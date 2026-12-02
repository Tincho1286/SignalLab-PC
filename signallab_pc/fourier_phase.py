"""Coordinates and phase factors for discrete Fourier grids."""
from fractions import Fraction
import math

import numpy as np

from .jobs import checkpoint


DFT_REFERENCES = {
    'sample_indices': 'Índices de la señal (n)',
    'record_offset': 'Primera muestra del registro (m=0)',
}


def dft_reference(signal):
    return dft_reference_for(signal.domain, signal.metadata)


def dft_reference_for(domain, metadata):
    if 'dft_phase_reference' in metadata:
        reference = metadata['dft_phase_reference']
        return reference if isinstance(reference, str) and reference in DFT_REFERENCES else None
    # Old window studies stored the phase-adjusted spectrum separately.
    if domain == 'frequency' and 'window_length' in metadata:
        return 'sample_indices'
    return 'record_offset'


def dft_values(values, length, origin=0):
    """Evaluate the DFT after placing the finite record at its integer indices."""
    from .spectral_scaling import fft_values

    offset = origin % length
    if not offset:
        return fft_values(values, size=length)
    samples = values[:length]
    if len(samples) == length:
        return fft_values(np.roll(samples, offset))
    placed = np.zeros(length, dtype=values.dtype)
    head = min(len(samples), length - offset)
    placed[offset:offset + head] = samples[:head]
    placed[:len(samples) - head] = samples[head:]
    return fft_values(placed)


def bin_frequency(index, length):
    return (index/length)*math.tau


def bin_range(start, stop, length):
    """Inclusive bounds in the same coordinate convention used to plot bins."""
    low, high = (start/math.tau)*length, (stop/math.tau)*length
    if max(abs(low), abs(high)) >= 2**52:
        raise ValueError('El intervalo excede la precisión de las frecuencias de la DFT.')
    first, last = math.ceil(low), math.floor(high)
    while bin_frequency(first-1, length) >= start:
        first -= 1
    while bin_frequency(first, length) < start:
        first += 1
    while bin_frequency(last+1, length) <= stop:
        last += 1
    while bin_frequency(last, length) > stop:
        last -= 1
    return first, last


def _simple_cycles(angle):
    if abs(angle) > 1e4:
        return None
    value = Fraction(angle/math.tau).limit_denominator(4096)
    return value if float(value)*math.tau == angle else None


def _cycles_grid(start, stop, count):
    first, last = _simple_cycles(start), _simple_cycles(stop)
    if first is None or last is None:
        return None
    step = (last-first)/(count-1)
    denominator = math.lcm(first.denominator, step.denominator)
    return int(first*denominator), int(step*denominator), denominator


def _angles(count, first, step, denominator, multiplier):
    offset = first*multiplier % denominator
    increment = step*multiplier % denominator
    half = denominator//2
    return np.fromiter(((((offset+j*increment+half)%denominator)-half)/denominator*math.tau
                        for j in range(count)), dtype=float, count=count)


def dtft_angles(omega, start, stop, origin):
    """Small local angles and a separate phase shift for the integer origin."""
    cycles = _cycles_grid(start, stop, len(omega))
    if cycles is not None:
        local = _angles(len(omega), *cycles, 1)
        shift = _angles(len(omega), *cycles, origin) if origin else np.zeros_like(omega)
        return local, np.exp(-1j*shift)

    if max(abs(start), abs(stop)) <= math.tau and max(abs(start*origin), abs(stop*origin)) < 1e4:
        return omega, np.exp(-1j*omega*origin)

    # The generic axis represents radian floats, not guessed rational multiples
    # of pi. Reduce its exact binary values before multiplying large indices.
    import mpmath
    precision = max(50, math.frexp(max(abs(start), abs(stop), 1))[1]//3+45)
    context = mpmath.mp.clone()
    context.dps = precision
    period = 2*context.pi
    local = np.empty_like(omega)
    shift = np.empty_like(omega)
    for index, angle in enumerate(omega):
        if index % 64 == 0:
            checkpoint()
        simple = _simple_cycles(float(angle))
        if simple is not None:
            local[index] = float(simple % 1)*math.tau
            shift[index] = float((simple*origin) % 1)*math.tau
        else:
            value = context.mpf(float(angle))
            local[index] = float(context.fmod(value, period))
            shift[index] = float(context.fmod(value*origin, period))
    return local, np.exp(-1j*shift)


def dft_origin_phase(indices, length, origin):
    offset = origin % length
    if length <= math.isqrt(np.iinfo(np.int64).max):
        cycles = ((indices % length)*offset % length)/length
    else:
        cycles = np.fromiter(((int(index)*offset % length)/length for index in indices),
                             dtype=float, count=len(indices))
    return np.exp(-1j*math.tau*cycles)


def periodic_phase(origin, size, start, count):
    """Phase e^(i*origin*n) without converting an absolute index to float."""
    offset = origin/math.tau
    cycles = _simple_cycles(origin)
    if abs(offset*size) < 2**52:
        nearest_bin = round(offset*size)
        if bin_frequency(nearest_bin,size)==origin:
            cycles = Fraction(nearest_bin,size)
        elif abs(origin-(-math.pi+math.pi/size))<=4*math.ulp(origin):
            cycles = Fraction(1-size,2*size)
    if cycles is not None:
        angle = _angles(count,cycles.numerator*start,cycles.numerator,cycles.denominator,1)
    else:
        import mpmath

        context = mpmath.mp.clone()
        context.dps = 50 + max(0,math.frexp(abs(origin))[1]//3)
        period = 2*context.pi
        initial = float(context.fmod(context.mpf(origin)*start,period))
        increment = float(context.fmod(context.mpf(origin),period))
        angle = initial+increment*np.arange(count)
    return np.exp(1j*angle)


def periodic_indices(start, count, size):
    return (np.arange(count,dtype=np.int64)+start%size)%size
