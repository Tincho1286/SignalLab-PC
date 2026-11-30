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
MAX_INLINE_PIECES = 12


def _literal(value):
    value=complex(value)
    def real(part):
        return str(int(part)) if part.is_integer() and abs(part)<1e16 else repr(part)
    if not value.imag:return real(value.real)
    if not value.real:return f'({real(value.imag)}*i)'
    sign='+' if value.imag>0 else '-'
    return f'({real(value.real)}{sign}{real(abs(value.imag))}*i)'


def _offset(variable,value):
    if not value:return variable
    sign='-' if value>0 else '+'
    return f'({variable}{sign}{_literal(abs(value))})'


def _horner_source(coefficients,factors):
    source=_literal(coefficients[-1])
    for coefficient,factor in zip(reversed(coefficients[:-1]),reversed(factors),strict=True):
        source=f'({_literal(coefficient)}+{factor}*{source})' if coefficient else f'({factor}*{source})'
    return source


@dataclass(frozen=True, slots=True)
class Interpolant:
    """The coefficients and intervals of the model used for the sampled result."""
    method: str
    nodes: np.ndarray
    scaled: np.ndarray
    center: float
    scale: float
    amplitude: float
    coefficients: np.ndarray
    extrapolate: bool
    weights: np.ndarray | None = None

    @property
    def piece_count(self):
        return len(self.nodes)-1 if self.method in ('linear','cubic','pchip') else 0

    @property
    def coordinate(self):
        x=_offset('x',self.center)
        return x if self.scale==1 else f'({x}/{_literal(self.scale)})'

    def interval(self,segment=None):
        if segment is None:
            return '' if self.extrapolate else f'{_literal(self.nodes[0])} <= x <= {_literal(self.nodes[-1])}'
        last=segment==self.piece_count-1
        lower='' if self.extrapolate and segment==0 else f'{_literal(self.nodes[segment])} <= '
        relation='<=' if last else '<'
        upper='' if self.extrapolate and last else f' {relation} {_literal(self.nodes[segment+1])}'
        return f'{lower}x{upper}' if lower or upper else ''

    def _rescale(self,expression):
        return expression if self.amplitude==1 else f'{_literal(self.amplitude)}*({expression})'

    def _piece(self,segment,u):
        delta=_offset(u,self.scaled[segment])
        if self.method=='linear':
            first,second=self.coefficients[segment:segment+2]
            width=self.scaled[segment+1]-self.scaled[segment]
            difference=second-first
            if difference:
                change=f'({delta}/{_literal(width)})*{_literal(difference)}'
                source=f'{_literal(first)}+{change}' if first else change
            else:source=_literal(first)
        else:
            column=self.coefficients[::-1,segment]
            source=_horner_source(column,[delta]*(len(column)-1))
        return self._rescale(source)

    def formula(self,segment=None,*,normalized=False):
        """Return a copyable expression in x, or show its normalized basis in u."""
        u='u' if normalized else self.coordinate
        if segment is not None:
            if not 0<=segment<self.piece_count:raise ValueError('El tramo no pertenece al interpolante.')
            cases=[(self._piece(segment,u),self.interval(segment))]
        elif self.piece_count:
            cases=[(self._piece(i,u),self.interval(i)) for i in range(self.piece_count)]
        elif self.method=='barycentric':
            terms=[f'({_literal(weight)}/{_offset(u,node)})' for weight,node in zip(self.weights,self.scaled,strict=True)]
            numerator='+'.join(f'{_literal(value)}*{term}' for value,term in zip(self.coefficients,terms,strict=True) if value) or '0'
            source=self._rescale(f'({numerator})/({"+".join(terms)})')
            cases=[(self._rescale(_literal(value)),f'x == {_literal(node)}')
                   for node,value in zip(self.nodes,self.coefficients,strict=True)]
            cases.append((source,self.interval()))
        else:
            if self.method=='newton':
                factors=[_offset(u,node) for node in self.scaled[:-1]]
                source=_horner_source(self.coefficients,factors)
            else:
                terms=[f'{_literal(value)}*ChebyshevT({i},{u})' if i>1 else
                       f'{_literal(value)}*{u}' if i==1 else _literal(value)
                       for i,value in enumerate(self.coefficients) if value]
                source='+'.join(terms) or '0'
            cases=[(self._rescale(source),self.interval())]
        if len(cases)==1 and not cases[0][1]:return cases[0][0]
        return 'Piecewise('+', '.join(f'({value}, {condition or "True"})' for value,condition in cases)+')'

    def scope(self,segment=None):
        condition=self.interval(segment)
        return ('Modelo con coeficientes numéricos. Válido para '+condition+'.' if condition else
                'Modelo con coeficientes numéricos. La extrapolación queda habilitada para x real.')

    def expression_fields(self,segment=None):
        source=self.formula(segment)
        return {'result':source,'display_result':source,'display_numeric':True,'evaluated':True,
                'output_variable':'x','scope':self.scope(segment),'calculation_status':'approximate'}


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
    model: Interpolant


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
        coefficients=condition=weights=None
        norm=max(float(np.max(abs(y.real))),float(np.max(abs(y.imag)))) or 1.
        normalized=y.real/norm+1j*(y.imag/norm)
        with np.errstate(divide='ignore',over='ignore',invalid='ignore'):
            if method=='linear':
                model_coefficients=normalized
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
                model_coefficients=diagonal
            elif method=='barycentric':
                function=BarycentricInterpolator(scaled,normalized,rng=0)
                model_coefficients=normalized
                weights=function.wi
            elif method=='cubic':
                function=CubicSpline(scaled,normalized)
                model_coefficients=function.c
            elif method=='pchip':
                function=PchipInterpolator(scaled,normalized.real)
                model_coefficients=function.c
            else:
                fit,condition=_polynomial(scaled,normalized,degree,penalty)
                coefficients=fit*norm
                model_coefficients=fit
                function=lambda coordinates:chebval(coordinates,fit)
                if condition is None:
                    warnings.append('La matriz de ajuste tiene rango deficiente en esta precisión.')
            nodes_estimate=np.asarray(function(scaled),complex)
            node_errors=abs(nodes_estimate-normalized)
            node_residual=float(np.max(node_errors)*norm)
            if not math.isfinite(node_residual) or (coefficients is not None and not np.isfinite(coefficients).all()):
                raise FloatingPointError('El residuo o los coeficientes exceden el rango disponible.')
            if weights is not None and (not np.isfinite(weights).all() or np.any(weights==0)):
                raise FloatingPointError('Los pesos baricéntricos exceden el rango disponible.')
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
        model=Interpolant(method,x.copy(),scaled,center,scale,norm,model_coefficients,extrapolate,weights)
        return InterpolationStudy(method,q.copy(),values,outside.copy(),(low,high),node_residual,
                                  ratio,condition,coefficients,(center,scale),tuple(warnings),model)

    return ctx.run(calculate,work_bytes=4096+128*estimate)
