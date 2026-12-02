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
    if sides not in ('centered', 'two-sided', 'one-sided'):
        raise ValueError('Elegí espectro centrado, bilateral o unilateral.')
    if scale not in ('amplitude', 'power', 'density', 'density_db'):
        raise ValueError('Elegí amplitud, potencia por bin o densidad.')
    if frequency_unit not in ('hz', 'rad'):
        raise ValueError('La unidad espectral debe ser Hz o frecuencia angular.')
    if sides == 'one-sided' and np.any(source.values.imag != 0):
        raise ValueError('El espectro unilateral requiere muestras reales.')
    if any(type(value) is not int for value in (length, overlap, nfft)) or not 0 <= overlap < length <= nfft or length < 2:
        raise ValueError('Ingresá L≥2, 0≤solapamiento<L y NFFT≥L con valores enteros.')
    count = len(source.values)
    padded = count + 2 * (length // 2) if boundary == 'centered' else count
    hop = length - overlap
    frames = 1 + max(0, (padded - length + hop - 1) // hop)
    if nfft * frames > MAX_STFT_CELLS:
        raise ResourceLimitError('La STFT excede el límite de celdas. Reducí NFFT o aumentá el salto.')
    ctx = execution or ExecutionContext()
    estimated = nfft * frames * 144 + count * 64 + nfft * 96
    with ctx.reserve(estimated):
        result = ctx.run(lambda: stft_tools.analyze(source, length, overlap, nfft, window, beta, boundary=boundary))
        recorded_rate = source.metadata.get('sample_rate_hz')
        physical = source.domain == 'discrete' and recorded_rate is not None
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
        weights = result['weights']
        gain = result['metadata']['window_gain']
        energy = result['metadata']['window_energy']
        spacing = (rate / nfft) * (math.tau if frequency_unit == 'rad' else 1)
        if not 0 < spacing < math.inf:
            raise ValueError('El espaciado espectral no se puede representar.')
        enbw = (energy / gain**2) * (rate * (math.tau if frequency_unit == 'rad' else 1))
        if not 0 < enbw < math.inf:
            raise ValueError('El ancho equivalente de la ventana excede el rango numérico.')
        amplitude = stft_tools.logarithmic_magnitude(values)
        if scale == 'amplitude':
            logarithm = amplitude
        else:
            bin_weight = spacing if scale == 'power' else 1.0
            logarithm = (2 * amplitude + 2 * math.log(gain)
                         - math.log(energy) - math.log(rate) + math.log(bin_weight))
            if frequency_unit == 'rad':
                logarithm -= math.log(math.tau)
        logarithm[doubled] += math.log(2)
        if scale == 'density_db':
            magnitude = logarithm * (10 / math.log(10))
        else:
            with np.errstate(over='ignore', under='ignore'):
                magnitude = np.exp(logarithm)
            if not np.isfinite(magnitude).all():
                raise FloatingPointError('La escala lineal excede el rango de float64.')
        unit = source.metadata.get('amplitude_units', 'arbitrary')
        metadata = dict(result['metadata'], sides=sides, scale=scale, frequency_units=frequency_units,
                        time_units=time_units, amplitude_units=unit, bin_spacing=spacing, equivalent_noise_bandwidth=enbw,
                        window_support=length, zero_padding_fft=nfft-length,
                        nola=bool(check_NOLA(weights, length, overlap)), cola=bool(check_COLA(weights, length, overlap)),
                        null_db='−inf representa una densidad nula' if scale == 'density_db' else None)
        ctx.checkpoint()
    return Spectrogram(magnitude, axis, time, metadata, result)


def reconstruct_stft(result: Spectrogram, *, execution=None):
    if not isinstance(result, Spectrogram):
        raise TypeError('Se requiere un espectrograma calculado por SignalLab.')
    ctx = execution or ExecutionContext()
    transform = result.transform
    source = transform['source']
    work = transform['values'].size * 48 + len(source.values) * 128
    with ctx.reserve(work):
        reconstructed = ctx.run(lambda: stft_tools.synthesize(transform))
        metadata = dict(source.metadata, **reconstructed.metadata)
        restored = source.copy_with(values=reconstructed.values, name=reconstructed.name, metadata=metadata, expression='')
        ctx.checkpoint()
    return restored
