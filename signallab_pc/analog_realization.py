"""Power-of-two state coordinates for proper, monic continuous transfers."""
from math import ldexp, log2

import numpy as np

from .jobs import checkpoint
from .rational_frequency import exact, mul, sub


def _exponent(value):
    """Floor of log2 of a nonzero dyadic rational, including subnormals."""
    return value.numerator.bit_length() - value.denominator.bit_length()


def _scaled(value, power):
    factor = 1 << abs(power)
    return float(value / factor if power >= 0 else value * factor)


def companion(num, den):
    """Build A,B,C,D in seconds without pruning a small numerator prefix.

    Multiply the original state j by F**(j+1). With F=2**e,
    A[0,j] = -a[j+1]/F**j, B[0] = F and
    C[j] = (b[j+1]-D*a[j+1])/F**(j+1). D is unchanged.
    """
    order = len(den)-1
    b = np.pad(np.asarray(num, dtype=complex), (order+1-len(num), 0))
    direct = exact(b[0])
    # For (s+w)^n, each nonzero coefficient gives the same estimate of
    # log2(w) after dividing by the corresponding binomial coefficient.
    target = -np.inf
    lower, upper = -1022, 1023
    log_binomial = 0.
    residuals = []
    for k, coefficient in enumerate(den[1:], 1):
        if k % 64 == 1:
            checkpoint()
        log_binomial += log2(order-k+1) - log2(k)
        amplitude = max(abs(coefficient.real), abs(coefficient.imag))
        if amplitude:
            target = max(target, (log2(amplitude)-log_binomial)/k)
        a = exact(coefficient)
        c = sub(exact(b[k]), mul(direct, a))
        residuals.append(c)
        # Bound the scale before constructing powers. Retain subnormal
        # components already in the input, without pushing them lower.
        for values, degree in ((a, k-1), (c, k)):
            if not degree:
                continue
            for value in values:
                if value:
                    exponent = _exponent(value)
                    lower = max(lower, -((1023-exponent)//degree))
                    floor = max(-1074, min(-1022, exponent))
                    upper = min(upper, (exponent-floor)//degree)
    if lower > upper:
        raise FloatingPointError('No se pueden representar juntos los coeficientes de la respuesta continua. Revisá las escalas de tiempo y ganancia.')
    e = min(upper, max(lower, round(target) if np.isfinite(target) else 0))
    rate = ldexp(1., e)
    matrix = np.zeros((order, order), dtype=complex)
    rows = np.arange(1, order)
    matrix[rows, rows-1] = rate
    drive = np.zeros((order, 1), dtype=complex)
    drive[0, 0] = rate
    readout = np.empty((1, order), dtype=complex)
    try:
        for j, (real, imag) in enumerate(residuals):
            matrix[0,j] = -complex(ldexp(den[j+1].real, -e*j), ldexp(den[j+1].imag, -e*j))
            readout[0,j] = complex(_scaled(real, e*(j+1)), _scaled(imag, e*(j+1)))
    except OverflowError as exc:
        raise FloatingPointError('La realización continua excede el rango numérico.') from exc
    return matrix, drive, readout, b[:1, None]
