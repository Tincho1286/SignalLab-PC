"""Repeat a nominal SISO loop at bounded parameter values."""

from dataclasses import dataclass
import math

import numpy as np

from .execution import ExecutionContext
from .filters import Transfer
from .jobs import checkpoint
from .loop_sensitivity import analyze_loop
from .probability import Distribution,generate_realizations
from .resources import ResourceLimitError


@dataclass(frozen=True,slots=True)
class ParameterStudy:
    parameter: str
    values: np.ndarray
    peak_s: np.ndarray
    peak_t: np.ndarray
    pole_margin: np.ndarray
    classifications: tuple[str,...]
    diagnostic: dict


def study_parameter(system,gain,frequencies,lower,upper,count,*,coefficient=None,seed=None,context=None):
    """Use a regular sweep or the Phase 05 reproducible uniform sampler."""
    if not isinstance(system,Transfer):raise TypeError('Se requiere una planta racional.')
    gain,lower,upper=map(float,(gain,lower,upper))
    if not all(map(math.isfinite,(gain,lower,upper,upper-lower))) or gain<0 or lower>upper:
        raise ValueError('Ingresá K positiva o cero y un intervalo de parámetros finito y ordenado.')
    if coefficient is None and lower<0:
        raise ValueError('El intervalo de ganancia K debe ser no negativo.')
    if coefficient is not None:
        if type(coefficient) is not int or not 1<=coefficient<len(system.a) or system.sos is not None or np.any(system.a.imag):
            raise ValueError('Elegí un coeficiente real de denominador a[k], con k≥1 y definido por un polinomio.')
    if type(count) is not int or not 2<=count<=256:
        raise ValueError('El estudio admite de 2 a 256 escenarios.')
    w=np.asarray(frequencies)
    if np.iscomplexobj(w) or w.ndim!=1 or not 2<=len(w)<=2048 or not np.isfinite(w).all() or np.any(np.diff(w)<=0):
        raise ValueError('Usá una malla creciente de 2 a 2.048 frecuencias reales.')
    if max(len(system.a),len(system.b))>17 or system.advance:
        raise ResourceLimitError('La comparación de diseños admite plantas causales de hasta grado 16.')
    ctx=context if context is not None else ExecutionContext()
    if seed is None:
        values=np.linspace(lower,upper,count)
        generation={'method':'sweep','seed':None}
    else:
        if lower==upper:raise ValueError('El muestreo uniforme requiere dos extremos distintos.')
        law=Distribution('uniform',{'low':lower,'high':upper})
        signal,=generate_realizations(law,count,seed,execution=ctx)
        values=signal.values.real.copy()
        generation={'method':'uniform','metadata':signal.metadata}

    def calculate():
        peaks=np.full((count,2),np.nan)
        margins=np.full(count,np.nan)
        statuses=[]
        for i,value in enumerate(values):
            checkpoint(i/count)
            if coefficient is None:
                variant,k=system,float(value)
            else:
                denominator=system.a.copy();denominator[coefficient]=value
                variant=Transfer(system.b,denominator,system.domain,system.name,sample_period_s=system.sample_period_s,roc={'mode':'right'})
                k=gain
            try:
                result=analyze_loop(variant,k,w)
            except (ValueError,FloatingPointError,np.linalg.LinAlgError) as error:
                statuses.append('Sin evaluación · '+str(error));continue
            statuses.append(result.stability)
            if result.margin is not None:margins[i]=result.margin
            for column,key in enumerate(('S','T')):
                if key in result.peaks:peaks[i,column]=result.peaks[key][1]
        axis='K' if coefficient is None else f'a[{coefficient}]'
        return ParameterStudy(axis,values,peaks[:,0],peaks[:,1],margins,tuple(statuses),{
            'lower':lower,'upper':upper,'gain':gain,'coefficient':coefficient,'generation':generation,
            'frequencies':w.copy(),'scope':'Cada escenario usa parámetros nominales y la misma malla. Las muestras no acreditan el intervalo continuo.'})

    return ctx.run(calculate,work_bytes=8192+512*len(w)+512*count)
