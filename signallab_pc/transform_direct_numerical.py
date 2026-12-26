"""Numerical slices of the direct Laplace and Z transforms."""

import math

import numpy as np
import sympy as sp

from .fourier import _dtft_sum, grid
from .fourier_numerical import _integrate_harmonics
from .resources import ensure_working_set
from .scalar_expression import integer_value, real_value
from .symbolic import N, T


def _radial_weights(values, indices, radius):
    """Apply r**(-n) without requiring the unscaled factor to fit in float64."""
    active = values != 0
    weighted = np.zeros(values.size, dtype=complex)
    powers = -indices[active]
    samples = values[active]
    with np.errstate(over='ignore', under='ignore', invalid='ignore'):
        factors = np.power(radius, powers)
        extreme = ~np.isfinite(factors) | (factors < np.finfo(float).tiny)
        factors[extreme] = 1.
        scaled = samples * factors
        if np.any(extreme):
            # A binary64 sample can compensate at most 2098 powers of two.
            exponent = np.clip(powers[extreme]*math.log2(radius), -2100., 2100.)
            whole = np.floor(exponent).astype(np.int32)
            fraction = np.exp2(exponent-whole)
            for component in (scaled.real, scaled.imag):
                mantissa, shift = np.frexp(component[extreme])
                component[extreme] = np.ldexp(mantissa*fraction, shift+whole)
    if np.any(scaled == 0) or not np.isfinite(scaled).all():
        raise ValueError('Elegí un radio más cercano a uno. La ponderación sale del rango numérico.')
    weighted[active] = scaled
    return weighted


def _z_values(request, axis, radius):
    from .expression_definition import fold_discrete_gates
    from .singularities import sample_symbolic
    from .symbolic import parse

    if 'samples' in request:
        first = integer_value(str(request['origin']))
        samples = np.asarray(request['samples'], dtype=float)
        if samples.ndim != 2 or samples.shape[1] != 2 or not len(samples) or not np.isfinite(samples).all():
            raise ValueError('La transformada Z requiere al menos una muestra finita con parte real e imaginaria.')
        values=samples[:,0]+1j*samples[:,1]
    else:
        if any(value.strip().replace('−','-') in ('-oo','oo') for value in (request['lower'],request['upper'])):
            raise ValueError('Ingresá los dos límites finitos del soporte para la suma numérica de Z.')
        first,last=map(integer_value,(request['lower'],request['upper']))
        count=last-first+1
        if count<1 or max(abs(first),abs(last))>2**53:
            raise ValueError('El soporte requiere índices enteros ordenados y representables.')
        ensure_working_set(count,live_arrays=12)
        indices=first+np.arange(count,dtype=np.int64)
        expression=fold_discrete_gates(parse(request['expression']))
        if expression.free_symbols-{N} or expression.has(sp.DiracDelta,sp.Integral,sp.Sum):
            raise ValueError('Ingresá una secuencia ordinaria en n con sus parámetros asignados.')
        values=np.broadcast_to(sample_symbolic(expression,N,indices),indices.shape)
    ensure_working_set(values.size,live_arrays=12)
    last=first+values.size-1
    if max(abs(first),abs(last))>2**53:
        raise ValueError('Los índices exceden la precisión del método numérico.')
    indices=first+np.arange(values.size,dtype=np.int64)
    weighted = _radial_weights(values, indices, radius)
    return _dtft_sum(weighted, axis, first, float(axis[0]), float(axis[-1])), (first, last)


def _laplace_values(request, axis, sigma):
    from .expression_definition import prepare
    from .impulse_pairs import distribution_parts
    from .periodic_signals import ImpulseTrain
    from .symbolic import parse

    lower=sp.S.Zero if request['interpretation']=='unilateral' else -sp.oo
    definition=prepare(request['expression'],T,'continuous')
    value = definition.integral_expression(cancel=False)
    if value.has(ImpulseTrain):
        raise ValueError('Usá el método algebraico para un tren de impulsos.')
    regular, impulses = distribution_parts(value, T, lower, sp.oo)
    if sigma:
        weight=sp.exp(-parse(request['contour'])*T)
        regular=sp.piecewise_fold(regular.rewrite(sp.Piecewise))
        pieces=regular.args if regular.func==sp.Piecewise else ((regular,sp.true),)
        regular=sp.Piecewise(*[(sp.powsimp(value*weight,combine='exp'),condition) for value,condition in pieces])
    values=_integrate_harmonics(regular,T,axis,float(lower),math.inf,-1)
    for position,area in impulses:
        values+=complex(area)*np.exp(-(sigma+1j*axis)*float(position))
    return values


def calculate(request):
    if request.get('input_conditions'):
        raise ValueError('La aproximación requiere que las condiciones importadas estén resueltas.')
    first,last,n=request['grid']
    start,stop=map(real_value,(first,last))
    count=integer_value(n)
    axis=grid(start,stop,count)
    coordinate=real_value(request['contour'])
    digital=request['transform'] in ('z_finite','z_expression')
    if digital:
        if coordinate<=0:
            raise ValueError('El radio r del contorno debe ser mayor que cero.')
        values,support=_z_values(request,axis,coordinate)
        scope=f'Valores de X(r·exp(jω)) con r={coordinate:.12g}, sumados sobre n={support[0]} a {support[1]}.'
    else:
        if request['transform']!='laplace':
            raise ValueError('Transformación directa no admitida.')
        values=_laplace_values(request,axis,coordinate)
        scope=(f'Valores de X(σ+jΩ) sobre σ={coordinate:.12g}. La integral '
               'requiere convergencia absoluta en esa línea.')
    if not np.isfinite(values).all():
        raise ValueError('La aproximación contiene valores fuera del rango finito.')
    return {'samples':np.column_stack((values.real,values.imag)).tolist(),
            'origin':start,'step':(stop-start)/(count-1),'contour':coordinate,'scope':scope}
