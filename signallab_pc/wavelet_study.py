"""Shared finite wavelet study requests and measurable reconstruction results."""

from dataclasses import dataclass
import json

import numpy as np

from .atomic_file import atomic_binary_file
from .comparison_core import errors
from .distributions import regular_only
from .execution import ExecutionContext
from .experimental_comparison import record_reference
from .experimental_signal import _finite
from .experimental_wavelets import (
    CWT_FAMILIES, DWT_FAMILIES, EXTENSIONS, MAX_SCALE, analyze_cwt, decompose_wavelet, denoise_wavelet,
    reconstruct_wavelet,
)
from .model import Signal
from .signal_semantics import require_temporal


@dataclass(frozen=True, slots=True)
class WaveletRequest:
    mode: str = 'reconstruct'
    wavelet: str = 'db4'
    extension: str = 'symmetric'
    level: int | None = None
    selection: str = 'all'
    detail: int = 1
    threshold_mode: str = 'soft'
    threshold: float | None = None

    def __post_init__(self):
        if self.mode not in ('reconstruct', 'denoise') or self.wavelet not in DWT_FAMILIES or self.extension not in EXTENSIONS:
            raise ValueError('Elegí una operación, familia wavelet y extensión compatibles.')
        if self.level is not None and (type(self.level) is not int or not 1 <= self.level <= 22):
            raise ValueError('El nivel de análisis debe ser automático o un entero de 1 a 22.')
        selections = ('all', 'detail', 'approximation') if self.mode == 'reconstruct' else ('all', 'detail')
        if self.selection not in selections or type(self.detail) is not int or not 1 <= self.detail <= 22:
            raise ValueError('Elegí todas las bandas, la aproximación o un detalle válido.')
        if self.selection == 'detail' and self.level is not None and self.detail > self.level:
            raise ValueError('El detalle elegido debe pertenecer a los niveles del análisis.')
        if self.threshold_mode not in ('hard', 'soft'):
            raise ValueError('Elegí umbral duro o suave.')
        if self.threshold is not None:
            level = _finite(self.threshold, 'Umbral')
            if level < 0:
                raise ValueError('El umbral debe ser no negativo.')
            object.__setattr__(self, 'threshold', level)


@dataclass(frozen=True, slots=True)
class WaveletResult:
    signal: Signal
    bands: tuple[int, ...]
    difference: dict
    reference_errors: dict | None


def study_wavelet(source, request, *, reference=None, execution=None):
    if not isinstance(request, WaveletRequest):
        raise TypeError('Se requiere una solicitud de estudio wavelet.')
    require_temporal(source)
    regular_only(source,'El análisis wavelet')
    if reference is not None:
        require_temporal(reference)
        regular_only(reference, 'La comparación wavelet')
        traits = ('sample_rate_hz', 'time_start_s', 'amplitude_units', 'center_frequency_hz', 'normalization')
        refs = (record_reference(source.metadata), record_reference(reference.metadata))
        if ((source.domain, source.origin, source.step, source.units, len(source.values))
                != (reference.domain, reference.origin, reference.step, reference.units, len(reference.values))
                or any(source.metadata.get(key)!=reference.metadata.get(key) for key in traits)
                or any(refs[0][key] != refs[1][key] for key in ('representation','center_hz','calibration_watts_per_unit2'))):
            raise ValueError('La referencia limpia debe compartir eje, reloj, centro, representación y escala con la entrada.')
    ctx = execution or ExecutionContext()
    basis = decompose_wavelet(source, wavelet=request.wavelet, level=request.level, extension=request.extension, execution=ctx)
    levels = (request.detail,) if request.selection == 'detail' else () if request.selection == 'approximation' else None
    if request.mode == 'denoise':
        output = denoise_wavelet(basis, mode=request.threshold_mode, threshold=request.threshold,
                                 levels=levels, execution=ctx)
        output.name = 'Señal con umbral wavelet'
    else:
        output = reconstruct_wavelet(basis, approximation=request.selection != 'detail', levels=levels, execution=ctx)
    with ctx.reserve(len(source.values)*160):
        ctx.checkpoint()
        difference = errors(source.values, output.values)
        reference_errors = (None if reference is None else
                            {'input': errors(reference.values, source.values), 'output': errors(reference.values, output.values)})
        output.metadata['wavelet_metrics'] = {'change': difference, 'reference_errors': reference_errors}
        ctx.checkpoint()
    return WaveletResult(output, (len(basis.approximation), *(len(band) for band in basis.details)), difference, reference_errors)


def scalogram_scales(wavelet, low, high, count):
    if wavelet not in CWT_FAMILIES or type(count) is not int or not 1 <= count <= 512:
        raise ValueError('Elegí una wavelet continua y entre 1 y 512 escalas.')
    low, high = _finite(low, 'Escala mínima', positive=True), _finite(high, 'Escala máxima', positive=True)
    if high < low or count > 1 and high == low or high > MAX_SCALE:
        raise ValueError('Ordená las escalas desde la menor y elegí una escala máxima de hasta 32768.')
    return np.geomspace(low, high, count)


def study_scalogram(source, *, wavelet='cmor1.5-1.0', low=2., high=32., count=32, execution=None):
    ctx = execution or ExecutionContext()
    surface = analyze_cwt(source, scalogram_scales(wavelet, low, high, count), wavelet=wavelet, execution=ctx)
    with ctx.reserve(surface.coefficients.size*32):
        db = surface.power(db=True)
        ctx.checkpoint()
    return surface, db


def save_scalogram(path, surface, *, source_digest=None, execution=None):
    """Write numerical arrays and a JSON scalar, readable without unpickling."""
    ctx = execution or ExecutionContext()
    metadata = json.dumps(dict(surface.metadata, format_version=1, source_sha256=source_digest), allow_nan=False)
    ctx.checkpoint()
    with atomic_binary_file(path, before_commit=ctx.checkpoint) as stream:
        np.savez(stream, time=surface.coordinates, scales=surface.scales, frequencies=surface.frequencies,
                 coefficients=surface.coefficients, edge_samples=surface.edge_samples, metadata=metadata)
