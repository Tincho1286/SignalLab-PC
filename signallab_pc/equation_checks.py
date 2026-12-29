"""Residuals with an explicit domain and a separate initial-condition check."""
import numpy as np
import sympy as sp
from .symbolic import parse,T,N,S


def right_of_zero(value):
    replacements={}
    for gate in value.atoms(sp.Heaviside):
        if gate.args[0]==T:replacements[gate]=sp.S.One
        elif gate.args[0]==-T:replacements[gate]=sp.S.Zero
    for impulse in value.atoms(sp.DiracDelta):
        if impulse.args[0] in (T,-T):replacements[impulse]=sp.S.Zero
    return value.xreplace(replacements)


def ode(request,result):
    if not result.get('evaluated'):return {'status':'No evaluada: la solución contiene transformadas pendientes.'}
    from .scalar_expression import exact_constant
    y=right_of_zero(parse(result['result']))
    f=right_of_zero(parse(result.get('forcing_used',request['expression'])))
    coefficients=[exact_constant(v, parameters=True) for v in request['coefficients']]
    if sp.count_ops(y)+sp.count_ops(f)>400:return {'status':'Residuo simbólico no reducido por el tamaño de la expresión. La solución se conserva.'}
    terms=[a*sp.diff(y,T,j) for j,a in enumerate(coefficients)]
    positive_time=sp.Dummy('time',positive=True)
    residual=sp.simplify((sum(terms)-f).subs(T,positive_time)).subs(positive_time,T)
    initial=[]
    # Remove the calculated forcing response before checking encoded 0− data.
    # An impulse at t=0 may legitimately make the full 0+ limit different.
    initial_solution=right_of_zero(sp.inverse_laplace_transform(parse(result['initial_transform']),S,T)) if result.get('initial_convention')=='0-' else y
    for j,text in enumerate(request['initial']):
        value=sp.limit(sp.diff(initial_solution,T,j),T,0,dir='+')
        error=sp.simplify(value-exact_constant(text, parameters=True))
        full=sp.limit(sp.diff(y,T,j),T,0,dir='+')
        initial.append({'derivative':j,'obtained':str(value),'right_limit':str(full),'requested':text,'residual':str(error),'satisfied':error==0,'convention':result.get('initial_convention','0+')})
    return {'status':'Identidad verificada para t>0.' if residual==0 else 'Residuo no nulo o no reducido; revisá las condiciones de la solución.','symbolic_residual':str(residual),'initial':initial,
            'scope':'Se sustituye la fórmula en la EDO para t>0. Los datos iniciales en 0− se comprueban sobre la respuesta de entrada cero. Se informa también el límite 0+ de la solución completa, que puede cambiar por la excitación impulsiva. Los impulsos en t=0 pertenecen al arranque causal y se excluyen sólo de la ecuación interior; los impulsos desplazados no se eliminan. Un residuo simbólico sin reducir no demuestra por sí solo que la solución sea incorrecta.'}


def _wide_residuals(a, history, y, f):
    """Evaluate extreme binary64 products before converting their residual to float."""
    from collections import deque
    from math import fsum, hypot
    from .jobs import checkpoint
    from .resources import ensure_working_set

    ensure_working_set(len(a), bytes_per_sample=4096, live_arrays=1)

    # Every binary64 number is an integer multiple of the least subnormal.
    # Accumulating in those units squared preserves even a small remainder
    # after cancellation between two products beyond the range of double.
    unit = 1 << 1074
    squared = unit * unit

    def units(value):
        num, den = float(value).as_integer_ratio()
        return num * (unit // den)

    def pair(value):
        return units(value.real), units(value.imag)

    coefficients = [pair(c) for c in a]
    past = deque(map(pair, history), maxlen=len(a))
    ratios, absolute = np.empty(len(y)), np.empty(len(y))
    for i, (sample, target) in enumerate(zip(y, f, strict=True)):
        if i % 64 == 0:
            checkpoint()
        past.appendleft(pair(sample))
        fr, fi = pair(target)
        terms = [(-fr*unit, -fi*unit)]
        for (ar, ai), (yr, yi) in zip(coefficients, past, strict=True):
            terms.append((ar*yr-ai*yi, ar*yi+ai*yr))
        real = sum(r for r, _ in terms)
        imag = sum(j for _, j in terms)
        if not (real or imag):
            ratios[i] = absolute[i] = 0.
            continue
        scale = max(max(abs(r), abs(j)) for r, j in terms)
        denominator = fsum(hypot(r/scale, j/scale) for r, j in terms)
        ratio = hypot(real/scale, imag/scale) / denominator
        ratios[i] = ratio if ratio else np.nan
        try:
            absolute[i] = hypot(real/squared, imag/squared)
        except OverflowError:
            absolute[i] = np.inf
        if absolute[i] == 0:
            absolute[i] = np.nan
    return ratios, absolute


def ordinary_recurrence_range(*arrays):
    """Reserve exponent room for products and guard bits for cancellation."""
    low, high = np.inf, 0.
    for values in arrays:
        for component in (values.real, values.imag):
            magnitude = np.abs(np.asarray(component, dtype=float))
            low = min(low, np.min(magnitude, where=magnitude!=0, initial=np.inf))
            high = max(high, np.max(magnitude, initial=0.))
    return high <= 2.**450 and low >= 2.**-450 and high * 2.**-48 <= low


def difference(request,result,arrays=None):
    values=result.get('numeric_samples');start=result['origin']
    data={'status':'Sin muestras numéricas: no se calcula un residuo de registro.','scope':'Se verifica la recurrencia de las muestras generadas y se incorpora el historial indicado. Esta comprobación numérica no certifica por sí sola la fórmula cerrada.'}
    if values:
        from scipy.signal import lfilter
        from .resources import ensure_working_set
        ensure_working_set(len(values)+(len(arrays[1]) if arrays is not None else len(result['initial'])),live_arrays=16)
        if arrays is not None:
            a,history,y,f=arrays
            data['normalized_equation']=True
            data['scope']+=' El residuo se mide sobre los datos redondeados a doble precisión tras dividir por a₀. El máximo absoluto usa esa escala. Al restar valores muy próximos, el redondeo puede alterar ese residuo.'
        else:
            a=np.array([complex(parse(v).evalf(18)) for v in result['coefficients']]);history=np.array([complex(parse(v).evalf(18)) for v in result['initial']]);y=np.array([complex(*v) for v in values])
            fexpr=parse(request['expression']);f=np.array([complex(fexpr.subs(N,start+i).evalf(18)) for i in range(len(y))])
        if not all(np.isfinite(v).all() for v in (a,history,y,f)):
            data['status']='El registro contiene valores no finitos. No se pudo evaluar el residuo.'
            return data
        if not ordinary_recurrence_range(a,history,y,f):
            normalized,absolute=_wide_residuals(a,history,y,f)
        else:
            ext=np.r_[history[::-1],y]
            absolute=abs(lfilter(a,[1],ext)[len(history):]-f)
            denominator=lfilter(abs(a),[1],abs(ext))[len(history):]+abs(f)
            normalized=np.divide(absolute,denominator,out=np.zeros_like(absolute),where=denominator>0)
        finite=np.isfinite(normalized)
        if finite.all():
            worst=int(np.argmax(normalized))
            maximum=float(np.max(absolute,where=~np.isnan(absolute),initial=0.))
            if maximum==0 and np.isnan(absolute).any():
                maximum=np.nan
            data.update(status='Residuo numérico evaluado sobre el registro.',normalized_max=float(normalized[worst]),worst_index=start+worst,absolute_max=maximum if np.isfinite(maximum) else None,interval=[start,start+len(y)-1],count=len(y))
        else:data['status']='El residuo excede el rango numérico; no se declara una comprobación satisfactoria.'
    return data


def section(data,discrete=False):
    from .result_summary import Section,Formula,number
    rows=[('Estado',data['status'])]
    if 'normalized_max' in data:rows.extend([('Máximo residuo normalizado',number(data['normalized_max'])),('Índice del máximo',str(data['worst_index'])),('Intervalo comprobado',str(data['interval'][0])+' a '+str(data['interval'][1])),('Máximo absoluto de la ecuación dividida por a₀' if data.get('normalized_equation') else 'Máximo absoluto',number(data['absolute_max']) if data['absolute_max'] is not None else 'Fuera del rango de doble precisión')])
    rows.extend(('Condición inicial · derivada '+str(v['derivative'])+' en '+('0−' if v.get('convention')=='0-' else '0+'),'Cumple sobre la respuesta de entrada cero' if v['satisfied'] and v.get('convention')=='0-' else 'Cumple por límite derecho' if v['satisfied'] else 'Residuo: '+v['residual']) for v in data.get('initial',[]))
    rows.extend(('Parte ordinaria · límite 0+ · derivada '+str(v['derivative']),v['right_limit']) for v in data.get('initial',[]) if 'right_limit' in v)
    formulas=[]
    if data.get('symbolic_residual') is not None:formulas.append(Formula('r(t) = '+data['symbolic_residual'],'r(t) = '+data['symbolic_residual']))
    if discrete:formulas.append(Formula('r[n] = (Sum(a[k]*y[n-k],(k,0,M))-f[n])/a[0]' if data.get('normalized_equation') else 'r[n] = Sum(a[k]*y[n-k],(k,0,M))-f[n]', 'r[n] = (Σ a[k]·y[n−k] − f[n])/a₀' if data.get('normalized_equation') else 'r[n] = Σ a[k]·y[n−k] − f[n]'))
    paragraphs=[data.get('scope','')]
    if discrete:paragraphs.append('Se normaliza |r[n]| por Σ|a[k]·y[n−k]|+|f[n]|. Si todos los términos son cero, el residuo normalizado es cero. Un valor cercano al redondeo mide coherencia numérica; no se convierte en una prueba de exactitud simbólica.')
    return Section('Comprobación de la solución',rows=rows,formulas=formulas,paragraphs=paragraphs)


def ode_summary(request,result):
    from .result_summary import Summary,Section,Formula
    equation=' + '.join('('+v+')*'+('y(t)' if j==0 else 'Derivative(y(t),(t,'+str(j)+'))') for j,v in enumerate(request['coefficients']))+' == '+request['expression']
    sections=[Section('Solución para t≥0',formulas=[Formula('y(t) = '+result['result'],'y(t) = '+result['result'])]),Section('Ecuación',formulas=[Formula(equation,equation)]),Section('Condiciones iniciales',rows=[('Derivada '+str(j)+' en 0−',v) for j,v in enumerate(request['initial'])])]
    if result.get('Y(s)') and result.get('order')!=0:
        sections.append(Section('Transformada obtenida',formulas=[Formula('Y(s) = '+result['Y(s)'],'Y(s) = '+result['Y(s)'])]))
    if result.get('order')==0:
        sections=[s for s in sections if s.title!='Condiciones iniciales']
        sections.append(Section('Orden cero',paragraphs=['Como no hay derivadas, la solución es f(t) dividida por a₀.']))
    if result.get('condition'):
        sections.append(Section('Dominio y condiciones',rows=[('Válido cuando',result['condition'])],paragraphs=[result.get('scope','')]))
    if result.get('residual_check'):sections.append(section(result['residual_check']))
    return Summary('Ecuación diferencial',sections)


def difference_symbolic(request,result,*,expressions=None):
    """Exact recurrence substitution, independent of the generated lfilter data."""
    if not result.get('closed_form'):
        return {'verified':None,'status':'La fórmula contiene una convolución pendiente; no se certifica una identidad cerrada.'}
    start=result['origin']
    if expressions is None:
        y=parse(result['result']);f=parse(request['expression'])
        a=[parse(v) for v in result['coefficients']];history=[parse(v) for v in result['initial']]
    else:
        y,f,a,history=expressions
    if sp.count_ops(y)+sp.count_ops(f)>200 or len(a)>12:
        return {'verified':None,'status':'Comprobación exacta no reducida por tamaño; la solución se conserva.'}
    order=len(a)-1;boundary=[]
    for n in range(start,start+order):
        lhs=sum(c*(y.subs(N,n-j) if n-j>=start else history[start-(n-j)-1]) for j,c in enumerate(a))
        boundary.append(sp.simplify(lhs-f.subs(N,n)))
    m=sp.Dummy('m',nonnegative=True,integer=True);index=start+order+m
    residual=sp.simplify(sum(c*y.subs(N,index-j) for j,c in enumerate(a))-f.subs(N,index))
    passed=residual==0 and all(v==0 for v in boundary)
    contradicted=any(v.is_zero is False and not v.free_symbols for v in boundary)
    return {'verified':True if passed else False if contradicted else None,
        'status':'Identidad exacta verificada desde n₀, incluido el arranque.' if passed else 'La fórmula no cumple el arranque de la recurrencia.' if contradicted else 'Residuo simbólico no reducido; no se certifica la fórmula.',
        'tail_residual':str(residual),'boundary_residuals':list(map(str,boundary)),
        'domain':'n >= '+str(start),'method':'Sustitución exacta en la recurrencia original con el historial cargado.'}
