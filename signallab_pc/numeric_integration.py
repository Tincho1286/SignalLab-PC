"""Numerical integration for ordinary continuous signals and their impulses."""

import math

import numpy as np
import sympy as sp
from scipy.integrate import quad_vec

from .jobs import checkpoint


def expression_function(expression, variable):
    from .hyperbolic import NUMERIC
    from .periodic_signals import ImpulseTrain, PVCot
    if expression.free_symbols-{variable}:
        raise ValueError('Asigná valores numéricos a los parámetros de la expresión.')
    if expression.has(sp.DiracDelta, ImpulseTrain, PVCot, sp.Integral, sp.Sum, sp.Limit):
        raise ValueError('La cuadratura ordinaria no admite esta distribución o integral pendiente.')
    if expression.has(sp.Heaviside):
        expression=sp.piecewise_fold(expression.replace(
            lambda value: value.func==sp.Heaviside,
            lambda value: value.rewrite(sp.Piecewise)))
    fn = sp.lambdify(variable, expression, modules=[NUMERIC,
        {'sqrt':np.emath.sqrt, 'log':np.emath.log}, 'scipy','numpy'])

    def evaluate(coordinates):
        with np.errstate(all='ignore'):
            values = np.asarray(fn(np.asarray(coordinates, dtype=float)), dtype=complex)
        if not np.all(np.isfinite(values)):
            raise ValueError('El integrando tiene valores sin definir. Revisá el dominio y las singularidades.')
        return values
    return evaluate


def breakpoints(expression, variable, start, stop):
    """Include known jumps so narrow piecewise intervals are sampled."""
    if expression.has(sp.Mod) and math.isfinite(start) and math.isfinite(stop):
        from .periodic_signals import wrapped_interval
        pieces=wrapped_interval(expression,variable,sp.Rational(str(start)),sp.Rational(str(stop)))
        if pieces:
            points={float(upper) for _,upper,_ in pieces[:-1]}
            for lower,upper,branch in pieces:
                points.update(breakpoints(branch,variable,float(lower),float(upper)))
            return sorted(points)
    candidates = {condition.lhs-condition.rhs
                  for condition in expression.atoms(sp.core.relational.Relational)}
    candidates.update(step.args[0] for step in expression.atoms(sp.Heaviside))
    candidates.update(power.base for power in expression.atoms(sp.Pow)
                      if power.exp.is_negative and power.base.has(variable))
    points = set()
    for argument in candidates:
        checkpoint()
        if not argument.has(variable):
            continue
        try:
            polynomial=argument.is_polynomial(variable) and sp.degree(argument,variable)<=4
            if polynomial or argument.has(sp.Abs) and sp.count_ops(argument)<=8 and not argument.has(sp.Mod):
                values=sp.solveset(argument,variable,domain=sp.S.Reals)
                if isinstance(values,sp.FiniteSet):
                    points.update(float(value) for value in values if value.is_finite)
        except (ValueError, TypeError, NotImplementedError):
            continue

    # On unbounded intervals, seed the neighborhoods of Gaussian peaks.
    # Otherwise the initial quadrature nodes can all lie far into the tails.
    for factor in expression.atoms(sp.exp):
        argument=factor.args[0]
        if not argument.is_polynomial(variable) or sp.degree(argument,variable)!=2:
            continue
        curvature,linear,_=sp.Poly(argument,variable).all_coeffs()
        if curvature.is_negative is True and linear.is_real is True:
            center=float(-linear/(2*curvature))
            width=float(1/sp.sqrt(-curvature))
            points.update(center+scale*width for scale in (-8,-2,0,2,8))
    return sorted(value for value in points if start < value < stop)


def integrate(function, lower, upper, points=()):
    """Absolute and relative tolerances apply to the sampled integrals."""
    def checked(x):
        checkpoint()
        return function(x)

    value, error, info = quad_vec(checked, lower, upper, norm='max',
        epsabs=1e-9, epsrel=1e-7, limit=2048, points=points, full_output=True)
    if not info.success or not math.isfinite(error) or not np.all(np.isfinite(value)):
        raise ValueError('La cuadratura no alcanzó la precisión requerida. '
                         'Revisá la convergencia, los saltos o las singularidades.')
    return value
