"""Composition, envelopes and fractional shifts of finite experimental records."""

from dataclasses import replace
import math
from numbers import Number

import numpy as np
from scipy.signal import convolve

from .execution import ExecutionContext
from .experimental_generation import MAX_RECORD_SAMPLES
from .experimental_signal import SampleBlock, _finite
from .model import Signal
from .resources import ResourceLimitError
from .spectral_scaling import bounded, restore_scale


EDIT_TITLES = {
    'concatenate': 'Concatenar registros', 'repeat': 'Repetir un registro',
    'delay': 'Aplicar retardo', 'gain': 'Ajustar amplitud y fase',
    'envelope': 'Aplicar una envolvente', 'normalize': 'Normalizar un registro',
}


def _count_ok(count):
    if not 1 <= count <= MAX_RECORD_SAMPLES:
        raise ResourceLimitError('La edición excede el límite de muestras de un registro finito.')


def _output(values, source, context, origin, operation, parameters, *, lost_before=0, discontinuity='continuous'):
    context.clock.validate(origin, len(values))
    metadata = {k: v for k, v in source.metadata.items() if k not in (
        'time_start_s', 'center_frequency_hz', 'communications_representation', 'calculated_formula',
        'normalization', 'full_axis_definition', 'periodic_definition', 'period_samples', 'period_s',
        'temporal_formula', 'inverse_model', 'derivation', 'derivation_operation', 'core_provenance', 'time_mapping',
    )}
    metadata.update(context.signal_metadata(origin, discontinuity, lost_before),
                    operation=operation, experimental_edit=parameters)
    return Signal(values, origin, units=source.units, name=source.name, metadata=metadata)


def _synthetic_grid(block):
    clock = replace(block.context.clock, source='synthetic', timestamp_utc=None)
    return replace(block.context, clock=clock, index_basis='sample_clock')


def _clock_matches(first, second, rate):
    if first is None or second is None:
        return first is second
    tolerance = min(.25/rate, 2*max(math.ulp(first), math.ulp(second)))
    return abs(first-second) <= tolerance


def relabel_clock(source, new_origin, *, values_changed=False):
    """Relabel a discrete index without shifting its observation in physical time."""
    from .experimental_signal import ExperimentalContext
    context = ExperimentalContext.from_document(source.metadata['experimental'])
    clock = context.clock
    if new_origin != source.origin:
        clock = replace(clock, anchor_index=clock.anchor_index+new_origin-source.origin)
        context = replace(context, clock=clock)
    if values_changed and context.representation == 'real' and np.any(source.values.imag):
        context = replace(context, representation='iq', sample_format='cf64_le', calibrated_watts_per_unit2=None)
    clock.validate(new_origin, len(source.values))
    return context.signal_metadata(new_origin, source.metadata.get('discontinuity','continuous'),
                                   source.metadata.get('lost_before',0))


def select_interval(source, start, stop=None, *, execution=None):
    """Cut out observed samples using offsets and retain their original clock."""
    count = len(source.values)
    stop = count if stop is None else stop
    if type(start) is not int or type(stop) is not int or not 0 <= start < stop <= count:
        raise ValueError('El intervalo [inicio, fin) debe estar dentro del registro.')
    _count_ok(stop-start)
    first = SampleBlock.from_signal(source, start=start, stop=start+1)
    ctx = execution or ExecutionContext()
    with ctx.reserve((stop-start)*32):
        result = _output(source.values[start:stop], source, first.context, first.first_index,
                         'experimental_interval', {'start': start, 'stop': stop},
                         lost_before=first.lost_before, discontinuity=first.discontinuity)
        ctx.checkpoint()
    # A selection changes the interval, while any sample-wise normalization
    # already applied to those samples remains part of their measurement basis.
    if 'normalization' in source.metadata:
        result.metadata['normalization'] = source.metadata['normalization']
    return result


def concatenate_records(records, *, placement='contiguous', execution=None):
    """Join records on an explicit grid, with stricter default than reindexing."""
    if not isinstance(records, (tuple, list)) or not 1 <= len(records) <= 1024:
        raise ValueError('Elegí entre 1 y 1024 registros.')
    if placement not in ('contiguous', 'append'):
        raise ValueError('Elegí continuidad de reloj o anexado con índices nuevos.')
    captured = [SampleBlock.from_signal(record, stop=1) for record in records]
    first = captured[0]
    metadata = first.context
    count = sum(len(record.values) for record in records)
    _count_ok(count)
    metadata.clock.validate(first.first_index, count)
    offset = 0
    for record, block in zip(records, captured):
        candidate = block.context
        # The concatenated record has one rate, scale, amplitude unit and RF reference.
        if (candidate.clock.sample_rate_hz, candidate.representation, candidate.center_hz, candidate.bandwidth_hz,
                candidate.amplitude_units, candidate.gain_db, candidate.full_scale, candidate.calibrated_watts_per_unit2) != (
                metadata.clock.sample_rate_hz, metadata.representation, metadata.center_hz, metadata.bandwidth_hz,
                metadata.amplitude_units, metadata.gain_db, metadata.full_scale, metadata.calibrated_watts_per_unit2):
            raise ValueError('Los registros difieren en reloj, representación, banda base, ganancia, unidades o calibración.')
        if offset and placement == 'contiguous':
            expected = first.first_index + offset
            time = metadata.clock.time_at(expected)
            other_time = candidate.clock.time_at(block.first_index)
            if (block.discontinuity != 'continuous' or block.first_index != expected
                    or candidate.clock.source != metadata.clock.source or candidate.index_basis != metadata.index_basis
                    or not _clock_matches(time, other_time, metadata.clock.sample_rate_hz)):
                raise ValueError('Los registros no son segmentos contiguos con el mismo reloj.')
        offset += len(record.values)
    ctx = execution or ExecutionContext()
    with ctx.reserve(count * 48):
        values = np.concatenate([record.values for record in records])
        target = metadata if placement == 'contiguous' else _synthetic_grid(first)
        result = _output(values, records[0], target, first.first_index, 'experimental_concatenate',
                         {'placement': placement, 'records': [
                             {'name': record.name, 'first_index': record.origin, 'sample_count': len(record.values),
                              'time_start_s': block.context.clock.time_at(block.first_index),
                              'discontinuity': block.discontinuity, 'lost_before': block.lost_before}
                             for record, block in zip(records, captured)]},
                         lost_before=first.lost_before if target is metadata else 0,
                         discontinuity=first.discontinuity if target is metadata else 'continuous')
        ctx.checkpoint()
    return result


def repeat_record(source, repetitions, *, execution=None):
    if type(repetitions) is not int or not 1 <= repetitions <= MAX_RECORD_SAMPLES:
        raise ValueError('La cantidad de copias debe ser entera y positiva.')
    first = SampleBlock.from_signal(source, stop=1)
    count = len(source.values) * repetitions
    _count_ok(count)
    ctx = execution or ExecutionContext()
    with ctx.reserve(count * 48):
        result = _output(np.tile(source.values, repetitions), source, _synthetic_grid(first), first.first_index,
                         'experimental_repeat', {'repetitions': repetitions, 'period_samples': len(source.values),
                                                 'source_discontinuity': first.discontinuity,
                                                 'source_lost_before': first.lost_before})
        ctx.checkpoint()
    return result


def apply_envelope(source, envelope, *, execution=None):
    """Apply a dimensionless real or complex gain per sample."""
    first = SampleBlock.from_signal(source, stop=1)
    count = len(source.values)
    _count_ok(count)
    if not isinstance(envelope, (np.ndarray, list, tuple)) or isinstance(envelope, np.ndarray) and envelope.ndim != 1 or len(envelope) != count:
        raise ValueError('La envolvente necesita una ganancia por muestra.')
    ctx = execution or ExecutionContext()
    with ctx.reserve(count * 96):
        if not isinstance(envelope, np.ndarray) and any(not isinstance(value, Number) for value in envelope):
            raise ValueError('Las ganancias de la envolvente deben ser escalares numéricos.')
        gains = np.asarray(envelope)
        if gains.shape != (count,) or gains.dtype.kind not in 'bfiuc' or not np.isfinite(gains).all():
            raise ValueError('Las ganancias de la envolvente deben ser escalares finitos.')
        from hashlib import sha256
        receipt = {'gain_hash': sha256(np.ascontiguousarray(gains, dtype='<c16')).hexdigest(),
                   'rule': 'sample-index product', 'samples': count}
        return _multiply(source, gains, first, 'experimental_envelope', receipt, ctx)


def _multiply(source, gain, first, operation, receipt, context):
    from .operation_provenance import settings_digest
    with np.errstate(over='ignore', invalid='ignore', under='ignore'):
        values = source.values * gain
    if not np.isfinite(values).all():
        raise FloatingPointError('La multiplicación excede el rango de amplitudes finitas.')
    target = first.context
    if target.representation == 'real' and np.any(values.imag):
        target = replace(target, representation='iq', sample_format='cf64_le', calibrated_watts_per_unit2=None)
    result = _output(values, source, target, first.first_index,
                     operation, {**receipt, 'settings_hash': settings_digest(receipt)},
                     lost_before=first.lost_before, discontinuity=first.discontinuity)
    context.checkpoint()
    return result


def envelope_record(source, envelope, *, execution=None):
    """Multiply by an indexed dimensionless record, checking any declared clock."""
    from .distributions import regular_only
    from .signal_semantics import require_temporal
    require_temporal(envelope)
    regular_only(envelope, 'La envolvente')
    first = SampleBlock.from_signal(source, stop=1)
    if (envelope.domain != 'discrete' or envelope.origin != source.origin
            or len(envelope.values) != len(source.values)):
        raise ValueError('La envolvente debe cubrir exactamente los mismos índices que la señal.')
    if envelope.metadata.get('amplitude_units') not in (None, 'arbitrary', '1'):
        raise ValueError('La envolvente representa una ganancia adimensional.')
    if envelope.metadata.get('sample_rate_hz') is not None:
        gain = SampleBlock.from_signal(envelope, stop=1)
        if gain.context.clock.sample_rate_hz != first.context.clock.sample_rate_hz:
            raise ValueError('La envolvente debe usar la misma Fs que la señal.')
        time = first.context.clock.time_at(source.origin)
        gain_time = gain.context.clock.time_at(envelope.origin)
        if gain_time is not None and not _clock_matches(time, gain_time, first.context.clock.sample_rate_hz):
            raise ValueError('La envolvente debe usar el mismo origen temporal que la señal.')
    return apply_envelope(source, envelope.values, execution=execution)


def apply_gain(source, amplitude=1., phase_rad=0., *, execution=None):
    """Apply a uniform nonnegative amplitude factor and a phase rotation in radians."""
    amplitude = _finite(amplitude, 'Factor de amplitud')
    phase_rad = _finite(phase_rad, 'Fase')
    if amplitude < 0:
        raise ValueError('El factor de amplitud debe ser no negativo. Usá π para invertir el signo.')
    count = len(source.values)
    _count_ok(count)
    first = SampleBlock.from_signal(source, stop=1)
    angle = math.remainder(phase_rad, math.tau)
    rotations = {0.: 1., math.pi: -1., -math.pi: -1., math.pi/2: 1j, -math.pi/2: -1j}
    gain = amplitude * rotations.get(angle, complex(math.cos(angle), math.sin(angle)))
    ctx = execution or ExecutionContext()
    with ctx.reserve(count * 64):
        return _multiply(source, gain, first, 'experimental_gain', {'amplitude': amplitude, 'phase_rad': phase_rad}, ctx)


def fractional_delay(source, delay_samples, *, half_length=32, beta=8.6, execution=None):
    """Shift by integer indices and a Kaiser-windowed sinc, with zero extension."""
    delay = _finite(delay_samples, 'Retardo en muestras')
    if type(half_length) is not int or not 4 <= half_length <= 2048:
        raise ValueError('La semilongitud FIR debe ser un entero entre 4 y 2048.')
    beta = _finite(beta, 'Beta de Kaiser')
    if not 0 <= beta <= 30:
        raise ValueError('Beta de Kaiser debe estar entre 0 y 30.')
    integer = round(delay)
    residual = delay - integer
    first = SampleBlock.from_signal(source, stop=1)
    count = len(source.values)
    _count_ok(count)
    origin = first.first_index + integer
    target = first.context
    time_start = target.clock.validate(origin, count)
    if first.lost_before is None and time_start is not None and origin != target.clock.anchor_index:
        target = replace(target, clock=replace(target.clock, anchor_index=origin, anchor_time_s=time_start, timestamp_utc=None))
    ctx = execution or ExecutionContext()
    with ctx.reserve((count + 2 * half_length + 1) * 192):
        weights = None
        values = source.values
        if residual:
            coordinates = np.arange(-half_length, half_length + 1)
            weights = np.sinc(coordinates - residual) * np.kaiser(len(coordinates), beta)
            weights /= math.fsum(weights)
            scaled, exponent = bounded(source.values)
            values = restore_scale(convolve(scaled, weights, mode='same'), exponent)
        result = _output(values, source, target, origin, 'experimental_delay',
                         {'delay_samples': delay, 'integer_shift': integer, 'sinc_offset': residual,
                          'boundary': 'zero', 'half_length': half_length, 'beta': beta,
                          'fir': weights.tolist() if weights is not None else None},
                         lost_before=first.lost_before, discontinuity=first.discontinuity)
        ctx.checkpoint()
    return result


def edit_clocked_record(operation, source, *, other=None, execution=None, **settings):
    """Execute a finite edit used by the desktop and CLI records."""
    from .experimental_measurements import normalize_record
    if operation not in EDIT_TITLES:
        raise ValueError('Elegí una operación de edición de registros.')
    if (operation in ('concatenate', 'envelope')) != (other is not None):
        raise ValueError('La operación requiere dos registros.' if other is None else 'La operación usa un solo registro.')
    if operation == 'concatenate':
        return concatenate_records([source, other], execution=execution, **settings)
    if operation == 'envelope':
        if settings:
            raise ValueError('La envolvente se define mediante sus muestras.')
        return envelope_record(source, other, execution=execution)
    handlers = {'repeat': repeat_record, 'delay': fractional_delay, 'gain': apply_gain, 'normalize': normalize_record}
    return handlers[operation](source, execution=execution, **settings)
