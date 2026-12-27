"""Finite differences and quadratures with explicit numerical diagnostics."""

from dataclasses import dataclass
import math

import numpy as np
from scipy.integrate import quad
from scipy.special import roots_legendre

from .execution import ExecutionContext
from .jobs import checkpoint
from .resources import ResourceLimitError


MAX_AXES = 32
MAX_FIXED_PANELS = 16384
MAX_GAUSS_NODES = 128
MAX_QUADRATURE_CALLS = 200_000
QUADRATURE_METHODS = ('trapezoid','simpson','gauss','adaptive')
DERIVATIVE_KINDS = ('gradient','jacobian','hessian','directional')
_EPS = np.finfo(float).eps


@dataclass(frozen=True, slots=True)
class DerivativeEstimate:
    value: np.ndarray
    indicator: np.ndarray
    step: np.ndarray
    evaluations: int
    kind: str
    method: str


@dataclass(frozen=True, slots=True)
class IntegralEstimate:
    value: complex | None
    indicator: float | None
    evaluations: int
    method: str
    reason: str
    absolute_tolerance: float | None
    relative_tolerance: float | None
    coarse_value: complex | None
    final_resolution: int | None


def _evaluation(function, coordinates, expected):
    checkpoint()
    result = np.asarray(function(*coordinates),dtype=complex)
    if result.shape != expected:
        raise ValueError('La salida de la función no tiene las dimensiones solicitadas.')
    if not np.isfinite(result).all():
        raise FloatingPointError('La función no tiene un valor finito en un punto del cálculo.')
    return result


def _shift(point, displacement):
    with np.errstate(over='ignore',invalid='ignore'):
        moved = point+displacement
    if not np.isfinite(moved).all() or not np.any(displacement) or np.any((displacement!=0)&(moved==point)):
        raise ValueError('El paso de derivación no se distingue del punto en alguna coordenada o sale del rango numérico. Aumentá el paso o cambiá el origen.')
    return moved


def _real_array(value):
    raw = np.asarray(value)
    if np.iscomplexobj(raw) and np.any(raw.imag):
        raise ValueError('Los puntos, pasos y direcciones de derivación deben ser reales.')
    return np.asarray(raw.real,dtype=float)


def _central(sample, p, h, kind, direction):
    if kind == 'directional':
        displacement = h[0]*direction
        return (sample(_shift(p,displacement))-sample(_shift(p,-displacement)))/h[0]/2
    axes = np.diag(h)
    plus = [sample(_shift(p,delta)) for delta in axes]
    minus = [sample(_shift(p,-delta)) for delta in axes]
    if kind != 'hessian':
        return np.stack([(a-b)/d/2 for a,b,d in zip(plus,minus,h,strict=True)],axis=-1)
    center = sample(p)
    result = np.empty((p.size,p.size),dtype=complex)
    for i,hi in enumerate(h):
        result[i,i] = ((plus[i]-center)+(minus[i]-center))/hi/hi
        for j in range(i):
            left,right = axes[i],axes[j]
            a = sample(_shift(p,left+right))-sample(_shift(p,left-right))
            b = sample(_shift(p,-left+right))-sample(_shift(p,-left-right))
            result[i,j] = result[j,i] = (a-b)/hi/h[j]/4
    return result


def differentiate(function, point, *, kind='gradient', method='richardson', step=None, direction=None,
                  context=None):
    """Estimate derivatives on real coordinates with real or complex output."""
    coordinates = _real_array(point)
    if coordinates.ndim != 1 or not 1 <= coordinates.size <= MAX_AXES or not np.isfinite(coordinates).all():
        raise ValueError(f'Ingresá de 1 a {MAX_AXES} coordenadas reales y finitas.')
    if not callable(function) or kind not in DERIVATIVE_KINDS or method not in ('central','richardson'):
        raise ValueError('Elegí una función, un tipo de derivada y un método admitidos.')
    if kind == 'directional':
        direction = _real_array(direction)
        if direction.shape != coordinates.shape or not np.isfinite(direction).all() or not np.any(direction):
            raise ValueError('La dirección requiere un vector real finito distinto de cero.')
    elif direction is not None:
        raise ValueError('La dirección sólo se usa para la derivada direccional.')
    derivative_order = 2 if kind == 'hessian' else 1
    accuracy_order = 4 if method == 'richardson' else 2
    scale = np.maximum(1.,abs(coordinates))
    if kind == 'directional':
        scale = np.array([np.max(scale)/np.max(abs(direction))])
    spacing = scale*_EPS**(1/(accuracy_order+derivative_order)) if step is None else np.broadcast_to(
        _real_array(step),scale.shape).copy()
    if not np.isfinite(spacing).all() or np.any(spacing <= 0):
        raise ValueError('Se requiere un paso positivo y finito por dirección.')
    ctx = context if context is not None else ExecutionContext()

    def calculate():
        first = np.asarray(function(*coordinates))
        expected = first.shape
        if kind == 'jacobian':
            if len(expected) != 1 or not 1 <= expected[0] <= MAX_AXES:
                raise ValueError(f'El Jacobiano requiere un vector de 1 a {MAX_AXES} componentes.')
        elif expected:
            raise ValueError('Gradiente, Hessiano y derivada direccional requieren una salida escalar.')
        if not np.isfinite(first).all():
            raise FloatingPointError('La función no está definida en el punto requerido.')
        count = 1

        def evaluate(p):
            nonlocal count
            count += 1
            return _evaluation(function,p,expected)

        with np.errstate(over='ignore',divide='ignore',invalid='ignore',under='ignore'):
            coarse = _central(evaluate,coordinates,spacing,kind,direction)
            fine = _central(evaluate,coordinates,spacing/2,kind,direction)
            if method == 'richardson':
                finer = _central(evaluate,coordinates,spacing/4,kind,direction)
                exact_coarse = fine+(fine-coarse)/3
                value = finer+(finer-fine)/3
                indicator = abs(value-exact_coarse)/15
                actual_step = spacing/4
            else:
                value,indicator,actual_step = fine,abs(fine-coarse)/3,spacing/2
        if not np.isfinite(value).all() or not np.isfinite(indicator).all():
            raise FloatingPointError('La derivada o su estimación de error excede el rango numérico.')
        return DerivativeEstimate(value,indicator,actual_step,count,kind,method)

    return ctx.run(calculate,work_bytes=4096+512*coordinates.size**2)


def _quadrature_axis(start, stop, method, size):
    if method == 'gauss':
        x,w = roots_legendre(size)
        x = start/2+stop/2+(stop-start)/2*x
        # Gauss uses distinct interior nodes. A rounded endpoint can produce
        # a spurious zero error when both refinements sample the same value.
        if not np.all((min(start,stop)<x)&(x<max(start,stop))) or np.any(np.diff(x)==0):
            raise ValueError('La malla de integración no es representable en esta escala. Cambiá el origen del intervalo.')
        return x,w*((stop-start)/2)
    x = np.linspace(start,stop,size+1)
    if np.any(np.diff(x) == 0):
        raise ValueError('La malla de integración no es representable en esta escala.')
    h = (stop-start)/size
    if method == 'trapezoid':
        w = np.full(size+1,h)
        w[[0,-1]] = h/2
    else:
        w = np.full(size+1,2*h/3)
        w[1::2],w[[0,-1]] = 4*h/3,h/3
    return x,w


def _fixed_integral(evaluate, bounds, method, count):
    nodes = [_quadrature_axis(start,stop,method,count) for start,stop in bounds]
    if len(nodes) == 1:
        x,w = nodes[0]
        return sum(weight*evaluate(value) for value,weight in zip(x,w,strict=True))
    (xs,wx),(ys,wy) = nodes
    return sum(weight*sum(inner*evaluate(x,y) for y,inner in zip(ys,wy,strict=True))
               for x,weight in zip(xs,wx,strict=True))


def _adaptive_integral(evaluate, edges, atol, rtol):
    value, error = 0j, 0.
    for start,stop in zip(edges,edges[1:]):
        def interior(x):
            if not start<x<stop:
                raise ValueError('La malla de integración no es representable en esta escala. Cambiá el origen del intervalo.')
            return evaluate(x)

        for component in ('real','imag'):
            integral = quad(lambda x:getattr(interior(x),component),start,stop,
                            epsabs=atol/(2*(len(edges)-1)),epsrel=rtol,full_output=True,limit=300)
            if len(integral) > 3:
                return None,None,'La cuadratura no acreditó convergencia. '+integral[3]
            estimate,bound,_ = integral
            value += estimate if component == 'real' else 1j*estimate
            error += abs(bound)
    if error > max(atol,rtol*abs(value)):
        return None,None,'La suma de los errores estimados supera la tolerancia solicitada.'
    return value,error,'Cuadratura adaptativa completada.'


def integrate_numeric(function, bounds, *, method='adaptive', size=None, points=(),
                      atol=1e-9, rtol=1e-7, max_evaluations=MAX_QUADRATURE_CALLS, context=None):
    """Integrate on an interval or on a finite rectangular domain."""
    if not callable(function) or method not in QUADRATURE_METHODS:
        raise ValueError('Elegí una función y un método de integración admitidos.')
    bounds = tuple(tuple(map(float,pair)) for pair in bounds)
    if (len(bounds) not in (1,2) or any(len(pair)!=2 for pair in bounds)
            or any(math.isnan(a) or math.isnan(b) or a==b for a,b in bounds)):
        raise ValueError('Ingresá uno o dos intervalos con límites distintos.')
    if type(max_evaluations) is not int or not 1 <= max_evaluations <= MAX_QUADRATURE_CALLS:
        raise ValueError(f'El presupuesto admite hasta {MAX_QUADRATURE_CALLS} evaluaciones.')
    points = tuple(map(float,points))
    adaptive = method == 'adaptive'
    if adaptive:
        if len(bounds) != 1 or size is not None:
            raise ValueError('La cuadratura adaptativa integra un intervalo y selecciona su propia malla.')
        start,stop = bounds[0]
        lower,upper = sorted((start,stop))
        if len(points) > 64 or any(not lower < point < upper for point in points):
            raise ValueError('Los puntos de división deben ser interiores al intervalo.')
        atol,rtol = float(atol),float(rtol)
        if not all(map(math.isfinite,(atol,rtol))) or atol <= 0 or not 0 < rtol < 1:
            raise ValueError('Las tolerancias de integración deben ser positivas y finitas.')
        edges = [lower,*sorted(set(points)),upper]
        size_hint = 300*len(edges)
    else:
        if points or any(not math.isfinite(b-a) for a,b in bounds):
            raise ValueError('Con intervalos impropios o divisiones usá cuadratura adaptativa.')
        limit = MAX_GAUSS_NODES if method == 'gauss' else MAX_FIXED_PANELS
        size = (16 if method=='gauss' else 128) if size is None else size
        if type(size) is not int or not 2 <= size <= limit or (method=='simpson' and size%2):
            raise ValueError(f'Se requieren de 2 a {limit} subdivisiones o nodos. Simpson usa un número par.')
        extra = 0 if method == 'gauss' else 1
        required = (size+extra)**len(bounds)+(2*size+extra)**len(bounds)
        if required > max_evaluations:
            raise ResourceLimitError('La cuadratura fija y su refinamiento superan el presupuesto de evaluaciones.')
        size_hint = 4*size
    ctx = context if context is not None else ExecutionContext()

    def calculate():
        calls = 0
        coarse = None

        def evaluate(*coordinates):
            nonlocal calls
            calls += 1
            if calls > max_evaluations:
                raise ResourceLimitError('Se agotó el presupuesto de evaluaciones de la integral.')
            if calls%256 == 0:
                checkpoint(calls/max_evaluations)
            return _evaluation(function,coordinates,()).item()

        if adaptive:
            result,indicator,reason = _adaptive_integral(evaluate,edges,atol,rtol)
            if result is not None and start > stop:
                result = -result
        else:
            coarse = _fixed_integral(evaluate,bounds,method,size)
            result = _fixed_integral(evaluate,bounds,method,2*size)
            factors = {'trapezoid':3,'simpson':15,'gauss':1}
            indicator = abs(result-coarse)/factors[method]
            reason = 'Comparación con el doble de subdivisiones o nodos.'
        if result is not None and (not np.isfinite(result) or not math.isfinite(indicator)):
            raise FloatingPointError('La aproximación o su indicador exceden el rango numérico.')
        return IntegralEstimate(complex(result) if result is not None else None,
                                float(indicator) if indicator is not None else None,calls,method,reason,
                                atol if adaptive else None,rtol if adaptive else None,coarse,
                                None if adaptive else 2*size)

    return ctx.run(calculate,work_bytes=4096+128*size_hint)
