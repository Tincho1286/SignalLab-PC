"""Impulse invariance via the exponential modulo a real monic denominator."""
import math

import numpy as np
from mpmath import mp

from .filters import Transfer
from .jobs import checkpoint
from .resources import ensure_working_set


def _product(ctx, left, right, modulus):
    """Multiply ascending coefficient vectors and reduce by a monic polynomial."""
    n = len(left)
    data = [ctx.zero]*(2*n-1)
    for j, value in enumerate(left):
        if j % 16 == 0:
            checkpoint()
        if value:
            for k, other in enumerate(right):
                data[j+k] += value*other
    for j in range(2*n-2, n-1, -1):
        if data[j]:
            for k, coefficient in enumerate(modulus):
                data[j-n+k] -= data[j]*coefficient
    return data[:n]


def _exponential(ctx, modulus, delta, squares):
    """Scaling and squaring in the polynomial basis 1, x, ..., x^(n-1)."""
    n = len(modulus)
    result = [ctx.one] + [ctx.zero]*(n-1)
    term = result
    for k in range(1, 2*ctx.prec+n):
        checkpoint()
        scale = delta/k
        shifted = [ctx.zero] + term[:-1]
        term = [(v-term[-1]*a)*scale for v, a in zip(shifted, modulus)]
        result = [x+y for x, y in zip(result, term)]
        if k >= n and max(map(abs, term)) < ctx.eps:
            break
    else:
        raise ArithmeticError('No se pudo acotar la serie de la exponencial para este período.')
    for _ in range(squares):
        result = _product(ctx, result, result, modulus)
    return result


def _coefficients(system, b, period):
    # For H(R x), A is the companion matrix of the scaled denominator.
    # Its characteristic equation allows exp(A R T) to be evaluated without
    # diagonalization, including for Jordan blocks. Bound the coefficient sum
    # of the reduced x^n by one, so the Taylor recurrence is contractive.
    n = len(system.a)-1
    dt = float(period)
    exponent = max((math.ceil(math.log2(abs(c.real))/k)+1
                    for k, c in enumerate(system.a[1:], 1) if c), default=0)
    squares = max(0, exponent+math.ceil(math.log2(dt))+1)
    ctx = mp.clone()
    ctx.dps = 50+2*n+int(squares*.31)
    ensure_working_set(n*n, bytes_per_sample=128+ctx.prec//8, live_arrays=8)
    rate = ctx.ldexp(ctx.one, exponent)
    duration = rate*ctx.mpf(dt)
    a = [ctx.ldexp(ctx.mpf(float(c.real)), -k*exponent) for k,c in enumerate(system.a)]
    b = [ctx.zero]*(n+1-len(b)) + [ctx.mpf(float(c.real)) for c in b]
    modulus = a[:0:-1]
    exponential = _exponential(ctx, modulus, ctx.ldexp(duration, -squares), squares)

    # Newton sums of the analog poles and the expansion of R*T*H(R x)
    # at infinity give tr(A^j) and the sampled impulse's initial derivatives.
    powers, moments = [ctx.mpf(n)], []
    for k in range(n):
        checkpoint()
        if k:
            powers.append(-k*a[k]-ctx.fdot(a[1:k], powers[:0:-1]))
        drive = ctx.ldexp(duration*b[k+1], -(k+1)*exponent)
        moments.append(drive-ctx.fdot(a[1:k+1], reversed(moments)))

    # For M=exp(A R T), recover det(I-qM) from tr(M^k) and convolve
    # with the impulse. The numerator in q=z^-1 has degree at most n-1.
    den, traces, samples = [ctx.one], [], [moments[0]]
    current = exponential
    for k in range(1, n):
        checkpoint()
        traces.append(ctx.fdot(current, powers))
        samples.append(ctx.fdot(current, moments))
        den.append(-ctx.fdot(den, reversed(traces))/k)
        if k+1 < n:
            current = _product(ctx, current, exponential, modulus)
    den.append((-1)**n*ctx.exp(-a[1]*duration))
    num = [ctx.fdot(den[:k+1], samples[k::-1]) for k in range(n)]
    for coefficients in (num, den):
        if any(not math.isfinite(float(v)) or (v and float(v) == 0.) for v in coefficients):
            raise ValueError('La conversión por impulso excede el rango de los coeficientes digitales. Revisá T y la escala del filtro.')
    return np.asarray(num, dtype=float), np.asarray(den, dtype=float)


def convert(system, b, period, roc):
    """Real strictly proper transfer, already reduced for external behavior."""
    name = 'Conversión por invarianza al impulso'
    if not np.any(b):
        return Transfer([0], [1], 'digital', name, sample_period_s=period, roc=roc)
    num, den = _coefficients(system, b, period)
    result = Transfer(num, den, 'digital', name, sample_period_s=period, roc=roc)
    from .mapped_sections import preserve_poles
    return preserve_poles(system, result, period, 'impulse')
