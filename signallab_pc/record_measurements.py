"""Deterministic measurements of finite temporal records and their linear model."""
import math
from copy import deepcopy
import numpy as np
from .model import Signal
from .jobs import checkpoint
from .resources import ensure_working_set
from .scalar_expression import integer_value, real_value
from .signal_semantics import require_temporal
from .spectral_measurements import quantity


def select(source, low=None, high=None):
    require_temporal(source)
    from .distributions import dirac_terms
    if dirac_terms(source):raise ValueError('Un impulso Dirac ideal no tiene energía cuadrática finita. Usá una señal ordinaria para estas medidas.')
    count=len(source.values)
    ensure_working_set(count,live_arrays=30)
    if source.domain=='discrete':
        first=int(source.origin);last=first+count-1
        a=first if low is None else integer_value(low);b=last if high is None else integer_value(high)
        if not first<=a<=b<=last:raise ValueError('Los índices deben estar ordenados y dentro del registro. Ambos extremos se incluyen.')
        begin=a-first;end=b-first+1;origin=a;step=1;values=source.values[begin:end]
    else:
        axis=source.axis;reverse=source.step<0
        if reverse and source.metadata.get('input_interpolation')=='hold':raise ValueError('La retención ZOH requiere un eje temporal creciente para conservar el lado retenido.')
        if reverse:axis=axis[::-1]
        a=float(axis[0]) if low is None else real_value(low);b=float(axis[-1]) if high is None else real_value(high)
        if not axis[0]<=a<b<=axis[-1]:raise ValueError('Los tiempos deben estar ordenados y dentro del intervalo. Se seleccionan los puntos guardados incluidos en esos límites.')
        begin=int(np.searchsorted(axis,a,side='left'));end=int(np.searchsorted(axis,b,side='right'))
        if end-begin<2:raise ValueError('La selección continua requiere al menos dos puntos guardados. Ampliá el intervalo.')
        values=(source.values[::-1] if reverse else source.values)[begin:end];origin=float(axis[begin]);step=abs(source.step)
    metadata=deepcopy(source.metadata);metadata.update(operation='selected_record',input_expression=source.expression,requested_interval=[a,b],measurement_scope='Muestras guardadas incluidas; extremos incluidos, sin extrapolación.')
    metadata.pop('core_provenance',None)
    if source.domain=='discrete':
        if 'experimental' in metadata:
            from .experimental_signal import SampleBlock
            first = SampleBlock.from_signal(source,start=begin,stop=begin+1)
            first.context.clock.validate(origin,end-begin)
            metadata.update(first.context.signal_metadata(origin,first.discontinuity,first.lost_before))
        elif metadata.get('sample_rate_hz') is not None:
            from .system_clock import reindex_clock
            metadata.update(reindex_clock(metadata,begin,end-begin))
    elif source.domain=='continuous':
        metadata['time_start_s']=origin
        if math.isfinite(1/step):metadata['sample_rate_hz']=1/step
    return Signal(values,origin,step,source.units,source.name+' · intervalo','discrete' if source.domain=='discrete' else 'continuous','',metadata)


def _average(values, discrete, held=False):
    # Sum the stored values before scaling: cancellation must not erase small terms.
    from itertools import chain
    if discrete or held:
        selected=values if discrete else values[:-1];parts=lambda component:iter(getattr(selected,component));divisor=len(selected)
    else:
        parts=lambda component:chain(getattr(values,component)[:1],getattr(values,component)[-1:],getattr(values,component)[1:-1],getattr(values,component)[1:-1]);divisor=2*(len(values)-1)
    def average(component):
        try:return math.fsum(parts(component))/divisor
        except OverflowError:
            from fractions import Fraction
            total=sum((Fraction(float(value)) for value in parts(component)),Fraction(0))
            return float(total/divisor)
    return complex(average('real'),average('imag'))


def _scaled(values,scale):
    # Complex division can form an overflowing reciprocal for subnormal scales.
    result=np.empty(len(values),complex)
    with np.errstate(over='ignore',under='ignore',invalid='ignore'):
        result.real=values.real/scale if scale else values.real
        result.imag=values.imag/scale if scale else values.imag
    return result


def _energy(values, discrete, held=False):
    if discrete or held:return np.abs(values[:len(values) if discrete else -1])**2
    a,b=values[:-1],values[1:]
    return np.abs(a/2+b/2)**2+np.abs(a-b)**2/12


def _physical(normalized, scale, factor=1., power=2):
    if normalized<=0 or scale==0:return quantity(-np.inf)
    from fractions import Fraction
    logvalue=math.log(normalized)+power*math.log(scale)+math.log(factor);result=quantity(logvalue)
    # exp(log(x)) can flush representable subnormals on some native runtimes.
    # Project this short product of stored floats exactly, without huge intermediates.
    exact=Fraction(float(normalized))*Fraction(float(scale))**power*Fraction(float(factor))
    try:value=float(exact)
    except OverflowError:value=None
    if value is not None and value>0 and math.isfinite(value):result.update(value=value,text=format(value,'.12g'))
    else:
        exponent=math.floor(logvalue/math.log(10));mantissa=math.exp(logvalue-exponent*math.log(10))
        result.update(value=None,text=f'{mantissa:.12g}e{exponent} (fuera de float64)')
    return result


def _cumulative_inside(a,b,u):
    # Integral |a+(b-a)v|² dv, evaluated by positive Gauss weights on [0,u].
    d=b-a;r=1/math.sqrt(3)
    return u*(abs(a+d*(u*(1-r)/2))**2+abs(a+d*(u*(1+r)/2))**2)/2


def _quantile(masses, cumulative, values, target, discrete, held=False):
    if target<=0:return 0.
    if target>=1:return float(len(values)-1)
    if discrete:return int(np.searchsorted(cumulative,target,side='left'))
    cell=min(int(np.searchsorted(cumulative,target,side='right'))-1,len(masses)-1);cell=max(0,cell)
    mass=masses[cell]
    if mass<=0:return float(cell)
    local=(target-cumulative[cell])/(cumulative[cell+1]-cumulative[cell]);left=0.;right=1.
    if held:return cell+local
    for _ in range(52):
        middle=(left+right)/2
        if _cumulative_inside(values[cell],values[cell+1],middle)<local*mass:left=middle
        else:right=middle
    return cell+(left+right)/2


def analyze(source, low=None, high=None, fraction=.9, level=.5, component='magnitude', *, experimental=False):
    fraction=real_value(fraction)
    if not 0<fraction<=1:raise ValueError('La fracción central de energía debe ser mayor que 0 y como máximo 1.')
    selected=select(source,low,high);discrete=selected.domain=='discrete';held=not discrete and selected.metadata.get('input_interpolation')=='hold';values=selected.values
    measured=values[:-1] if held else values
    scale=max(float(np.max(abs(measured.real))),float(np.max(abs(measured.imag))))
    q=_scaled(values,scale);count=len(values);span=count-1
    factor=1. if discrete else float(selected.step)
    duration=float(count) if discrete else factor*span
    if not math.isfinite(duration) or duration<=0:raise ValueError('El tamaño de la ventana excede el rango numérico.')
    mean=_average(values,discrete,held);mean_q=_scaled(np.array([mean]),scale)[0]
    weights=_energy(q,discrete,held);total=math.fsum(weights);power=total/(count if discrete else span)
    with np.errstate(over='ignore',under='ignore',invalid='ignore'):
        ac_values=np.empty(count,complex);ac_values.real=values.real-mean.real;ac_values.imag=values.imag-mean.imag
    ac_representable=bool(np.isfinite(ac_values).all())
    ac_q=_scaled(ac_values,scale) if ac_representable else q-mean_q
    ac_weights=_energy(ac_q,discrete,held);ac_power=math.fsum(ac_weights)/(count if discrete else span)
    measures=dict(energy=_physical(total,scale,factor),power=_physical(power,scale),rms=_physical(math.sqrt(power),scale,power=1),dc_power=_physical(abs(mean_q)**2,scale),ac_power=_physical(ac_power,scale),ac_rms=_physical(math.sqrt(ac_power),scale,power=1))
    mean_scale=max(abs(mean.real),abs(mean.imag));mean_unit=_scaled(np.array([mean]),mean_scale)[0]
    measures['dc_power']=_physical(abs(mean_unit)**2,mean_scale)
    cumulative=None;distribution=dict(centroid=None,rms_width=None,central_interval=None,central_span=None,fraction=fraction)
    if total>0:
        normalized=weights/total;cdf=np.cumsum(normalized)
        cdf=np.maximum.accumulate(np.clip(cdf,0,1));cdf[-1]=1.
        if not discrete:cdf=np.r_[0.,cdf]
        metadata=deepcopy(selected.metadata);metadata.update(operation='record_energy_fraction',quantity='Fracción de energía acumulada en los nodos',scope='Valores en las muestras; en continuo la acumulada real del modelo lineal es cúbica entre nodos. La unión de puntos sólo guía la lectura.')
        metadata.pop('input_interpolation',None)
        if held:metadata['scope']='Fracción acumulada de energía del modelo retenido ZOH; lineal entre nodos.'
        cumulative=selected.copy_with(values=cdf,name='Fracción de energía acumulada',metadata=metadata,expression='')
        # Work with local offsets to preserve discrete origins larger than 2**53.
        if discrete:
            nodes=np.arange(count,dtype=float);mass=normalized
        else:
            u=np.array([(1-math.sqrt(3/5))/2,.5,(1+math.sqrt(3/5))/2]);gauss=np.array([5/18,4/9,5/18])
            nodes=(np.arange(span)[:,None]+u).reshape(-1)
            density=np.abs(q[:-1,None]+np.zeros_like(u) if held else q[:-1,None]*(1-u)+q[1:,None]*u)**2
            mass=(density*gauss/total).reshape(-1)
        center=float(np.dot(nodes,mass));width=math.sqrt(max(0.,float(np.dot((nodes-center)**2,mass))))
        left=_quantile(weights,cdf,q,(1-fraction)/2,discrete,held);right=_quantile(weights,cdf,q,1-(1-fraction)/2,discrete,held)
        coordinate=lambda offset:int(selected.origin)+int(offset) if discrete and float(offset).is_integer() else float(selected.origin)+float(offset)*selected.step
        distribution.update(centroid_offset=center*selected.step,centroid=coordinate(center),centroid_text=(str(selected.origin)+' + '+format(center,'.12g')+' muestras') if discrete and abs(selected.origin)>2**52 and not center.is_integer() else str(coordinate(center)),rms_width=width*selected.step,central_interval=[coordinate(left),coordinate(right)],central_span=(right-left)*selected.step)
        if discrete and abs(selected.origin)>2**52 and not center.is_integer():distribution['centroid']=None
    notice='';ac=None
    if ac_representable:
        ac=selected.copy_with(values=ac_values,name='Componente alterna · '+source.name,metadata={**deepcopy(selected.metadata),'operation':'record_ac','mean_removed':[mean.real,mean.imag]},expression='')
    else:notice='La componente alterna contiene valores fuera de float64; se conservan sus medidas y no se publica una señal numérica alterada.'
    dc=selected.copy_with(values=np.full(count,mean,complex),name='Componente continua · '+source.name,metadata={**deepcopy(selected.metadata),'operation':'record_dc'},expression='')
    events=crossings(selected,level,component)
    result = dict(selected=selected,cumulative=cumulative,dc=dc,ac=ac,mean=[mean.real,mean.imag],measures=measures,distribution=distribution,events=events,level=real_value(level),component=component,notice=notice,discrete=discrete,held=held,interval=[int(selected.origin) if discrete else float(selected.origin),int(selected.origin)+count-1 if discrete else float(selected.origin)+(count-1)*selected.step],samples=count,units=selected.units,scope='Suma sobre índices enteros.' if discrete else 'Integral exacta de la retención ZOH entre puntos; el último valor no agrega duración.' if held else 'Integral exacta del modelo lineal entre los puntos seleccionados. No reevalúa la fórmula ni extrapola.',duration=duration)
    if experimental and discrete:
        from .experimental_measurements import measure_record
        result['experimental_measurements'] = measure_record(selected)
    return result


def crossings(source,level,component='magnitude'):
    level=real_value(level)
    if component not in ('real','imag','magnitude'):raise ValueError('Elegí parte real, imaginaria o módulo.')
    if component=='magnitude' and level<0:raise ValueError('El nivel del módulo no puede ser negativo.')
    values=source.values
    scalar=lambda v:float(v.real) if component=='real' else float(v.imag) if component=='imag' else abs(v)
    with np.errstate(over='ignore'):sampled=values.real if component=='real' else values.imag if component=='imag' else np.hypot(values.real,values.imag)
    sign=np.where(sampled>level,1,np.where(sampled<level,-1,0))
    count=len(values);raw=[]
    def local_pair(index):
        pair=values[index:index+2];scale=max(float(np.max(abs(pair.real))),float(np.max(abs(pair.imag))),abs(level))
        return _scaled(pair,scale),level/scale if scale else 0.
    held=source.domain=='continuous' and source.metadata.get('input_interpolation')=='hold'
    if source.domain=='discrete' or held:
        i=0
        while i<count:
            if i%512==0:checkpoint()
            if sign[i]==0:
                j=i
                while j+1<count and sign[j+1]==0:j+=1
                left=sign[i-1] if i else None;right=sign[j+1] if j+1<count else None
                end=j+1 if held and j<count-1 else j
                raw.append((i,end,'Tramo igual al nivel [desde,hasta)' if held and end>i and j<count-1 else 'Tramo igual al nivel' if end>i else _kind(left,right)));i=j+1
            else:
                if i and sign[i-1]!=0 and sign[i-1]!=sign[i]:raw.append((i,i,('Salto ascendente sobre el nivel' if sign[i]>0 else 'Salto descendente sobre el nivel') if held else 'Cruce ascendente' if sign[i]>0 else 'Cruce descendente'))
                i+=1
    else:
        for i in range(count-1):
            if i%512==0:checkpoint()
            (a,b),threshold=local_pair(i)
            d=b-a
            if component!='magnitude':
                v0=scalar(a)-threshold;v1=scalar(b)-threshold
                if sign[i]==sign[i+1]==0:raw.append((float(i),float(i+1)))
                elif sign[i]==0:raw.append((float(i),float(i)))
                elif sign[i+1]==0:raw.append((float(i+1),float(i+1)))
                elif sign[i]!=sign[i+1]:
                    point=i+v0/(v0-v1);raw.append((point,point))
            else:
                den=abs(d)**2
                if den==0:
                    if abs(a)==threshold:raw.append((float(i),float(i+1)))
                    continue
                middle=-(a.real*d.real+a.imag*d.imag)/den;perpendicular=abs(a+d*middle)
                if threshold<perpendicular:continue
                distance=math.sqrt(max(0.,(threshold-perpendicular)*(threshold+perpendicular)/den))
                for root in sorted(set((middle-distance,middle+distance))):
                    if 0<=root<=1:raw.append((i+root,i+root))
        merged=[]
        for low,high in sorted(raw):
            if merged and low<=merged[-1][1]:merged[-1]=(merged[-1][0],max(high,merged[-1][1]))
            else:merged.append((low,high))
        def side(position):
            cell=min(int(position),count-2);u=position-cell
            (a,b),threshold=local_pair(cell)
            return np.sign(scalar(a*(1-u)+b*u)-threshold)
        raw=[]
        for i,(low,high) in enumerate(merged):
            left=side(((merged[i-1][1] if i else 0.)+low)/2) if low>0 else None
            right=side((high+(merged[i+1][0] if i+1<len(merged) else count-1))/2) if high<count-1 else None
            raw.append((low,high,'Tramo igual al nivel' if high>low else _kind(left,right)))
    coordinate=lambda p:int(source.origin)+int(p) if source.domain=='discrete' else float(source.origin)+source.step*p
    return [dict(kind=kind,start=coordinate(a),end=coordinate(b),span=(b-a)*source.step) for a,b,kind in raw]


def _kind(left,right):
    if left is None or right is None:return 'Nivel en extremo del registro'
    if left<0<right:return 'Cruce ascendente'
    if left>0>right:return 'Cruce descendente'
    return 'Contacto con el nivel'


def summary(data):
    from .result_summary import Summary,Section,number
    m=data['measures'];d=data['distribution'];mean=complex(*data['mean'])
    sections=[
        Section('Energía y amplitud',rows=[('Energía',m['energy']['text']),('Potencia media del intervalo',m['power']['text']),('Valor eficaz (RMS)',m['rms']['text'])]),
        Section('Intervalo medido',rows=[('Desde',str(data['interval'][0])),('Hasta',str(data['interval'][1])),('Muestras incluidas',str(data['samples'])),('Unidad del eje',data['units'])],paragraphs=[data['scope']]),
        Section('Continua y alterna',rows=[('Media compleja',number(mean)),('Potencia de la componente continua',m['dc_power']['text']),('Potencia de la componente alterna',m['ac_power']['text']),('RMS alterno',m['ac_rms']['text'])],paragraphs=[data['notice']] if data['notice'] else []),
    ]
    if (extra := data.get('experimental_measurements')) is not None:
        units = extra['amplitude_units']
        rows = [(f'Amplitud pico ({units})',extra['peak_amplitude']['text']),
                ('Factor de cresta',number(extra['crest_factor']) if extra['crest_factor'] is not None else 'Indefinido para señal nula'),
                ('PAPR (relación lineal)',number(extra['papr']) if extra['papr'] is not None else 'Indefinido para señal nula')]
        if extra['trend_per_sample'] is not None:
            rows.append((f'Tendencia ({units}/muestra)',number(complex(*extra['trend_per_sample']))))
        if extra['sample_rate_hz'] is not None:
            rows.extend([('Fs (Hz)',number(extra['sample_rate_hz'])),('Duración N/Fs (s)',number(extra['duration_s'])),
                         (f'Energía con retención ({units}²·s)',extra['held_record_energy']['text'])])
        if 'average_power_dbfs' in extra:
            level = extra['average_power_dbfs']
            rows.append(('Potencia media (dBFS)',number(level) if level is not None else '−∞'))
        if 'average_power_watts' in extra:
            rows.append(('Potencia media calibrada (W)',extra['average_power_watts']['text']))
            level = extra['average_power_dbm']
            rows.append(('Potencia media calibrada (dBm)',number(level) if level is not None else '−∞'))
        sections.append(Section('Medidas del registro discreto',rows=rows))
        if extra['peaks']:
            sections.append(Section('Picos interiores por amplitud',rows=[
                (f"n = {peak['index']}",peak['amplitude']['text']+' '+units) for peak in extra['peaks']]))
    if data['cumulative'] is None:sections.append(Section('Distribución de energía',paragraphs=['El registro tiene energía nula, por lo que el centro y el intervalo de energía quedan indefinidos.']))
    else:sections.append(Section('Distribución de energía',rows=[('Centro energético',d['centroid_text']),('Centro respecto del primer punto',number(d['centroid_offset'])),('Dispersión RMS del eje',number(d['rms_width'])),('Fracción central solicitada',number(d['fraction'])),('Intervalo central',str(d['central_interval'])),('Separación entre sus extremos',number(d['central_span']))]))
    sections.append(Section('Cruces y contactos',rows=[('Componente',{'real':'Parte real','imag':'Parte imaginaria','magnitude':'Módulo'}[data['component']]),('Nivel',number(data['level'])),('Eventos encontrados',str(len(data['events'])))],paragraphs=['La entrada usa retención constante entre muestras (ZOH).'] if data['held'] else []))
    return Summary('Medidas del registro',sections)
