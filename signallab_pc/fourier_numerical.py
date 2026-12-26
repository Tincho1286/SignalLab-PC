"""Approximations on an explicit output grid, using the requested Fourier convention."""

import math

import numpy as np
import sympy as sp

from .fourier import _dtft_sum, grid
from .jobs import checkpoint
from .numeric_integration import expression_function, integrate, integration_intervals, integration_spans
from .resources import ensure_working_set
from .symbolic import N, T, W, parse


def _real(source):
    value = parse(source)
    if value.is_real is not True or value.is_finite is not True:
        raise ValueError('Ingresá un valor real y finito para el eje de salida.')
    return float(value)


def _integer(source):
    value = parse(source)
    if value.is_integer is not True:
        raise ValueError('Ingresá un entero para el índice o la cantidad de puntos.')
    return int(value)


def _axis(request, transform):
    fields=request['grid']
    count=_integer(fields[-1])
    if transform=='inverse_dtft_expression':
        origin=_integer(fields[0])
        if count<1 or max(abs(origin),abs(origin+count-1))>2**53:
            raise ValueError('Ingresá índices representables y al menos una muestra.')
        ensure_working_set(count,live_arrays=12)
        return origin+np.arange(count,dtype=np.int64),origin,1,None
    lower,upper=map(_real,fields[:2])
    return grid(lower,upper,count),lower,(upper-lower)/(count-1),(lower,upper)


def _dtft(request, axis, bounds):
    from .expression_definition import fold_discrete_gates
    from .singularities import sample_symbolic

    if request['lower'].strip().replace('−','-')=='-oo' or request['upper'].strip()=='oo':
        raise ValueError('Para la suma numérica de la DTFT, indicá ambos índices finitos '
                         'del soporte. Para una secuencia infinita, usá el método algebraico.')
    first,last=map(_integer,(request['lower'],request['upper']))
    count=last-first+1
    if count<1 or max(abs(first),abs(last))>2**53:
        raise ValueError('El soporte debe tener índices enteros representables y ordenados.')
    ensure_working_set(count,live_arrays=12)
    indices=first+np.arange(count,dtype=np.int64)
    expression=fold_discrete_gates(parse(request['expression']))
    if expression.has(sp.DiracDelta,sp.Integral,sp.Sum) or expression.free_symbols-{N}:
        raise ValueError('Ingresá una secuencia numérica en n definida en todo el soporte.')
    values=np.broadcast_to(sample_symbolic(expression,N,indices),indices.shape)
    if not np.isfinite(values).all():
        raise ValueError('La secuencia tiene muestras no definidas en el soporte indicado.')
    return _dtft_sum(values,axis,first,*bounds), f'Suma sobre los índices inclusivos {first} a {last}.'


def _integrate_harmonics(regular, variable, axis, lower, upper, sign):
    result = np.zeros(axis.size,dtype=complex)
    for evaluate,left,right,points in integration_spans(regular,variable,lower,upper):
        # Numerical cancellation is insufficient to verify convergence.
        integrate(lambda x:abs(evaluate(x)),left,right,points)
        for start in range(0,axis.size,128):
            checkpoint()
            phase=(sign*1j)*axis[start:start+128]
            result[start:start+128]+=integrate(lambda x:evaluate(x)*np.exp(phase*x),left,right,points)
    return result


def _integral(request, transform, axis):
    from .expression_definition import prepare
    from .impulse_pairs import distribution_parts, inverse_periodic_impulses
    from .inverse_frequency_domain import require_inverse_domain
    from .periodic_signals import ImpulseTrain
    inverse=transform.startswith('inverse')
    discrete=transform=='inverse_dtft_expression'
    variable=W if inverse else T
    lo=parse(request.get('period_origin','-pi')) if discrete else -sp.oo
    hi=lo+2*sp.pi if discrete else sp.oo
    if discrete and (lo.is_real is not True or lo.is_finite is not True):
        raise ValueError('El origen del período debe ser real y finito.')
    definition=prepare(request['expression'],variable,'periodic_frequency' if discrete else
                       'frequency' if inverse else 'continuous')
    value=definition.integral_expression(cancel=False)
    if inverse:
        require_inverse_domain(request,value,sp.Interval(lo,hi),variable)
    if discrete:
        lines,regular=inverse_periodic_impulses(value,W,N,lo,hi)
        line_values=expression_function(lines,N)(axis)
    else:
        if value.has(ImpulseTrain):
            raise ValueError('Un tren infinito genera un espectro de líneas. Usá el método algebraico.')
        regular,lines=distribution_parts(value,variable,lo,hi)
        line_values=np.zeros(axis.size,dtype=complex)
        for position,area in lines:
            line_values+=complex(area)*np.exp((1j if inverse else -1j)*axis*float(position))
        if inverse:line_values/=math.tau
    integral=_integrate_harmonics(regular,variable,axis,lo,hi,1 if inverse else -1)
    if inverse:integral/=math.tau
    scope=('Cuadratura de un período completo del espectro, con factor 1/(2π).' if discrete else
           'Cuadratura sobre todo el eje. La aproximación requiere que la parte ordinaria sea '
           'absolutamente integrable. Los impulsos aislados conservan su área.')
    return integral+line_values,scope


def series(request):
    from .expression_definition import prepare
    from .impulse_pairs import distribution_parts

    start,duration=(parse(request[name]) for name in ('start','period'))
    if duration.is_positive is not True or duration.is_finite is not True:
        raise ValueError('El período T debe ser positivo y finito.')
    if start.is_real is not True or start.is_finite is not True:
        raise ValueError('El inicio del período debe ser real y finito.')
    harmonics=_integer(request['harmonics'])
    if harmonics<0:
        raise ValueError('K debe ser un entero no negativo.')
    count=2*harmonics+1
    ensure_working_set(count,live_arrays=12)
    indices = np.arange(-harmonics, harmonics+1)
    upper=start+duration
    lo,hi=float(start),float(upper)
    if hi<=lo:
        raise ValueError('Los extremos del período no se distinguen con la precisión disponible.')
    source=prepare(request['expression'],T,'continuous').integral_expression(cancel=False)
    regular,lines=distribution_parts(source,T,start,upper,right_open=True)
    # Normalize each active interval after finding its exact boundaries.
    # Subtracting rounded endpoints can erase a narrow band near a large offset.
    values = np.zeros(count, dtype=complex)
    for branch, left, right in integration_intervals(regular, T, start, upper):
        checkpoint()
        width = right-left
        fraction = float((width/duration).evalf(50))
        if fraction <= 0:
            raise ValueError('El ancho del tramo queda fuera del rango numérico.')
        local = branch.subs(T, left + width*T)
        phase = float(sp.Mod(left/duration + sp.S.Half, 1) - sp.S.Half)
        area = _integrate_harmonics(local, T, math.tau*(indices*fraction), sp.S.Zero, sp.S.One, -1)
        values += fraction*area*np.exp(-1j*math.tau*(indices*phase))
    for position, area in lines:
        checkpoint()
        phase = float(sp.Mod(position/duration, 1))
        values += complex(area/duration)*np.exp(-1j*math.tau*(indices*phase))
    if not np.isfinite(values).all():
        raise ValueError('Hay coeficientes fuera del rango numérico.')
    return {'samples':np.column_stack((values.real,values.imag)).tolist(),
            'impulses':[[float(position),[complex(area).real,complex(area).imag]] for position,area in lines]}


def calculate(request):
    transform=request['transform']
    if request.get('input_conditions'):
        raise ValueError('La aproximación necesita una expresión con todas sus condiciones resueltas.')
    axis,origin,step,bounds=_axis(request,transform)
    values,scope=(_dtft(request,axis,bounds) if transform=='dtft_expression' else
                  _integral(request,transform,axis))
    if not np.isfinite(values).all():
        raise ValueError('La aproximación contiene resultados fuera del rango finito.')
    return {'samples':np.column_stack((values.real,values.imag)).tolist(),
            'origin':origin,'step':step,'scope':scope,
            **({'bounds':bounds} if bounds is not None else {})}
