"""Reusable definitions of the finite sums used by reconstruction and Fourier."""
from .jobs import checkpoint
from .resources import ensure_working_set


# Keep expanded source within the CAS parser limits. Large results use the same
# formula with the complete coefficient vector available in the result table.
MAX_EXPANDED_LAGS = 256
MAX_ALGEBRA_SOURCE = 12000


def literal(value):
    z=complex(value)

    def real(part):
        return str(int(part)) if part.is_integer() and abs(part)<1e16 else repr(part)

    if z.imag==0:return real(z.real)
    sign='+' if z.imag>0 else '-'
    return f'({real(z.real)}{sign}{real(abs(z.imag))}*i)'


def _difference(variable, offset):
    if not offset:return variable
    sign='-' if offset>0 else '+'
    magnitude=str(abs(offset)) if isinstance(offset,int) else literal(abs(offset))
    return f'({variable}{sign}{magnitude})'


def _weighted_sum(values, basis):
    ensure_working_set(len(values),bytes_per_sample=768,live_arrays=2)
    terms=[]
    for index,value in enumerate(values):
        if index%256==0:checkpoint()
        if value:
            factor=basis(index)
            terms.append(literal(value) if factor=='1' else factor if value==1 else f'{literal(value)}*{factor}')
    count=len(terms)
    if not count:return '0',count
    # Keep the AST shallow for copying large sums and evaluating them in CAS.
    while len(terms)>1:
        grouped=[f'({terms[i]}+{terms[i+1]})' for i in range(0,len(terms)-1,2)]
        if len(terms)%2:grouped.append(terms[-1])
        terms=grouped
    return terms[0],count


def _definition(values,basis,display,variable,scope,parameters=()):
    source,count=_weighted_sum(values,basis)
    return {'source':source,'display':display,'variable':variable,'scope':scope,
            'parameters':list(parameters),'terms':count,'first_coefficients':[literal(v) for v in values[:6]]}


def correlation_formula(*, continuous, periodic, normalization, periodic_span=None):
    """Formula for the same lag convention, support and scale as the engine."""
    if continuous:
        integrand = 'x(t)*conjugate(y(t-tau))'
        bounds = f'0,{literal(periodic_span)}' if periodic else '-oo,oo'
        operation = f'Integral({integrand},(t,{bounds}))'
        interval = f'0 a {literal(periodic_span)}' if periodic else '−∞ a ∞'
        text = f'∫ ({interval}) x(t) · conj(y(t−τ)) dt'
    else:
        summand = 'x[n]*conjugate(y[n-k])'
        bounds = f'0,{periodic_span-1}' if periodic else '-oo,oo'
        operation = f'Sum({summand},(n,{bounds}))'
        interval = f'0…{periodic_span-1}' if periodic else '−∞…∞'
        text = f'Σ (n = {interval}) x[n] · conj(y[n−k])'
    if normalization == 'energy':
        return f'({operation})/sqrt(E_x*E_y)', f'[{text}] / √(Eₓ·Eᵧ)'
    if normalization == 'mean':
        period = literal(periodic_span)
        return f'({operation})/{period}', f'[{text}] / {period}'
    return operation, text


def dtft_formula(values, first):
    def basis(index):
        n=first+index
        return '1' if n==0 else f'exp(i*({-n})*w)'

    return _definition(values,basis,f'Sum(v[m]*exp(-i*w*({first}+m)),(m,0,{len(values)-1}))','w',
                       'DTFT del registro extendido con ceros. La expresión es periódica en ω con período 2π.',
                       [('Primer índice n₀',str(first)),('Muestras v[m]',str(len(values)))])


def ctft_formula(signal, impulses):
    count = len(signal.values)
    dt, start = literal(signal.step), literal(signal.origin)
    display = f'{dt}*Sum(x_r[m]*exp(-i*w*(({start})+m*{dt})),(m,0,{count-1}))'
    scope = ('xᵣ[m] es la parte regular de la entrada en el instante t₀ + m·Δt. '
             'Se usa la cuadratura rectangular del registro.')
    parameters = [('Primer instante t₀',start+' s'), ('Paso Δt',dt+' s'), ('Muestras de entrada',str(count))]
    if impulses:
        display += f'+Sum(a[j]*exp(-i*w*t[j]),(j,0,{len(impulses)-1}))'
        scope += ' a[j] y t[j] son el peso y el instante de cada impulso Dirac de la entrada.'
        parameters.append(('Impulsos de entrada',str(len(impulses))))
    source = None
    terms = count+len(impulses)
    if terms <= MAX_EXPANDED_LAGS:
        def basis(time):
            return f'exp(-i*w*({literal(time)}))' if time else '1'
        axis = signal.axis
        regular, n_regular = _weighted_sum(signal.values,lambda index:basis(axis[index]))
        positions, weights = zip(*impulses) if impulses else ((),())
        singular, n_singular = _weighted_sum(weights,lambda index:basis(positions[index]))
        source = f'({dt})*({regular})' if n_regular else '0'
        if n_singular:
            source = f'{source}+({singular})' if n_regular else singular
        terms = n_regular+n_singular
    if source is not None and len(source)>MAX_ALGEBRA_SOURCE:
        source = None
    return dict(source=source,display=display,lhs='X(w)',scope=scope,variable='w',
                parameters=parameters,terms=terms,first_coefficients=[],
                compact_note='Las muestras y los impulsos se consultan en la señal de entrada.')


def energy_density_formula(spectrum):
    model = stored(spectrum)
    original = (model.get('source') if model else None) or spectrum.expression
    options = dict(lhs='E(w)',variable='w',display='abs(X(w))**2',parameters=[],
                   first_coefficients=[],terms=1)
    if original and original != 'lista ingresada':
        from .expression_dialects import to_symbolic
        expression = f'abs(({to_symbolic(original)}))**2'
        if len(expression) <= MAX_ALGEBRA_SOURCE:
            options.update(source=expression,scope='Densidad de energía del espectro de entrada, en su dominio de validez.',
                           frequency_condition=spectrum.metadata.get('source_frequency_condition','True'))
            return options
    return dict(options,source=None,scope='X(ω) es el espectro complejo de entrada. E(ω) se obtiene en las mismas frecuencias.',
                compact_note='La tabla Valores contiene la densidad calculada para las frecuencias de la entrada.')


def periodogram_formula(samples, weights, *, rate, power_divisor, segment, hop, blocks, remove_mean):
    """The same averaged windowed DTFT squared as the FFT estimator at its bins."""
    rate_text = literal(rate)
    span = segment-1
    transform = f'Sum(b[j,m]*exp(-2*pi*i*f*m/({rate_text})),(m,0,{span}))'
    display = f'Sum(abs({transform})**2,(j,0,{blocks-1}))/({blocks}*({power_divisor}))'
    scope = ('b[j,m] es la muestra m del bloque j multiplicada por la ventana. '
             f'Cada bloque empieza {hop} muestras después del anterior. f se mide en Hz.')
    if remove_mean:
        scope += ' La media de cada bloque se resta antes de aplicar la ventana.'
    source = None
    if blocks*segment <= MAX_EXPANDED_LAGS:
        import numpy as np

        parts = []
        with np.errstate(over='ignore',invalid='ignore'):
            for block in range(blocks):
                values = samples[block*hop:block*hop+segment]
                if remove_mean:
                    from .spectral_scaling import centered_bounded, restore_scale
                    centered, exponent = centered_bounded(values)
                    values = restore_scale(centered, exponent)
                data = values*weights
                if not np.isfinite(data).all():
                    break
                expression,_ = _weighted_sum(data,lambda m:f'exp(-2*pi*i*f*{m}/({rate_text}))' if m else '1')
                parts.append(f'abs({expression})**2')
        if len(parts)==blocks:
            expression = f"({'+'.join(parts)})/({blocks}*({power_divisor}))"
            if len(expression)<=MAX_ALGEBRA_SOURCE:
                source = expression
    return dict(source=source,display=display,lhs='P(f)',variable='f',scope=scope,terms=blocks*segment,
                compact_note='El espectro se calculó en los bins mostrados. Los bloques se forman a partir de la señal de entrada.',
                parameters=[('Bloques',str(blocks)),('Muestras por bloque',str(segment)),
                            ('Divisor de potencia por bloque',power_divisor)],first_coefficients=[])


def synthesis_formula(values, first, *, period=None):
    discrete=period is None
    variable='n' if discrete else 't'
    period=len(values) if discrete else period
    divisor=literal(period)

    def basis(index):
        k=first+index
        return '1' if k==0 else f'exp(i*({2*k})*pi*{variable}/{divisor})'

    expression=f'Sum(c[m]*exp(i*2*pi*({first}+m)*{variable}/{divisor}),(m,0,{len(values)-1}))'
    scope='Síntesis periódica para índices enteros.' if discrete else 'Síntesis de los armónicos disponibles, válida para todo t real.'
    return _definition(values,basis,expression,variable,scope,
                       [('Período',divisor+(' muestras' if discrete else ' s')),('Primer armónico k₀',str(first)),
                        ('Coeficientes c[m]',str(len(values)))])


def reconstruction_formula(values, method, rate, start, *, origin, step, before, factor):
    import math
    from .system_clock import reconstruction_hold_end

    position=f'({literal(rate)}*{_difference("t",start)})'
    kernels={'zoh':'Pulso','linear':'Tri','sinc':'Sinc'}

    def basis(index):
        u=_difference(position,index)
        if method=='zoh':
            # Use the same representable edge as the graph at discontinuities.
            offset = (before + index) * factor
            lower = origin + step * offset
            upper = reconstruction_hold_end(origin, step, offset, factor)
            condition = f'{literal(lower)}<=t'
            if math.isfinite(upper):
                condition += f'<{literal(upper)}'
            return f'where({condition},1,0)'
        if method=='linear':return f'where(abs({u})<1,1-abs({u}),0)'
        return f'sinc({u})'

    scope={'zoh':'Retención derecha. Pulso(u) vale 1 para 0 ≤ u < 1. Los bordes usan el reloj del gráfico con la precisión del eje.',
           'linear':'Tri(u) vale 1 − |u| para |u| < 1 y cero en el resto. El registro se extiende con ceros.',
           'sinc':'Sinc(u) es sin(πu)/(πu) y vale 1 en u = 0. Las colas continúan fuera de la ventana graficada.'}[method]
    expression=f'Sum(v[m]*{kernels[method]}({position}-m),(m,0,{len(values)-1}))'
    return _definition(values,basis,expression,'t',scope,
                       [('Tasa Fs',literal(rate)+' muestras/s'),('Primer instante t₀',literal(start)+' s'),
                        ('Muestras v[m]',str(len(values)))])


def sequence_formula(signal, *, circular=False, correlation=False, name='y'):
    """Expresión de una secuencia finita de soporte conocido o de un período."""
    count = len(signal.values)
    first = int(signal.origin)
    variable = 'k' if correlation else 'n'
    lhs = 'r[k]' if correlation else f'{name}[n]'
    coefficient = 'r_0' if correlation else 'v'
    last = first + count - 1

    def argument(index):
        offset = _difference(variable, first + index)
        return f'Mod({offset},{count})' if circular else offset

    index = _difference(variable, first) + '-m'
    display = f'Sum({coefficient}[m]*KroneckerDelta({index},0),(m,0,{count-1}))'
    span = f'{first} ≤ {variable} ≤ {last}'
    scope = (f'La primera fórmula describe un período completo, para {span}. La segunda indica cómo se repite.'
             if circular else f'Válida para {variable} entero. El resultado vale cero fuera de {span}.')
    parameters = [('Primer retardo' if correlation else 'Primer índice', str(first)),
                  ('Muestras del resultado', str(count))]
    if count <= MAX_EXPANDED_LAGS:
        model = _definition(signal.values, lambda index: f'KroneckerDelta({argument(index)},0)',
                            display, variable, scope, parameters)
    else:
        model = dict(source=None, display=display, variable=variable, scope=scope,
                     parameters=parameters, terms=count, first_coefficients=[literal(v) for v in signal.values[:6]])
    index_text = index.replace('-', '−')
    offset_text = _difference('m', -first).strip('()').replace('-', '−')
    model.update(lhs=lhs, coefficient=coefficient,
                 display_text=f'Σ (m = 0…{count-1}) {coefficient.replace("_0","₀")}[m] · δ[{index_text}]',
                 coefficient_note=f'{coefficient.replace("_0", "₀")}[m] es el valor de {lhs} en '
                                  f'el {"retardo" if correlation else "índice"} {offset_text}.')
    if circular:
        model['repetition'] = lhs.replace(f'[{variable}]', f'[{variable}+{count}]')+' = '+lhs
        model['scope'] += f' Por ejemplo, {lhs.replace(variable,str(first-1))} = {lhs.replace(variable,str(last))}.'
        if model['source'] is not None and model['terms'] <= 6:
            model['base_source'], _ = _weighted_sum(
                signal.values, lambda index: f'KroneckerDelta({_difference(variable,first+index)},0)')
    return model


def stored(signal):
    operation=signal.metadata.get('operation')
    if signal.domain=='discrete' and signal.step==1:
        if signal.full_definition and operation in ('time_shift','time_reversal','scale','even_odd_decomposition'):return None
        if operation in ('correlation','linear_cross_correlation'):
            return sequence_formula(signal,circular=bool(signal.metadata.get('circular')),correlation=True)
        if operation in ('linear_convolution','circular_convolution','block_convolution','sum','signal_product','signal_taper','scale',
                         'time_shift','time_reversal','even_odd_decomposition',
                         'hilbert_fft','resample_rational'):
            name=signal.metadata.get('hilbert_symbol','y') if operation=='hilbert_fft' else 'y'
            if operation=='even_odd_decomposition':name='q' if signal.metadata.get('component','impar' if signal.name.endswith('impar') else 'par')=='impar' else 'p'
            return sequence_formula(signal,circular=operation in ('circular_convolution','hilbert_fft'),name=name)
        if operation in ('windowed_impulse','fir_window'):
            return sequence_formula(signal,name='h' if operation=='windowed_impulse' else 'w')
    if operation in ('DTFT','CTFT_rectangle','energy_density','spectral_density','continuous_series_synthesis',
                     'discrete_series_synthesis','reconstruction_study','continuous_convolution','continuous_correlation',
                     'periodic_continuous_correlation','sum','signal_product','hilbert_fft'):
        model = signal.metadata.get('calculated_formula')
        if model is not None and model.get('shape') not in (None,[signal.origin,signal.step,len(signal.values)]):
            return None
        if model is not None and model.get('fingerprint') is not None:
            from hashlib import sha256
            if model['fingerprint'] != sha256(memoryview(signal.values).cast('B')).hexdigest():
                return None
        return model
    return None


def sections(signal, title='Fórmula del resultado'):
    model=stored(signal)
    if not model:return []
    from .result_summary import Formula,Section
    lhs=model.get('lhs') or {'w':'X(w)','t':'x(t)','n':'x[n]'}[model['variable']]
    source=model['source']
    shown_source = model.get('base_source') if 'repetition' in model else source
    expanded=shown_source is not None and model['terms']<=6 and len(shown_source)<=500
    text=lhs+' = '+(shown_source if expanded else model['display'])
    plain_text = lhs.replace('tau','τ')+' = '+model['display_text'] if not expanded and model.get('display_text') else text
    formulas = [Formula(text,plain_text,numeric=True)]
    if not expanded and (definition := model.get('definition')):
        formulas.append(Formula(definition,definition,numeric=True))
    if repetition := model.get('repetition'):
        formulas.append(Formula(repetition,repetition))
    notes=[model['scope']]
    if not expanded and model.get('coefficient_note'):
        notes.append(model['coefficient_note']+' El impulso δ vale 1 cuando su argumento es cero y vale 0 en los demás índices.')
    if not expanded and source is not None:
        notes.append('Usá la fórmula del resultado para copiar la expresión con todos los coeficientes o enviarla al CAS.')
    elif source is None:
        if model.get('compact_note'):
            notes.append(model['compact_note'])
        elif model['first_coefficients']:
            notes.append('El vector completo está en Valores. Se muestra la suma compacta para evitar expandir todos los términos.')
        else:
            notes.append('La expresión compacta usa los modelos de las entradas. La tabla Valores contiene la evaluación en la rejilla.')
    rows=list(model['parameters'])
    if not expanded:
        name=model.get('coefficient','c' if model['display'].startswith('Sum(c[') else 'v')
        rows.extend((f'{name.replace("_0","₀")}[{index}]',value) for index,value in enumerate(model['first_coefficients']))
    return [Section(title,formulas=formulas),
            Section('Coeficientes y alcance',paragraphs=notes,rows=rows)]


def publish(window, signal, *, parent, operation):
    model=stored(signal)
    if not model or model['source'] is None:return None
    source=model['source']
    result={'result':source,'output_variable':model['variable'],'evaluated':True,'scope':model['scope'],
            'calculation_status':'approximate','display_numeric':True,'display_result':source}
    if model['variable']=='w':result['frequency_units']=signal.units
    if model.get('frequency_condition') not in (None,'True'):
        result['frequency_condition']=model['frequency_condition']
    return window.publish({'result':result},title='Fórmula · '+signal.name,operation=operation,parents=[parent])
