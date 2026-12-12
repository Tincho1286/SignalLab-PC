"""Finite reconstruction kernels, common-clock comparisons and nodal error measures."""
from bisect import bisect_right
import math
from copy import deepcopy
from fractions import Fraction
import numpy as np
from .model import Signal
from . import sampling
from .interpolation_kernels import linear_grid, linear_value, subnormal_product, weighted_sum
from .operations import _discrete
from .record_measurements import _physical,_scaled
from .resources import ensure_working_set
from .jobs import checkpoint,OperationCancelled
from .scalar_expression import real_value,integer_value

METHODS={'zoh':'ZOH','linear':'Lineal','sinc':'SINC'}


def weights(method,position,count):
    if method not in METHODS:raise ValueError('Elegí ZOH, lineal o SINC.')
    if method != 'linear' or not isinstance(position, Fraction):
        position = real_value(position)
    out=np.zeros(count,float)
    if method=='zoh':
        index=math.floor(position)
        if 0<=index<count:out[index]=1.
    elif method=='linear':
        index=math.floor(position);fraction=position-index
        if 0<=index<count:out[index]=1-fraction
        if 0<=index+1<count:out[index+1]=fraction
    elif position.is_integer():
        index=int(position)
        if 0<=index<count:out[index]=1.
    else:
        nearest=round(position);fraction=position-nearest
        numerator=math.sin(math.pi*fraction)*(-1 if nearest%2 else 1)
        indices=np.arange(count,dtype=np.int64)
        out=numerator*np.where(indices%2,-1.,1.)/math.pi/(position-indices)
    return out


def _sinc(values,factor,before,after):
    count=(len(values)-1+before+after)*factor+1
    if count * len(values) > 2_000_000:
        padded = np.zeros(len(values) + before + after, complex)
        padded[before:before + len(values)] = values
        try:
            result = sampling.resample(Signal(padded), factor, 'sinc').values
        except FloatingPointError:
            # The compensated direct sum can keep terms that cannot be scaled
            # safely for the FFT and can succeed even when its roundoff overshoots.
            pass
        else:
            return result, 'Convolución FFT del núcleo SINC, con nudos conservados por construcción.'
    result=np.empty(count,complex)
    for j in range(count):
        if j%64==0:checkpoint()
        result[j]=weighted_sum(weights('sinc',(j-before*factor)/factor,len(values)),values)
    return result,'Suma directa compensada del núcleo SINC; nudos cardinales exactos.'


def statistics(values):
    scale=max(float(np.max(abs(values.real))),float(np.max(abs(values.imag))))
    q=_scaled(values,scale);squares=np.abs(q)**2;total=math.fsum(squares)
    return dict(energy=_physical(total,scale),rms=_physical(math.sqrt(total/len(values)),scale,power=1),maximum=_physical(float(np.max(abs(q))),scale,power=1))


def error_measurement(reference,calculated):
    with np.errstate(over='ignore',under='ignore',invalid='ignore'):difference=calculated.values-reference.values
    error=None
    if np.isfinite(difference).all():
        metrics=statistics(difference)
        error=calculated.copy_with(values=difference,name='Error '+calculated.metadata['method_label']+' − referencia',metadata={**calculated.metadata,'operation':'reconstruction_error','input_interpolation':'linear','scope':'Diferencia en los puntos de la rejilla común; no es una integral continua del error.'},expression='')
    else:
        scale=max(float(np.max(abs(reference.values.real))),float(np.max(abs(reference.values.imag))),float(np.max(abs(calculated.values.real))),float(np.max(abs(calculated.values.imag))))
        q=_scaled(calculated.values,scale)-_scaled(reference.values,scale);squares=abs(q)**2;total=math.fsum(squares)
        metrics=dict(energy=_physical(total,scale),rms=_physical(math.sqrt(total/len(q)),scale,power=1),maximum=_physical(float(np.max(abs(q))),scale,power=1))
    ref=statistics(reference.values)['energy'];err=metrics['energy']
    if ref['log_value'] is None and err['log_value'] is None:snr=None;text='No definido: referencia y error nulos.'
    elif err['log_value'] is None:snr=None;text='+∞: error nulo y referencia no nula.'
    elif ref['log_value'] is None:snr=None;text='−∞: referencia nula y error no nulo.'
    else:snr=10/math.log(10)*(ref['log_value']-err['log_value']);text=format(snr,'.12g')+' dB'
    return dict(signal=error,metrics=metrics,snr_db=snr,snr_text=text,notice='' if error is not None else 'La diferencia contiene valores fuera de float64: se conservan las medidas, sin publicar una señal de error alterada.')


def analyze(source,rate,start,factor=16,before=0,after=0,*,override_clock=False,reference=None):
    from .finite_formula import reconstruction_formula
    _discrete(source);factor=integer_value(factor);before=integer_value(before);after=integer_value(after)
    if factor<1 or before<0 or after<0:raise ValueError('Las subdivisiones deben ser positivas y los períodos antes/después enteros no negativos.')
    source=source.copy_with(metadata=deepcopy(source.metadata));clock=sampling.reconstruct(source,rate,start,1,'zoh',override_clock=override_clock)
    rate=clock.metadata['source_rate_hz'];start=clock.origin;count=(len(source.values)-1+before+after)*factor+1
    ensure_working_set(max(count,len(source.values)+before+after),live_arrays=40)
    origin=start-before/rate;step=1/rate/factor
    from .system_clock import validate_time_step
    validate_time_step(origin,step,count)
    padded=np.zeros(len(source.values)+before+after,complex);padded[before:before+len(source.values)]=source.values
    signals={};methods=[];positions=np.arange(count,dtype=np.int64)//factor
    metadata=dict(operation='reconstruction_study',source_rate_hz=rate,source_time_start_s=start,input_origin=int(source.origin),input_length=len(source.values),subdivisions=factor,before_periods=before,after_periods=after,clock_override=bool(override_clock),time_start_s=origin)
    if math.isfinite(1/step):metadata['sample_rate_hz']=1/step
    for method,label in METHODS.items():
        checkpoint();error='';signal=None;algorithm='Retención por la derecha.' if method=='zoh' else 'Interpolación convexa entre muestras, con extensión nula.'
        try:
            if method=='zoh':values=padded[positions]
            elif method=='linear':values=linear_grid(padded,factor)
            else:values,algorithm=_sinc(source.values,factor,before,after)
            signal=Signal(values,origin,step,'s',label+' · '+source.name,'continuous','',{**metadata,'method':method,'method_label':label,'input_interpolation':'hold' if method=='zoh' else 'linear','algorithm':algorithm,'scope':'Extensión nula de la secuencia original. ZOH retiene cada muestra un período; lineal utiliza núcleos triangulares y SINC conserva todas las colas del registro finito dentro de la ventana mostrada.'})
            signal.metadata['calculated_formula']=reconstruction_formula(source.values,method,rate,start,
                origin=origin,step=step,before=before,factor=factor)
            signals[method]=signal
            at_nodes=values[before*factor:(before+len(source.values)-1)*factor+1:factor]
            node_stats=statistics(at_nodes-source.values)
        except (ValueError,FloatingPointError,OverflowError) as exc:error=str(exc);node_stats=None
        methods.append(dict(method=method,label=label,error=error,nodes=node_stats,algorithm=algorithm))
    if not signals:raise ValueError('Ningún método pudo representarse numéricamente: '+'; '.join(row['error'] for row in methods))
    expected=None;reference_notice='';errors={}
    if reference is not None:
        try:
            if not str(reference).strip():raise ValueError('Completá la expresión de referencia r(t).')
            from .continuous_expression import sample_continuous
            from .distributions import dirac_terms
            expected=sample_continuous(str(reference),origin,step,count,name='Referencia r(t)')
            if dirac_terms(expected):raise ValueError('Una referencia con Dirac ideal no admite error cuadrático puntual.')
            for method,value in signals.items():errors[method]=error_measurement(expected,value)
        except OperationCancelled:raise
        except Exception as exc:reference_notice='Referencia no evaluada: '+str(exc);expected=None;errors={}
    return dict(source=source,source_rate=rate,source_start=start,factor=factor,before=before,after=after,signals=signals,methods=methods,reference=expected,reference_expression=str(reference) if reference is not None else None,reference_notice=reference_notice,errors=errors,interval=[origin,origin+(count-1)*step],count=count)


def inspect(run,time,method):
    from .system_clock import reconstruction_hold_end

    time = real_value(time)
    source, rate, start = run['source'], run['source_rate'], run['source_start']
    origin, end = run['interval']
    factor = run['factor']
    first = run['before'] * factor
    count = len(source.values)
    last = first + (count - 1) * factor
    step = 1 / rate / factor

    def grid_time(index):
        return origin + step * index

    # Compare actual plotted coordinates. An epsilon here would merge times
    # immediately to the left and right of a discontinuity.
    index = bisect_right(range(run['count']), time, key=grid_time) - 1
    on_grid = index >= 0 and grid_time(index) == time
    exact_position = (Fraction(index - first, factor) if on_grid else
                      (Fraction(time) - Fraction(start)) * Fraction(rate))
    try:
        position = float(exact_position)
    except OverflowError:
        raise ValueError('Ese instante no se puede expresar respecto del reloj guardado.') from None
    if method == 'zoh':
        selected = bisect_right(range(first, last + 1, factor), time, key=grid_time) - 1
        if time >= reconstruction_hold_end(origin, step, last, factor):
            selected = count
        coeff = weights(method, selected, count)
    else:
        coeff = weights(method, exact_position if method == 'linear' else position, count)
    if method == 'linear':
        left = math.floor(exact_position)
        fraction = exact_position - left
        a = source.values[left] if 0 <= left < count else 0j
        b = source.values[left + 1] if -1 <= left < count - 1 else 0j
        value = linear_value(a, b, fraction)
    else:
        value = weighted_sum(coeff, source.values)
    with np.errstate(over='ignore',under='ignore',invalid='ignore'):
        products=np.empty(len(coeff),complex);products.real=coeff*source.values.real;products.imag=coeff*source.values.imag
    unsafe = ~np.isfinite(products)
    tiny = (subnormal_product(products.real, source.values.real, coeff)
            | subnormal_product(products.imag, source.values.imag, coeff))
    for i in np.flatnonzero(tiny & ~unsafe):
        checkpoint()
        if method == 'linear':
            weight = 1 - fraction if i == left else fraction
        else:
            weight = Fraction(float(coeff[i]))
        sample, product = source.values[i], products[i]
        unsafe[i] = (weight * Fraction(float(sample.real)) != Fraction(float(product.real))
                     or weight * Fraction(float(sample.imag)) != Fraction(float(product.imag)))
    metadata=deepcopy(source.metadata);metadata.update(operation='reconstruction_kernel',method=method,query_time_s=time,query_position=position,source_time_start_s=start,source_rate_hz=rate)
    kernel=source.copy_with(values=coeff,name='Pesos '+METHODS[method]+' en t='+format(time,'.12g'),metadata=metadata,expression='')
    contributions=None if unsafe.any() else source.copy_with(values=products,name='Aportes '+METHODS[method]+' en t='+format(time,'.12g'),metadata={**metadata,'operation':'reconstruction_contributions'},expression='')
    rows=[dict(index=int(source.origin)+i,time=grid_time(first+i*factor),weight=float(w),sample=complex(x),contribution=None if bad else complex(p)) for i,(w,x,p,bad) in enumerate(zip(coeff,source.values,products,unsafe))]
    signal = run['signals'].get(method)
    stored = complex(signal.values[index]) if on_grid and signal is not None else None
    residual = stored - value if stored is not None else None
    return dict(method=method,time=time,position=position,value=value,stored=stored,residual=residual,weights=kernel,contributions=contributions,rows=rows,outside_window=not origin<=time<=end)


def summary(run,*,selected=None):
    from .finite_formula import sections as formula_sections
    from .result_summary import Summary,Section,number
    sections=[]
    for method,signal in run['signals'].items():
        if selected is None or selected==method:
            sections.extend(formula_sections(signal,'Fórmula · '+METHODS[method]))
    sections.append(Section('Reloj y ventana',rows=[('Fs de entrada',number(run['source_rate'])+' muestras/s'),('Primer instante original',number(run['source_start'])+' s'),('Subdivisiones por período',str(run['factor'])),('Ventana mostrada',str(run['interval'])+' s'),('Puntos comunes',str(run['count']))]))
    for row in run['methods']:
        if row['error']:sections.append(Section(row['label'],paragraphs=['No se obtuvo una señal representable: '+row['error']]));continue
        rows=[('Máximo desvío en los nudos originales',row['nodes']['maximum']['text']),('RMS del desvío en los nudos',row['nodes']['rms']['text'])]
        sections.append(Section(row['label']+' · muestras originales',rows=rows,paragraphs=[row['algorithm']]))
        if row['method'] in run['errors']:
            e=run['errors'][row['method']];sections.append(Section(row['label']+' · error frente a referencia',rows=[('RMS de los puntos de error',e['metrics']['rms']['text']),('Máximo módulo del error',e['metrics']['maximum']['text']),('SNR referencia/error',e['snr_text'])],paragraphs=[e['notice']] if e['notice'] else []))
    if run['reference_notice']:sections.append(Section('Referencia',paragraphs=[run['reference_notice']]))
    sections.append(Section('Alcance',paragraphs=['La coincidencia en las muestras originales comprueba ese punto de la reconstrucción. El error entre muestras se mide frente a una referencia.']))
    return Summary('Comparación de reconstrucciones',sections)


def inspection_summary(data):
    from .result_summary import Summary,Section,number
    rows=[('Método',METHODS[data['method']]),('Instante',number(data['time'])+' s'),('Posición local Fs·(t−t₀)',number(data['position'])),('Suma de aportes',number(data['value']))]
    if data['stored'] is not None:rows.extend([('Punto guardado en la figura',number(data['stored'])),('Guardado menos suma',number(data['residual']))])
    paragraphs=['El instante consultado queda fuera de la ventana del gráfico.'] if data['outside_window'] else []
    if data['contributions'] is None:
        paragraphs.append('Los aportes fuera de la precisión disponible se omiten en la tabla. La suma conserva sus efectos.')
    return Summary('Aportes de las muestras a la reconstrucción',[Section('Instante consultado',rows=rows,paragraphs=paragraphs)])
