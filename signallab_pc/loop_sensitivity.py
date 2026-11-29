"""Nominal sensitivity functions on one explicit SISO frequency grid."""

from dataclasses import dataclass

import numpy as np

from .filters import Transfer
from .jobs import checkpoint
from .resources import ResourceLimitError,ensure_working_set
from .root_locus import _polynomial,_polynomials
from .system_conditions import require_causal_roc
from .transfer_plane import convergence,plane_poles


@dataclass(frozen=True,slots=True)
class LoopSensitivity:
    omega: np.ndarray
    tracks: dict
    transfers: dict
    peaks: dict
    stability: str
    margin: float | None
    separation: float | None
    units: str


def _closed_transfers(system,denominator,numerator,gain):
    combined=_polynomial(denominator,numerator,gain)
    leading=np.flatnonzero(combined)
    if not len(leading):
        raise ValueError('El denominador de lazo cerrado es idénticamente cero. La realimentación está mal planteada.')
    first=int(leading[0])
    advance=first if system.domain=='digital' else 0
    scale=max(1.,gain)
    outputs={}
    for key,title,coefficients in (('S','Sensibilidad S',denominator/scale),
                                   ('T','Sensibilidad complementaria T',numerator*(gain/scale)),
                                   ('PS','Perturbación de entrada P·S',numerator/scale)):
        values=np.trim_zeros(coefficients,'f') if system.domain=='analog' else coefficients
        if ((system.domain=='analog' and len(values)>len(combined)-first)
                or (advance and np.any(values[:advance]))):
            raise ValueError('El lazo cerrado sería impropio o requeriría un avance. Revisá la ganancia y el paso directo.')
        if advance:
            values=values[advance:]
        outputs[key]=Transfer(values if len(values) else [0],combined[first:],system.domain,title,
                              sample_period_s=system.sample_period_s,roc={'mode':'right'})
    return outputs


def analyze_loop(system,gain,omega):
    if not isinstance(system,Transfer):
        raise TypeError('El análisis requiere una transferencia de la planta.')
    gain=float(gain)
    w=np.asarray(omega)
    if np.iscomplexobj(w):raise ValueError('Ingresá frecuencias reales.')
    w=np.asarray(w,dtype=float)
    if not np.isfinite(gain) or gain<0 or w.ndim!=1 or not w.size or not np.isfinite(w).all() or np.any(np.diff(w)<=0):
        raise ValueError('Ingresá K real no negativa y frecuencias finitas en orden creciente.')
    if len(w)>16_384 or max(len(system.a),len(system.b))>65:
        raise ResourceLimitError('La sensibilidad admite hasta 16.384 frecuencias y 64 grados.')
    if system.advance:
        raise ValueError('Este análisis de supresión de perturbaciones requiere una planta sin avances.')
    require_causal_roc(system)
    ensure_working_set(len(w)+max(len(system.a),len(system.b))**2,live_arrays=32)
    den,num=_polynomials(system)
    if system.sos is not None:
        verification=Transfer(system.b,system.a,system.domain,sample_period_s=system.sample_period_s)
        check=np.unique(np.r_[np.linspace(0,np.pi,257),w])
        expected,expanded=system.response(check),verification.response(check)
        with np.errstate(over='ignore',invalid='ignore'):
            acceptable=np.isclose(expected,expanded,rtol=1e-8,atol=1e-10,equal_nan=True)
        if not acceptable.all():
            raise ValueError('La expansión de las secciones pierde precisión en el intervalo. Se requiere un lazo de menor orden o en espacio de estados.')
    transfers=_closed_transfers(system,den,num,gain)
    tracks={}
    for key,value in transfers.items():
        checkpoint()
        tracks[key]=value.response(w)
    with np.errstate(over='ignore',invalid='ignore'):
        derivative=tracks['PS']*tracks['S']
        tracks['dT_dK']=np.where(np.isfinite(derivative),derivative,complex(np.nan,np.nan))
    peaks={}
    for key,values in tracks.items():
        with np.errstate(over='ignore',invalid='ignore'):
            magnitude=abs(values)
        if np.isfinite(magnitude).any():
            i=int(np.argmax(np.where(np.isfinite(magnitude),magnitude,-np.inf)))
            peaks[key]=(float(w[i]),float(magnitude[i]))
    digital=system.domain=='digital'
    poles=np.concatenate(tuple(plane_poles(value) for value in transfers.values()))
    if poles.size:
        boundary=any(convergence(value)['boundary'] for value in transfers.values())
        margin=float(np.min(1-abs(poles) if digital else -poles.real))
        stability=('Inestable para algún canal de sensibilidad' if margin<0
                   else 'Sobre o cerca de la frontera' if boundary
                   else 'Estable para los canales calculados')
    else:
        margin=None
        stability='Sin polos dinámicos en los canales calculados'
    peak=peaks.get('S')
    separation=1/peak[1] if peak and peak[1]>0 and np.isfinite(tracks['S']).all() else None
    checkpoint()
    return LoopSensitivity(w.copy(),tracks,transfers,peaks,stability,margin,separation,'rad/muestra' if digital else 'rad/s')
