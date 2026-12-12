"""Route an existing rational inverse through its numerical engine."""

import math

import numpy as np

from .rational_input import formula_system
from .scalar_expression import integer_value, real_value
from .transfer_plane import convergence
from .transform_numeric import MAX_LAPLACE_TIMES, MAX_Z_INDICES, MAX_Z_INDEX_MAGNITUDE
from .transform_numeric_application import TransformNumericRequest, run_transform_numeric


def _contour(system):
    info=convergence(system)
    lower,upper=info['inner'],info['outer']
    if lower < 1 < upper and not info['boundary']:
        return 1.
    if math.isinf(upper):
        return 1.+lower
    if lower==0:
        return upper/2
    return math.sqrt(lower)*math.sqrt(upper)


def inverse(request, laplace_grid=()):
    if request.get('input_conditions') or request.get('source_roc_condition'):
        raise ValueError('La inversión numérica requiere que las condiciones importadas estén resueltas.')
    digital=request['operation']=='z_inverse_expression'
    if digital:
        if not request['include_samples'] or request['complete_finite']:
            raise ValueError('Para invertir numéricamente, activá el registro y elegí Intervalo indicado.')
        start,count=map(integer_value,(request['start'],request['count']))
        if not 1<=count<=MAX_Z_INDICES or max(abs(start),abs(start+count-1))>MAX_Z_INDEX_MAGNITUDE:
            raise ValueError('Ingresá de 1 a 4.096 índices consecutivos dentro de [−4096, 4096].')
        mode=request['roc']
        system=formula_system(request['expression'],'digital',allow_advance=True)
        system.roc={'mode':mode}
        if mode=='radius':
            radius=real_value(request['radius'])
            system.roc['radius']=radius
        else:
            radius=_contour(system)
        config=TransformNumericRequest('inverse',tuple(range(start,start+count)),radius=radius)
    else:
        start,stop=map(real_value,laplace_grid[:2]);count=integer_value(laplace_grid[2])
        if not 2<=count<=MAX_LAPLACE_TIMES or stop<=start:
            raise ValueError('Elegí un intervalo creciente y entre 2 y 64 puntos.')
        mode=request.get('laplace_roc','right')
        system=formula_system(request['expression'],'analog')
        system.roc={'mode':mode}
        if mode=='line':
            system.roc['sigma']=real_value(request['sigma'])
        info=convergence(system)
        reverse=math.isinf(info['inner']) and math.isfinite(info['outer'])
        if not reverse and not math.isinf(info['outer']):
            raise ValueError('Para una ROC entre polos, usá la inversa algebraica.')
        if reverse:
            if stop>=0:
                raise ValueError('Para una ROC izquierda, elegí un intervalo de tiempos negativos.')
            # Reflect time and use the causal inverse of X(-s).
            from .filters import Transfer
            b=system.b*(-1.)**np.arange(len(system.b)-1,-1,-1)
            a=system.a*(-1.)**np.arange(len(system.a)-1,-1,-1)
            origin_roc=system.roc
            system=Transfer(b,a,'analog',system.name,roc={'mode':'right'})
            config=TransformNumericRequest('inverse',tuple(np.linspace(-stop,-start,count).tolist()))
        else:
            if start<=0:
                raise ValueError('Para una ROC derecha, elegí un intervalo de tiempos positivos.')
            config=TransformNumericRequest('inverse',tuple(np.linspace(start,stop,count).tolist()))
    execution=run_transform_numeric(system,config)
    if execution.signal is None:
        raise ValueError('La inversión no respetó la tolerancia en todos los puntos. '
                         'Probá un intervalo más corto o el método algebraico.')
    signal=execution.signal
    if not digital and reverse:
        from .model import Signal
        signal=Signal(signal.values[::-1].copy(),start,signal.step,'s',signal.name,'continuous',
                      metadata={'operation':'numerical_laplace_inverse',
                                'roc':origin_roc,'time_reflection':True})
    scope=(execution.result.scope.replace('Inversa causal en t > 0','Inversa izquierda en t < 0')
           if not digital and reverse else execution.result.scope)
    indicator=float(np.max(execution.result.indicator))
    return signal,scope,indicator
