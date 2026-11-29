"""Bounded interpolation and polynomial approximation of recorded coordinates."""

from dataclasses import dataclass
import math

import numpy as np
from numpy.polynomial.chebyshev import chebval,chebvander
from scipy.interpolate import BarycentricInterpolator,CubicSpline,PchipInterpolator

from .execution import ExecutionContext
from .jobs import checkpoint
from .resources import ResourceLimitError,ensure_working_set


INTERPOLATION_METHODS = {
    'linear':'Lineal por tramos','barycentric':'Lagrange baricéntrico','newton':'Newton por diferencias divididas',
    'cubic':'Spline cúbico','pchip':'Cúbico que preserva monotonicidad','polynomial':'Ajuste polinómico',
}
MAX_INTERPOLATION_NODES = 4096
MAX_INTERPOLATION_POINTS = 100_000
MAX_GLOBAL_NODES = 128


@dataclass(frozen=True, slots=True)
class InterpolationStudy:
    method: str
    coordinates: np.ndarray
    values: np.ndarray
    extrapolated: np.ndarray
    domain: tuple[float,float]
    node_residual: float
    node_spacing_ratio: float
    condition: float | None
    coefficients: np.ndarray | None
    normalization: tuple[float,float]
    warnings: tuple[str,...]


def _real_vector(value,label,max_count):
    raw=np.asarray(value)
    if np.iscomplexobj(raw) and np.any(raw.imag):
        raise ValueError(f'{label} requiere coordenadas reales.')
    values=np.asarray(raw.real,dtype=float)
    if values.ndim!=1 or not 1<=len(values)<=max_count or not np.isfinite(values).all():
        raise ValueError(f'{label} requiere un vector de hasta {max_count} valores finitos.')
    return values


def _newton(nodes,values):
    diagonal=values.copy()
    for degree in range(1,len(nodes)):
        checkpoint()
        diagonal[degree:] = (diagonal[degree:]-diagonal[degree-1:-1])/(nodes[degree:]-nodes[:-degree])
    return diagonal


def _horner_newton(nodes,diagonal,coordinate):
    result=np.full_like(coordinate,diagonal[-1],dtype=complex)
    for index in range(len(diagonal)-2,-1,-1):
        result=result*(coordinate-nodes[index])+diagonal[index]
    return result


def _polynomial(nodes,values,degree,penalty):
    design=chebvander(nodes,degree)
    singular=np.linalg.svd(design,compute_uv=False)
    threshold=singular[0]*max(design.shape)*np.finfo(float).eps
    condition=float(singular[0]/singular[-1]) if singular[-1]>threshold else None
    if penalty:
        regularizer=np.sqrt(penalty)*np.eye(degree+1)[1:]
        design=np.vstack((design,regularizer))
        values=np.r_[values,np.zeros(degree)]
    coefficients=np.linalg.lstsq(design,values,rcond=None)[0]
    return coefficients,condition


def interpolate_samples(nodes, samples, queries, *, method='linear', extrapolate=False, degree=None,
                        penalty=0., context=None):
    if not isinstance(method,str) or method not in INTERPOLATION_METHODS or type(extrapolate) is not bool:
        raise ValueError('Elegí un método y un modo de extrapolación admitidos.')
    x=_real_vector(nodes,'Los nodos',MAX_INTERPOLATION_NODES)
    q=_real_vector(queries,'Las consultas',MAX_INTERPOLATION_POINTS)
    y=np.asarray(samples,dtype=complex)
    if y.shape!=x.shape or not np.isfinite(y).all() or len(x)<2:
        raise ValueError('Se requieren dos o más pares de nodo y muestra finita.')
    if np.any(x[1:]<=x[:-1]):
        raise ValueError('Los nodos deben ser distintos y estar en orden creciente.')
    if method in ('newton','barycentric') and len(x)>MAX_GLOBAL_NODES:
        raise ResourceLimitError(f'El perfil de polinomios interpoladores admite hasta {MAX_GLOBAL_NODES} nodos.')
    if method=='pchip' and np.any(y.imag):
        raise ValueError('PCHIP preserva monotonicidad de valores reales.')
    if method=='polynomial':
        degree=min(3,len(x)-1) if degree is None else degree
        penalty=float(penalty)
        if type(degree) is not int or not 0<=degree<min(len(x),33) or not math.isfinite(penalty) or penalty<0:
            raise ValueError('Elegí un grado menor que el número de nodos, hasta 32, y penalización no negativa.')
    elif degree is not None or penalty:
        raise ValueError('El grado y la regularización corresponden al ajuste polinómico.')
    low,high=float(x[0]),float(x[-1])
    center=low/2+high/2
    scale=max(high-center,center-low)
    scaled=(x-center)/scale
    spacings=np.diff(scaled)
    if not np.isfinite(scaled).all() or np.any(spacings<=0):
        raise ValueError('El reescalado no conserva la separación de todos los nodos.')
    ratio=float(spacings.min()/spacings.max())
    outside=(q<low)|(q>high)
    ctx=context if context is not None else ExecutionContext()
    estimate=len(q)+16*len(x)+len(x)*(min(len(x),MAX_GLOBAL_NODES) if method in ('newton','barycentric','polynomial') else 4)
    ensure_working_set(estimate,live_arrays=8)

    def calculate():
        values=np.full(q.shape,complex(np.nan,np.nan))
        warnings=[]
        if ratio<1e-6:
            warnings.append('Los nodos tienen separaciones muy dispares. Revisá sensibilidad y redondeo.')
        if outside.any():
            warnings.append('La extrapolación depende del modelo y puede amplificar errores.' if extrapolate
                            else 'Los puntos fuera del intervalo se conservaron como no disponibles.')
        coefficients=condition=None
        norm=max(float(np.max(abs(y.real))),float(np.max(abs(y.imag)))) or 1.
        normalized=y.real/norm+1j*(y.imag/norm)
        with np.errstate(divide='ignore',over='ignore',invalid='ignore'):
            if method=='linear':
                def function(coordinates):
                    result=np.interp(coordinates,scaled,normalized)
                    below,above=coordinates<scaled[0],coordinates>scaled[-1]
                    for mask,i,j in ((below,0,1),(above,-1,-2)):
                        result[mask]=normalized[i]+(coordinates[mask]-scaled[i])*(normalized[j]-normalized[i])/(scaled[j]-scaled[i])
                    return result
            elif method=='newton':
                diagonal=_newton(scaled,normalized)
                if not np.isfinite(diagonal).all():
                    raise FloatingPointError('Las diferencias divididas exceden el rango disponible.')
                function=lambda coordinates:_horner_newton(scaled,diagonal,coordinates)
                coefficients=diagonal*norm
            elif method=='barycentric':
                function=BarycentricInterpolator(scaled,normalized,rng=0)
            elif method=='cubic':
                function=CubicSpline(scaled,normalized)
            elif method=='pchip':
                function=PchipInterpolator(scaled,normalized.real)
            else:
                fit,condition=_polynomial(scaled,normalized,degree,penalty)
                coefficients=fit*norm
                function=lambda coordinates:chebval(coordinates,fit)
                if condition is None:
                    warnings.append('La matriz de ajuste tiene rango deficiente en esta precisión.')
            nodes_estimate=np.asarray(function(scaled),complex)
            node_errors=abs(nodes_estimate-normalized)
            node_residual=float(np.max(node_errors)*norm)
            if not math.isfinite(node_residual) or (coefficients is not None and not np.isfinite(coefficients).all()):
                raise FloatingPointError('El residuo o los coeficientes exceden el rango disponible.')
            for start in range(0,len(q),256):
                checkpoint(start/len(q))
                section=slice(start,start+256)
                block=q[section]
                mask=np.ones(block.shape,dtype=bool) if extrapolate else ~outside[section]
                if mask.any():
                    block_scaled=(block[mask]-center)/scale
                    selected=np.asarray(function(block_scaled),complex)*norm
                    if not np.isfinite(selected).all():
                        raise FloatingPointError('La evaluación produjo un valor fuera del rango disponible.')
                    values[section][mask]=selected
        return InterpolationStudy(method,q.copy(),values,outside.copy(),(low,high),node_residual,
                                  ratio,condition,coefficients,(center,scale),tuple(warnings))

    return ctx.run(calculate,work_bytes=4096+128*estimate)
