"""Finite-record measurements and scale-aware normalization for clocked signals."""

from dataclasses import replace
import math

import numpy as np
from scipy.signal import find_peaks

from .execution import ExecutionContext
from .distributions import regular_only
from .experimental_signal import SampleBlock, _finite
from .operations import _discrete
from .record_measurements import _average, _physical, _scaled, crossings


def _scale(values):
    return max(float(np.max(np.abs(values.real))), float(np.max(np.abs(values.imag))))


def _power(values, component_scale):
    normalized = _scaled(values, component_scale)
    powers = normalized.real**2 + normalized.imag**2
    return normalized, powers, float(np.sum(powers))


def measure_record(source, *, maximum_peaks=20, zero_component=None, execution=None):
    """Measure stored samples. Power is the mean squared magnitude of the record."""
    _discrete(source)
    regular_only(source, 'La medición de un registro')
    if type(maximum_peaks) is not int or not 0 <= maximum_peaks <= 1024:
        raise ValueError('La cantidad máxima de picos debe estar entre 0 y 1024.')
    if zero_component not in (None, 'real', 'imag'):
        raise ValueError('Para cruces por cero elegí la parte real o imaginaria.')
    context = execution or ExecutionContext()
    values = source.values
    count = len(values)
    with context.reserve(count * (256 if zero_component else 144)):
        scale = _scale(values)
        normalized, powers, total = _power(values, scale)
        power = total / count
        peak = float(np.max(powers))
        mean = _average(values, True)
        mean_scale = max(abs(mean.real), abs(mean.imag))
        mean_normalized = abs(_scaled(np.array([mean]), mean_scale)[0])**2
        if count > 1:
            sample_fraction = np.arange(count, dtype=np.float64) / (count - 1) - 0.5
            slope = np.dot(sample_fraction, normalized) / np.dot(sample_fraction, sample_fraction) / (count - 1)
            with np.errstate(over='ignore', under='ignore'):
                slope *= scale
            trend = [float(slope.real), float(slope.imag)] if np.isfinite(slope) else None
        else:
            trend = None
        metadata = source.metadata
        experimental = SampleBlock.from_signal(source, stop=1).context if 'experimental' in metadata else None
        from .system_clock import common_rate
        # A nominal Fs cannot determine the final hold interval of an
        # irregular record. Sample-domain energy and RMS are still defined.
        rate = None if metadata.get('irregular_time_grid') else (
            experimental.clock.sample_rate_hz if experimental is not None else common_rate(source))
        result = {
            'sample_count': count, 'first_index': source.origin,
            'amplitude_units': experimental.amplitude_units if experimental is not None else metadata.get('amplitude_units', 'arbitrary'),
            'duration_samples': count, 'sample_rate_hz': rate,
            'mean': [mean.real, mean.imag], 'trend_per_sample': trend,
            'record_energy': _physical(total, scale), 'average_power': _physical(power, scale),
            'rms': _physical(math.sqrt(power), scale, power=1),
            'dc_power': _physical(mean_normalized, mean_scale),
            'peak_amplitude': _physical(math.sqrt(peak), scale, power=1),
            'papr': peak / power if power else None, 'crest_factor': math.sqrt(peak / power) if power else None,
        }
        if rate is not None:
            # This is a time-weighted sum under a one-sample hold model.
            period = 1 / rate
            duration = count * period
            if not math.isfinite(duration):
                raise ValueError('La duración física del registro excede el rango numérico.')
            result.update(duration_s=duration, held_record_energy=_physical(total, scale, period))
        if (exp := experimental) is not None:
            if exp.calibrated_watts_per_unit2 is not None:
                watts = _physical(power, scale, exp.calibrated_watts_per_unit2)
                result['average_power_watts'] = watts
                result['average_power_dbm'] = 30 + 10 * watts['log_value'] / math.log(10) if power else None
            if exp.full_scale is not None:
                result['average_power_dbfs'] = (10 * math.log10(power) + 20 * (math.log10(scale) - math.log10(exp.full_scale))) if power else None
        result['peaks'] = _local_peaks(powers, scale, source.origin, maximum_peaks)
        context.checkpoint()
        if zero_component is not None:
            result['zero_crossings'] = context.run(lambda: crossings(source, 0, zero_component))
        context.checkpoint()
    return result


def _local_peaks(powers, scale, origin, limit):
    if not limit:
        return []
    # Match a peak against both neighbors. Endpoints are explicitly excluded.
    positions = find_peaks(powers)[0]
    strengths = powers[positions]
    if len(positions) > limit:
        cut = np.partition(strengths, len(positions)-limit)[-limit]
        stronger = strengths > cut
        ties = np.flatnonzero(strengths == cut)[:limit-int(stronger.sum())]
        stronger[ties] = True
        positions, strengths = positions[stronger], strengths[stronger]
    ranked = positions[np.argsort(-strengths, kind='stable')]
    return [{'index': int(origin) + int(position), 'amplitude': _physical(math.sqrt(powers[position]), scale, power=1)}
            for position in ranked]


def normalize_record(source, mode='peak', *, target=1.0, execution=None):
    """Publish a dimensionless Signal with the original index and sample clock."""
    _discrete(source)
    regular_only(source, 'La normalización')
    if mode not in ('peak', 'energy', 'power'):
        raise ValueError('Elegí normalizar por amplitud de pico, energía o potencia.')
    target = _finite(target, 'Objetivo', positive=True)
    context = execution or ExecutionContext()
    values = source.values
    with context.reserve(len(values) * 128):
        normalized, powers, total = _power(values, _scale(values))
        if not total:
            raise ValueError('Una señal nula no se puede normalizar a un objetivo positivo.')
        if mode == 'peak':
            factor = target / math.sqrt(float(np.max(powers)))
        else:
            norm = total if mode == 'energy' else total / len(values)
            factor = math.sqrt(target) / math.sqrt(norm)
        with np.errstate(over='ignore', invalid='ignore'):
            values = normalized * factor
        metadata = dict(source.metadata, operation='experimental_normalization', amplitude_units='1',
                        normalization={'mode': mode, 'target': target,
                                       'source_amplitude_units': source.metadata.get('amplitude_units', 'arbitrary')})
        for key in ('core_provenance', 'calculated_formula', 'period_samples', 'period_s', 'temporal_formula',
                    'inverse_model', 'derivation', 'derivation_operation'):
            metadata.pop(key, None)
        if 'experimental' in metadata:
            first = SampleBlock.from_signal(source, stop=1)
            derived = replace(first.context, amplitude_units='1', full_scale=None, calibrated_watts_per_unit2=None)
            metadata.update(derived.signal_metadata(source.origin,first.discontinuity,first.lost_before))
            metadata['normalization']['source_amplitude_units'] = first.context.amplitude_units
        result = source.copy_with(values=values, expression='', metadata=metadata)
        context.checkpoint()
    return result
