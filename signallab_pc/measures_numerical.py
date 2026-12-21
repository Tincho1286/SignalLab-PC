"""Finite-interval and one-period approximations of energy and power."""

import math
from fractions import Fraction

import numpy as np
import sympy as sp

from .numeric_integration import integrate, integration_spans
from .resources import ensure_working_set
from .scalar_expression import exact_constant
from .symbolic import N, T


def _constant(text, discrete):
    value=exact_constant(text)
    if value.is_real is not True or value.is_finite is not True or discrete and value.is_integer is not True:
        raise ValueError('Ingresá límites reales finitos; en discreto deben ser enteros.')
    return value


def _results(total, width):
    # Round only the final quantities. P may be subnormal even when RMS is normal.
    mean=total/width
    try:
        energy,power=float(total),float(mean)
    except OverflowError as error:
        raise ValueError('Las medidas numéricas exceden el rango finito. Usá el cálculo algebraico.') from error
    if total and (not energy or not power):
        raise ValueError('La energía o el promedio no nulo es menor que el rango numérico. Usá el cálculo algebraico.')
    scale=(mean.numerator.bit_length()-mean.denominator.bit_length())//2
    rms=math.ldexp(math.sqrt(float(mean*Fraction(2)**(-2*scale))),scale)
    return dict(energy=energy,mean_square=power,rms=rms)


def sampled_measures(samples, *, duration=None):
    """Inclusive sum for sequences or trapezoids on a uniform time grid."""
    from .spectral_scaling import bounded
    if not np.isfinite(samples).all():
        raise ValueError('La ventana incluye valores no finitos; no se sustituyen por cero.')
    values,exponent=bounded(samples,normalize=True)
    with np.errstate(under='ignore'):
        density=values.real**2+values.imag**2
    if duration is None:
        mass=Fraction(float(np.sum(density)))
        width=len(samples)
    else:
        width=Fraction(duration)
        mass=Fraction(float(np.trapezoid(density)))*width/(len(samples)-1)
    return _results(mass*Fraction(2)**(2*exponent),width)


def _span_energy(evaluate,start,stop,points):
    """Keep the integrand on a useful scale even on very short time spans."""
    width=stop-start
    if not math.isfinite(width):
        raise ValueError('La duración del tramo excede el rango numérico.')
    cuts=[(point-start)/width for point in points]
    if len(set(cuts))!=len(cuts) or any(not 0<cut<1 for cut in cuts):
        raise ValueError('La precisión del eje no distingue los cortes del tramo.')

    class Rescale(Exception):
        pass

    exponent=None
    def density(u):
        nonlocal exponent
        value=complex(evaluate(start+u*width))
        peak=max(abs(value.real),abs(value.imag))
        if not peak:return 0.
        shift=math.frexp(peak)[1]
        if exponent is None:
            exponent=shift
        elif shift>exponent+128:
            # Restart with a single scale for all quadrature nodes.
            exponent=shift
            raise Rescale
        return math.ldexp(value.real,-exponent)**2+math.ldexp(value.imag,-exponent)**2

    while True:
        try:
            # The scale can change on a restart. An absolute tolerance in the
            # new units could otherwise hide divergence near an endpoint.
            area=integrate(density,0.,1.,cuts,epsabs=np.finfo(float).tiny)
            if area==0 and exponent is not None:
                raise ValueError('La cuadratura no pudo representar la energía de este tramo.')
            return Fraction(float(area))*Fraction(width)*Fraction(2)**(2*(exponent or 0))
        except Rescale:
            continue


def check_numeric_scale(formula):
    from .scalar_expression import numerical_value
    if formula.is_number:
        numerical_value(formula)
    elif any(term.q.bit_length()>1074 and float(term)==0. for term in formula.atoms(sp.Rational)):
        raise ValueError('Un coeficiente no nulo es menor que el rango numérico. Usá el cálculo algebraico.')


def calculate(request):
    if request.get('input_conditions'):
        raise ValueError('La aproximación necesita una expresión con todas sus condiciones resueltas.')
    if request.get('domain') not in ('continuous','discrete') or request.get('mode') not in ('interval','periodic'):
        raise ValueError('La aproximación requiere un intervalo o un período en tiempo continuo o discreto.')
    discrete=request['domain']=='discrete'
    axis=N if discrete else T
    from .expression_definition import fold_discrete_gates, prepare
    formula=prepare(request['expression'],axis,request['domain']).expression
    if formula.free_symbols-{axis}:
        raise ValueError('Asigná valores numéricos a los parámetros de la expresión.')
    check_numeric_scale(formula)
    periodic=request['mode']=='periodic'
    if periodic:
        from .periodic_signals import wrapped_period
        from .signal_period import expression_period
        declared=request.get('period')
        if declared is None or not str(declared).strip():
            period=expression_period(formula,axis)
            if not period:
                raise ValueError('No se pudo detectar un período. Ingresá el período de la señal.')
        else:
            period=_constant(declared,discrete)
        if period<=0:
            raise ValueError('El período debe ser positivo.')
        wrapped=wrapped_period(formula,axis)
        if wrapped is not None and (period/wrapped[0]).is_integer is True:
            lower=wrapped[1]
        else:
            detected=expression_period(formula,axis)
            if detected is None or detected!=0 and (period/detected).is_integer is not True:
                if sp.trigsimp(sp.simplify(formula.subs(axis,axis+period)-formula))!=0:
                    raise ValueError('No se pudo demostrar que el período indicado repita la expresión.')
            lower=sp.S.Zero
        upper=lower+period-int(discrete)
    else:
        lower=_constant(request['lower'],discrete)
        upper=_constant(request['upper'],discrete)
    width=upper-lower+int(discrete)
    if width<=0:
        raise ValueError('El intervalo debe ser creciente; en discreto puede contener un único índice.')
    if discrete:
        from .singularities import sample_symbolic
        if max(abs(lower),abs(upper))>2**53:
            raise ValueError('Los índices no se representan exactamente en la evaluación numérica.')
        count=int(width)
        ensure_working_set(count,live_arrays=14)
        indices=int(lower)+np.arange(count,dtype=np.int64)
        samples=np.broadcast_to(sample_symbolic(fold_discrete_gates(formula),axis,indices),indices.shape)
        result=sampled_measures(samples)
    else:
        from .continuous_algebra import divergent_energy_pole
        pole=divergent_energy_pole(formula,axis,lower,upper)
        if pole is not None:
            raise ValueError(f'La energía diverge en t = {pole}. Revisá los límites del intervalo.')
        duration=float(width)
        if not math.isfinite(duration) or duration<=0:
            raise ValueError('La duración del intervalo está fuera del rango numérico.')
        spans=integration_spans(formula,axis,lower,upper,relative_time=True)
        energy=sum((_span_energy(*span) for span in spans),Fraction())
        result=_results(energy,Fraction(duration))
    return {**result,'bounds':[str(lower),str(upper)],
            'scope':('Se aproximan las medidas en un período completo. Una señal periódica no nula '
                     'tiene energía total infinita.' if periodic else
                     'El promedio cuadrático y la energía corresponden al intervalo indicado.')}
