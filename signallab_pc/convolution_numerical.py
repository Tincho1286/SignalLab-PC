"""Sample the continuous convolution or correlation integral itself."""

import numpy as np
import sympy as sp

from .fourier import grid
from .jobs import checkpoint
from .numeric_integration import breakpoints, expression_function, integrate
from .symbolic import T, parse


def calculate(request):
    if request.get('input_conditions'):
        raise ValueError('La cuadratura necesita una expresión con todas sus condiciones resueltas.')
    if request.get('integral') not in ('continuous_convolution','continuous_correlation'):
        raise ValueError('Elegí convolución o correlación continua para la integral.')
    correlation=request['integral']=='continuous_correlation'
    causal=not correlation and request.get('causal',False)
    period=None
    from .expression_definition import prepare
    left,right=(prepare(request[name],T,'continuous').integral_expression(cancel=False)
                for name in ('left','right'))
    if correlation and request.get('period'):
        from .continuous_algebra import _require_period
        duration=sp.simplify(parse(request['period']))
        if duration.is_positive is not True or duration.is_finite is not True:
            raise ValueError('El período común debe ser real, positivo y finito.')
        for value in (left,right):
            _require_period(value,T,duration)
        period=float(duration)
    left_fn,right_fn=(expression_function(value,T) for value in (left,right))
    start,stop=request['plot_window'] or ((-period/2,period/2) if period else (0,5) if causal else (-5,5))
    times=grid(start,stop,301)
    left_points,right_points=(breakpoints(value,T,-np.inf,np.inf) for value in (left,right))
    values=np.zeros(times.size,dtype=complex)
    for i,time in enumerate(times):
        checkpoint(i/times.size)
        if causal and time<=0:
            continue
        lo,hi=(0,period) if period else (0,time) if causal else (-np.inf,np.inf)
        if correlation:
            def product(x):
                return left_fn(x)*right_fn(x-time).conjugate()
            shifted=(point+time for point in right_points)
        else:
            def product(x):
                return left_fn(x)*right_fn(time-x)
            shifted=(time-point for point in right_points)
        points=sorted({point for point in (*left_points,*shifted) if lo < point < hi})
        def observed(x):
            value=product(x)
            return np.array((value,abs(value)))
        value=integrate(observed,lo,hi,points)
        values[i]=value[0]
    scope=('Integral sobre un período común, con conjugación de la segunda señal y sin dividir por T.' if period else
           'Integra desde 0 hasta t porque ambas entradas son causales.' if causal else
           'Integra sobre todo el eje. La aproximación requiere convergencia absoluta en cada punto.')
    return {'samples':np.column_stack((values.real,values.imag)).tolist(),
            'origin':float(start),'step':(stop-start)/(len(times)-1),'scope':scope}
