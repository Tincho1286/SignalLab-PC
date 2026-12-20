"""Numerical plane evaluation and bounded inverses of rational transforms."""

from dataclasses import dataclass
import math

from mpmath import mp
import numpy as np
from .polynomial_roots import polynomial_roots

from .execution import ExecutionContext
from .filters import Transfer
from .jobs import checkpoint
from .resources import ResourceLimitError,ensure_working_set
from .transfer_plane import convergence,effective_plane_system,evaluate_plane

MAX_LAPLACE_TIMES=64
MAX_Z_INDICES=4096
MAX_Z_INDEX_MAGNITUDE=4096
MAX_Z_CONTOUR=65_536
MAX_TRANSFORM_ORDER=256
_ETA=64*np.finfo(float).eps


@dataclass(frozen=True,slots=True)
class PlaneEvaluation:
    coordinates: np.ndarray
    values: np.ndarray
    inside_roc: np.ndarray
    roc_known: bool
    scope: str


@dataclass(frozen=True,slots=True)
class NumericalInverse:
    coordinates: np.ndarray
    values: np.ndarray
    indicator: np.ndarray
    converged: np.ndarray
    method: str
    scope: str
    contour: float | None = None
    resolution: int | None = None


def _checked_order(system):
    order=max(len(system.a)-1,len(system.b)-1+system.advance)
    if order>MAX_TRANSFORM_ORDER:
        raise ResourceLimitError(f'El cálculo numérico admite grado efectivo de hasta {MAX_TRANSFORM_ORDER}.')
    return order


def roc_membership(system, points, information=None):
    info=convergence(system) if information is None else information
    points=np.asarray(points,dtype=complex)
    if not info['known']:
        return np.zeros(points.shape,dtype=bool),info
    with np.errstate(over='ignore',invalid='ignore'):
        coordinate=np.abs(points) if system.domain=='digital' else points.real
        low,high=info['inner'],info['outer']
        inside=np.isfinite(points)&np.isfinite(coordinate)
        if math.isfinite(low):
            inside &= coordinate>low+_ETA*abs(low)
            if system.domain=='digital' and info.get('zero_included'):
                inside |= (coordinate==0)
        if math.isfinite(high):
            inside &= coordinate<high-_ETA*abs(high)
    return inside,info


def evaluate_rational(system, points, *, formal=False, context=None):
    if not isinstance(system,Transfer) or type(formal) is not bool:
        raise TypeError('La evaluación requiere una transferencia racional y una política de dominio.')
    order=_checked_order(system)
    coordinates=np.asarray(points,dtype=complex)
    ensure_working_set(max(1,coordinates.size),live_arrays=16)
    ctx=context if context is not None else ExecutionContext()

    def calculate():
        inside,info=roc_membership(system,coordinates)
        allowed=np.isfinite(coordinates) if formal else inside
        values=np.full(coordinates.shape,complex(np.nan,np.nan))
        if allowed.any():
            values[allowed]=evaluate_plane(system,coordinates[allowed])
        scope=('Evaluación algebraica. Los valores fuera de la ROC no representan la transformada convergente.' if formal
               else 'Evaluación en puntos interiores a la ROC acreditada.' if info['known']
               else 'La ROC no está especificada. Se requiere una región para acreditar valores de la transformada.')
        return PlaneEvaluation(coordinates.copy(),values,inside,bool(info['known']),scope)

    return ctx.run(calculate,work_bytes=4096+256*coordinates.size+128*order**2)


def _tolerances(atol,rtol):
    a,r=float(atol),float(rtol)
    if not all(map(math.isfinite,(a,r))) or a<=0 or not 0<r<1:
        raise ValueError('Las tolerancias de inversión deben ser positivas y finitas.')
    return a,r


def inverse_laplace_numeric(system, time, *, atol=1e-10,rtol=1e-7,degree=24,context=None):
    if not isinstance(system,Transfer) or system.domain!='analog':
        raise ValueError('La operación requiere una transferencia en s.')
    _checked_order(system)
    coordinates=np.asarray(time)
    if np.iscomplexobj(coordinates) and np.any(coordinates.imag):
        raise ValueError('Los tiempos de evaluación deben ser reales.')
    times=np.asarray(coordinates.real,dtype=float)
    if times.ndim!=1 or not 1<=len(times)<=MAX_LAPLACE_TIMES or not np.isfinite(times).all() or np.any(times<=0):
        raise ValueError(f'Ingresá de 1 a {MAX_LAPLACE_TIMES} tiempos positivos y finitos.')
    if type(degree) is not int or not 16<=degree<=48:
        raise ValueError('El orden base de de Hoog debe estar entre 16 y 48.')
    atol,rtol=_tolerances(atol,rtol)
    ctx=context if context is not None else ExecutionContext()

    def calculate():
        reduced=effective_plane_system(system)
        b,a=np.trim_zeros(reduced.b,'f'),reduced.a
        if np.any(b.imag) or np.any(a.imag) or len(b)>=len(a):
            raise ValueError('La inversión numérica requiere coeficientes reales y una función estrictamente propia.')
        if len(a)>33:
            raise ResourceLimitError('La inversión numérica de Laplace admite hasta 32 polos.')
        info=convergence(reduced)
        if info['known'] and not math.isinf(info['outer']):
            raise ValueError('Esta inversión numérica admite una ROC derecha o la interpretación causal explícita.')
        limits=polynomial_roots(a) if not info['known'] else info['poles']
        if not np.isfinite(limits).all():
            raise ValueError('Los polos no se distinguen a esta escala.')
        # Both orders can miss a distant oscillatory pole when the contour
        # samples span too small an imaginary range for the requested time.
        max_frequency=float(np.max(abs(limits.imag),initial=0.))
        if max_frequency>0 and np.max(times)>(degree*.5)/max_frequency:
            raise ResourceLimitError('Acortá el intervalo o usá la inversa algebraica: el perfil numérico no resuelve la oscilación de mayor frecuencia para esos tiempos.')
        right=max(0.,float(np.max(limits.real,initial=0.)))
        context_mp=mp.clone()
        numerator=[context_mp.mpf(float(value.real)) for value in b]
        denominator=[context_mp.mpf(float(value.real)) for value in a]
        values=np.zeros(times.shape)
        indicator=np.zeros(times.shape)
        for i,time in enumerate(times):
            checkpoint(i/len(times))
            if not numerator:
                continue
            location=context_mp.mpf(float(time))
            shift=context_mp.mpf(right)+1/location
            def evaluate(s):
                checkpoint()
                coordinate=s+shift
                return context_mp.polyval(numerator,coordinate)/context_mp.polyval(denominator,coordinate)
            with context_mp.workdps(3*degree):
                coarse=context_mp.invertlaplace(evaluate,location,method='dehoog',degree=degree)
                fine=context_mp.invertlaplace(evaluate,location,method='dehoog',degree=2*degree)
                correction=context_mp.exp(shift*location)
                values[i]=float(fine*correction)
                indicator[i]=float(abs(fine-coarse)*correction)
        if not np.isfinite(values).all() or not np.isfinite(indicator).all():
            raise FloatingPointError('La inversión o su indicador exceden el rango numérico.')
        valid=indicator<=atol+rtol*abs(values)
        return NumericalInverse(times.copy(),values,indicator,valid,'dehoog',
                                'Inversa causal en t > 0. Indicador por comparación de órdenes, sin cota global.',
                                resolution=2*degree)

    return ctx.run(calculate,work_bytes=8192+128*degree**2+256*len(times))


def _radial_scale(samples, exponents):
    q=np.asarray(samples,dtype=complex)
    with np.errstate(over='ignore',under='ignore',invalid='ignore',divide='ignore'):
        amplitude=abs(q)
        magnitude=np.exp(np.log(amplitude)+exponents)
        return np.divide(q,amplitude,out=np.zeros_like(q),where=amplitude>0)*magnitude


def inverse_z_numeric(system, indices, radius, *, atol=1e-10,rtol=1e-7,max_nodes=MAX_Z_CONTOUR,context=None):
    if not isinstance(system,Transfer) or system.domain!='digital':
        raise ValueError('La operación requiere una transferencia racional en z.')
    order=_checked_order(system)+1
    n=np.asarray(indices)
    if (n.ndim!=1 or not 1<=len(n)<=MAX_Z_INDICES or n.dtype.kind not in 'iu'
            or np.any(n<-MAX_Z_INDEX_MAGNITUDE) or np.any(n>MAX_Z_INDEX_MAGNITUDE)):
        raise ValueError('Ingresá hasta 4.096 índices enteros en el intervalo [−4096, 4096].')
    n=n.astype(np.int64)
    r=float(radius)
    if not math.isfinite(r) or r<=0:
        raise ValueError('El radio del contorno debe ser positivo y finito.')
    if type(max_nodes) is not int or not 256<=max_nodes<=MAX_Z_CONTOUR:
        raise ValueError(f'El contorno admite de 256 a {MAX_Z_CONTOUR} puntos.')
    atol,rtol=_tolerances(atol,rtol)
    if system.roc is None:
        raise ValueError('Especificá la ROC antes de invertir por contorno.')
    ctx=context if context is not None else ExecutionContext()

    def calculate():
        membership,_=roc_membership(system,np.asarray([r]))
        if not membership[0]:
            raise ValueError('El radio de integración debe estar dentro de la ROC.')
        extent=int(np.max(abs(n)))
        base=max(128,1<<(4*(extent+order+1)-1).bit_length())
        if base*2>max_nodes:
            raise ResourceLimitError('El presupuesto del contorno no permite separar los índices y comparar dos mallas.')
        exponents=n*math.log(r)

        def contour(count):
            theta=(2*np.pi/count)*np.arange(count)
            coordinates=r*np.exp(1j*theta)
            evaluated=np.empty(count,dtype=complex)
            for start in range(0,count,2048):
                checkpoint()
                evaluated[start:start+2048]=evaluate_plane(system,coordinates[start:start+2048])
            if not np.isfinite(evaluated).all():
                raise FloatingPointError('El contorno contiene muestras fuera del rango disponible.')
            scale=max(float(np.max(abs(evaluated.real))),float(np.max(abs(evaluated.imag)))) or 1.
            samples=np.fft.ifft(evaluated.real/scale+1j*(evaluated.imag/scale))[n%count]
            radial=exponents+math.log(scale)
            with np.errstate(over='ignore',under='ignore'):
                roundoff=np.exp(math.log(_ETA*math.log2(count))+radial)
            return _radial_scale(samples,radial),roundoff

        count=base
        coarse,_=contour(count)
        while count*2<=max_nodes:
            count*=2
            values,roundoff=contour(count)
            with np.errstate(over='ignore',invalid='ignore'):
                indicator=abs(values-coarse)+roundoff
                verified=np.isfinite(values)&np.isfinite(indicator)&(indicator<=atol+rtol*abs(values))
            if verified.all():
                break
            coarse=values
        return NumericalInverse(n.copy(),values,indicator,verified,'contour-fft',
                                'Inversa sobre un círculo interior a la ROC. Indicador de malla y redondeo.',
                                r,count)

    return ctx.run(calculate,work_bytes=4096+320*max_nodes+256*len(n)+128*order**2)
