"""Wavelet CWT and multiresolution analysis on existing SignalLab records."""

from dataclasses import dataclass
from copy import deepcopy
import math

import numpy as np

from .distributions import regular_only
from .communications_data import immutable_array
from .execution import ExecutionContext
from .experimental_signal import _finite
from .model import Signal
from .resources import ResourceLimitError
from .signal_semantics import require_temporal
from .spectral_scaling import bounded, restore_scale
from .stft_tools import logarithmic_magnitude


CWT_FAMILIES = ('morl', 'mexh', 'cmor1.5-1.0')
DWT_FAMILIES = ('haar', 'db2', 'db4', 'sym4', 'coif1')
EXTENSIONS = ('symmetric', 'periodization', 'zero', 'reflect')
MAX_CWT_CELLS = 4_194_304
MAX_WAVELET_SAMPLES = 4_194_304
MAX_SCALE = 32768


@dataclass(frozen=True, slots=True)
class Scalogram:
    coefficients: np.ndarray
    scales: np.ndarray
    frequencies: np.ndarray
    coordinates: np.ndarray
    edge_samples: np.ndarray
    metadata: dict

    def power(self, *, db=False):
        logarithm = 2 * logarithmic_magnitude(self.coefficients)
        if db:
            return 10 / math.log(10) * logarithm
        with np.errstate(over='ignore', under='ignore'):
            values = np.exp(logarithm)
        if not np.isfinite(values).all():
            raise FloatingPointError('El escalograma lineal excede float64. Usá la escala en dB.')
        return values


@dataclass(frozen=True, slots=True)
class WaveletDecomposition:
    approximation: np.ndarray
    details: tuple[np.ndarray, ...]
    source: Signal
    wavelet: str
    extension: str

    @property
    def level(self):
        return len(self.details)


def _check_signal(source):
    require_temporal(source)
    regular_only(source, 'El análisis wavelet')
    if source.domain not in ('discrete', 'continuous') or source.step <= 0:
        raise ValueError('Se necesita un registro temporal con eje creciente.')
    if len(source.values) > MAX_WAVELET_SAMPLES:
        raise ResourceLimitError('Seleccioná un intervalo dentro del límite de muestras wavelet.')


def _sampling(source):
    if source.domain == 'continuous':
        return source.step, f'ciclos/{source.units}', source.axis, source.units
    rate = source.metadata.get('sample_rate_hz')
    if rate is None:
        return 1., 'ciclos/muestra', source.axis, 'n'
    rate = _finite(rate, 'Fs', positive=True)
    start = source.metadata.get('time_start_s')
    unit = 's' if start is not None else 's relativos al primer índice'
    start = _finite(start, 'Origen temporal') if start is not None else 0.0
    from .system_clock import validate_clock_resolution
    validate_clock_resolution(start, rate, len(source.values))
    return 1/rate, 'Hz', start + np.arange(len(source.values)) / rate, unit


def analyze_cwt(source: Signal, scales, *, wavelet='cmor1.5-1.0', execution=None):
    """Complex CWT, pseudo-frequency and a conservative boundary exclusion per scale."""
    _check_signal(source)
    if wavelet not in CWT_FAMILIES:
        raise ValueError('Familia de wavelet continua desconocida.')
    if not isinstance(scales, (tuple, list, np.ndarray)) or isinstance(scales, np.ndarray) and scales.ndim != 1 or not 1 <= len(scales) <= 512:
        raise ValueError('Indicá entre 1 y 512 escalas en un vector.')
    from numbers import Real
    if not isinstance(scales, np.ndarray) and any(not isinstance(scale, Real) or isinstance(scale, bool) for scale in scales):
        raise ValueError('Las escalas deben ser números reales.')
    scales = np.asarray(scales)
    if scales.dtype.kind not in 'fui':
        raise ValueError('Las escalas deben ser números reales.')
    scales = np.asarray(scales, dtype=np.float64)
    if not np.isfinite(scales).all() or scales[0] <= 0 or scales[-1] > MAX_SCALE or np.any(np.diff(scales) <= 0):
        raise ValueError('Indicá escalas positivas, crecientes y dentro del límite de 32768.')
    count = len(source.values)
    cells = count * len(scales)
    if cells > MAX_CWT_CELLS:
        raise ResourceLimitError('La matriz CWT es demasiado grande. Reducí el intervalo o las escalas.')
    ctx = execution or ExecutionContext()
    import pywt

    mother = pywt.ContinuousWavelet(wavelet)
    radius = max(abs(mother.lower_bound), abs(mother.upper_bound))
    work = cells * 32 + (count + math.ceil(2*radius*scales[-1])) * 192
    with ctx.reserve(work):
        dt, frequency_units, coordinates, time_units = _sampling(source)
        normalized_freq = pywt.scale2frequency(mother, scales, precision=12)
        if np.any(normalized_freq > .5):
            raise ValueError('Una escala ubica su frecuencia equivalente por encima de Nyquist.')
        with np.errstate(over='ignore', under='ignore'):
            frequencies = normalized_freq / dt
        if not np.isfinite(frequencies).all() or np.any(frequencies <= 0):
            raise ValueError('El reloj no permite representar las frecuencias equivalentes.')
        values, exponent = bounded(source.values)
        coefficients = np.empty((len(scales), count), dtype=np.complex128)
        for row, scale in enumerate(scales):
            ctx.checkpoint()
            band, _ = pywt.cwt(values, [scale], mother, method='fft', precision=12)
            coefficients[row] = restore_scale(band[0], exponent)
        if not np.isfinite(coefficients).all():
            raise FloatingPointError('La CWT excede el rango de float64.')
        ctx.checkpoint()
    edges = np.ceil(scales * radius).astype(np.int64)
    metadata = {'wavelet': wavelet, 'extension': 'zero', 'translation_origin': source.origin,
                'time_units': time_units, 'time_step': dt, 'frequency_units': frequency_units,
                'normalization': 'CWT con factor de escala 1/sqrt(s); escalograma |coeficiente|²',
                'edge_rule': 'Excluir ceil(escala × radio del soporte numérico) muestras de cada borde.',
                'calibrated_psd': False, 'amplitude_units': source.metadata.get('amplitude_units', 'arbitrary')}
    return Scalogram(coefficients, scales.copy(), frequencies, coordinates, edges, metadata)


def wavelet_level(count,wavelet,level=None,extension='symmetric'):
    if wavelet not in DWT_FAMILIES or extension not in EXTENSIONS:
        raise ValueError('Elegí una wavelet discreta y un modo de extensión admitidos.')
    if type(count) is not int or not 1<=count<=MAX_WAVELET_SAMPLES:
        raise ResourceLimitError('Seleccioná un intervalo dentro del límite de muestras wavelet.')
    import pywt
    basis = pywt.Wavelet(wavelet)
    max_level = pywt.dwt_max_level(count, basis.dec_len)
    level = max_level if level is None else level
    if type(level) is not int or not 1 <= level <= max_level:
        raise ValueError(f'La longitud y la wavelet admiten hasta {max_level} niveles útiles.')
    return basis,level


def decompose_wavelet(source: Signal, *, wavelet='db4', level=None, extension='symmetric', execution=None):
    _check_signal(source)
    import pywt

    count=len(source.values)
    basis,level=wavelet_level(count,wavelet,level,extension)
    ctx = execution or ExecutionContext()
    with ctx.reserve(count * 160):
        values, exponent = bounded(source.values)
        detail_bands = []
        for _ in range(level):
            ctx.checkpoint()
            values, detail = pywt.dwt(values, basis, mode=extension)
            detail_bands.append(immutable_array(restore_scale(detail, exponent), np.complex128))
        approximation = immutable_array(restore_scale(values, exponent), np.complex128)
        if any(not np.isfinite(level).all() for level in (approximation, *detail_bands)):
            raise FloatingPointError('Los coeficientes wavelet exceden el rango de float64.')
        snapshot = source.copy_with(metadata=deepcopy(source.metadata))
        snapshot.values = immutable_array(snapshot.values, np.complex128)
        ctx.checkpoint()
    return WaveletDecomposition(approximation, tuple(detail_bands), snapshot, wavelet, extension)


def reconstruct_wavelet(result: WaveletDecomposition, *, approximation=True, levels=None, execution=None):
    """Reconstruct all bands or select explicit detail levels (1 is finest)."""
    if not isinstance(result, WaveletDecomposition) or type(approximation) is not bool:
        raise TypeError('Se requiere una descomposición y una selección explícita de la aproximación.')
    if levels is None:
        levels = tuple(range(1, result.level+1))
    elif not isinstance(levels, (list, tuple)) or any(type(level) is not int or not 1 <= level <= result.level for level in levels):
        raise ValueError('Los niveles elegidos deben estar en la descomposición.')
    return _reconstruct(result, approximation, levels, execution, 'experimental_inverse_dwt', {})


def _reconstruct(result, approximation, levels, execution, operation, settings):
    import pywt

    ctx = execution or ExecutionContext()
    count = len(result.source.values)
    with ctx.reserve(count * 160):
        bands = [result.approximation if approximation else np.zeros_like(result.approximation)]
        bands.extend(band if position in levels else np.zeros_like(band)
                     for position, band in reversed(tuple(enumerate(result.details, 1))))
        maximum = max(max(float(np.max(np.abs(band.real))), float(np.max(np.abs(band.imag)))) for band in bands)
        _, exponent = math.frexp(maximum)
        normalized = [restore_scale(band, -exponent) for band in bands]
        ctx.checkpoint()
        samples = pywt.waverec(normalized, result.wavelet, mode=result.extension)
        samples = restore_scale(samples[:count], exponent)
        if not np.isfinite(samples).all():
            raise FloatingPointError('La síntesis wavelet excede el rango de float64.')
        metadata = dict(result.source.metadata, operation=operation,
                        wavelet_analysis={'wavelet': result.wavelet, 'extension': result.extension,
                                          'decomposition_level': result.level, 'detail_levels': sorted(set(levels)),
                                          'approximation': approximation, **settings})
        metadata.pop('core_provenance', None)
        signal = result.source.copy_with(values=samples, name='Reconstrucción wavelet', metadata=metadata, expression='')
        ctx.checkpoint()
    return signal


def denoise_wavelet(result: WaveletDecomposition, *, mode='soft', threshold=None, levels=None, execution=None):
    """Apply radial hard or soft shrinkage to selected detail bands."""
    if not isinstance(result, WaveletDecomposition) or mode not in ('hard', 'soft'):
        raise ValueError('Elegí una descomposición y umbral duro o suave.')
    if levels is None:
        selected = tuple(range(1, result.level+1))
    elif not isinstance(levels, (list, tuple)) or any(type(level) is not int or not 1 <= level <= result.level for level in levels):
        raise ValueError('Los niveles de umbralización deben estar en la descomposición.')
    else:
        selected = tuple(levels)
    ctx = execution or ExecutionContext()
    count = len(result.source.values)
    with ctx.reserve(count * 96):
        complex_record = bool(np.any(result.source.values.imag))
        finest, exponent = bounded(result.details[0])
        unit_mad = float(np.median(np.abs(finest)))
        divisor = math.sqrt(math.log(2)) if complex_record else .6744897501960817
        log_factor = math.sqrt(math.log(count) * (1 if complex_record else 2))
        with np.errstate(over='ignore', under='ignore'):
            sigma = float(np.ldexp(unit_mad / divisor, exponent))
        actual = sigma * log_factor if threshold is None else _finite(threshold, 'Umbral')
        if not 0 <= actual < math.inf:
            raise ValueError('El umbral debe ser finito y no negativo.')
        details = []
        for position, band in enumerate(result.details, 1):
            ctx.checkpoint()
            details.append(_shrink(band, mode, actual) if position in selected and actual else band)
        denoised = WaveletDecomposition(result.approximation, tuple(details), result.source, result.wavelet, result.extension)
        signal = _reconstruct(denoised, True, range(1, result.level+1), ctx, 'experimental_wavelet_denoise',
                              {'threshold': actual, 'threshold_mode': mode, 'threshold_levels': sorted(set(selected)),
                               'noise_rms_estimate': sigma if math.isfinite(sigma) else None,
                               'noise_model': 'complex circular' if complex_record else 'real gaussian'})
    return signal


def _shrink(band, mode, threshold):
    normalized, exponent = bounded(band)
    with np.errstate(over='ignore', under='ignore'):
        level = float(np.ldexp(threshold, -exponent))
    magnitude = np.abs(normalized)
    keep = magnitude >= level
    if mode == 'hard':
        return np.where(keep, band, 0)
    factor = np.ones(len(band))
    np.divide(level, magnitude, out=factor, where=keep & (magnitude > 0))
    return band * np.where(keep, 1-factor, 0)
