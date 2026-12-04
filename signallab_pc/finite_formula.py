"""Reusable definitions of the finite sums used by reconstruction and Fourier."""
from .jobs import checkpoint
from .resources import ensure_working_set


# Keep expanded source within the CAS parser limits. Large results use the same
# formula with the complete coefficient vector available in the result table.
MAX_EXPANDED_LAGS = 256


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

    position=f'({literal(rate)}*{_difference("t",start)})'
    kernels={'zoh':'Pulso','linear':'Tri','sinc':'Sinc'}

    def basis(index):
        u=_difference(position,index)
        if method=='zoh':
            # Use the same representable edge as the graph at discontinuities.
            lower=origin+step*((before+index)*factor)
            upper=origin+step*((before+index+1)*factor)
            if math.isfinite(upper) and lower<upper:
                return f'where({literal(lower)}<=t<{literal(upper)},1,0)'
            return f'where(0<={u}<1,1,0)'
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
        if operation in ('correlation','linear_cross_correlation'):
            return sequence_formula(signal,circular=bool(signal.metadata.get('circular')),correlation=True)
        if operation in ('linear_convolution','circular_convolution','sum','signal_product'):
            return sequence_formula(signal,circular=operation=='circular_convolution')
        if operation in ('windowed_impulse','fir_window'):
            return sequence_formula(signal,name='h' if operation=='windowed_impulse' else 'w')
    if operation in ('DTFT','continuous_series_synthesis','discrete_series_synthesis','reconstruction_study',
                     'continuous_convolution','continuous_correlation','periodic_continuous_correlation','sum','signal_product'):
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
    if repetition := model.get('repetition'):
        formulas.append(Formula(repetition,repetition))
    notes=[model['scope']]
    if not expanded and model.get('coefficient_note'):
        notes.append(model['coefficient_note']+' El impulso δ vale 1 cuando su argumento es cero y vale 0 en los demás índices.')
    if not expanded and source is not None:
        notes.append('Usá la fórmula del resultado para copiar la expresión con todos los coeficientes o enviarla al CAS.')
    elif source is None:
        if model['first_coefficients']:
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
    if model['variable']=='w':result['frequency_units']='rad/muestra'
    return window.publish({'result':result},title='Fórmula · '+signal.name,operation=operation,parents=[parent])
