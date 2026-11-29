"""Compare FIR windows using one specification and one measurement contract."""
from time import perf_counter
import csv
from .jobs import checkpoint

WINDOWS={'kaiser':'Kaiser','hann':'Hann','hamming':'Hamming','blackman':'Blackman','bartlett':'Bartlett','boxcar':'Rectangular'}


def compare(wp,ws,dp,ds,windows,*,mode='tolerances',length=65,amplitudes=(1,),units='absolute'):
    from .amplitude_design import design,limits
    from .course_tools import bands
    from .scalar_expression import integer_value
    wp,ws,kind=bands(wp,ws);limits(kind,amplitudes,dp,ds,units)
    windows=list(dict.fromkeys(windows))
    if not windows or any(window not in WINDOWS for window in windows):raise ValueError('Elegí al menos una ventana admitida para comparar.')
    if mode not in ('length','tolerances'):raise ValueError('Elegí igual longitud o iguales tolerancias.')
    fixed=None
    if mode=='length':
        if isinstance(length,bool):raise ValueError('La longitud común debe ser un entero positivo.')
        fixed=integer_value(length)
        if fixed<1:raise ValueError('La longitud común debe ser positiva.')
        if kind in ('highpass','bandstop') and fixed%2==0:
            raise ValueError('Estas bandas requieren paso en π. Las ventanas simétricas necesitan longitud impar; elegí L impar.')
    systems=[];rows=[];spec=None
    for window in windows:
        checkpoint();begin=perf_counter()
        try:
            result=design(wp,ws,dp,ds,'kaiser',window=window,amplitudes=amplitudes,units=units,fixed_length=fixed)
            system=result['systems'][0];metadata=result['fir_metadata'];metrics=result['specification_metrics'];spec=result['specifications']
            system.name='FIR '+WINDOWS[window]+' · L='+str(metadata['length'])
            passing=metrics['passing'] if metrics else []
            deviations=[max(abs(v['minimum']-a),abs(v['maximum']-a)) for v,a in zip(passing,spec['amplitudes'])]
            stop=max((v['maximum'] for v in metrics['stopping']),default=0.) if metrics else None
            margin=min([v['minimum']-lo for v,lo in zip(passing,spec['pass_lower'])]+[hi-v['maximum'] for v,hi in zip(passing,spec['pass_upper_bands'])]+[spec['stop_upper']-stop]) if metrics else None
            row=dict(window=window,name=WINDOWS[window],system_index=len(systems),length=metadata['length'],order=metadata['order'],
                     fir_type=metadata['type'],delay=metadata['delay'],beta=metadata['beta'] if window=='kaiser' else None,
                     pass_deviation=max(deviations) if deviations else None,stop_maximum=stop,margin=margin,
                     met=bool(result['specification_met']),metrics=metrics,report=result['report'],error=None)
            systems.append(system)
        except ValueError as exc:
            row=dict(window=window,name=WINDOWS[window],system_index=None,length=None,order=None,fir_type=None,delay=None,beta=None,
                     pass_deviation=None,stop_maximum=None,margin=None,met=False,metrics=None,report='',error=str(exc))
        row['seconds']=perf_counter()-begin;rows.append(row)
    scope=('Todas las ventanas utilizan L='+str(fixed)+'. El informe indica cuáles cumplen los límites; tener la misma longitud no garantiza el mismo rechazo.' if fixed is not None else
           'Cada ventana busca su primera longitud que supera la comprobación numérica con las mismas bandas, amplitudes y tolerancias. No es una certificación analítica de orden mínimo.')
    data=dict(mode=mode,length=fixed,rows=rows,scope=scope)
    summary=comparison_summary(data)
    return dict(systems=systems,signals=[],comparison=True,fir_comparison=data,specifications=spec,
                specification_met=all(row['met'] for row in rows),fir_summary=summary,report=summary.plain_text())


def comparison_summary(data):
    from .result_summary import Summary,Section,number
    sections=[Section('Criterio común',paragraphs=[
        f'Todos los diseños usan L = {data["length"]}.' if data['mode'] in ('length','methods') else
        'Se comprobó cada ventana con las mismas bandas y tolerancias. La longitud informada es la menor que pasó la verificación numérica.'
    ])]
    sections[0].rows.extend((f'Transición {index}',number(width)+' rad/muestra')
                            for index,width in enumerate(data.get('transition_widths_rad_per_sample',()),1))
    for row in data['rows']:
        if row['error']:
            sections.append(Section(row['name'],paragraphs=['No se obtuvo un diseño: '+row['error']]));continue
        measurements=[('Longitud L',str(row['length'])),('Orden nominal M=L−1',str(row['order'])),('FIR simétrico · tipo',row['fir_type']),
                      ('Retardo D',number(row['delay'])+' muestras'),('Tiempo de diseño y medición',number(row['seconds'])+' s'),
                      ('Estado','Dentro de tolerancias numéricas' if row['met'] else 'Fuera de tolerancias o con mediciones pendientes')]
        if row['beta'] is not None:measurements.append(('β de Kaiser',number(row['beta'])))
        for key,label in [('pass_deviation','Desvío máximo respecto de la amplitud de paso'),('stop_maximum','Máximo módulo en rechazo'),('margin','Menor margen frente a los límites')]:
            if row[key] is not None:measurements.append((label,number(row[key])))
        precision=row.get('coefficient_precision')
        if precision is not None:
            measurements.extend([
                ('Formato de comparación',precision['format']+' · empate al par'),
                ('Variación máxima de |H| por cuantización',number(precision['absolute_magnitude_change'])),
                ('Coeficientes saturados',str(precision['saturated'])),
                ('Tolerancias con coeficientes cuantizados','Cumple' if precision['meets_specification'] else 'Fuera de tolerancias'),
                ('Multiplicaciones directas por muestra',str(row['estimated_multiplications'])),
            ])
        sections.append(Section(row['name'],rows=measurements))
        if row['metrics']:
            for category,title in [('passing','Paso'),('stopping','Rechazo')]:
                for i,band in enumerate(row['metrics'][category],1):
                    sections.append(Section(row['name']+' · '+title+' '+str(i),rows=[
                        ('Mínimo |H|',number(band['minimum'])),('En ω',number(band['minimum_at'])+' rad/muestra'),
                        ('Máximo |H|',number(band['maximum'])),('En ω',number(band['maximum_at'])+' rad/muestra')]))
        else:sections.append(Section('Detalle',paragraphs=[row['report']]))
    return Summary('Comparación de métodos FIR' if data['mode']=='methods' else 'Comparación FIR por ventanas',sections)


def compare_methods(wp,ws,dp,ds,length,*,amplitudes=(1,),units='absolute',fractional_bits=14):
    from math import pi
    from .amplitude_design import design,evaluate_spec,limits
    from .band_extrema import intervals
    from .course_tools import bands
    from .dsp_application import design_fir
    from .fir_band_design import FIRBand,FIRBandDesignRequest
    from .precision import Encoding,quantize_coefficients
    import numpy as np

    wp,ws,kind=bands(wp,ws)
    target,low,high,rejection=limits(kind,amplitudes,dp,ds,units)
    if type(length) is not int or length<3 or length%2==0:
        raise ValueError('La comparación de tres métodos requiere una longitud impar.')
    if type(fractional_bits) is not int or not 0<=fractional_bits<=32:
        raise ValueError('La comparación admite entre 0 y 32 bits fraccionarios.')
    encoding=Encoding('fixed',2,fractional_bits,'nearest_even')
    spec={'kind':kind,'wp':wp.tolist(),'ws':ws.tolist(),'amplitudes':target.tolist(),
          'pass_lower':low.tolist(),'pass_upper_bands':high.tolist(),'stop_upper':rejection,
          'tolerance_units':units,'dp':dp,'ds':ds}
    passing,stopping=intervals(wp,ws,kind,pi)
    deviations=[float(min(amplitude-lower,upper-amplitude)) for amplitude,lower,upper in zip(target,low,high,strict=True)]
    if any(value<=0 for value in deviations):
        raise ValueError('La diferencia entre los límites y el objetivo queda por debajo de la resolución numérica.')
    weights=[1/value for value in deviations]
    weights.append(1/rejection)
    base=min(weights)
    design_bands=[FIRBand(float(a),float(b),float(amplitude),float(weight/base))
                  for (a,b),amplitude,weight in zip(passing,target,weights[:-1],strict=True)]
    design_bands.extend(FIRBand(float(a),float(b),0.,float(weights[-1]/base)) for a,b in stopping)
    specification=tuple(sorted(design_bands,key=lambda band:band.start))
    systems,rows=[],[]
    for method,title in [('kaiser','Kaiser'),('equiripple','Equiripple'),('least_squares','Mínimos cuadrados')]:
        checkpoint()
        begin=perf_counter()
        try:
            if method=='kaiser':
                kaiser=design(wp,ws,dp,ds,method,amplitudes=amplitudes,units=units,fixed_length=length)
                system=kaiser['systems'][0]
                beta=kaiser['fir_metadata']['beta']
            else:
                system=design_fir(FIRBandDesignRequest(method,length,specification)).transfer
                beta=None
            met,report,metrics=evaluate_spec(system,spec,return_metrics=True)
            if metrics is None:raise ValueError(report)
            passing,stopping=metrics['passing'],metrics['stopping']
            deviations=[max(abs(band['minimum']-goal),abs(band['maximum']-goal))
                        for band,goal in zip(passing,target,strict=True)]
            stop=max(band['maximum'] for band in stopping)
            margin=min([band['minimum']-lower for band,lower in zip(passing,low,strict=True)]+
                       [upper-band['maximum'] for band,upper in zip(passing,high,strict=True)]+[rejection-stop])
            quantized=quantize_coefficients(system,encoding)
            delta=float(np.max(abs(abs(quantized['stored_response'])-abs(quantized['original_response']))))
            quantized_pass,evaluation=evaluate_spec(quantized['system'],spec)
            system.name=f'{title} · L={length}'
            row=dict(window=method,name=title,system_index=len(systems),length=length,order=length-1,fir_type='I',
                     delay=(length-1)/2,beta=beta,pass_deviation=max(deviations),stop_maximum=stop,margin=float(margin),
                     met=bool(met),metrics=metrics,report=report,error=None,estimated_multiplications=length,
                     coefficient_precision={'format':encoding.name,'fractional_bits':fractional_bits,
                                            'absolute_magnitude_change':delta,'saturated':quantized['metrics']['saturated'],
                                            'meets_specification':bool(quantized_pass),'report':evaluation})
            systems.append(system)
        except ValueError as exc:
            row=dict(window=method,name=title,system_index=None,length=None,order=None,fir_type=None,delay=None,beta=None,
                     pass_deviation=None,stop_maximum=None,margin=None,met=False,metrics=None,report='',error=str(exc))
        row['seconds']=perf_counter()-begin
        rows.append(row)
    transition_widths=[right.start-left.stop for left,right in zip(specification,specification[1:])
                       if right.start>left.stop]
    data=dict(mode='methods',length=length,rows=rows,transition_widths_rad_per_sample=transition_widths,
              scope='Los métodos usan la misma longitud, bandas y amplitudes. Equiripple y mínimos cuadrados ponderan según las tolerancias.')
    summary=comparison_summary(data)
    return dict(systems=systems,signals=[],comparison=True,fir_comparison=data,specifications=spec,
                specification_met=all(row['met'] for row in rows),fir_summary=summary,report=summary.plain_text())


def export_csv(data,path):
    columns=['Método' if data['mode']=='methods' else 'Ventana','L','M','Tipo FIR','Retardo (muestras)','Beta Kaiser','Desvío máximo paso (amplitud)','Máximo rechazo (amplitud)','Margen mínimo (amplitud)','Tiempo (s)','Cumple','Observación']
    with open(path,'w',newline='',encoding='utf-8-sig') as target:
        writer=csv.writer(target,delimiter=';');writer.writerow(columns)
        for r in data['rows']:
            writer.writerow([r['name'],r['length'],r['order'],r['fir_type'],r['delay'],r['beta'],r['pass_deviation'],r['stop_maximum'],r['margin'],r['seconds'],'Sí' if r['met'] else 'No',r['error'] or 'Evaluación numérica por bandas'])
