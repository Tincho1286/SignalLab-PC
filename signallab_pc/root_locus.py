"""Nominal root-locus continuation and diagnostics for a scalar feedback loop."""

from dataclasses import dataclass
import math

import numpy as np
from .polynomial_roots import polynomial_roots
from scipy.optimize import linear_sum_assignment

from .jobs import checkpoint
from .resources import ResourceLimitError,ensure_working_set
from .sampling import positive_integer
from .transfer_plane import effective_plane_system

_EPS=np.finfo(float).eps
_MAX_ORDER=64


@dataclass(frozen=True,slots=True)
class LocusStudy:
    gains: np.ndarray
    poles: np.ndarray
    domain: str
    uncertain_links: np.ndarray
    multiple_roots: tuple
    singular_gains: tuple
    asymptote_center: complex | None
    asymptote_angles: tuple


def _polynomials(system):
    model=effective_plane_system(system)
    a,b=model.a,model.b
    if model.domain=='analog':
        n=max(len(a),len(b))
        denominator,numerator=np.pad(a,(n-len(a),0)),np.pad(b,(n-len(b),0))
    else:
        n=max(len(a)+model.advance,len(b))
        denominator=np.pad(a,(model.advance,n-len(a)-model.advance))
        numerator=np.pad(b,(0,n-len(b)))
    scale=max(np.max(abs(denominator)),np.max(abs(numerator)))
    if not scale or not np.isfinite(scale):
        raise ValueError('El lugar de raíces requiere coeficientes distinguibles a una escala común.')
    den,num=denominator/scale,numerator/scale
    if np.any((denominator!=0)&(den==0)) or np.any((numerator!=0)&(num==0)):
        raise ValueError('La diferencia de escala entre coeficientes excede la precisión disponible.')
    return den,num


def _polynomial(denominator,numerator,gain):
    scale=max(1.,gain)
    with np.errstate(under='ignore'):
        den = denominator / scale
        num = (gain / scale) * numerator
    # A lost coefficient can mimic a degree change or hide a damping term.
    # Only an actual cancellation should remove a pole from the locus.
    if np.any((denominator != 0) & (den == 0)) or (
            gain != 0 and np.any((numerator != 0) & (num == 0))):
        raise FloatingPointError('La ganancia y la escala de los coeficientes exceden la precisión disponible.')
    return den + num


def _critical_gains(denominator,numerator,start,stop):
    a,b=np.trim_zeros(denominator,'f'),np.trim_zeros(numerator,'f')
    if not b.size:return (),(),None,()
    derivative_a=np.polyder(a) if len(a)>1 else np.array([0])
    derivative_b=np.polyder(b) if len(b)>1 else np.array([0])
    with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
        turning=np.polysub(np.polymul(derivative_a,b),np.polymul(a,derivative_b))
        candidates=polynomial_roots(np.trim_zeros(turning,'f'))
        ratios=-np.polyval(a,candidates)/np.polyval(b,candidates)
        singular=-denominator[0]/numerator[0] if denominator[0]!=0 and numerator[0]!=0 else np.nan
    def is_real_gain(value):
        return np.isfinite(value) and abs(value.imag)<=128*_EPS*max(1.,abs(value.real)) and start<=value.real<=stop
    events=[]
    for candidate,gain in zip(candidates,ratios):
        if not is_real_gain(gain):continue
        polynomial=_polynomial(denominator,numerator,float(gain.real))
        with np.errstate(over='ignore',invalid='ignore'):
            scale=np.polyval(abs(polynomial),abs(candidate))
            error=abs(np.polyval(polynomial,candidate))
        if np.isfinite(scale) and np.isfinite(error) and error<=1e-7*scale:
            events.append((float(gain.real),complex(candidate)))
    degree_difference=len(a)-len(b)
    center=None;angles=()
    if degree_difference>0 and not np.any(a.imag) and not np.any(b.imag):
        with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
            center=(-a[1]/a[0]+(b[1]/b[0] if len(b)>1 else 0))/degree_difference
        if np.isfinite(center):
            phase=1 if np.signbit(a[0].real)==np.signbit(b[0].real) else 0
            angles=tuple(float(np.pi*(2*k+phase)/degree_difference) for k in range(degree_difference))
            center=complex(center)
        else:center=None
    return (tuple(sorted(events,key=lambda item:(item[0],item[1].real,item[1].imag))),
            (float(singular.real),) if is_real_gain(singular) else (),center,angles)


def _match(previous,current,polynomial,numerator,gain,increment):
    magnitude=max(1.,np.max(abs(previous)),np.max(abs(current)))
    point=previous/magnitude
    candidates=current/magnitude
    derivative=np.polyder(polynomial)
    with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
        evaluated=np.polyval(derivative,previous)
        bound=np.polyval(abs(derivative),abs(previous))
        delta=-((increment/max(1.,gain))/magnitude)*np.polyval(numerator,previous)/evaluated
    reliable=np.isfinite(delta)&np.isfinite(bound)&(abs(evaluated)>np.sqrt(_EPS)*bound)
    if len(previous)>1:
        prior=abs(point[:,None]-point[None,:]);np.fill_diagonal(prior,np.inf)
        separation=prior.min(axis=1)
        reliable &= separation>np.sqrt(_EPS)
        reliable &= abs(delta)<4*separation
    prediction=point+np.where(reliable,delta,0)
    costs=.85*abs(prediction[:,None]-candidates[None,:])+.15*abs(point[:,None]-candidates[None,:])
    rows,columns=linear_sum_assignment(costs)
    ambiguous=not reliable.all()
    if len(previous)>1:
        ranking=np.partition(costs,1,axis=1)[:,:2]
        ambiguous=ambiguous or np.any(ranking[:,1]-ranking[:,0]<=np.sqrt(_EPS))
    return rows,columns,bool(ambiguous)


def study(system,start,stop,count):
    count=positive_integer(count,'Cantidad de ganancias')
    start,stop=float(start),float(stop)
    if not math.isfinite(start) or not math.isfinite(stop) or start<0 or stop<=start or count<2:
        raise ValueError('Usá 0 ≤ K inicial < K final y al menos dos ganancias.')
    order=max(len(system.a)+system.advance,len(system.b))-1
    if order>_MAX_ORDER:
        raise ResourceLimitError(f'El lugar de raíces admite hasta {_MAX_ORDER} grados.')
    if count>16_384:
        raise ResourceLimitError('El lugar de raíces admite hasta 16.384 valores de K.')
    denominator,numerator=_polynomials(system)
    order=len(denominator)-1
    if order<=0:
        raise ValueError('La transferencia estática no tiene ramas de polos.')
    ensure_working_set(count*order+order*order,live_arrays=12)
    gains=np.linspace(start,stop,count)
    if np.any(np.diff(gains)<=0):
        raise ValueError('El intervalo no permite distinguir los valores de K con la precisión disponible.')
    poles=np.full((count,order),complex(np.nan,np.nan))
    uncertain=np.zeros(count-1,dtype=bool)
    events,singular,center,angles=_critical_gains(denominator,numerator,start,stop)
    critical=np.sort([gain for gain,_ in events]+list(singular))
    previous_polynomial=None
    for index,gain in enumerate(gains):
        checkpoint(index/count)
        polynomial=_polynomial(denominator,numerator,gain)
        if not np.isfinite(polynomial).all():
            raise FloatingPointError('La ecuación característica excede el rango numérico.')
        with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
            roots=polynomial_roots(np.trim_zeros(polynomial,'f'))
        if not np.isfinite(roots).all():
            raise FloatingPointError('Algún polo no se distingue con la precisión disponible.')
        if index and len(roots)==order and np.isfinite(poles[index-1]).all():
            left=gains[index-1]
            rows,columns,ambiguous=_match(poles[index-1],roots,previous_polynomial,numerator,left,gain-left)
            poles[index,rows]=roots[columns]
            crosses=np.searchsorted(critical,gain,'right')>np.searchsorted(critical,left,'left')
            uncertain[index-1]=ambiguous or crosses
        else:
            poles[index,:len(roots)]=roots[np.lexsort((roots.imag,roots.real))]
            if index:uncertain[index-1]=True
        previous_polynomial=polynomial
    checkpoint(1.)
    return LocusStudy(gains,poles,system.domain,uncertain,events,singular,center,angles)
