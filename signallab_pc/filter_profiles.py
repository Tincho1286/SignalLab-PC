"""Complementary digital filter designs and conditioning of SOS cascades."""

from dataclasses import dataclass
import math

import numpy as np
from .polynomial_roots import polynomial_roots
from scipy import signal as scipy_signal

from .execution import ExecutionContext
from .filters import Transfer
from .model import Signal
from .resources import ResourceLimitError
from .signal_semantics import require_temporal
from .system_conditions import require_causal_roc
from .system_clock import reindex_clock


def selective_profile(method,omega,q,*,sample_period_s=None,context=None):
    ctx=context if context is not None else ExecutionContext()
    if method not in ('notch','resonator','comb_notch','comb_peak'):
        raise ValueError('Elegí notch, resonador o peine.')
    if not math.isfinite(omega) or not 0<omega<math.pi or not math.isfinite(q) or q<=0:
        raise ValueError('Se requiere 0 < ω < π rad/muestra y un Q positivo.')
    if method.startswith('comb'):
        spacing=math.tau/omega
        if not math.isfinite(spacing) or spacing>128.5:
            raise ResourceLimitError('El peine admite un período de hasta 128 muestras.')
        period=round(spacing)
        if not math.isclose(period*omega,math.tau,abs_tol=1e-12,rel_tol=0):
            raise ValueError('La separación del peine debe ser 2π/P con P entero. Por ejemplo 2*pi/8.')
        if q<=.5:
            raise ValueError('El Q del peine debe superar 0.5 para separar sus bandas.')
    elif not 0<omega/q<math.pi:
        raise ValueError('El ancho de banda ω/Q debe estar entre 0 y π rad/muestra.')
    with ctx.reserve(32768):
        if method.startswith('comb'):
            b,a=scipy_signal.iircomb(math.tau/period,q,ftype='notch' if method=='comb_notch' else 'peak',fs=math.tau)
            stable=abs(a[-1])<1
        else:
            operation=scipy_signal.iirnotch if method=='notch' else scipy_signal.iirpeak
            b,a=operation(omega,q,fs=math.tau)
            # Jury conditions for the actual rounded second-order denominator.
            stable=abs(a[2])<a[0] and math.fsum((a[0],a[2],-abs(a[1])))>0
        if not stable or not np.any(b) or np.array_equal(b,a):
            raise ValueError('La precisión de los coeficientes no permite representar este filtro estable. Ajustá ω o Q.')
        title={'notch':'Notch','resonator':'Resonador','comb_notch':'Peine de rechazo','comb_peak':'Peine resonante'}[method]
        model=Transfer(b,a,name=title,roc={'mode':'right'},sample_period_s=sample_period_s)
        ctx.checkpoint()
    return model


def savitzky_golay(taps,degree,derivative=0,*,sample_period_s=None,context=None):
    ctx=context if context is not None else ExecutionContext()
    if type(taps) is not int or not 3<=taps<=513 or taps%2==0:
        raise ValueError('Savitzky–Golay requiere una longitud impar entre 3 y 513.')
    if type(degree) is not int or type(derivative) is not int or not 0<=derivative<=degree<min(taps,13):
        raise ValueError('Elegí un grado de 0 a 12 menor que la longitud y una derivada que no supere ese grado.')
    period=1. if sample_period_s is None else sample_period_s
    if not math.isfinite(period) or period<=0:
        raise ValueError('El período de muestreo debe ser positivo y finito.')
    # Solve in normalized coordinates. Monomials in unscaled sample indices
    # lose several digits at large lengths and degrees.
    with ctx.reserve(128*taps*(degree+1)):
        radius=(taps-1)/2
        abscissas=np.linspace(-1,1,taps)
        model=np.polynomial.legendre.legvander(abscissas,degree)
        targets=np.array([np.polynomial.Legendre.basis(order).deriv(derivative)(0.)
                          for order in range(degree+1)])
        if derivative:
            try:
                factor=(period*radius)**derivative
            except OverflowError as exc:
                raise ValueError('El escalado de la derivada excede el rango numérico.') from exc
            if not math.isfinite(factor) or factor<=0:
                raise ValueError('El escalado de la derivada excede el rango numérico.')
            with np.errstate(over='ignore'):
                targets/=factor
            if not np.isfinite(targets).all():
                raise ValueError('El escalado de la derivada excede el rango numérico.')
        values=np.linalg.lstsq(model.T,targets,rcond=None)[0]
        values=(values+(-1)**derivative*values[::-1])/2
        # A causal h indexes the newest sample first, the fit above uses the oldest first.
        system=Transfer(values[::-1],[1],name='Savitzky–Golay',roc={'mode':'right'},sample_period_s=sample_period_s)
        ctx.checkpoint()
    return system


def median_filter(source: Signal,window,*,boundary='nearest',context=None):
    ctx=context if context is not None else ExecutionContext()
    if not isinstance(source,Signal) or source.domain!='discrete' or np.any(source.values.imag):
        raise ValueError('La mediana deslizante requiere muestras reales discretas.')
    require_temporal(source)
    if type(window) is not int or not 1<=window<=513 or window%2==0:
        raise ValueError('Usá una longitud impar de hasta 513 muestras.')
    modes={'nearest':'edge','symmetric':'symmetric','zero':'constant'}
    if boundary not in modes:raise ValueError('Elegí extensión por extremos, reflejada o nula.')
    count=len(source.values)
    if count*window>16_777_216:
        raise ResourceLimitError('El registro combinado con el tamaño de ventana supera el presupuesto.')
    with ctx.reserve(96*(count+512*window)):
        half=window//2
        padded=np.pad(source.values.real,half,mode=modes[boundary])
        frames=np.lib.stride_tricks.sliding_window_view(padded,window)
        result=np.empty(count)
        for start in range(0,count,512):
            ctx.checkpoint()
            result[start:start+512]=np.median(frames[start:start+512],axis=1)
        metadata=reindex_clock(source.metadata,0,count)
        metadata.update(operation='median_filter',window=window,boundary=boundary,linear=False)
        if 'amplitude_units' in source.metadata:metadata['amplitude_units']=source.metadata['amplitude_units']
        output=source.copy_with(values=result,metadata=metadata,expression='',name='Mediana deslizante')
        ctx.checkpoint()
    return output


@dataclass(frozen=True, slots=True)
class SOSConditioning:
    transfer: Transfer
    report: dict


def _gain_peaks(sections,omega):
    powers=np.exp(-1j*omega[:,None]*np.arange(3))
    responses=(powers@sections[:,:3].T)/(powers@sections[:,3:].T)
    return responses,np.max(abs(responses),axis=0)


def condition_sos(system,*,order='radius',scaling='balanced',context=None):
    ctx=context if context is not None else ExecutionContext()
    if not isinstance(system,Transfer) or system.domain!='digital' or system.sos is None or system.advance:
        raise ValueError('Cargá una cascada digital SOS causal.')
    require_causal_roc(system,operation='El acondicionamiento SOS requiere una cascada causal.')
    if order not in ('keep','radius','peak','least_growth') or scaling not in ('keep','balanced'):
        raise ValueError('Elegí un criterio válido de orden y escalado.')
    count=len(system.sos)
    if count>32:raise ResourceLimitError('El acondicionamiento admite hasta 32 secciones.')
    with ctx.reserve(4097*count*96):
        omega=np.linspace(0,np.pi,4097)
        with np.errstate(all='ignore'):
            responses,peaks=_gain_peaks(system.sos,omega)
        if not np.isfinite(peaks).all() or not np.all(peaks>0):
            raise ValueError('Las secciones deben tener ganancia finita y no nula en la malla.')
        poles=[polynomial_roots(row[3:]) for row in system.sos]
        radii=np.asarray([np.max(abs(row),initial=0) for row in poles])
        if order=='radius':indices=np.argsort(radii,kind='stable')
        elif order=='peak':indices=np.argsort(peaks,kind='stable')
        elif order=='least_growth':
            magnitudes=np.maximum(abs(responses),np.finfo(float).tiny)
            logs=np.log(magnitudes)
            cumulative=np.zeros(len(omega))
            available=list(range(count))
            sequence=[]
            while available:
                ctx.checkpoint()
                selected=min(available,key=lambda index:float(np.max(cumulative+logs[:,index])))
                sequence.append(selected)
                cumulative+=logs[:,selected]
                available.remove(selected)
            indices=np.asarray(sequence)
        else:indices=np.arange(count)
        sections=system.sos[indices].copy()
        factors=np.ones(count)
        if scaling=='balanced':
            logs=np.log(peaks[indices])
            exponents=np.mean(logs)-logs
            exponents[-1]=-math.fsum(exponents[:-1])
            with np.errstate(over='ignore',under='ignore',invalid='ignore'):
                factors=np.exp(exponents)
                scaled=sections[:,:3]*factors[:,None]
            if not np.isfinite(scaled).all() or np.any((sections[:,:3]!=0)&(scaled==0)):
                raise ValueError('El escalado excede el rango de representación de los coeficientes.')
            sections[:,:3]=scaled
        ctx.checkpoint()
        with np.errstate(all='ignore'):
            after,conditioned_peaks=_gain_peaks(sections,omega)
            before_prefix=np.cumprod(responses,axis=1)
            after_prefix=np.cumprod(after,axis=1)
        if not np.isfinite(before_prefix).all() or not np.isfinite(after_prefix).all():
            raise FloatingPointError('La respuesta acumulada de una sección excede el rango numérico.')
        scale=max(1.,float(np.max(abs(before_prefix[:,-1]))))
        difference=float(np.max(abs(before_prefix[:,-1]/scale-after_prefix[:,-1]/scale)))
        if difference>1e-10:
            raise ValueError('El acondicionamiento no conservó la respuesta medida de la cascada.')
        result=Transfer([1],[1],name=system.name+' · SOS acondicionadas',sos=sections,roc=system.roc,
                        sample_period_s=system.sample_period_s)
        report={'order':order,'scaling':scaling,'section_order':(indices+1).tolist(),'gain_factors':factors.tolist(),
                'input_peak_by_section':peaks.tolist(),'output_peak_by_section':conditioned_peaks.tolist(),
                'internal_peak_before':float(np.max(abs(before_prefix))),'internal_peak_after':float(np.max(abs(after_prefix))),
                'max_response_delta_over_scale':difference,'response_scale':scale,
                'poles':[[[float(p.real),float(p.imag)] for p in poles[index]] for index in indices],
                'grid_points':len(omega)}
        ctx.checkpoint()
    return SOSConditioning(result,report)


def condition_iir_design(bundle,*,order,scaling,context=None):
    ctx=context if context is not None else ExecutionContext()
    options=[]
    reports=[]
    descriptions=[]
    for system in bundle['systems']:
        if system.sos is None:
            options.append(system)
            continue
        adjusted=condition_sos(system,order=order,scaling=scaling,context=ctx)
        options.append(adjusted.transfer)
        report={'filter':system.name,**adjusted.report}
        reports.append(report)
        descriptions.append(
            f"{system.name}. Orden: {', '.join(map(str,report['section_order']))}. "
            f"Pico interno medido antes {report['internal_peak_before']:.7g} y después {report['internal_peak_after']:.7g}. "
            f"Diferencia de respuesta sobre escala {report['max_response_delta_over_scale']:.3g}."
        )
    return {**bundle,'systems':options,'sos_conditioning':reports,
            'report':bundle['report']+'\n\nAcondicionamiento de secciones SOS\n'+'\n'.join(descriptions)}
