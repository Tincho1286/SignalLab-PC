"""Display and reconstruction contracts over SignalLab's finite STFT."""

from dataclasses import dataclass
import math

import numpy as np
from scipy.signal import check_COLA, check_NOLA

from . import stft_tools
from .execution import ExecutionContext
from .experimental_signal import _finite
from .model import Signal
from .resources import ResourceLimitError


MAX_STFT_CELLS = 8_388_608


@dataclass(frozen=True, slots=True)
class Spectrogram:
    magnitude: np.ndarray
    frequencies: np.ndarray
    coordinates: np.ndarray
    metadata: dict
    transform: dict


def spectrogram(source: Signal, *, length, overlap, nfft, window='hann', beta=5., boundary='centered',
                sides='centered', scale='density', frequency_unit='hz', execution=None):
    """Return a calibrated spectrogram and keep the original coefficient matrix for synthesis."""
    _validate_view(source, sides, scale, frequency_unit)
    ctx = execution or ExecutionContext()
    result = analyze_stft(source, length, overlap, nfft, window, beta, boundary=boundary, execution=ctx)
    return stft_view_data(result, sides=sides, scale=scale, frequency_unit=frequency_unit, execution=ctx)


def _validate_view(source, sides, scale, frequency_unit):
    if sides not in ('centered', 'two-sided', 'one-sided'):
        raise ValueError('Elegí espectro centrado, bilateral o unilateral.')
    if scale not in ('amplitude', 'relative_db', 'power', 'power_db', 'density', 'density_db'):
        raise ValueError('Elegí amplitud, potencia por bin o densidad.')
    if frequency_unit not in ('hz', 'rad'):
        raise ValueError('La unidad espectral debe ser Hz o frecuencia angular.')
    if sides == 'one-sided' and np.any(source.values.imag != 0):
        raise ValueError('El espectro unilateral requiere muestras reales.')


def analyze_stft(source, length, overlap, nfft, window, beta=5., *, boundary='centered', execution=None):
    """Compute reusable centered coefficients within the experimental cell budget."""
    if any(type(value) is not int for value in (length, overlap, nfft)) or not 0 <= overlap < length <= nfft or length < 2:
        raise ValueError('Ingresá L≥2, 0≤solapamiento<L y NFFT≥L con valores enteros.')
    count = len(source.values)
    padded = count + 2 * (length // 2) if boundary == 'centered' else count
    hop = length - overlap
    frames = 1 + max(0, (padded - length + hop - 1) // hop)
    if nfft * frames > MAX_STFT_CELLS:
        raise ResourceLimitError('La STFT excede el límite de celdas. Reducí NFFT o aumentá el salto.')
    ctx = execution or ExecutionContext()
    estimated = nfft * frames * 64 + count * 64 + nfft * 96
    with ctx.reserve(estimated):
        return ctx.run(lambda: stft_tools.analyze(source, length, overlap, nfft, window, beta, boundary=boundary))


def window_constraints(result):
    weights, metadata = result['weights'], result['metadata']
    length, overlap = metadata['window_length'], metadata['overlap']
    return bool(check_NOLA(weights, length, overlap)), bool(check_COLA(weights, length, overlap))


def stft_view_data(result, *, sides='centered', scale='density', frequency_unit='hz', physical=None, execution=None):
    """Apply scientific display conventions to coefficients calculated once."""
    source = result['source']
    _validate_view(source, sides, scale, frequency_unit)
    nfft = result['metadata']['nfft']
    if physical is None:
        physical = source.domain == 'discrete' and source.metadata.get('sample_rate_hz') is not None
    ctx = execution or ExecutionContext()
    with ctx.reserve(result['values'].size * 112):
        if frequency_unit == 'hz' and source.domain == 'discrete' and not physical:
            raise ValueError('Registrá Fs o elegí frecuencia angular en rad/muestra.')
        _, time, angle_units, time_units, rate = stft_tools.axes(result, physical=physical)
        rate = _finite(rate, 'Fs', positive=True)
        axis = np.fft.fftfreq(nfft) * rate
        values = result['values']
        doubled = slice(0, 0)
        if sides == 'centered':
            axis = np.fft.fftshift(axis)
        else:
            values = np.fft.ifftshift(values, axes=0)
        if sides == 'one-sided':
            axis = np.arange(nfft // 2 + 1, dtype=float) * (rate / nfft)
            values = values[:len(axis)]
            doubled = slice(1, -1 if nfft % 2 == 0 else None)
        frequency_units = 'Hz' if frequency_unit == 'hz' else angle_units
        if frequency_unit == 'rad':
            axis *= math.tau
        if not np.isfinite(axis).all():
            raise ValueError('El eje de frecuencias excede el rango numérico.')
        gain = result['metadata']['window_gain']
        energy = result['metadata']['window_energy']
        spacing = (rate / nfft) * (math.tau if frequency_unit == 'rad' else 1)
        if not 0 < spacing < math.inf:
            raise ValueError('El espaciado espectral no se puede representar.')
        enbw = (energy / gain**2) * (rate * (math.tau if frequency_unit == 'rad' else 1))
        if not 0 < enbw < math.inf:
            raise ValueError('El ancho equivalente de la ventana excede el rango numérico.')
        amplitude = stft_tools.logarithmic_magnitude(values)
        if scale in ('amplitude', 'relative_db'):
            logarithm = amplitude
        else:
            bin_weight = spacing if scale in ('power', 'power_db') else 1.0
            logarithm = (2 * amplitude + 2 * math.log(gain)
                         - math.log(energy) - math.log(rate) + math.log(bin_weight))
            if frequency_unit == 'rad':
                logarithm -= math.log(math.tau)
        logarithm[doubled] += math.log(2)
        if scale == 'relative_db':
            peak = float(logarithm.max())
            magnitude = 20 / math.log(10) * (logarithm - peak) if math.isfinite(peak) else logarithm
        elif scale in ('density_db', 'power_db'):
            magnitude = logarithm * (10 / math.log(10))
        else:
            with np.errstate(over='ignore', under='ignore'):
                magnitude = np.exp(logarithm)
            if not np.isfinite(magnitude).all():
                raise FloatingPointError('La escala lineal excede el rango de float64.')
        unit = source.metadata.get('amplitude_units', 'arbitrary')
        length = result['metadata']['window_length']
        nola, cola = window_constraints(result)
        metadata = dict(result['metadata'], sides=sides, scale=scale, frequency_units=frequency_units,
                        time_units=time_units, amplitude_units=unit, bin_spacing=spacing, equivalent_noise_bandwidth=enbw,
                        window_support=length, zero_padding_fft=nfft-length,
                        nola=nola, cola=cola,
                        null_db='−inf representa un nivel nulo' if scale.endswith('_db') else None)
        ctx.checkpoint()
    return Spectrogram(magnitude, axis, time, metadata, result)


def reconstruct_stft(result: Spectrogram, *, execution=None):
    if not isinstance(result, Spectrogram):
        raise TypeError('Se requiere un espectrograma calculado por SignalLab.')
    return synthesize_stft(result.transform, execution=execution)


def synthesize_stft(transform, *, execution=None):
    ctx = execution or ExecutionContext()
    source = transform['source']
    work = transform['values'].size * 48 + len(source.values) * 128
    with ctx.reserve(work):
        reconstructed = ctx.run(lambda: stft_tools.synthesize(transform))
        metadata = dict(source.metadata, **reconstructed.metadata)
        metadata.pop('core_provenance', None)
        restored = source.copy_with(values=reconstructed.values, name=reconstructed.name, metadata=metadata, expression='')
        ctx.checkpoint()
    return restored
