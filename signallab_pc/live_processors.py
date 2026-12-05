"""Incremental processors for the live workflow compiler."""
from dataclasses import dataclass, replace
import math
from types import SimpleNamespace

import numpy as np

from .execution import ExecutionContext
from .experimental_dsp import _check_contiguous, _processed_context
from .experimental_signal import MAX_BLOCK_SAMPLES, ExperimentalContext, SampleBlock
from .jobs import checkpoint
from .operation_provenance import content_digest, settings_digest
from .operations import _discrete, scale_values
from .sequence_workflow import window_units
from .system_clock import validate_discrete_clocks
from .windowing import windowed_values


@dataclass(frozen=True, slots=True)
class FrameState:
    next_index: int
    context: ExperimentalContext
    pending: np.ndarray
    discontinuity: str
    lost_before: int | None


def frame_input(block, state):
    if state is None:
        return block.values, block.first_index, block.discontinuity, block.lost_before
    _check_contiguous(block, state.next_index, state.context)
    return (np.concatenate((state.pending, block.values)), block.first_index - len(state.pending),
            state.discontinuity, state.lost_before)


def frame_state(block, values, count, mark, loss):
    pending = values[count:].copy()
    pending.setflags(write=False)
    return FrameState(block.next_index, block.context, pending,
                      'continuous' if count else mark, 0 if count else loss)


@dataclass(frozen=True, slots=True)
class LiveInterval:
    first: int
    stop: int | None

    def process(self, block, state=None, *, execution=None):
        seen = state or 0
        next_seen = seen + len(block.values)
        start = max(0, self.first - seen)
        end = len(block.values) if self.stop is None else min(len(block.values), self.stop - seen)
        if end <= start:
            return None, next_seen
        if execution is not None:
            execution.checkpoint()
        # The first published block can skip samples intentionally. It is a new
        # observation segment and retains its physical sample clock.
        mark = 'restart' if seen <= self.first and start else block.discontinuity
        return SampleBlock(block.values[start:end], block.first_index + start, block.context, mark,
                           block.lost_before if not start else 0), next_seen


@dataclass(frozen=True, slots=True)
class WindowedLiveTransform:
    operation: str
    options: dict
    length: int

    def process(self, block, state=None, *, execution=None):
        ctx = execution or ExecutionContext()
        values, first, mark, loss = frame_input(block, state)
        count = len(values) // self.length * self.length
        if count > MAX_BLOCK_SAMPLES:
            raise ValueError('La operación por ventanas excede el máximo de muestras por bloque.')
        pending = frame_state(block, values, count, mark, loss)
        if not count:
            return None, pending
        context = _processed_context(block.context, {'operation': self.operation, 'window_samples': self.length},
                                     representation=block.context.representation)
        if self.operation == 'exp_normalize':
            context = replace(context, amplitude_units='1', full_scale=None, calibrated_watts_per_unit2=None)
        with ctx.reserve(count * 64):
            output = np.empty(count, dtype=complex)
            for start in range(0, count, self.length):
                ctx.checkpoint()
                stop = start + self.length
                source = SampleBlock(values[start:stop], first + start, block.context).to_signal()
                if self.operation == 'exp_normalize':
                    from .experimental_measurements import normalize_record
                    if not np.any(source.values):
                        output[start:stop] = 0
                        continue
                    result = normalize_record(source, **self.options, execution=ctx)
                elif self.operation == 'exp_wavelet':
                    from .wavelet_study import WaveletRequest, study_wavelet
                    result = study_wavelet(source, WaveletRequest(**self.options), execution=ctx).signal
                else:
                    from .experimental_time_frequency import analyze_stft, synthesize_stft
                    opts = self.options
                    length = opts['window_length'] or min(1024, self.length)
                    overlap = opts['overlap'] if opts['overlap'] is not None else length // 2
                    transformed = analyze_stft(source, length, overlap, opts['nfft'] or length,
                                               opts['window'], opts['beta'], boundary=opts['boundary'], execution=ctx)
                    result = synthesize_stft(transformed, execution=ctx)
                output[start:stop] = result.values
            ctx.checkpoint()
            return SampleBlock(output, first, context, mark, loss), pending


@dataclass(frozen=True, slots=True)
class LiveStateTrajectory:
    model: object
    request: object
    family: str
    channel: int
    component: int

    def process(self, block, state=None, *, execution=None):
        from .sampled_state import propagate_samples, state_step

        ctx = execution or ExecutionContext()
        if state is None:
            transition = state_step(self.model, 1 / block.context.clock.sample_rate_hz, 'hold')
            initial = self.request.initial if self.component != 1 else ()
            memory = np.asarray(initial or (0,) * self.model.states, dtype=complex)
        else:
            next_index, context, transition, memory = state
            _check_contiguous(block, next_index, context)
        values = block.values[:, None] if self.component != 2 else np.zeros((len(block.values), 1), dtype=complex)
        estimate = len(values) * (self.model.states + self.model.outputs + 2) * 64
        output, states = ctx.run(lambda: propagate_samples(self.model, transition, values, memory), work_bytes=estimate)
        next_memory = transition.A @ states[-1] + transition.left @ values[-1]
        if not np.isfinite(next_memory).all():
            raise ValueError('La simulación de estados excedió el rango numérico.')
        observed = {'outputs': output, 'states': states, 'inputs': values}[self.family][:, self.channel]
        representation = 'iq' if block.context.representation == 'iq' or any(
            np.any(array.imag) for array in (self.model.A, self.model.B, self.model.C, self.model.D)) or any(
            complex(value).imag for value in self.request.initial) else 'real'
        result_context = _processed_context(block.context, {'operation': 'state_simulate', 'family': self.family,
                                            'channel': self.channel + 1, 'component': self.component},
                                            representation=representation)
        result = SampleBlock(observed, block.first_index, result_context, block.discontinuity, block.lost_before)
        return result, (block.next_index, block.context, transition, next_memory)


class StreamingFixedFilter:
    """Reuse the exact casts and realization of the finite point-fixed engine."""

    def __init__(self, system, request, role='output'):
        from .fixed_filter import (_Cuts, _initial, _quantize_sections, validate_realization_size)
        from .system_conditions import require_causal_roc

        require_causal_roc(system)
        if system.domain != 'digital' or system.advance:
            raise ValueError('Punto fijo en vivo requiere un H(z) causal.')
        if request.tail or request.trace_states:
            raise ValueError('En vivo, desactivá los ceros finales y la traza de estados de punto fijo.')
        groups = ([(row[:3], row[3:]) for row in system.sos] if request.keep_sections and system.sos is not None
                  else [(system.b, system.a)])
        if any(np.any(np.asarray(b).imag) or np.any(np.asarray(a).imag) for b, a in groups):
            raise ValueError('Punto fijo requiere coeficientes reales. En I/Q se procesan ambas partes por separado.')
        validate_realization_size(len(system.b), len(system.a), 0 if system.sos is None else len(system.sos), 1, request)
        self.request, self.role, self.period = request, role, system.sample_period_s
        self.original, self.fixed, _ = _quantize_sections(groups, request, _Cuts(request), ExecutionContext())
        self.initial = _initial(self.original, request)
        self.limit = max(1, min(65536, 262144 // sum(len(group.b) + len(group.a) for group in self.fixed)))

    def process(self, block, state=None, *, execution=None):
        from fractions import Fraction
        from .fixed_filter import _Cuts, _identity, _section_step, _split_state

        ctx = execution or ExecutionContext()
        request, role = self.request, self.role
        machine = _Cuts(request)
        if state is None:
            if self.period is not None and not math.isclose(self.period, 1 / block.context.clock.sample_rate_hz, rel_tol=1e-12):
                raise ValueError('El período de punto fijo difiere del reloj del flujo.')
            groups = self.original if role == 'reference' else self.fixed
            initial = self.initial
            cast_state = _identity if role == 'reference' else machine
            states = tuple(_split_state(groups, values, cast_state) for values in
                           (initial, (Fraction(0),) * len(initial)))
        else:
            next_index, context, previous = state
            _check_contiguous(block, next_index, context)
            states = tuple([list(section) for section in lane] for lane in previous)
            groups = self.original if role == 'reference' else self.fixed
        if len(block.values) > self.limit:
            raise ValueError('El bloque supera el límite de trabajo de punto fijo.')
        exact = role == 'output'
        zero = Fraction(0) if exact else 0.
        convert = machine.convert if exact else _identity
        with ctx.reserve(len(block.values) * 32):
            values = np.zeros(len(block.values), dtype=complex)
            components = [(block.values.real, values.real)]
            if block.context.representation == 'iq':
                components.append((block.values.imag, values.imag))
            for (source, output), sections in zip(components, states):
                for offset, sample in enumerate(source):
                    if offset % 64 == 0:
                        ctx.checkpoint()
                    machine.index = block.first_index + offset
                    machine.section = 0
                    value = (machine.convert(Fraction.from_float(float(sample)), 'input') if role != 'reference'
                             else float(sample))
                    if not exact:
                        value = float(value)
                    for i, group in enumerate(groups):
                        machine.section = i
                        value, sections[i] = _section_step(group, sections[i], value, request.structure, convert, zero)
                    output[offset] = float(value)
            result_context = _processed_context(block.context, {'operation': 'fixed_realize', 'role': role,
                                                'request': request.document()}, representation=block.context.representation)
            result = SampleBlock(values, block.first_index, result_context, block.discontinuity, block.lost_before)
        return result, (block.next_index, block.context, tuple(tuple(tuple(g) for g in lane) for lane in states))


@dataclass(frozen=True, slots=True)
class LiveGain:
    factor: complex
    offset: complex

    def process(self, block, state=None, *, execution=None):
        context = execution or ExecutionContext()
        real = block.context.representation == 'real' and not (self.factor.imag or self.offset.imag)
        factor = self.factor.real if real else self.factor
        offset = self.offset.real if real else self.offset
        with context.reserve(64*len(block.values)):
            values = scale_values(block.values, factor, offset)
            target = _processed_context(block.context, {'operation':'signal_gain',
                                        'factor':[self.factor.real,self.factor.imag],
                                        'offset':[self.offset.real,self.offset.imag]},
                                        representation='real' if real else 'iq')
            output = SampleBlock(values, block.first_index, target, block.discontinuity, block.lost_before)
            context.checkpoint()
        return output, None


class LiveTaper:
    def __init__(self, window, repeat):
        from .model import Signal

        if not isinstance(window, Signal) or window.units != 'n' or not window_units(window.metadata.get('amplitude_units')):
            raise ValueError('La ventana en vivo debe aportar coeficientes adimensionales sobre n.')
        _discrete(window)
        self.window = window
        self.repeat = repeat
        self.complex_weights = bool(np.any(window.values.imag))
        self.settings = dict(operation='signal_taper', repeat=repeat, window_sha256=content_digest(window, checkpoint),
                             length=len(window.values), origin=window.origin)

    def _context(self, source):
        clock = source.clock
        reference = SimpleNamespace(origin=clock.anchor_index, metadata={
            'sample_rate_hz': clock.sample_rate_hz, 'time_start_s': clock.anchor_time_s})
        validate_discrete_clocks(reference, self.window)
        representation = 'iq' if self.complex_weights else source.representation
        result = _processed_context(source, self.settings, representation=representation)
        return replace(result, bandwidth_hz=None, full_scale=None, gain_db=None)

    def process(self, block, state=None, *, execution=None):
        execution = execution or ExecutionContext()
        with execution.reserve(88*len(block.values)):
            target = state[1] if state is not None and state[0] == block.context else self._context(block.context)
            weights = self.window.values if self.complex_weights else self.window.values.real
            values = windowed_values(block.values, block.first_index, weights, self.window.origin, self.repeat)
            result = SampleBlock(values, block.first_index, target, block.discontinuity, block.lost_before)
            execution.checkpoint()
        return result, (block.context, target)


@dataclass(frozen=True, slots=True)
class LivePair:
    """Combine the common indices of two live branches with bounded pending data."""
    operation: str
    alignment: str = 'index'

    def process(self, blocks, state=None, *, execution=None):
        pending, next_index = ((None,None),None) if state is None else state
        context = execution or ExecutionContext()
        size = sum(len(block.values) for block in (*pending, *blocks) if block is not None)
        with context.reserve(80*size):
            return self._combine(pending, next_index, blocks, context)

    def _combine(self, pending, next_index, blocks, context):
        def extend(old, new):
            if new is None:
                return old
            if old is None or new.discontinuity != 'continuous':
                return new
            _check_contiguous(new,old.next_index,old.context)
            if len(old.values)+len(new.values)>MAX_BLOCK_SAMPLES:
                raise ValueError('La combinación en vivo acumula demasiadas muestras. Usá ramas con retardos y longitudes compatibles.')
            return SampleBlock(np.concatenate((old.values,new.values)),old.first_index,old.context,
                               old.discontinuity,old.lost_before)

        def tail(block, first):
            if first >= block.next_index:
                return None
            if first <= block.first_index:
                return block
            return SampleBlock(block.values[first-block.first_index:],first,block.context)

        left,right = (extend(old,new) for old,new in zip(pending,blocks,strict=True))
        if left is None or right is None:
            return None, ((left,right),next_index)
        a,b = left.context,right.context
        product = self.operation == 'signal_product'
        if a.clock.sample_rate_hz!=b.clock.sample_rate_hz or a.center_hz!=b.center_hz:
            raise ValueError('La combinación en vivo requiere igual Fs y centro en ambas ramas.')
        if not product and a.amplitude_units!=b.amplitude_units:
            raise ValueError('La suma o diferencia en vivo requiere las mismas unidades de amplitud en ambas ramas.')
        first=max(left.first_index,right.first_index)
        last=min(left.next_index,right.next_index)
        if self.alignment=='physical' or self.operation!='compare':
            t1,t2=a.clock.time_at(first),b.clock.time_at(first)
            if (self.alignment=='physical' and (t1 is None or t2 is None)
                    or t1 is not None and t2 is not None and abs(t1-t2)>.25/a.clock.sample_rate_hz):
                raise ValueError('La alineación física requiere relojes con el mismo tiempo para cada índice.')
        if last<=first:
            return None, ((tail(left,first),tail(right,first)),next_index)
        left_values=left.values[first-left.first_index:last-left.first_index]
        right_values=right.values[first-right.first_index:last-right.first_index]
        representation='real' if a.representation==b.representation=='real' else 'iq'
        operation = 'live_difference' if self.operation == 'compare' else self.operation
        metadata = {'operation':operation,'alignment':self.alignment}
        if self.operation != 'compare':
            metadata['second_context_sha256'] = settings_digest(b.document())
        result_context = _processed_context(a, metadata,
                                            representation=representation, changed_center=product)
        if product:
            left_units, right_units = a.amplitude_units, b.amplitude_units
            units = (left_units if right_units == '1' else right_units if left_units == '1'
                     else 'arbitrary' if 'arbitrary' in (left_units, right_units)
                     else f'{left_units}·{right_units}')
            result_context=replace(result_context,amplitude_units=units,calibrated_watts_per_unit2=None,
                                   gain_db=None,bandwidth_hz=None,full_scale=None)
        elif a.calibrated_watts_per_unit2!=b.calibrated_watts_per_unit2:
            result_context=replace(result_context,calibrated_watts_per_unit2=None)
        mark='restart' if (next_index is not None and next_index!=first or
                           any(item.discontinuity!='continuous' for item in (left,right))) else 'continuous'
        loss=0
        if (self.operation!='compare' and left.first_index==right.first_index
                and left.discontinuity==right.discontinuity!='continuous' and left.lost_before==right.lost_before):
            mark,loss=left.discontinuity,left.lost_before
        with np.errstate(over='ignore',invalid='ignore'):
            combine = {'compare':np.subtract, 'signal_sum':np.add, 'signal_product':np.multiply}
            result=SampleBlock(combine[self.operation](left_values,right_values),first,result_context,mark,loss)
        context.checkpoint()
        return result, ((tail(left,last),tail(right,last)),last)
