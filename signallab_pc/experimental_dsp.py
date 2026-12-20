"""Clocked NCO, causal filters, and streaming digital frequency conversion."""

from dataclasses import dataclass, replace
from fractions import Fraction
import math

import numpy as np
from scipy import signal as scipy_signal

from .communications_data import immutable_array
from .execution import ExecutionContext
from .experimental_generation import MAX_RECORD_SAMPLES
from .experimental_signal import (
    ExperimentalContext, MAX_BLOCK_SAMPLES, SampleBlock, _finite, _index, _json_document, concatenate_blocks,
)
from .filters import Transfer
from .repeated_filter import RepeatedFilter
from .multirate_stream import MAX_BLOCK, MAX_OUTPUT, MAX_PRODUCTS, PolyphasePlan, PolyphaseState, filter_block
from .operation_provenance import settings_digest
from .resources import ResourceLimitError


PHASE_MODULUS = 1 << 64
MAX_FILTER_ORDER = 1024


def _frequency(value, rate):
    frequency = _finite(value, 'Frecuencia')
    if abs(frequency) > rate / 2:
        raise ValueError('La frecuencia de mezcla excede la banda de Nyquist del reloj aplicable.')
    return frequency


@dataclass(frozen=True, slots=True)
class OscillatorState:
    rate_hz: float
    frequency_hz: float
    phase_word: int = 0

    def __post_init__(self):
        rate = _finite(self.rate_hz, 'Fs del oscilador', positive=True)
        object.__setattr__(self, 'rate_hz', rate)
        object.__setattr__(self, 'frequency_hz', _frequency(self.frequency_hz, rate))
        if type(self.phase_word) is not int or not 0 <= self.phase_word < PHASE_MODULUS:
            raise ValueError('La fase interna debe ser una palabra de 64 bits sin signo.')

    @classmethod
    def start(cls, rate, frequency, phase_rad=0.):
        phase = math.remainder(_finite(phase_rad, 'Fase inicial'), math.tau)
        word = round(Fraction(phase) / Fraction(math.tau) * PHASE_MODULUS) % PHASE_MODULUS
        return cls(rate, frequency, word)

    def retune(self, frequency_hz):
        """Set the frequency for future samples, keeping the phase of the next sample."""
        return replace(self, frequency_hz=frequency_hz)

    @property
    def increment(self):
        return round(Fraction(self.frequency_hz) / Fraction(self.rate_hz) * PHASE_MODULUS) % PHASE_MODULUS

    def advance(self, samples):
        if type(samples) is not int or samples < 0:
            raise ValueError('Avanzá una cantidad entera no negativa de muestras.')
        return replace(self, phase_word=(self.phase_word + samples * self.increment) % PHASE_MODULUS)


def oscillate(state: OscillatorState, count: int, *, execution=None):
    if not isinstance(state, OscillatorState):
        raise TypeError('Se requiere el estado de un oscilador.')
    if type(count) is not int or not 1 <= count <= MAX_BLOCK_SAMPLES:
        raise ResourceLimitError('El oscilador requiere un bloque con cantidad acotada de muestras.')
    ctx = execution or ExecutionContext()
    with ctx.reserve(count * 72):
        values = oscillator_at(state, np.arange(count, dtype=np.uint64))
        updated = state.advance(count)
        ctx.checkpoint()
    return values, updated


def oscillator_at(state: OscillatorState, offsets: np.ndarray):
    """Evaluate the same phase accumulator at given nonnegative sample offsets."""
    words = offsets.astype(np.uint64, copy=False) * np.uint64(state.increment) + np.uint64(state.phase_word)
    turns = words.astype(np.float64) * (1 / PHASE_MODULUS)
    return np.exp(1j * math.tau * turns)


def _pairs(values):
    return [[complex(value).real, complex(value).imag] for value in values]


@dataclass(frozen=True, slots=True)
class FilterState:
    plan_digest: str
    input_context: ExperimentalContext
    output_context: ExperimentalContext
    next_index: int
    memory: tuple


class StreamingFilter:
    """Apply the existing causal transfer (BA or SOS) with explicit final state."""

    def __init__(self, transfer: Transfer):
        if not isinstance(transfer, Transfer) or transfer.domain != 'digital' or transfer.advance or (
                transfer.roc is not None and transfer.roc.get('mode') != 'right'):
            raise ValueError('Se requiere un filtro digital causal para procesamiento incremental.')
        if max(len(transfer.a), len(transfer.b)) - 1 > MAX_FILTER_ORDER:
            raise ResourceLimitError('El orden del filtro incremental excede el límite.')
        self.b = immutable_array(transfer.b, np.complex128)
        self.a = immutable_array(transfer.a, np.complex128)
        self.sos = transfer.sos.copy() if transfer.sos is not None else None
        if self.sos is not None:
            self.sos.setflags(write=False)
        self.period = transfer.sample_period_s
        self.state_shape = (len(self.sos), 2) if self.sos is not None else (max(len(self.b), len(self.a))-1,)
        self.cascade = RepeatedFilter.build(self.b, self.a) if self.sos is None else None
        settings = {'b': _pairs(self.b), 'a': _pairs(self.a), 'sample_period_s': self.period,
                    'sos': None if self.sos is None else self.sos.tolist()}
        if self.cascade:
            self.state_shape = (self.cascade.size,)
            settings['repeated_factors'] = [_pairs(row) for row in self.cascade.factors]
            if self.cascade.forced:
                settings['reduced_forcing'] = {
                    'offset': self.cascade.original_size,
                    'b': _pairs(self.cascade.forced.b),
                    'denominators': [_pairs(row) for row in self.cascade.forced.factors],
                }
        self.digest = settings_digest(settings)

    def start(self, block: SampleBlock, initial_state=None):
        context = block.context
        rate = context.clock.sample_rate_hz
        if self.period is not None and not math.isclose(self.period, 1/rate, rel_tol=1e-12):
            raise ValueError('El período del filtro difiere del reloj del flujo.')
        if initial_state is None:
            memory = np.zeros(self.state_shape, dtype=np.complex128)
        else:
            memory = np.asarray(initial_state, dtype=np.complex128)
            if self.cascade and memory.shape == (self.cascade.order,):
                memory = self.cascade.start(memory)
            if memory.shape != self.state_shape or not np.isfinite(memory).all():
                raise ValueError('El estado inicial no coincide con la realización del filtro.')
        representation = 'iq' if np.any(self.b.imag) or np.any(self.a.imag) or np.any(memory.imag) else context.representation
        output = _processed_context(context, {'filter_sha256': self.digest}, representation=representation)
        return FilterState(self.digest, context, output, block.first_index, tuple(memory.ravel()))

    def process(self, block: SampleBlock, state: FilterState | None = None, *, initial_state=None, execution=None):
        if not isinstance(block, SampleBlock):
            raise TypeError('Se requiere un bloque de señal experimental.')
        if state is None:
            state = self.start(block, initial_state)
        else:
            if not isinstance(state, FilterState) or state.plan_digest != self.digest or initial_state is not None:
                raise ValueError('El estado debe corresponder al mismo filtro. Usá estado inicial al empezar un segmento.')
            _check_contiguous(block, state.next_index, state.input_context)
        ctx = execution or ExecutionContext()
        count = len(block.values)
        extra = 64*min(count, 4096) if self.cascade else 0
        with ctx.reserve(count * 80 + math.prod(self.state_shape) * 64 + extra):
            values = np.empty(count, dtype=np.complex128)
            memory = np.array(state.memory, dtype=np.complex128).reshape(self.state_shape)
            sections = None if self.sos is None else self.sos.copy()
            for begin in range(0, count, 4096):
                ctx.checkpoint()
                end = min(count, begin+4096)
                piece = block.values[begin:end]
                if self.cascade:
                    values[begin:end], memory = self.cascade.process(piece, memory, ctx.checkpoint)
                elif sections is None:
                    values[begin:end], memory = scipy_signal.lfilter(self.b, self.a, piece, zi=memory)
                else:
                    values[begin:end], memory = scipy_signal.sosfilt(sections, piece, zi=memory)
                if not np.isfinite(values[begin:end]).all() or not np.isfinite(memory).all():
                    raise FloatingPointError('El procesamiento causal excede el rango de float64.')
            output = SampleBlock(values, block.first_index, state.output_context, block.discontinuity, block.lost_before)
            updated = replace(state, next_index=block.next_index, memory=tuple(memory.ravel()))
            ctx.checkpoint()
        return output, updated


def _check_contiguous(block, next_index, input_context):
    if block.first_index != next_index or block.context != input_context or block.discontinuity != 'continuous':
        raise ValueError('El flujo perdió continuidad de índice, reloj o configuración. Iniciá un segmento nuevo.')


def _processed_context(source, operation, *, representation='iq', clock=None, center_hz=None, changed_center=False):
    settings = {'source_context_sha256': settings_digest(source.document()), 'processing': operation}
    return replace(source, clock=source.clock if clock is None else clock, representation=representation,
                   sample_format='rf64_le' if representation == 'real' else 'cf64_le', scale=1.,
                   center_hz=center_hz if changed_center else source.center_hz,
                   calibrated_watts_per_unit2=(source.calibrated_watts_per_unit2 if representation == source.representation else None),
                   configuration_json=_json_document(settings))


def filter_record(source, transfer, *, block_size=8192, execution=None):
    """Apply a causal filter to a finite clocked record while carrying state across blocks."""
    if type(block_size) is not int or not 1 <= block_size <= MAX_BLOCK_SAMPLES:
        raise ValueError('Ingresá una cantidad válida de muestras por bloque.')
    plan = StreamingFilter(transfer)
    count = len(source.values)
    if not 1 <= count <= MAX_RECORD_SAMPLES:
        raise ResourceLimitError('El registro excede la capacidad finita del filtro.')
    ctx = execution or ExecutionContext()
    state = None

    def blocks():
        nonlocal state
        for start in range(0,count,block_size):
            source_block=SampleBlock.from_signal(source,start=start,stop=min(count,start+block_size))
            output,state=plan.process(source_block,state,execution=ctx)
            yield output

    result = concatenate_blocks(blocks(),name=f'{transfer.name} · {source.name}',context=ctx,max_samples=count)
    result.units = source.units
    result.metadata.update(operation='experimental_filter',experimental_filter={
        'filter_sha256':plan.digest,'block_size':block_size,'initial_state':'zero',
        'state_shape':list(plan.state_shape),'final_state':_pairs(state.memory),
        'boundary':'causal, output length equal to input length'})
    if plan.cascade:
        result.metadata['experimental_filter']['repeated_factors'] = [_pairs(row) for row in plan.cascade.factors]
        if plan.cascade.forced:
            result.metadata['experimental_filter']['reduced_forcing_offset'] = plan.cascade.original_size
    return result


@dataclass(frozen=True, slots=True)
class ConversionPlan:
    mode: str
    offset_hz: float
    rate_plan: PolyphasePlan
    phase_rad: float = 0.
    output_origin: int = 0

    def __post_init__(self):
        if self.mode not in ('ddc', 'duc'):
            raise ValueError('Elegí DDC o DUC.')
        if not isinstance(self.rate_plan, PolyphasePlan):
            raise ValueError('La conversión requiere el plan FIR polifásico de SignalLab.')
        object.__setattr__(self, 'offset_hz', _finite(self.offset_hz, 'Desplazamiento'))
        object.__setattr__(self, 'phase_rad', _finite(self.phase_rad, 'Fase inicial'))
        object.__setattr__(self, 'output_origin', _index(self.output_origin, 'Origen de la salida'))

    def output_count(self, count, *, flush=False):
        if type(count) is not int or count < 1 or type(flush) is not bool:
            raise ValueError('La conversión necesita un registro finito y un modo de vaciado explícito.')
        rate = self.rate_plan
        last = (count-1)*rate.up + (len(rate.taps)-1 if flush else min(rate.up-1, len(rate.taps)-1))
        output = (last-rate.phase)//rate.down+1
        if output < 1:
            raise ValueError('No hay muestras de salida para la fase y el intervalo elegidos.')
        if output > MAX_RECORD_SAMPLES:
            raise ResourceLimitError('La conversión excede la capacidad de un registro finito.')
        return output


@dataclass(frozen=True, slots=True)
class ConversionState:
    plan: ConversionPlan
    input_context: ExperimentalContext
    output_context: ExperimentalContext
    next_index: int
    phase: OscillatorState
    resampling: PolyphaseState
    pending_discontinuity: str
    pending_lost: int | None
    emitted: bool = False


def _start_conversion(plan, block):
    source = block.context
    clock = source.clock
    rate = clock.sample_rate_hz
    ratio = plan.rate_plan
    output_rate = _finite(rate * (ratio.up / ratio.down), 'Fs convertida', positive=True)
    time = clock.time_at(block.first_index)
    if time is not None:
        time += (ratio.phase / ratio.up) / rate
    # An arbitrary new origin describes the output grid. Its first sample is the
    # requested decimation phase on the intermediate clock.
    same_anchor = ratio.phase == 0 and block.first_index == clock.anchor_index
    converted_clock = replace(clock, anchor_index=plan.output_origin, sample_rate_hz=output_rate, anchor_time_s=time,
                              timestamp_utc=clock.timestamp_utc if same_anchor else None)
    translation = -plan.offset_hz if plan.mode == 'ddc' else plan.offset_hz
    oscillator_rate = rate if plan.mode == 'ddc' else output_rate
    phase = OscillatorState.start(oscillator_rate, translation, plan.phase_rad)
    center = None if source.center_hz is None else source.center_hz - translation
    settings = {'operation': plan.mode, 'translation_hz': translation, 'rate_plan_sha256': ratio.digest,
                'output_origin': plan.output_origin, 'input_first_index': block.first_index,
                'phase_rad': plan.phase_rad, 'boundary': 'zero before segment', 'input_lost_before': block.lost_before,
                'causal_fir_delay': 'determined by supplied coefficients'}
    output_context = _processed_context(source, settings, clock=converted_clock, center_hz=center, changed_center=True)
    output_context = replace(output_context, bandwidth_hz=None)
    # A count of missing input samples is not a count of missing output samples.
    initial = 'restart' if block.discontinuity != 'continuous' else 'continuous'
    return ConversionState(plan, source, output_context, block.first_index, phase, ratio.start(), initial, 0)


def convert_frequency(plan: ConversionPlan, block: SampleBlock, state: ConversionState | None = None, *, execution=None):
    """DDC mixes before the FIR/rate stage; DUC mixes after it."""
    if not isinstance(plan, ConversionPlan) or not isinstance(block, SampleBlock):
        raise TypeError('Se requieren un plan y un bloque experimental.')
    ctx = execution or ExecutionContext()
    ctx.checkpoint()
    if state is None:
        state = _start_conversion(plan, block)
    else:
        if not isinstance(state, ConversionState) or plan != state.plan or state.resampling.finalized:
            raise ValueError('El estado no corresponde al plan de conversión activo.')
        _check_contiguous(block, state.next_index, state.input_context)
    samples = block.values
    phase = state.phase
    with ctx.reserve(len(samples) * 48):
        if plan.mode == 'ddc':
            oscillator, phase = oscillate(phase, len(samples), execution=ctx)
            samples = oscillator * samples
        resampled = filter_block(plan.rate_plan, samples, state.resampling, context=ctx)
        updated = replace(state, next_index=block.next_index, phase=phase, resampling=resampled.state)
        return _conversion_output(resampled, updated, ctx)


def _conversion_output(filtered, state, ctx):
    values = filtered.values
    if not len(values):
        ctx.checkpoint()
        return None, state
    with ctx.reserve(len(values) * 64):
        if state.plan.mode == 'duc':
            oscillator, phase = oscillate(state.phase, len(values), execution=ctx)
            values = values * oscillator
            state = replace(state, phase=phase)
        origin = state.plan.output_origin + filtered.first_output
        output = SampleBlock(values, origin, state.output_context,
                             'continuous' if state.emitted else state.pending_discontinuity,
                             0 if state.emitted else state.pending_lost)
        ctx.checkpoint()
    return output, replace(state, emitted=True)


def finish_conversion(state: ConversionState, *, flush=False, execution=None):
    """Finalize input, optionally exposing the finite zero-extended FIR tail."""
    if not isinstance(state, ConversionState) or state.resampling.finalized or type(flush) is not bool:
        raise ValueError('Se requiere un estado activo y una decisión explícita de vaciado.')
    ctx = execution or ExecutionContext()
    ctx.checkpoint()
    if not flush:
        return None, replace(state, resampling=replace(state.resampling, finalized=True))
    filtered = filter_block(state.plan.rate_plan, [], state.resampling, final=True, context=ctx)
    return _conversion_output(filtered, replace(state, resampling=filtered.state), ctx)


def convert_record(source, plan: ConversionPlan, *, block_size=8192, flush=False, execution=None):
    """Finite-record boundary of the same DDC/DUC engine used by live streams."""
    if not isinstance(plan, ConversionPlan) or type(block_size) is not int or block_size < 1 or type(flush) is not bool:
        raise ValueError('Se requieren un plan, una cantidad entera de muestras por bloque y el modo de vaciado.')
    count = len(source.values)
    rate = plan.rate_plan
    output_count = plan.output_count(count, flush=flush)
    per_sample = (len(rate.taps)+rate.up-1)//rate.up
    per_block = min(MAX_OUTPUT, MAX_PRODUCTS//per_sample)
    block_size = min(MAX_BLOCK, block_size, max(1, (per_block-1)*rate.down//rate.up))
    ctx = execution or ExecutionContext()

    def blocks():
        state = None
        for start in range(0, count, block_size):
            source_block = SampleBlock.from_signal(source, start=start, stop=min(count, start+block_size))
            output, state = convert_frequency(plan, source_block, state, execution=ctx)
            if output is not None:
                yield output
        tail, _ = finish_conversion(state, flush=flush, execution=ctx)
        if tail is not None:
            yield tail

    return concatenate_blocks(blocks(), name=f'{plan.mode.upper()} · {source.name}', context=ctx,
                              max_samples=output_count)
