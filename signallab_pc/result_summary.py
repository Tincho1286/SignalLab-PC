"""Readable scientific summaries, separate from stored values and provenance."""
from dataclasses import dataclass,field,is_dataclass,asdict
from .model import Signal

@dataclass
class Formula:
    expression:str
    text:str
    lines:list=field(default_factory=list)
    numeric:bool=False
@dataclass
class Section:
    title:str
    paragraphs:list=field(default_factory=list)
    rows:list=field(default_factory=list)
    formulas:list=field(default_factory=list)
@dataclass
class Summary:
    title:str
    sections:list
    def plain_text(self):
        blocks=[self.title]
        for section in self.sections:
            if section.title:blocks.append(section.title)
            blocks.extend(str(value) for value in section.paragraphs)
            blocks.extend(str(key)+': '+str(value) for key,value in section.rows)
            blocks.extend(formula.text for formula in section.formulas)
        return '\n\n'.join(blocks)

def number(value):
    if isinstance(value,int):return str(value)
    z=complex(value)
    if not z.imag:return format(z.real,'.12g')
    if not z.real:return format(z.imag,'.12g')+'i'
    return format(z.real,'.12g')+(' + ' if z.imag>=0 else ' − ')+format(abs(z.imag),'.12g')+'i'


def sampled_values_section(signal):
    """Preview computed ordinates without building the full table in the report."""
    count=min(signal.values.size,12)
    from .uniform_axis import sample_coordinate
    label=('Coeficientes' if signal.data_kind in ('harmonics','dft_bins') else
           'Muestras' if signal.data_kind=='temporal' else 'Valores evaluados')
    symbol={'n':'n','k':'k','bin k':'k','s':'t','rad/s':'Ω','rad/muestra':'ω','Hz':'f'}.get(signal.units,'Eje')
    rows=[(f'{symbol} = {number(sample_coordinate(signal,index))}',number(complex(signal.values[index])))
          for index in range(count)]
    if count<signal.values.size:
        return Section(label,rows=rows,paragraphs=[
            f'Primeros {count} de {signal.values.size} valores. Abrí Valores para consultar la tabla completa.'])
    return Section(label,rows=rows)


def interval_text(bounds):
    if bounds is None or any(value is None for value in bounds):
        return 'Indeterminado'
    return '['+', '.join(number(value) for value in bounds)+']'


def campaign_summary(report, *, directory=None):
    status={'incomplete':'Campaña interrumpida','max_replicas':'Se completaron todas las réplicas',
            'target_precision':'Se alcanzó el semiancho objetivo'}
    rows=[('Estado',status[report['status']]),('Réplicas verificadas',str(report['replicas'])),
          ('Semilla maestra',str(report['specification']['seed']))]
    if directory is not None:
        rows.append(('Carpeta',str(directory)))
    sections=[Section('Campaña',rows=rows,paragraphs=[report['scope']])]
    context=report['specification'].get('scientific_context')
    if isinstance(context,str) and len(context)<=65536:
        import json
        try:
            model=json.loads(context)
        except ValueError:
            model=None
        if isinstance(model,dict) and model.get('operation')=='fir_gaussian_marginal':
            keys=('output_mean','output_std','empirical_psd_power')
            if all(type(model.get(key)) in (int,float) for key in keys) and isinstance(model.get('scope'),str):
                sections.append(Section('Marginal del proceso filtrado',rows=[
                    ('Media del modelo',number(model['output_mean'])),
                    ('Desviación del modelo',number(model['output_std'])),
                    ('Integral de la PSD observada',number(model['empirical_psd_power'])),
                    *([('Unidad de amplitud',model['amplitude_units'])] if model.get('amplitude_units') else []),
                ],paragraphs=[model['scope']]))
    for row in report['summaries']:
        entries=[('Estimación',number(row['value'])),('Intervalo',interval_text(row['interval']))]
        if row['theory']['value'] is not None:
            entries.append(('Referencia del modelo',number(row['theory']['value'])))
        if 'successes' in row:
            entries.append(('Eventos observados',f"{row['successes']} de {row['trials']} · "+row['evidence']))
        sections.append(Section(row['scenario'],rows=entries))
    for row in report['differences']:
        sections.append(Section(row['second']+' − '+row['first'],rows=[
            ('Diferencia estimada',number(row['value']) if row['value'] is not None else 'Fuera de rango'),
            ('Intervalo para la diferencia',interval_text(row['interval'])),
        ],paragraphs=[row['pairing']]))
    return Summary('Simulación de Monte Carlo',sections)


def bootstrap_summary(result):
    return Summary('Incertidumbre por bootstrap',[Section('Remuestreo',rows=[
        ('Estimación',number(result['estimate'])),('Intervalo percentil',interval_text(result['interval'])),
        ('Error estándar bootstrap',number(result['standard_error'])),
        ('Sesgo observado en réplicas',number(result['replicate_bias'])),
        ('Longitud de bloque',str(result['block_length'])),('Semilla',str(result['seed'])),
        *([('Unidad del estadístico',result['metric_units'])] if 'metric_units' in result else []),
    ],paragraphs=[result['scope']])])


def distribution_fit_summary(result):
    from .probability import FAMILIES
    model=result['estimated_distribution']
    chart=FAMILIES[model['family']]
    labels={'mean':'Media','std':'Desviación estándar','p':'Probabilidad de éxito','rate':'Tasa de recuentos',
            'trials':'Cantidad de ensayos','scale':'Escala','shape':'Forma','low':'Límite inferior',
            'high':'Límite superior','alpha':'Forma α','beta':'Forma β','location':'Ubicación',
            'log_mean':'Media del logaritmo','log_std':'Desviación del logaritmo'}
    component={'real':'Parte real','imag':'Parte imaginaria','magnitude':'Módulo','phase':'Fase (rad)'}
    rows=[('Estimador',{'ml':'Máxima verosimilitud','moments':'Método de los momentos'}[result['estimator']]),
          ('Observaciones',result['sample_counts'][0]),('Componente',component[result['component']])]
    if result.get('amplitude_units'):
        rows.append(('Unidad de entrada',result['amplitude_units']))
    rows.extend((labels.get(key,key),number(value)) for key,value in model['parameters'].items())
    sections=[Section(chart.label,rows=rows,paragraphs=[result['scope']])]
    if 'confidence_intervals' in result:
        intervals=result['confidence_intervals']
        rows=[(labels.get(key,key),interval_text([bound['value'] for bound in values]))
              for key,values in intervals['parameters'].items()]
        sections.append(Section(f"Intervalos bilaterales ({100*intervals['level']:g} %)",rows=rows,
                                paragraphs=[intervals['method']]))
    return Summary('Ajuste de distribución',sections)


def project_campaign_summary(value):
    report=value['report']
    point=value['checkpoint']
    if value['kind']=='monte_carlo':
        summary=campaign_summary(report)
    else:
        summary=Summary('Barrido de comunicaciones',[Section('Campaña',rows=[
            ('Estado','Completa' if value['complete'] else 'Interrumpida'),
            ('Corridas verificadas',f"{point['completed']} de {value['planned']}"),
        ],paragraphs=[report['scope']])])
        for group in report['summaries']:
            title=' · '.join(str(name)+' = '+number(setting) for name,setting in group['parameters'].items())
            rows=[]
            for name,metric in group['measurements'].items():
                mean,interval=metric['mean'],metric['confidence']
                units=' %' if name=='evm' else ''
                rows.append((name.upper(),(number(mean)+units if mean is not None else 'Sin medición')+
                             f" · {metric['valid']} válidas"))
                if interval is not None:
                    rows.append(('Intervalo de '+name.upper(),interval_text((interval['lower'],interval['upper']))+units))
            summary.sections.append(Section(title,rows=rows))
    summary.sections.append(Section('Punto de control',rows=[
        ('SHA-256 de configuración',point['definition_sha256']),('SHA-256 de corridas verificadas',point['prefix_sha256']),
    ]))
    return summary

OPERATIONS={
 'window_generation':'Generar ventana',
 'generate':'Crear una señal','measures':'Energía, potencia y RMS','shift':'Desplazar una secuencia','time_shift':'Desplazar una secuencia','reverse':'Invertir una secuencia','time_reversal':'Invertir una secuencia','scale':'Escalar amplitud','sum':'Suma de señales','parity':'Partes par e impar','even_odd_decomposition':'Partes par e impar','convolve':'Convolución lineal','linear_convolution':'Convolución lineal','circular':'Convolución circular','circular_convolution':'Convolución circular','correlate':'Correlación lineal','linear_cross_correlation':'Correlación lineal','correlation':'Correlación','continuous_convolve':'Convolución continua','continuous_convolution':'Convolución continua','continuous_correlation':'Correlación continua','continuous_time_transform':'Transformación temporal continua','dft':'DFT','DFT':'DFT','idft':'DFT inversa','IDFT':'DFT inversa',
 'dtft_expression':'DTFT algebraica','fourier_angular':'Fourier continua algebraica','inverse_fourier_angular':'Fourier inversa algebraica','inverse_dtft_expression':'DTFT inversa algebraica',
 'laplace':'Laplace directa','inverse_laplace':'Laplace inversa','z_expression':'Transformada Z','z_finite':'Transformada Z finita','z_inverse_expression':'Z inversa con región de convergencia','system_analysis':'Análisis de sistema','system_formula':'Definición de sistema','ode':'Ecuación diferencial'}
def operation_label(value):return OPERATIONS.get(str(value),str(value))

def measurement_summary(value,source=None):
    from .operations import measure_text
    data=asdict(value) if is_dataclass(value) else value
    if not isinstance(data,dict) or not {'energy','average_power','rms','sample_count'}<=data.keys():return None
    count=int(data['sample_count']);continuous=data.get('domain')=='continuous';rows=[('Puntos del registro N' if continuous else 'Muestras N',str(count))]
    if continuous:
        start,stop=data['interval'];unit=data.get('axis_units','s');duration=data.get('duration') if data.get('duration') is not None else stop-start;rows.extend([('Intervalo temporal',number(start)+' a '+number(stop)+' '+unit),('Duración T',number(duration)+' '+unit)])
        formulas=[Formula('E = Integral(abs(x(t))^2,(t,a,a+T))','E = ∫ desde a hasta a+T de |x(t)|² dt'),Formula('P = E/T','P = E / T'),Formula('R = sqrt(P)','R = √P')]
        interpretation='La integración usa una interpolación lineal entre los puntos del registro.'
    else:
        if source is not None:rows.append(('Índices del registro',str(source.origin)+' a '+str(source.origin+count-1)))
        formulas=[Formula('E = Sum(abs(x[n])^2,(n,a,a+N-1))','E = Σ desde n=a hasta a+N−1 de |x[n]|²'),Formula('P = E/N','P = E / N'),Formula('R = sqrt(P)','R = √P')]
        interpretation='La suma incluye las muestras del intervalo indicado.'
    return Summary('Energía, potencia y RMS del registro',[
        Section('Resultados',rows=[
            ('Energía E', measure_text(data['energy'], data.get('energy_status'))),
            ('Potencia media del registro P', measure_text(data['average_power'], data.get('power_status'))),
            ('RMS R', measure_text(data['rms'], data.get('rms_status'))),
        ]),
        Section('Definición',rows=rows,formulas=formulas),
        Section('Alcance',paragraphs=[interpretation+' La potencia media corresponde al registro observado.'])])

def signal_record_rows(signal):
    from .uniform_axis import sample_coordinate
    meta = signal.metadata
    count = signal.values.size
    last = sample_coordinate(signal, count - 1)
    if signal.domain == 'discrete':
        coefficient = signal.units in ('k', 'bin k') or meta.get('operation') in ('DFT', 'discrete_fourier_series', 'continuous_fourier_series')
        domain = 'Coeficientes de índice entero k' if coefficient else 'Secuencia discreta x[n]'
        axis = 'Índices k' if coefficient else 'Índices n'
        unit = ''
    else:
        domain = 'Registro de una señal continua' if signal.domain == 'continuous' else 'Respuesta o espectro en frecuencia'
        axis = 'Intervalo temporal' if signal.domain == 'continuous' else 'Intervalo de frecuencia'
        unit = ' ' + signal.units
    rows = [('Dominio', domain), ('Valores almacenados', str(count)),
            (axis, number(signal.origin) + ' a ' + number(last) + unit)]
    if signal.domain != 'discrete':
        rows.append(('Separación entre puntos', number(signal.step) + unit))
    if 'N' in meta:
        rows.append(('Longitud N', str(meta['N'])))
    elif 'nfft' in meta:
        rows.append(('Puntos de DFT N', str(meta['nfft'])))
    if 'sample_rate_hz' in meta:
        rows.append(('Tasa de muestreo Fs', number(meta['sample_rate_hz']) + ' muestras/s'))
    if 'time_start_s' in meta:
        rows.append(('Tiempo de la primera muestra', number(meta['time_start_s']) + ' s'))
    if 'time_reference' in meta:
        rows.append(('Referencia del eje temporal', meta['time_reference']))
    return rows


def signal_summary(value,operation=None):
    signals=value if isinstance(value,tuple) else (value,)
    if not signals or not all(isinstance(signal,Signal) for signal in signals):return None
    sections=[]
    for signal in signals:
        meta=signal.metadata
        op=meta.get('operation','')
        transformed=signal.full_definition and op in ('time_shift','time_reversal','scale','even_odd_decomposition','continuous_time_transform')
        if transformed:
            component=meta.get('component','impar' if signal.name.endswith('impar') else 'par')
            section_title='Definición de la parte '+component if op=='even_odd_decomposition' else 'Definición de la señal transformada'
            symbol=('p' if component=='par' else 'q') if op=='even_odd_decomposition' else 'y'
            lhs=symbol+'[n]' if signal.domain=='discrete' else symbol+'(t)'
            equation=lhs+' = '+signal.full_definition
            sections.append(Section(section_title,paragraphs=['La fórmula describe la señal en todo su eje; el gráfico muestra la ventana evaluada.'],formulas=[Formula(equation,equation)]))
        from .finite_formula import sections as calculated_sections
        calculated=calculated_sections(signal)
        sections.extend(calculated)
        sections.append(Section(signal.name,rows=signal_record_rows(signal)))
        if signal.data_kind in ('harmonics','dft_bins') or op in ('DTFT','CTFT_rectangle','ICTFT','IDFT'):
            sections.append(sampled_values_section(signal))
        from .temporal_formula import sections as temporal_sections
        if not calculated:
            sections.extend(temporal_sections(signal))
        if signal.expression and signal.expression!='lista ingresada' and not transformed:
            sections.append(Section('Expresión de origen',formulas=[Formula(signal.expression,signal.expression)]))
        reading=[];formulas=[]
        if op=='DFT':
            from .fourier_phase import dft_reference

            reference = dft_reference(signal)
            if reference == 'sample_indices':
                formulas=[Formula('X[k] = Sum(v[m]*exp(-2*pi*i*k*(n0+m)/N),(m,0,N-1))','X[k] = Σ desde m=0 hasta N−1 de v[m]·exp(−j2πk(n₀+m)/N)')]
                reading=['La fase sigue los índices n de la señal. La primera muestra tiene índice n₀.']
            elif reference == 'record_offset':
                formulas=[Formula('X[k] = Sum(v[m]*exp(-2*pi*i*k*m/N),(m,0,N-1))','X[k] = Σ desde m=0 hasta N−1 de v[m]·exp(−j2πkm/N)')]
                reading=['La fase toma la primera muestra como m=0.']
            else:
                reading=['La referencia de fase guardada no es válida.']
            if 'input_origin' in meta or 'source_origin' in meta:
                reading.append(f"Índice inicial de la entrada n₀ = {meta.get('input_origin', meta.get('source_origin'))}.")
            if meta.get('dft_order')=='centered':
                reading.append('Los bins se ordenan en el intervalo −π ≤ ω < π, con ω = 2πk/N.')
        elif op=='IDFT':
            if meta.get('input_dft_phase_reference')=='sample_indices':
                formulas=[Formula('x[n_s+m] = Sum(X[k]*exp(2*pi*i*k*(n0+m)/N),(k,0,N-1))/N','x[nₛ+m] = (1/N)·Σ desde k=0 hasta N−1 de X[k]·exp(j2πk(n₀+m)/N)')]
                reading=[f"El eje de salida empieza en nₛ = {signal.origin}."]
                if 'original_origin' in meta:
                    reading.insert(0, f"La inversa corrige la fase de entrada con n₀ = {meta['original_origin']}.")
            else:
                formulas=[Formula('x[n0+m] = Sum(X[k]*exp(2*pi*i*k*m/N),(k,0,N-1))/N','x[n₀+m] = (1/N)·Σ desde k=0 hasta N−1 de X[k]·exp(j2πkm/N)')]
        elif op=='linear_convolution':
            formulas=[Formula('y[n] = Sum(x[m]*h[n-m],(m,-oo,oo))','y[n] = Σ sobre m de x[m]·h[n−m]')]
            reading=['Las entradas se extienden con ceros antes y después de sus registros.']
        elif op=='circular_convolution':reading=['El resultado representa un período de la convolución circular.']
        elif op=='signal_taper':reading=[meta['scope']]
        elif op in ('linear_cross_correlation','correlation'):
            reading=['El eje indica el retardo en muestras según el orden de las entradas.']
        elif op=='continuous_convolution':reading=['La aproximación usa tramos lineales para la parte regular de cada entrada.']
        elif op=='continuous_correlation':reading=['El eje indica el retardo en segundos según el orden de las entradas.']
        elif op=='sampling':reading=['El tiempo de cada muestra sigue t = t₀ + (n−n₀)/Fs.']
        elif op=='resample_rational':
            rows=[('Multiplicador L',str(meta['up'])),('Divisor M',str(meta['down'])),('Fs de entrada',number(meta['input_rate_hz'])+' muestras/s'),('Coeficientes del filtro',str(meta['filter_taps']))]
            sections.append(Section('Conversión de tasa',rows=rows))
        elif op=='even_odd_decomposition':
            if signal.domain=='continuous':
                formulas=[Formula('p(t) = (x(t)+x(-t))/2','Parte par: p(t) = (x(t)+x(−t))/2'),Formula('q(t) = (x(t)-x(-t))/2','Parte impar: q(t) = (x(t)−x(−t))/2')]
            else:
                formulas=[Formula('p[n] = (x[n]+x[-n])/2','Parte par: p[n] = (x[n]+x[−n])/2'),Formula('q[n] = (x[n]-x[-n])/2','Parte impar: q[n] = (x[n]−x[−n])/2')]
            reading=[meta.get('scope','La suma de las partes recupera la señal dentro del intervalo de cálculo.')]
        if reading or formulas:sections.append(Section('Cómo leer el resultado',paragraphs=reading,formulas=formulas))
        from .inverse_fourier_report import numeric_section,stored_model
        inverse=stored_model(signal)
        if inverse:
            sections.append(numeric_section(inverse,'h' if op=='frequency_filter_impulse' else 'x'))
        from .distributions import dirac_terms
        terms=dirac_terms(signal)
        if terms:
            rows=[('Posición '+('ω' if signal.domain=='frequency' else 't')+' = '+number(t)+' '+signal.units,'Peso '+number(w)) for t,w in terms[:12]]
            visible='Se muestran los primeros 12.' if len(terms)>12 else ''
            sections.append(Section('Impulsos ideales',rows=rows,paragraphs=[f'La señal incluye {len(terms)} impulsos registrados por separado. {visible}'.strip()]))
        if meta.get('excluded_dirac_positions'):sections.append(Section('Intervalo observado',paragraphs=[str(len(meta['excluded_dirac_positions']))+' posiciones Dirac quedaron fuera del intervalo elegido y no forman parte de este registro. Ampliá el intervalo para incluirlas.']))
    sections.append(Section('Lectura y exportación',paragraphs=['Los valores completos están en Valores y en la exportación de la señal. Los índices enteros se muestran completos; las demás coordenadas se presentan con hasta 12 cifras significativas y sus unidades.']))
    return Summary(operation_label(operation) if operation else 'Resumen del resultado',sections)

def link_summary(value):
    operation=value.get('operation')
    conditions=value.get('conditions',[])
    if operation=='rf_flat_link' and {'adaptation','link_budget'}<=value.keys():
        match,budget=value['adaptation'],value['link_budget']
        return Summary('Presupuesto de enlace desde red RF',[
            Section('Adaptación en transmisión',rows=[
                ('Portadora (Hz)',number(match['carrier_hz'])),
                ('Banda comprobada (Hz)',interval_text(match['band_hz'])),
                ('Ganancia de potencia entregada (dB)',number(match['power_gain_db'])),
                ('Variación compleja relativa máxima',number(match['maximum_relative_variation'])),
                ('Reflexión de entrada en la portadora',number(complex(*match['center_input_reflection']))),
            ]),
            Section('Entrada del receptor',rows=[
                ('Potencia recibida (dBm)',number(budget['received_at_antenna_dbm'])),
                ('Densidad de ruido (dBm/Hz)',number(budget['noise']['input_density_dbm_per_hz'])),
                ('Margen de enlace (dB)',number(budget['margin_db'])),
            ]),
            Section('Condiciones del modelo',paragraphs=conditions),
        ])
    if operation=='rf_baseband_calibration' and {'bit_rate_bps','formula','eb_n0_db'}<=value.keys():
        return Summary('Equivalente complejo de banda base',[
            Section('Canal AWGN',rows=[('Tasa bruta (bit/s)',number(value['bit_rate_bps'])),
                                      ('Eb/N₀ (dB)',number(value['eb_n0_db']))],
                    paragraphs=[value['formula']]),
            Section('Condiciones del modelo',paragraphs=conditions),
        ])
    if operation=='communications_comparison' and {'metrics','comparison_basis'}<=value.keys():
        metrics=value['metrics']
        before,after,delta=(metrics[key] for key in ('baseline','variant','difference'))
        return Summary('Comparación de calidad del enlace',[
            Section('Referencia A → variante B',rows=[
                (name.upper(),f'{number(before[name])}{unit} → {number(after[name])}{unit} · Δ {number(delta[name])}'
                 + (' pp' if name=='evm' else ''))
                for name,unit in (('ber',''),('ser',''),('evm',' %'))
            ]), Section('Alcance',paragraphs=conditions)
        ])
    if value.get('format')=='signallab-communications' and value.get('kind')=='experiment':
        report=value.get('report',{})
        spec=report.get('specification',{})
        if not {'symbol_rate_hz','bit_count'}<=spec.keys():
            return None
        sections=[Section('Transmisión',rows=[('Bits',spec['bit_count']),
                                             ('Reloj (símbolos/s)',number(spec['symbol_rate_hz']))])]
        channel=report.get('channel')
        if isinstance(channel,dict) and channel.get('eb_n0_db') is not None:
            sections.append(Section('Canal AWGN',rows=[('Eb/N₀ (dB)',number(channel['eb_n0_db']))]))
        metrics=report.get('metrics')
        if isinstance(metrics,dict):
            sections.append(Section('Calidad medida',rows=[
                *[(key.upper(),f"{metrics[key]['errors']} / {metrics[key]['evaluated']}") for key in ('ber','ser')],
                ('EVM',number(metrics['evm']['percent'])+' %' if metrics['evm']['percent'] is not None else 'Sin medición'),
            ]))
        else:
            sections.append(Section('Recepción',paragraphs=['El experimento no produjo decisiones válidas.']))
        return Summary('Experimento de comunicaciones',sections)
    return None


def fixed_filter_summary(document):
    from .fixed_filter import STRUCTURE_LABELS
    request=document['request']
    cycle=document['cycle']
    if cycle and cycle['nonzero_state']:
        cycle_text=f"Ciclo confirmado de {cycle['period']} muestras con entrada nula desde n={cycle['zero_input_since']}."
    elif cycle:
        cycle_text='Los estados llegaron a cero con entrada nula.'
    else:
        cycle_text='El registro calculado no contiene una repetición de estado con entrada nula.'
    rows=[('Estructura',STRUCTURE_LABELS[request['structure']]),('Muestras',len(document['output_codes'])),
          ('Estados',len(document['state_names']))]
    for name,title in (('total_error','Error total respecto del original'),
                       ('arithmetic_error','Error de la aritmética en punto fijo')):
        metric=document[name]
        if metric['compared']:
            rms=number(metric['rms_error_over_scale'])
            rows.append((title,f"RMS/S {rms} · S = {number(metric['scale'])} · {metric['compared']} muestras"))
        else:
            rows.append((title,'Sin referencias finitas'))
    sections=[Section('Realización',rows=rows,paragraphs=[cycle_text]),
              Section('Conversión de coeficientes',paragraphs=[
                  'La estabilidad corresponde a los polos de cada sección lineal. El ciclo se mide con los cuantizadores activos.'],
                  rows=[(f"Sección {row['section']}",row['original_stability']+' → '+row['quantized_stability'])
                        for row in document['linearized']['sections']])]
    translated={'input':'Entrada','coefficient':'Coeficiente','product':'Producto','accumulator':'Acumulador',
                'state':'Estado','output':'Salida'}
    affected=[row for row in document['conversions'] if row['overflows']]
    sections.append(Section('Desbordes',rows=[
        (f"S{row['section']} · {translated[row['boundary']]} {row['label']}".rstrip(),
         f"{row['overflows']}"+(f" · primero en n={row['first_overflow']}" if row['first_overflow'] is not None else ' · al inicializar'))
        for row in affected],paragraphs=[] if affected else ['Ningún desborde en el registro calculado.']))
    return Summary('Realización en punto fijo',sections)


def calculation_summary(value):
    if isinstance(value,dict) and value.get('format')=='sigmf':
        from .sigmf_storage import is_sigmf_reference
        if is_sigmf_reference(value):
            return Summary('Referencia SigMF',[Section('Grabación externa verificada',rows=[
                ('Nombre del archivo',value['path_hint']),('Muestras',value['samples']),
                ('Tasa de muestreo (Hz)',value['sample_rate_hz']),('SHA-512 declarado','Sí' if value['hash_declared'] else 'No (calculado por SignalLab)'),
                ('Huella del dataset',value['dataset_sha512']),('Huella de metadatos',value['metadata_sha256'])],
                paragraphs=['Para recuperar muestras, seleccioná el archivo en Recepción SDR. Se verifica la referencia antes de leer; al abrir un proyecto no se accede automáticamente al archivo.'])])
    if isinstance(value,dict) and value.get('kind')=='fixed-filter':
        try:
            return fixed_filter_summary(value)
        except (KeyError,TypeError,ValueError):
            pass
    if isinstance(value,dict):
        try:
            link=link_summary(value)
        except (KeyError,TypeError,ValueError):
            link=None
        if link is not None:return link
    if isinstance(value,dict) and value.get('operation')=='result_comparison':
        from .comparison_core import summary
        return summary(value)
    if isinstance(value,dict) and value.get('operation')=='monte_carlo' and {
            'specification','status','replicas','scope','summaries','differences'}<=value.keys():
        return campaign_summary(value)
    if isinstance(value,dict) and value.get('operation') in ('bootstrap','distribution_fit'):
        formatter=bootstrap_summary if value['operation']=='bootstrap' else distribution_fit_summary
        try:
            return formatter(value)
        except (KeyError,TypeError,ValueError):
            pass
    if isinstance(value,dict) and value.get('operation')=='project_campaign' and {
            'kind','checkpoint','planned','complete','report'}<=value.keys():
        return project_campaign_summary(value)
    if isinstance(value,dict) and value.get('request',{}).get('operation')=='ode':
        from .equation_checks import ode_summary
        return ode_summary(value['request'],value['result'])
    if isinstance(value,dict) and {'frequency_hz','sample_rate_hz','signed_alias_hz'}<=value.keys():return alias_summary(value)
    measured=measurement_summary(value)
    if measured is not None:return measured
    if not isinstance(value,dict) or not isinstance(value.get('result'),dict):return None
    result=value['result'];request=value.get('request',{});sections=[]
    if request.get('operation') in {'laplace','inverse_laplace','z_expression','z_inverse_expression','z_finite'}:return transform_summary(request,result)
    if request.get('operation')=='signal_measures_expression':return expression_measure_summary(request,result)
    name=operation_label(request.get('operation',result.get('operation','Resultado algebraico')))
    expression=result.get('transfer',result.get('result'))
    if isinstance(expression,str):sections.append(Section('Expresión obtenida',formulas=[Formula(expression,expression)]))
    for index,branch in enumerate(result.get('branches',[])):
        if isinstance(branch,dict):sections.append(Section('Rama '+str(index+1),rows=[('Condición',branch.get('condition','No indicada'))],formulas=[Formula(branch['expression'],branch['expression'])] if isinstance(branch.get('expression'),str) else []))
    labels={'convergence':'Convergencia','condition':'Condición','scope':'Alcance','roc':'Región de convergencia','roc_finite_plane':'ROC en el plano finito','causal_impulse':'Respuesta al impulso causal','Y(s)':'Salida Y(s)','parameters':'Parámetros por asignar','factored':'Forma factorizada'}
    rows=[]
    for key,label in labels.items():
        if key in result:rows.append((label,', '.join(map(str,result[key])) if isinstance(result[key],list) else str(result[key])))
    if rows:sections.append(Section('Condiciones e interpretación',rows=rows))
    if request.get('input_conditions'):sections.append(Section('Condiciones de la expresión de entrada',paragraphs=request['input_conditions']))
    if result.get('evaluated') is False:sections.insert(0,Section('Estado del cálculo',paragraphs=['El motor conserva términos sin resolver. El resultado no se presenta como una solución completamente evaluada.']))
    return Summary(name,sections) if sections else None

def transfer_summary(value):
    from .filters import Transfer
    if not isinstance(value,Transfer):return None
    digital=value.domain=='digital'
    rows=[('Dominio','Discreto · H(z)' if digital else 'Continuo · H(s)'),('Numerador b',', '.join(number(v) for v in value.b)),('Denominador a',', '.join(number(v) for v in value.a))]
    if value.sample_period_s is not None:rows.append(('Período físico T (s)',number(value.sample_period_s)))
    if value.sos is not None:rows.append(('Realización','Cascada de '+str(len(value.sos))+' secciones de segundo orden'))
    if value.advance:rows.append(('Avance temporal conservado',str(value.advance)+' muestras; H(z)=z^('+str(value.advance)+') B(z^(-1))/A(z^(-1))'))
    if digital and value.roc is not None:
        mode=value.roc['mode'];rows.append(('ROC registrada',{'right':'Exterior a los polos no cancelados','left':'Interior a los polos no cancelados','radius':'Anillo que contiene r='+str(value.roc.get('radius',''))}[mode]))
    sections=[Section('Definición',rows=rows)]
    from .phase_summary import transfer_formula
    formula,compact=transfer_formula(value)
    sections.append(Section('Función de transferencia',formulas=[formula],paragraphs=['La suma finita usa los coeficientes b[k] y a[k] indicados, sin omitir términos.'] if compact else []))
    from .system_conditions import section
    sections.insert(0,section(value))
    return Summary(value.name,sections)

def alias_summary(value):
    import math
    fs=value['sample_rate_hz'];original=value.get('frequency_rad_s',2*math.pi*value['frequency_hz']);alias=value.get('signed_alias_rad_s',2*math.pi*value['signed_alias_hz']);nyquist=math.pi*fs
    sections=[Section('Frecuencias',rows=[('Tono Ω',number(original)+' rad/s'),('Tasa de muestreo Fs',number(fs)+' muestras/s'),('Límite de Nyquist π·Fs',number(nyquist)+' rad/s'),('Alias firmado Ωa',number(alias)+' rad/s'),('Equivalente angular discreto ωa',number(alias/fs)+' rad/muestra')])]
    reading='El tono cumple |Ω| < π·Fs.' if value['strict_nyquist'] else 'El tono no cumple la condición estricta |Ω| < π·Fs.'
    if value.get('alias_at_nyquist',abs(alias)==nyquist):reading+=' En el borde de Nyquist, la fase puede hacer desaparecer las muestras de un seno.'
    sections.append(Section('Condición de Nyquist',paragraphs=[reading]))
    sections.append(Section('Cómo se obtiene el alias',paragraphs=['Sumá o restá múltiplos de 2πFs hasta ubicar el tono en la banda principal [−πFs, πFs).'],
                            formulas=[Formula('Omega_a = Mod(Omega+pi*Fs,2*pi*Fs)-pi*Fs','Ωa = (Ω + πFs) módulo (2πFs) − πFs')]))
    return Summary('Nyquist y aliasing',sections)


def quantization_summary(result):
    first,last=result.signal.metadata['snr_rows_inclusive']
    if result.snr_db is None:
        snr='Indefinida con señal y error nulos'
    elif result.snr_db==float('inf'):
        snr='+∞ dB con error nulo'
    elif result.snr_db==-float('inf'):
        snr='−∞ dB con señal nula'
    else:
        snr=number(result.snr_db)+' dB'
    return Summary('Cuantización y ruido',[
        Section('Resultado',rows=[('SNR',snr),('Muestras saturadas',str(result.clipped_samples)),
                                  ('Niveles',str(result.levels)),('Paso Δ',format(result.step,'.17g')),
                                  ('Rango efectivo',f'{result.effective_min:.17g} a {result.effective_max:.17g}'),
                                  ('Filas incluidas en SNR',f'{first} a {last} · {result.selected_samples} muestras')]),
        Section('Interpretación',paragraphs=[
            'El gráfico, la tabla y las acciones de resultado incluyen la señal cuantizada y el error firmado, definido como valor cuantizado menos valor de entrada.',
            'La SNR compara la energía de la señal y la del error en las mismas filas. Incluye el error de saturación y conserva la componente media.'],
            formulas=[Formula('e(n) = x_q(n) - x(n)','e[n] = xq[n] − x[n]')])])


def transform_summary(request,result):
    op=request['operation'];inverse=op in ('inverse_laplace','z_inverse_expression');z=op.startswith('z_')
    title={'laplace':'Laplace directa','inverse_laplace':'Laplace inversa causal','z_expression':'Transformada Z directa','z_inverse_expression':'Transformada Z inversa','z_finite':'Z de una secuencia finita'}[op]
    if not z and request.get('interpretation')=='bilateral':title='Laplace inversa bilateral' if inverse else 'Laplace directa bilateral'
    lhs='x[n]' if inverse and z else 'x(t)' if inverse else 'X(z)' if z else 'X(s)'
    sections=[]
    if request.get('expression'):
        sections.append(Section('Definición de entrada',formulas=[Formula(request['expression'],request['expression'])]))
    if op=='z_expression':sections.append(Section('Soporte de x[n]',rows=[('Primer índice',str(request.get('lower','0'))),('Último índice',str(request.get('upper','oo')))],paragraphs=['Fuera del soporte indicado se considera x[n]=0. Los límites son inclusivos.']))
    elif op=='z_finite':sections.append(Section('Registro de entrada',rows=[('Primer índice',str(request['origin'])),('Muestras',str(len(request['samples'])))],paragraphs=['Se considera cero fuera del registro. Los decimales representan los valores almacenados.']))
    branches=result.get('branches',[])
    if result.get('convergence_empty'):
        sections.append(Section('Sin región abierta de convergencia',paragraphs=[('La suma bilateral' if z else 'La integral bilateral')+' exige condiciones incompatibles para las dos colas de la señal.']))
    elif result.get('evaluated') is False:
        sections.append(Section('Cálculo pendiente',paragraphs=['Quedaron términos sin resolver en la expresión.']))
    if result.get('boundary_dtft'):
        boundary='X(exp(i*w)) = '+result['boundary_dtft']
        sections.append(Section('Transformada de Fourier (DTFT)',paragraphs=['La DTFT existe aunque la transformada Z carece de una ROC abierta. Su período es 2π y en los saltos toma el promedio de los límites laterales.'],formulas=[Formula(boundary,boundary)]))
    elif result.get('boundary_fourier'):
        boundary='X(w) = '+result['boundary_fourier']
        sections.append(Section('Espectro de Fourier continuo',paragraphs=['La señal periódica tiene un espectro de líneas que podés reutilizar en Fourier inversa.'],formulas=[Formula(boundary,boundary)]))
    if branches:
        for i,branch in enumerate(branches):
            expression=lhs+' = '+branch['expression']
            sections.append(Section('Resultado condicionado' if len(branches)==1 else 'Resultado: rama '+str(i+1),rows=[('Válido cuando',branch['condition'])],formulas=[Formula(expression,expression)]))
    elif not (result.get('boundary_dtft') or result.get('boundary_fourier')):
        expression=lhs+' = '+result.get('display_result',result['result'])
        terms=result.get('display_terms',[]);lines=[]
        if len(terms)>1:lines=[lhs+' = '+terms[0],*[(term if term.startswith('-') else '+'+term) for term in terms[1:]]]
        heading=('Suma de definición' if z else 'Integral de definición') if result.get('convergence_empty') else 'Aproximación de la expresión' if result.get('display_numeric') else 'Expresión obtenida' if result.get('evaluated',True) else 'Expresión sin resolver'
        sections.append(Section(heading,formulas=[Formula(expression,expression,lines,numeric=bool(result.get('display_numeric')))]))
    rows=([('Estado del cálculo',result['calculation_status']['label'])] if result.get('calculation_status') else [])+[('Dominio','Discreto · índices n enteros' if z else 'Continuo · tiempo t'),('Interpretación','Transformada inversa con ROC' if inverse and z else 'Suma sobre el soporte indicado' if z else 'Bilateral' if request.get('interpretation')=='bilateral' else 'Unilateral / causal')]
    for key,label in [('convergence','Convergencia'),('condition','Condición adicional'),('roc','Región de convergencia'),('roc_finite_plane','ROC en el plano finito')]:
        if key in result and result[key]!='True':
            displayed=result[key]
            if key=='convergence' and result.get('convergence_abscissa')=='-oo':displayed='Todo el plano s finito'
            elif key=='convergence' and result.get('convergence_abscissa')=='oo':displayed='No se obtuvo un semiplano finito de convergencia'
            rows.append((label,displayed))
    if 'infinity_included' in result:rows.append(('Incluye z=∞','Sí' if result['infinity_included'] else 'No'))
    if result.get('parameters'):rows.append(('Parámetros por asignar',', '.join(result['parameters'])))
    if rows:sections.append(Section('Condiciones',rows=rows))
    paragraphs=[result['scope']] if result.get('scope') else []
    if op=='z_inverse_expression':
        values=result.get('numeric_samples')
        if result.get('sample_scope_notice'):paragraphs.append(result['sample_scope_notice'])
        if result.get('numeric_notice'):paragraphs.append(result['numeric_notice'])
        if values:paragraphs.append('La tabla y el gráfico muestran el intervalo elegido. La fórmula describe la secuencia completa.')
        elif result.get('parameters'):paragraphs.append('La expresión conserva parámetros. Asignales valores antes de obtener muestras numéricas.')
        elif not result.get('numeric_notice'):paragraphs.append('Se obtuvo la expresión sin generar un registro numérico. Activá Graficar un intervalo si querés consultar muestras.')
    if paragraphs:sections.append(Section('Cómo interpretarlo',paragraphs=paragraphs))
    return Summary(title,sections)


def expression_measure_summary(request,result):
    discrete=request.get('domain')=='discrete';mode=request.get('mode','global');lhs='x[n]' if discrete else 'x(t)'
    titles={'global':'Energía y potencia de toda la señal','interval':'Medidas de un intervalo','periodic':'Medidas de una señal periódica'}
    sections=[Section('Definición de la señal',formulas=[Formula(lhs+' = '+request['expression'],lhs+' = '+request['expression'])])]
    rows=[]
    if mode=='interval':rows=[('Desde',request['lower']),('Hasta',request['upper'])]
    if mode=='periodic':rows=[('Período en muestras' if discrete else 'Período (s)',request['period'])]
    sections.append(Section('Alcance',rows=rows,paragraphs=[result['scope']]))
    states={'finite':'Finito','divergent':'Divergente (+∞)','conditional':'Sujeto a parámetros o condiciones','unevaluated':'Pendiente de evaluación','convergent':'Finito, en forma de suma o integral','undetermined':'No determinado','undefined':'No definido'}
    quantities=[('Energía del intervalo' if mode=='interval' else 'Energía total','E',result['energy']),('Promedio cuadrático del intervalo' if mode=='interval' else 'Potencia media','P',result['mean_square']),('Valor eficaz','R',result['rms'])]
    if 'period_energy' in result:quantities.append(('Energía de un período','Ep',result['period_energy']))
    for title,symbol,data in quantities:
        rows=[('Estado',states.get(data['status'],data['status']))]
        if 'approximation' in data:rows.append(('Aproximación decimal',number(data['approximation'])))
        formula=symbol+' = '+data['exact'];sections.append(Section(title,rows=rows,formulas=[Formula(formula,formula)]))
    sections.append(Section('Interpretación',paragraphs=[result['classification']]))
    if result.get('parameters'):sections.append(Section('Parámetros por asignar',paragraphs=[', '.join(result['parameters'])]))
    if request.get('input_conditions'):sections.append(Section('Condiciones de la expresión de entrada',paragraphs=request['input_conditions']))
    return Summary(titles.get(mode,'Energía y potencia'),sections)
