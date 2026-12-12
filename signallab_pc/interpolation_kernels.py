"""Finite interpolation kernels with one rounding for subnormal contributions."""
from fractions import Fraction
import math

import numpy as np

from .jobs import checkpoint


_MIN_NORMAL = np.finfo(float).tiny


def subnormal_product(product, sample, weight):
    return (np.abs(product) < _MIN_NORMAL) & (sample != 0) & (weight != 0) & (np.abs(weight) != 1)


def _rounded(total):
    value = float(total)
    if value == 0 and total:
        raise FloatingPointError('La suma no nula queda por debajo de float64; no se sustituye por cero.')
    return value


def weighted_sum(coefficients, values):
    """Compensated sum with exact products when their range would affect accuracy."""
    with np.errstate(over='ignore', under='ignore', invalid='ignore'):
        real = coefficients * values.real
        imag = coefficients * values.imag
    unsafe = (~np.isfinite(real) | ~np.isfinite(imag)
              | subnormal_product(real, values.real, coefficients)
              | subnormal_product(imag, values.imag, coefficients))
    try:
        if unsafe.any():
            raise OverflowError
        return complex(math.fsum(real), math.fsum(imag))
    except OverflowError:
        def component(samples):
            total = Fraction()
            for i, (weight, value) in enumerate(zip(coefficients, samples)):
                if i % 256 == 0:
                    checkpoint()
                total += Fraction(float(weight)) * Fraction(float(value))
            return _rounded(total)

        return complex(component(values.real), component(values.imag))


def linear_grid(values, factor):
    """Interpolate on an integer subdivision grid between consecutive samples."""
    if factor == 1 or len(values) == 1:
        return values.copy()
    count = (len(values) - 1) * factor + 1
    index = np.arange(count, dtype=np.int64)
    left, remainder = np.divmod(index, factor)
    alpha = remainder / factor
    right = np.minimum(left + 1, len(values) - 1)
    a = values[left]
    b = values[right]
    with np.errstate(over='ignore', under='ignore', invalid='ignore'):
        result = (1 - alpha) * a + alpha * b
    same = a == b
    result[same] = a[same]
    unsafe = ~np.isfinite(result)
    # Positive weights are at least 1/factor, apart from rounding at the
    # last bits. Only these input amplitudes can yield subnormal products.
    threshold = (2 * _MIN_NORMAL) * factor
    real, imag = np.abs(values.real), np.abs(values.imag)
    tiny = ((0 < real) & (real < threshold)) | ((0 < imag) & (imag < threshold))
    if tiny.any():
        unsafe |= (tiny[left] | tiny[right]) & (remainder != 0) & ~same
    for j in np.flatnonzero(unsafe):
        checkpoint()
        weight = Fraction(int(remainder[j]), factor)
        result[j] = linear_value(a[j], b[j], weight)
    return result


def linear_value(left, right, weight):
    """Blend two complex values with an exact fractional position."""
    def blend(a, b):
        return _rounded((1 - weight) * Fraction(float(a)) + weight * Fraction(float(b)))

    return complex(blend(left.real, right.real), blend(left.imag, right.imag))
