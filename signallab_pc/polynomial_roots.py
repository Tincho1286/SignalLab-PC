"""Keep exact multiplicities of stored transfer polynomials before eigensolving."""
from functools import lru_cache

import numpy as np

from .jobs import checkpoint


def _square_free_modulo(coefficients, p=65537, imaginary=256):
    """Fast sufficient test. An inconclusive reduction requires exact division."""
    # Every finite binary float is a rational with power-of-two denominator.
    # 256**2 = -1 modulo 65537, so the map also preserves complex products.
    # When the leading coefficient survives, any repeated factor must survive.

    def residue(x):
        numerator, denominator = float(x).as_integer_ratio()
        return numerator * pow(denominator, -1, p) % p

    a = np.array([(residue(c.real) + imaginary*residue(c.imag)) % p for c in coefficients],
                 dtype=np.int64)
    if not a[0]:
        return False
    b = np.trim_zeros(a[:-1] * np.arange(len(a)-1, 0, -1) % p, 'f')
    while len(b) > 1:
        checkpoint()
        inverse = pow(int(b[0]), -1, p)
        for i in range(len(a)-len(b)+1):
            if a[i]:
                scale = int(a[i])*inverse % p
                a[i:i+len(b)] = (a[i:i+len(b)] - scale*b) % p
        a, b = b, np.trim_zeros(a, 'f')
    return len(b) == 1


@lru_cache(maxsize=64)
def _factors(coefficients, *, require_exact=False):
    if (len(coefficients) <= 2 or _square_free_modulo(coefficients)
            or _square_free_modulo(coefficients, 257, 16)):
        return ((coefficients, 1),)
    import sympy as sp
    checkpoint()
    real = all(c.imag == 0 for c in coefficients)
    values = [sp.Rational(c.real) + sp.I*sp.Rational(c.imag) for c in coefficients]
    polynomial = sp.Poly.from_list(values, sp.Symbol('x'), domain=sp.QQ if real else sp.QQ_I)
    factors = polynomial.sqf_list()[1]
    if len(factors) == 1 and factors[0][1] == 1:
        return ((coefficients, 1),)
    groups = []
    for factor, multiplicity in factors:
        checkpoint()
        values = factor.all_coeffs()
        converted = tuple(complex(v) for v in values)
        if require_exact and any(sp.Rational(v.real) + sp.I*sp.Rational(v.imag) != original
                                 for v, original in zip(converted, values)):
            return ((coefficients, 1),)
        if not np.isfinite(converted).all() or any(v != 0 and c == 0 for v, c in zip(values, converted)):
            raise ValueError('Los factores del polinomio exceden el rango numérico.')
        groups.append((converted, multiplicity))
    return tuple(groups)


def repeated_denominators(a):
    """Split only monic factors with lossless binary coefficients."""
    if len(a) < 3 or a[0] != 1:
        return ()
    active = np.trim_zeros(a, 'b')
    groups = _factors(tuple(map(complex, active)), require_exact=True)
    if not any(m > 1 for _, m in groups):
        return ()
    return tuple(factor for factor, m in groups for _ in range(m))


def polynomial_roots(coefficients):
    """Descending powers. Keep origin roots, never cluster neighbouring roots."""
    values = np.trim_zeros(np.asarray(coefficients, dtype=complex), 'f')
    active = np.trim_zeros(values, 'b')
    if len(active) < 2:
        return np.zeros(len(values)-len(active), dtype=complex)
    checkpoint()
    roots = []
    for group, multiplicity in _factors(tuple(map(complex, active))):
        coeff = np.asarray(group)
        if not np.any(coeff.imag):
            coeff = coeff.real
        roots.append(np.repeat(np.roots(coeff), multiplicity))
    roots.append(np.zeros(len(values)-len(active), dtype=complex))
    return np.concatenate(roots)


def pole_margins(poles, digital):
    """Signed distance to the Fourier boundary and the ROC roundoff band."""
    poles = np.asarray(poles)
    distance = abs(poles) - 1 if digital else poles.real
    scale = 1. if digital else np.maximum(abs(poles), np.finfo(float).tiny)
    return distance, 64*np.finfo(float).eps*scale


def strictly_stable(poles, digital=True):
    distance, tolerance = pole_margins(poles, digital)
    return bool(np.all(distance < -tolerance))
