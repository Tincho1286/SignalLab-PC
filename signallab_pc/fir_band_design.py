"""Digital linear-phase FIR design and per-band evaluation in radians/sample."""

from dataclasses import dataclass
import math

import numpy as np
from scipy import signal as scipy_signal

from .execution import ExecutionContext
from .filters import Transfer, positive_integer
from .resources import ResourceLimitError


MAX_TAPS = 513
MAX_BANDS = 12
METHODS = ('equiripple', 'least_squares', 'hilbert', 'differentiator', 'halfband')


@dataclass(frozen=True, slots=True)
class FIRBand:
    start: float
    stop: float
    gain: float
    weight: float = 1.0
    end_gain: float | None = None

    def __post_init__(self):
        if not all(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                   for value in (self.start, self.stop, self.gain, self.weight)):
            raise ValueError('Los bordes, la ganancia y el peso deben ser reales finitos.')
        if not 0 <= self.start < self.stop <= math.pi or not 0 < self.weight <= 1e6:
            raise ValueError('Cada banda requiere 0 ≤ inicio < fin ≤ π y un peso entre 0 y 10⁶.')
        gains = (self.gain,) if self.end_gain is None else (self.gain, self.end_gain)
        if not all(isinstance(value, (float, int)) and not isinstance(value, bool) and abs(value) <= 1e6 for value in gains):
            raise ValueError('La magnitud de cada ganancia debe quedar dentro de 10⁶.')


@dataclass(frozen=True, slots=True)
class FIRBandDesignRequest:
    method: str
    taps: int
    bands: tuple[FIRBand, ...]
    sample_period_s: float | None = None

    def __post_init__(self):
        if self.method not in METHODS:
            raise ValueError('Elegí un método admitido de diseño por bandas.')
        taps = positive_integer(self.taps, 'Cantidad de coeficientes')
        if taps > MAX_TAPS:
            raise ResourceLimitError(f'El diseño por bandas admite hasta {MAX_TAPS} coeficientes.')
        object.__setattr__(self, 'taps', taps)
        if (not isinstance(self.bands, tuple) or not 1 <= len(self.bands) <= MAX_BANDS
                or any(not isinstance(band, FIRBand) for band in self.bands)
                or any(left.stop >= right.start for left, right in zip(self.bands, self.bands[1:]))):
            raise ValueError(f'Ingresá de 1 a {MAX_BANDS} bandas ordenadas, con una transición entre cada par.')
        if self.method == 'least_squares' and taps % 2 == 0:
            raise ValueError('Mínimos cuadrados usa FIR simétrico tipo I. Elegí una longitud impar.')
        if self.method != 'least_squares' and any(band.end_gain is not None for band in self.bands):
            raise ValueError('Las rampas de ganancia por banda se admiten en mínimos cuadrados.')
        first, last = self.bands[0], self.bands[-1]
        antisymmetric = self.method in ('hilbert', 'differentiator')
        if antisymmetric and taps < 2:
            raise ValueError('Un FIR antisimétrico necesita al menos dos coeficientes.')
        if self.method == 'hilbert' and first.start == 0 and first.gain:
            raise ValueError('Un FIR Hilbert tiene un cero en 0. Dejá una transición entre 0 y la banda útil.')
        if last.stop == math.pi and last.gain and (antisymmetric == bool(taps % 2)):
            raise ValueError('El tipo de FIR seleccionado fuerza un cero en π. Cambiá la paridad o dejá una transición cerca de π.')
        if self.method == 'halfband' and (taps < 3 or not taps % 2 or len(self.bands) != 2
                or first.start != 0 or last.stop != math.pi or first.gain != 1 or last.gain != 0
                or first.weight != last.weight or not math.isclose(first.stop+last.start, math.pi, abs_tol=1e-14, rel_tol=0)):
            raise ValueError('Un half-band requiere longitud impar, paso unitario y rechazo cero con bordes y pesos simétricos alrededor de π/2.')

    @classmethod
    def halfband(cls, taps, pass_edge, sample_period_s=None):
        return cls('halfband', taps, (FIRBand(0., pass_edge, 1.), FIRBand(math.pi-pass_edge, math.pi, 0.)),
                   sample_period_s)

    @classmethod
    def from_document(cls, value):
        keys = {'method', 'taps', 'bands'}
        if (not isinstance(value, dict) or not keys <= value.keys() or value.keys()-keys-{'sample_period_s'}
                or not isinstance(value['bands'], list) or not 1 <= len(value['bands']) <= MAX_BANDS
                or not all(isinstance(band, dict) for band in value['bands'])):
            raise ValueError('La solicitud requiere método, longitud y una lista de bandas.')
        return cls(value['method'], value['taps'], tuple(FIRBand(**band) for band in value['bands']),
                   value.get('sample_period_s'))


def _coefficients(request):
    edges = [edge for band in request.bands for edge in (band.start, band.stop)]
    weights = [band.weight for band in request.bands]
    if request.method == 'least_squares':
        targets = [gain for band in request.bands for gain in (band.gain, band.gain if band.end_gain is None else band.end_gain)]
        values = scipy_signal.firls(request.taps, edges, targets, weight=weights, fs=2*math.pi)
    else:
        mode = request.method if request.method in ('hilbert', 'differentiator') else 'bandpass'
        gain_factor = -1 if mode == 'hilbert' else 2*math.pi if mode == 'differentiator' else 1
        values = scipy_signal.remez(request.taps, edges, [gain_factor*band.gain for band in request.bands],
                                   weight=weights, type=mode, fs=2*math.pi, maxiter=48, grid_density=16)
    if not np.all(np.isfinite(values)):
        raise ValueError('El método no devolvió coeficientes finitos. Revisá las bandas o cambiá la longitud.')
    if request.method == 'halfband':
        center = request.taps//2
        values[(np.arange(request.taps)-center) % 2 == 0] = 0
        values[center] = .5
    return values


def measure_fir_bands(system, request, context):
    delay = (request.taps-1)/2
    rows = []
    for band in request.bands:
        context.checkpoint()
        omega = np.linspace(band.start, band.stop, 4097)
        response = system.response(omega)*np.exp(1j*omega*delay)
        endpoint = band.gain if band.end_gain is None else band.end_gain
        target = np.linspace(band.gain, endpoint, len(omega))
        if request.method == 'hilbert':
            target = -1j*target
        if request.method == 'differentiator':
            target = 1j*omega*target
        error = np.abs(response-target)
        peak = int(np.argmax(error))
        rows.append({'start_rad_per_sample': band.start, 'end_rad_per_sample': band.stop,
                     'weight': band.weight, 'minimum_magnitude': float(np.min(abs(response))),
                     'maximum_magnitude': float(np.max(abs(response))), 'peak_error': float(error[peak]),
                     'peak_error_omega': float(omega[peak]), 'rms_error': float(np.sqrt(np.mean(error**2)))})
    return {'delay_samples': delay, 'grid_points_per_band': 4097, 'bands': rows}


def design_by_bands(request: FIRBandDesignRequest, context: ExecutionContext):
    estimate = 128*request.taps**2 + 256*4097
    with context.reserve(estimate):
        try:
            values = _coefficients(request)
        except (ValueError, np.linalg.LinAlgError) as error:
            raise ValueError('El cálculo no encontró un diseño numérico para esas bandas y longitud. '
                             f'Ajustá los bordes, los pesos o la longitud. Detalle: {error}') from error
        context.checkpoint()
        system = Transfer(values, [1.], name='FIR · '+{
            'equiripple': 'Equiripple', 'least_squares': 'Mínimos cuadrados',
            'differentiator': 'Diferenciador', 'hilbert': 'Hilbert', 'halfband': 'Half-band',
        }[request.method], roc={'mode': 'right'}, sample_period_s=request.sample_period_s)
        metrics = measure_fir_bands(system, request, context)
        context.checkpoint()
    return system, metrics
