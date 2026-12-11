"""Bounded STFT/Welch frames and temporal measurements on continuous blocks."""

from dataclasses import dataclass, field, replace
from fractions import Fraction
import math

import numpy as np
from scipy.fft import fft, fftshift
from scipy.signal import get_window

from .communications_data import immutable_array
from .execution import ExecutionContext
from .experimental_dsp import _check_contiguous
from .experimental_signal import ExperimentalContext, SampleBlock, _finite
from .record_measurements import _physical, _scaled
from .resources import ResourceLimitError
from .spectral_scaling import restore_scale
from .stft_tools import logarithmic_magnitude, window_transform


MAX_FFT_SIZE = 65_536
MAX_FRAME_CELLS = 2_097_152
WINDOWS = ('boxcar', 'hann', 'hamming', 'blackman', 'bartlett', 'kaiser', 'blackmanharris')


@dataclass(frozen=True, slots=True)
class StreamingSpectrumPlan:
    length: int
    overlap: int
    nfft: int
    window: str = 'hann'
    beta: float = 5.
    remove_mean: bool = False
    weights: np.ndarray = field(init=False, repr=False, compare=False)
    gain: float = field(init=False)
    energy: float = field(init=False)

    def __post_init__(self):
        if any(type(value) is not int for value in (self.length, self.overlap, self.nfft)) or not (
                2 <= self.length <= self.nfft <= MAX_FFT_SIZE and 0 <= self.overlap < self.length):
            raise ValueError('Se requiere 2≤L≤NFFT≤65536 y 0≤solapamiento<L.')
        if type(self.remove_mean) is not bool:
            raise ValueError('La remoción de media debe ser booleana.')
        beta = _finite(self.beta, 'Beta')
        if self.window not in WINDOWS or not 0 <= beta <= 30:
            raise ValueError('Elegí una ventana admitida con beta entre 0 y 30.')
        descriptor = ('kaiser', beta) if self.window == 'kaiser' else self.window
        weights = get_window(descriptor, self.length, fftbins=True)
        gain, energy = float(weights.sum()), float(np.dot(weights, weights))
        if not 0 < gain < math.inf or not 0 < energy < math.inf:
            raise ValueError('La ventana debe tener ganancia y energía positivas.')
        object.__setattr__(self, 'weights', immutable_array(weights, np.float64))
        object.__setattr__(self, 'gain', gain)
        object.__setattr__(self, 'energy', energy)

    @property
    def hop(self):
        return self.length - self.overlap


@dataclass(frozen=True, slots=True)
class SpectrumState:
    plan: StreamingSpectrumPlan
    context: ExperimentalContext
    next_index: int
    tail: np.ndarray
    frame_count: int
    mean_density: np.ndarray
    finished: bool = False


@dataclass(frozen=True, slots=True)
class SpectrumBatch:
    frame_starts: tuple[int, ...]
    coefficients: np.ndarray
    densities: np.ndarray
    frequencies_hz: np.ndarray
    zero_padded_samples: int = 0


def _start_spectrum(plan, block):
    return SpectrumState(plan, block.context, block.first_index,
                         immutable_array([], np.complex128), 0, immutable_array(np.zeros(plan.nfft), np.float64))


def process_spectrum(plan, block, state=None, *, execution=None):
    """Emit whole windows and keep at most L−1 samples for the next block."""
    if not isinstance(plan, StreamingSpectrumPlan) or not isinstance(block, SampleBlock):
        raise TypeError('Se requieren un plan de espectro y un bloque experimental.')
    if state is None:
        state = _start_spectrum(plan, block)
    else:
        if not isinstance(state, SpectrumState) or state.plan != plan or state.finished:
            raise ValueError('El estado de espectro no corresponde al plan activo.')
        _check_contiguous(block, state.next_index, state.context)
    ctx = execution or ExecutionContext()
    retained = len(state.tail)
    count = retained + len(block.values)
    frames = 0 if count < plan.length else 1 + (count-plan.length)//plan.hop
    if frames * plan.nfft > MAX_FRAME_CELLS:
        raise ResourceLimitError('El bloque produciría demasiadas celdas espectrales. Reducí el tamaño del bloque.')
    # Output plus a bounded batch of transient FFT/logarithm arrays.
    batch_cells = min(MAX_FRAME_CELLS, frames*plan.nfft, max(plan.nfft, 262_144))
    with ctx.reserve((count + plan.nfft) * 96 + frames * plan.nfft * 32 + batch_cells*128):
        values = np.concatenate((state.tail, block.values))
        batch, running = _compute_frames(state, values, frames, state.next_index-retained, ctx)
        tail = immutable_array(values[frames*plan.hop:], np.complex128)
        updated = replace(state, next_index=block.next_index, tail=tail, frame_count=state.frame_count+frames,
                          mean_density=running)
        ctx.checkpoint()
    return batch, updated


def _compute_frames(state, values, frames, first_index, ctx, zero_padding=0):
    plan = state.plan
    fs = state.context.clock.sample_rate_hz
    frequencies = np.fft.fftshift(np.fft.fftfreq(plan.nfft)) * fs
    starts = tuple(first_index + row*plan.hop for row in range(frames))
    coefficients = np.empty((frames, plan.nfft), dtype=np.complex128)
    densities = np.empty((frames, plan.nfft), dtype=np.float64)
    running = state.mean_density.copy()
    density_offset = math.log(fs) + math.log(plan.energy)
    density_scale = math.sqrt(fs) * math.sqrt(plan.energy)
    group = max(1, min(64, 262_144//plan.nfft))
    windows = np.lib.stride_tricks.sliding_window_view(values, plan.length)[::plan.hop] if frames else None
    for first in range(0,frames,group):
        ctx.checkpoint()
        end = min(first+group,frames)
        chunk = windows[first:end]
        if plan.remove_mean:
            chunk = chunk - np.mean(chunk,axis=1,keepdims=True)
        # Keep exactly the same binary-amplitude convention as the scalar
        # transform: ordinary rows need no scaling, extreme rows are handled
        # by the original overflow/underflow-safe path.
        peaks = np.maximum(np.max(np.abs(chunk.real),axis=1),np.max(np.abs(chunk.imag),axis=1))
        _, exponents = np.frexp(peaks)
        ordinary = np.abs(exponents) <= 450
        if np.any(ordinary):
            full_group = np.all(ordinary)
            slots = slice(first,end) if full_group else first+np.flatnonzero(ordinary)
            samples = chunk if full_group else chunk[ordinary]
            transformed=fftshift(fft(samples*plan.weights,plan.nfft,axis=-1),axes=-1)
            coefficients[slots]=transformed/plan.gain
            with np.errstate(over='ignore',under='ignore'):
                densities[slots]=np.square(np.abs(transformed)/density_scale)
        for offset in np.flatnonzero(~ordinary):
            row = first+offset
            ctx.checkpoint()
            transformed, exponent = window_transform(chunk[offset],plan.weights,plan.nfft)
            coefficients[row] = restore_scale(transformed/plan.gain,exponent)
            logarithm = 2*(logarithmic_magnitude(transformed)+exponent*math.log(2))-density_offset
            with np.errstate(over='ignore',under='ignore'):
                densities[row]=np.exp(logarithm)
        if not np.isfinite(coefficients[first:end]).all() or not np.isfinite(densities[first:end]).all():
            raise FloatingPointError('El módulo o densidad de la ventana excede el rango de float64.')
        # Do not make the accumulated mean depend on block or FFT batch size.
        for row in range(first,end):
            running += (densities[row]-running)/(state.frame_count+row+1)
    batch = SpectrumBatch(starts, coefficients, densities, frequencies, zero_padding)
    return batch, immutable_array(running, np.float64)


def finish_spectrum(state, *, pad_tail=False, execution=None):
    if not isinstance(state, SpectrumState) or state.finished or type(pad_tail) is not bool:
        raise ValueError('Se requiere un análisis espectral activo.')
    ctx = execution or ExecutionContext()
    ctx.checkpoint()
    if not pad_tail or len(state.tail) <= (state.plan.overlap if state.frame_count else 0):
        return None, replace(state, finished=True)
    count = state.plan.length
    padding = count-len(state.tail)
    with ctx.reserve((count + state.plan.nfft)*192):
        values = np.pad(state.tail, (0, padding))
        batch, running = _compute_frames(state, values, 1, state.next_index-len(state.tail), ctx, padding)
        updated = replace(state, mean_density=running, frame_count=state.frame_count+1, finished=True)
        ctx.checkpoint()
    return batch, updated


@dataclass(frozen=True, slots=True)
class StatisticsState:
    context: ExperimentalContext
    next_index: int
    samples: int = 0
    mean: complex = 0j
    real_sum: int = 0
    imaginary_sum: int = 0
    component_scale: float = 0.
    scaled_energy: float = 0.
    threshold: float | None = None
    above_threshold: bool | None = None
    crossings: int = 0

    def measurements(self):
        if not self.samples:
            raise ValueError('Agregá muestras antes de obtener medidas del flujo.')
        mean_square = self.scaled_energy / self.samples
        return {'samples': self.samples, 'mean': self.mean,
                'energy': _physical(self.scaled_energy, self.component_scale),
                'power': _physical(mean_square, self.component_scale),
                'rms': _physical(math.sqrt(mean_square), self.component_scale, power=1),
                'crossings': self.crossings}


def process_statistics(block, state=None, *, threshold=None, max_events=1024, execution=None):
    """Update finite moments and magnitude crossings across partition boundaries."""
    if not isinstance(block, SampleBlock):
        raise TypeError('Se requiere un bloque para medir.')
    if type(max_events) is not int or not 0 <= max_events <= 65536:
        raise ValueError('El límite de eventos debe estar entre 0 y 65536.')
    if threshold is not None:
        threshold = _finite(threshold, 'Umbral de módulo', positive=True)
    if state is None:
        state = StatisticsState(block.context, block.first_index, threshold=threshold)
    else:
        if not isinstance(state, StatisticsState):
            raise TypeError('Se requiere un estado de medición.')
        if threshold is not None and threshold != state.threshold:
            raise ValueError('El umbral nuevo requiere empezar otro segmento de medición.')
        _check_contiguous(block, state.next_index, state.context)
    ctx = execution or ExecutionContext()
    values = block.values
    count = len(values)
    total_count = state.samples + count
    with ctx.reserve(count*112 + 131072):
        scale = max(state.component_scale, float(np.max(np.abs(values.real))), float(np.max(np.abs(values.imag))))
        normalized = _scaled(values, scale)
        powers = normalized.real**2 + normalized.imag**2
        factor = state.component_scale/scale if scale else 0.
        energy = state.scaled_energy * factor**2 + float(np.sum(powers))
        real_sum = state.real_sum + _exact_component_sum(values.real)
        imaginary_sum = state.imaginary_sum + _exact_component_sum(values.imag)
        divisor = total_count << 1074
        mean = complex(float(Fraction(real_sum, divisor)), float(Fraction(imaginary_sum, divisor)))
        events = ()
        found = 0
        last = state.above_threshold
        if state.threshold is not None:
            with np.errstate(over='ignore'):
                above = np.hypot(values.real, values.imag) >= state.threshold
            last = bool(above[-1])
            first = bool(above[0]) if state.above_threshold is None else state.above_threshold
            crossings = np.flatnonzero(np.diff(above, prepend=first))
            found = len(crossings)
            events = tuple((block.first_index+int(index), 'rising' if above[index] else 'falling')
                           for index in crossings[:max_events])
        updated = replace(state, next_index=block.next_index, samples=total_count, mean=mean,
                          real_sum=real_sum, imaginary_sum=imaginary_sum,
                          component_scale=scale, scaled_energy=energy, above_threshold=last,
                          crossings=state.crossings+found)
        ctx.checkpoint()
    return events, updated


def _exact_component_sum(component):
    """An exact integer count of binary64 subnormal units (2**-1074)."""
    bits = component.view(np.uint64)
    exponent = ((bits >> 52) & 2047).astype(np.intp)
    mantissa = (bits & ((1 << 52)-1)) | np.where(exponent, np.uint64(1 << 52), np.uint64(0))
    sign = np.where(bits >> 63, -1., 1.)
    # A SampleBlock is at most 2**18 elements. Each signed bucket is
    # therefore less than 2**50 and exact in the bincount's float64 sum.
    lower = np.bincount(exponent, weights=(mantissa & ((1 << 32)-1))*sign)
    upper = np.bincount(exponent, weights=(mantissa >> 32)*sign)
    nonzero = np.flatnonzero((lower != 0) | (upper != 0))
    return sum((int(lower[k]) + (int(upper[k]) << 32)) << max(0, int(k)-1) for k in nonzero)
