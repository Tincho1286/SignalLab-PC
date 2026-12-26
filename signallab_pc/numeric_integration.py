"""Numerical integration for ordinary continuous signals and their impulses."""

import math

import numpy as np
import sympy as sp
from scipy.integrate import quad_vec

from .jobs import checkpoint
from .resources import ResourceLimitError


_QUADRATURE_LIMIT = 2048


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
        try:
            with np.errstate(all='ignore'):
                values = np.asarray(fn(np.asarray(coordinates, dtype=float)), dtype=complex)
        except OverflowError as exc:
            raise ValueError('El integrando excede el rango numérico. Revisá la escala de la señal.') from exc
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
    if math.isfinite(start) and math.isfinite(stop):
        from .trig_breakpoints import trig_breakpoints
        lower, upper = sp.Rational(str(start)), sp.Rational(str(stop))
        crossings = set()
        for argument in candidates:
            if argument.has(sp.sin,sp.cos,sp.tan):
                boundaries = trig_breakpoints(argument,variable,lower,upper,limit=_QUADRATURE_LIMIT-1)
                if boundaries is not None:
                    crossings.update(boundaries)
        grid = {float(point.evalf(50)) for point in crossings}
        if len(grid) != len(crossings) or any(not start < point < stop for point in grid):
            raise ValueError('La precisión del eje no distingue los bordes trigonométricos del intervalo.')
        points.update(grid)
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

    # A narrow envelope may already be zero at every initial quadrature node.
    # Seed the peak and several decay lengths, independently of a carrier phase.
    def seed(center, slope, direction):
        if not math.isfinite(center) or slope.is_zero is not False:
            return
        width=float(1/sp.Abs(slope))
        if center+direction*width==center and start<=center<=stop:
            raise ValueError('La precisión del eje no distingue el decaimiento exponencial.')
        points.update(center+direction*multiple*width for multiple in (1,8,40))

    for factor in expression.atoms(sp.exp):
        argument=sp.re(factor.args[0])
        if argument.free_symbols-{variable}:continue
        if argument.is_polynomial(variable) and sp.degree(argument,variable)==1:
            slope=argument.diff(variable)
            if slope.is_negative:seed(start,slope,1)
            elif slope.is_positive:seed(stop,slope,-1)
            continue
        scale,shape=argument.as_independent(variable,as_Add=False)
        if shape.func==sp.Abs and scale.is_negative:
            inner=shape.args[0]
            if inner.is_polynomial(variable) and sp.degree(inner,variable)==1 and inner.is_real:
                slope=inner.diff(variable)
                center=float(-inner.subs(variable,0)/slope)
                points.add(center)
                seed(min(center,stop),scale*slope,-1)
                seed(max(center,start),scale*slope,1)
            continue
        if not argument.is_polynomial(variable) or sp.degree(argument,variable)!=2:
            continue
        curvature,linear,_=sp.Poly(argument,variable).all_coeffs()
        if curvature.is_negative is True and linear.is_real is True:
            center=float(-linear/(2*curvature))
            width=float(1/sp.sqrt(-curvature))
            points.update(center+scale*width for scale in (-8,-2,0,2,8))
    return sorted(value for value in points if start < value < stop)


def integration_intervals(expression, variable, lower, upper):
    """Retain exact endpoints until the caller chooses its local coordinate."""
    lower, upper = sp.sympify(lower, strict=True), sp.sympify(upper, strict=True)
    intervals = None
    if expression.has(sp.Piecewise,sp.Heaviside):
        from .fourier_bands import _band_intervals
        intervals = _band_intervals(expression,variable,sp.Interval(lower,upper),limit=_QUADRATURE_LIMIT)
    for integrand, start, stop in intervals if intervals is not None else [(expression,lower,upper)]:
        if integrand != 0:
            yield integrand, start, stop


def integration_spans(expression, variable, lower, upper, *, relative_time=False):
    """Integrate recognized branches without rounding their Boolean guards."""
    for integrand, start, stop in integration_intervals(expression, variable, lower, upper):
        left,right = float(start.evalf(50)),float(stop.evalf(50))
        if relative_time:
            # Form a local time coordinate before rounding large timestamps.
            # Fourier kernels still need absolute time for the phase.
            duration=float((stop-start).evalf(50))
            if max(math.ulp(left),math.ulp(right)) > duration*1e-9:
                integrand=sp.simplify(integrand.subs(variable,variable+start))
                for term in integrand.atoms(sp.Function):
                    for addition in term.atoms(sp.Add):
                        if not addition.has(variable):continue
                        offset,_=addition.as_independent(variable,as_Add=True)
                        if offset.is_number and math.ulp(abs(complex(offset))) > duration*1e-9:
                            raise ValueError('La precisión temporal no permite evaluar la función. Usá un origen local.')
                left,right=0.,duration
        if left >= right:
            raise ValueError('La precisión del eje no distingue los extremos de un tramo activo.')
        yield expression_function(integrand,variable),left,right,breakpoints(integrand,variable,left,right)


def integrate(function, lower, upper, points=(), *, epsabs=1e-9):
    """Absolute and relative tolerances apply to the sampled integrals."""
    if len(points) >= _QUADRATURE_LIMIT:
        raise ResourceLimitError('Los cortes conocidos exceden las subdivisiones de la cuadratura. Reducí el intervalo.')

    def checked(x):
        checkpoint()
        return function(x)

    value, error, info = quad_vec(checked, lower, upper, norm='max',
        epsabs=epsabs, epsrel=1e-7, limit=_QUADRATURE_LIMIT, points=points, full_output=True)
    if not info.success or not math.isfinite(error) or not np.all(np.isfinite(value)):
        raise ValueError('La cuadratura no alcanzó la precisión requerida. '
                         'Revisá la convergencia, los saltos o las singularidades.')
    return value
