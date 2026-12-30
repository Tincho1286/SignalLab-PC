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
STFT_WINDOWS = ('boxcar', 'hann', 'hamming', 'blackman', 'bartlett', 'kaiser')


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


def stft_frame_count(count, length, overlap, nfft, *, boundary='centered'):
    """Admit a finite STFT layout and count its padded analysis windows."""
    if any(type(value) is not int for value in (length, overlap, nfft)) or not 0 <= overlap < length <= nfft or length < 2:
        raise ValueError('Ingresá L≥2, 0≤solapamiento<L y NFFT≥L con valores enteros.')
    if length > count or boundary not in ('centered','tail'):
        raise ValueError('La ventana debe caber en el registro y el tratamiento de bordes debe estar definido.')
    padded = count + 2 * (length // 2) if boundary == 'centered' else count
    hop = length - overlap
    frames = 1 + max(0, (padded - length + hop - 1) // hop)
    if nfft * frames > MAX_STFT_CELLS:
        raise ResourceLimitError('La STFT excede el límite de celdas. Reducí NFFT o aumentá el salto.')
    return frames


def stft_layout(count, *, length=None, overlap=None, nfft=None, boundary='centered'):
    length = length if length is not None else min(32,count)
    overlap = overlap if overlap is not None else length//2
    nfft = nfft if nfft is not None else max(128,length)
    return length, overlap, nfft, stft_frame_count(count,length,overlap,nfft,boundary=boundary)


def analyze_stft(source, length, overlap, nfft, window, beta=5., *, boundary='centered', execution=None):
    """Compute reusable centered coefficients within the experimental cell budget."""
    count = len(source.values)
    frames = stft_frame_count(count, length, overlap, nfft, boundary=boundary)
    ctx = execution or ExecutionContext()
    estimated = nfft * frames * 64 + count * 64 + nfft * 96
    with ctx.reserve(estimated):
        return ctx.run(lambda: stft_tools.analyze(source, length, overlap, nfft, window, beta, boundary=boundary))


def window_constraints(result):
    weights, metadata = result['weights'], result['metadata']
    length, overlap = metadata['window_length'], metadata['overlap']
    return bool(check_NOLA(weights, length, overlap)), bool(check_COLA(weights, length, overlap))


def stft_frame_signal(transform, index, *, physical=False, hz=False, phase='global', density=False):
    """Extract a centered frame with the requested clock, phase and units."""
    if hz and transform['metadata']['input_domain']=='discrete' and not physical:
        raise ValueError('Registrá Fs para expresar las frecuencias de la ventana en Hz.')
    result = (stft_tools.density_spectrum(transform,index,physical) if density else
              stft_tools.spectrum(transform,index,physical=physical,phase=phase))
    amplitude_units = transform['source'].metadata.get('amplitude_units','arbitrary')
    units = 'Hz' if hz else result.units
    metadata = dict(result.metadata, amplitude_units=amplitude_units, frequency_units=units)
    if density:
        metadata.update(density_units=f'{amplitude_units}² / {units}', sidedness='two-sided')
    if not hz:
        result.metadata = metadata
        return result
    with np.errstate(over='ignore'):
        values = result.values*math.tau if density else result.values
    if not np.isfinite(values).all():
        raise ValueError('La densidad por Hz excede el rango numérico.')
    if density:
        metadata['normalization'] = '|FFT(x*w)|² / (Fs*sum(w²))'
    return Signal(values,result.origin/math.tau,result.step/math.tau,'Hz',result.name,'frequency',metadata=metadata)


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
        elif sides == 'one-sided':
            axis = np.arange(nfft // 2 + 1, dtype=float) * (rate / nfft)
            # The centered matrix already ends with DC and the positive bins.
            # For even transforms the Nyquist bin is stored in row zero.
            positive = values[nfft//2:]
            logarithm = np.empty((len(axis), values.shape[1]), dtype=float)
            batch=max(1,65536//values.shape[1])
            for start in range(0,len(positive),batch):
                ctx.checkpoint()
                stop=min(len(positive),start+batch)
                logarithm[start:stop]=stft_tools.logarithmic_magnitude(positive[start:stop])
            if not nfft%2:
                logarithm[-1]=stft_tools.logarithmic_magnitude(values[0])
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
        # Apply the window bandwidth before converting to radians: the full
        # angular sample rate can overflow even when the bandwidth is finite.
        enbw = (energy / gain**2) * rate * (math.tau if frequency_unit == 'rad' else 1)
        if not 0 < enbw < math.inf:
            raise ValueError('El ancho equivalente de la ventana excede el rango numérico.')
        if sides!='one-sided':
            logarithm = stft_tools.logarithmic_magnitude(values)
            if sides=='two-sided':
                logarithm = np.fft.ifftshift(logarithm, axes=0)
        if scale not in ('amplitude', 'relative_db'):
            bin_weight = spacing if scale in ('power', 'power_db') else 1.0
            logarithm *= 2
            logarithm += 2 * math.log(gain)
            logarithm -= math.log(energy)
            logarithm -= math.log(rate)
            logarithm += math.log(bin_weight)
            if frequency_unit == 'rad':
                logarithm -= math.log(math.tau)
        logarithm[doubled] += math.log(2)
        if scale == 'relative_db':
            peak = float(logarithm.max())
            if math.isfinite(peak):
                logarithm -= peak
                logarithm *= 20 / math.log(10)
        elif scale in ('density_db', 'power_db'):
            logarithm *= 10 / math.log(10)
        else:
            with np.errstate(over='ignore', under='ignore'):
                np.exp(logarithm,out=logarithm)
            if not np.isfinite(logarithm).all():
                raise FloatingPointError('La escala lineal excede el rango de float64.')
        magnitude = logarithm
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
