"""Finite-interval and one-period approximations of energy and power."""

import math

import numpy as np
import sympy as sp

from .numeric_integration import breakpoints, expression_function, integrate
from .resources import ensure_working_set
from .symbolic import N, T, parse


def _constant(text, discrete):
    value=sp.simplify(parse(text))
    if value.is_real is not True or value.is_finite is not True or discrete and value.is_integer is not True:
        raise ValueError('Ingresá límites reales finitos; en discreto deben ser enteros.')
    return value


def calculate(request):
    if request.get('input_conditions'):
        raise ValueError('La aproximación necesita una expresión con todas sus condiciones resueltas.')
    discrete=request['domain']=='discrete'
    axis=N if discrete else T
    from .expression_definition import fold_discrete_gates, prepare
    formula=prepare(request['expression'],axis,request['domain']).expression
    if formula.free_symbols-{axis}:
        raise ValueError('Asigná valores numéricos a los parámetros de la expresión.')
    periodic=request['mode']=='periodic'
    if periodic:
        from .periodic_signals import wrapped_period
        from .signal_period import expression_period
        period=_constant(request['period'],discrete)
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
        energy=float(np.sum(np.abs(samples)**2))
    else:
        start,stop=float(lower),float(upper)
        evaluate=expression_function(formula,axis)
        energy=float(integrate(lambda x:abs(evaluate(x))**2,start,stop,
                               breakpoints(formula,axis,start,stop)))
    power=energy/float(width)
    if not math.isfinite(energy) or not math.isfinite(power):
        raise ValueError('La aproximación contiene valores fuera del rango finito.')
    return {'energy':energy,'mean_square':power,'rms':math.sqrt(power),'bounds':[str(lower),str(upper)],
            'scope':('Se aproximan las medidas en un período completo. Una señal periódica no nula '
                     'tiene energía total infinita.' if periodic else
                     'El promedio cuadrático y la energía corresponden al intervalo indicado.')}
