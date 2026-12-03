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


def _count_ok(count):
    if not 1 <= count <= MAX_RECORD_SAMPLES:
        raise ResourceLimitError('La edición excede el límite de muestras de un registro finito.')


def _output(values, source, context, origin, operation, parameters, *, lost_before=0, discontinuity='continuous'):
    context.clock.validate(origin, len(values))
    metadata = {k: v for k, v in source.metadata.items() if k not in (
        'time_start_s', 'center_frequency_hz', 'communications_representation', 'calculated_formula',
        'normalization', 'full_axis_definition', 'periodic_definition',
    )}
    metadata.update(context.signal_metadata(origin, discontinuity, lost_before),
                    operation=operation, experimental_edit=parameters)
    return Signal(values, origin, name=source.name, metadata=metadata)


def _synthetic_grid(block):
    clock = replace(block.context.clock, source='synthetic', timestamp_utc=None)
    return replace(block.context, clock=clock, index_basis='sample_clock')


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
    result.units = source.units
    result.metadata.pop('core_provenance', None)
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
            tolerance = min(.25/metadata.clock.sample_rate_hz, 2*max(math.ulp(time), math.ulp(other_time))) if time is not None and other_time is not None else 0.0
            clock_matches = time == other_time or time is not None and other_time is not None and abs(time-other_time) <= tolerance
            if (block.discontinuity != 'continuous' or block.first_index != expected
                    or candidate.clock.source != metadata.clock.source or candidate.index_basis != metadata.index_basis
                    or not clock_matches):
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
        with np.errstate(over='ignore', invalid='ignore'):
            values = source.values * gains
        target_context = first.context
        if target_context.representation == 'real' and np.any(values.imag):
            target_context = replace(target_context, representation='iq', sample_format='cf64_le')
        from .operation_provenance import settings_digest
        from hashlib import sha256
        receipt = {'gain_hash': sha256(np.asarray(gains, dtype='<c16').tobytes()).hexdigest(),
                   'rule': 'sample-index product', 'samples': count}
        result = _output(values, source, target_context, first.first_index,
                         'experimental_envelope', {**receipt, 'settings_hash': settings_digest(receipt)},
                         lost_before=first.lost_before, discontinuity=first.discontinuity)
        ctx.checkpoint()
    return result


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
    first.context.clock.validate(origin, count)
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
        result = _output(values, source, first.context, origin, 'experimental_delay',
                         {'delay_samples': delay, 'integer_shift': integer, 'sinc_offset': residual,
                          'boundary': 'zero', 'half_length': half_length, 'beta': beta,
                          'fir': weights.tolist() if weights is not None else None},
                         lost_before=first.lost_before, discontinuity=first.discontinuity)
        ctx.checkpoint()
    return result
