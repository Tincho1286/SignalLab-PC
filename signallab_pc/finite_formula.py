"""Reusable definitions of the finite sums used by reconstruction and Fourier."""
from .jobs import checkpoint
from .resources import ensure_working_set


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
    return f'({variable}{sign}{literal(abs(offset))})'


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


def stored(signal):
    if signal.metadata.get('operation') in ('DTFT','continuous_series_synthesis','discrete_series_synthesis','reconstruction_study'):
        return signal.metadata.get('calculated_formula')
    return None


def sections(signal, title='Fórmula del resultado'):
    model=stored(signal)
    if not model:return []
    from .result_summary import Formula,Section
    lhs={'w':'X(w)','t':'x(t)','n':'x[n]'}[model['variable']]
    expanded=model['terms']<=6 and len(model['source'])<=500
    text=lhs+' = '+(model['source'] if expanded else model['display'])
    notes=[model['scope']]
    if not expanded:
        notes.append('Usá la fórmula del resultado para copiar la expresión con todos los coeficientes o enviarla al CAS.')
    rows=list(model['parameters'])
    if not expanded:
        name='c' if model['display'].startswith('Sum(c[') else 'v'
        rows.extend((f'{name}[{index}]',value) for index,value in enumerate(model['first_coefficients']))
    return [Section(title,formulas=[Formula(text,text,numeric=True)]),
            Section('Coeficientes y alcance',paragraphs=notes,rows=rows)]


def publish(window, signal, *, parent, operation):
    model=stored(signal)
    if not model:return None
    source=model['source']
    result={'result':source,'output_variable':model['variable'],'evaluated':True,'scope':model['scope'],
            'calculation_status':'approximate','display_numeric':True,'display_result':source}
    if model['variable']=='w':result['frequency_units']='rad/muestra'
    return window.publish({'result':result},title='Fórmula · '+signal.name,operation=operation,parents=[parent])
