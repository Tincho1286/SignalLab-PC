"""Algebraic bilateral Z transforms with explicit support/ROC choices."""
import math
import sympy as sp
from .symbolic import parse,Z,N,T,S,W
from .resources import ensure_working_set


def direct(request):
    lower=sp.simplify(parse(request.get('lower','0')));upper=sp.simplify(parse(request.get('upper','oo')))
    if lower!=-sp.oo and not isinstance(lower,sp.Integer):raise ValueError('Inicio entero o -oo.')
    if upper!=sp.oo and not isinstance(upper,sp.Integer):raise ValueError('Final entero u oo.')
    if lower>upper:raise ValueError('El índice final debe ser mayor o igual al inicial.')
    if lower.is_finite and upper.is_finite:ensure_working_set(int(upper-lower+1),bytes_per_sample=1024,live_arrays=8)
    from .expression_definition import prepare,attach
    definition=prepare(request['expression'],N,'discrete',(lower,upper),request.get('input_conditions',()))
    expression=definition.expression
    if expression.has(Z,T,S,W):raise ValueError('Z directa: la secuencia x[n] usa n. Para X(z), elegí Inversa.')
    if lower==-sp.oo or upper==sp.oo:
        from .periodic_signals import cycle_dtft, cycle_weight, discrete_cycle

        cycle=discrete_cycle(expression,N)
        if cycle is not None:
            _,samples=cycle
            period=len(samples)
            if all(sample.is_zero is True for sample in samples):
                return attach({'operation':'Transformada Z algebraica','result':'0','evaluated':True,
                    'condition':'True','output_variable':'z','roc_finite_plane':'Todo el plano z',
                    'scope':'Las muestras de un período son nulas.'},definition,exact=sp.S.Zero)
            if lower==-sp.oo and upper==sp.oo and any(sample.is_zero is False for sample in samples):
                spectrum=cycle_dtft(cycle,W)
                return attach({'operation':'Transformada Z algebraica','result':'No existe una ROC abierta.',
                    'evaluated':False,'condition':'False','output_variable':'z','convergence_empty':True,
                    'boundary_dtft':str(spectrum),'boundary_distribution':True,'roc':'Sin región de convergencia bilateral.',
                    'scope':'La secuencia se repite a ambos lados y tiene al menos una muestra no nula. Las dos colas requieren |z| > 1 y |z| < 1, respectivamente. Su DTFT existe como espectro de líneas.'},definition)
            if lower.is_finite or upper.is_finite:
                right=lower.is_finite
                first=lower if right else upper-period+1
                numerator=cycle_weight(cycle,first,lambda index: Z**(-index))
                result=numerator/(1-Z**(-period if right else period))
                condition=sp.Abs(Z)>1 if right else sp.Abs(Z)<1
                from .z_direct_pairs import exclude_origin_pole
                condition=exclude_origin_pole(result,condition)
                return attach({'operation':'Transformada Z algebraica','result':str(result),'evaluated':True,
                    'condition':str(condition),'output_variable':'z','roc':str(condition),
                    'branches':[{'expression':str(result),'condition':str(condition)}],
                    'inverse_roc_hint':'right' if right else 'left','method':'periodic_geometric_sum',
                    'scope':'Cada período aporta los mismos coeficientes desplazados. La suma de esos aportes es geométrica.'},definition,exact=result,condition=condition)
    from .z_direct_pairs import direct_pairs
    try:pair=direct_pairs(expression,lower,upper)
    except (sp.PolynomialError,NotImplementedError):pair=None
    if pair is None:result=sp.summation(sp.simplify(expression*Z**(-N)),(N,lower,upper))
    elif pair['empty']:result=pair['result']
    elif pair['condition'] is sp.true:result=pair['result']
    else:result=sp.Piecewise((pair['result'],pair['condition']),(sp.Sum(expression*Z**(-N),(N,lower,upper)),True),evaluate=False)
    # Never simplify the whole Piecewise: SymPy can turn a complex-plane
    # modulus condition into inequalities on a real z.
    if isinstance(result,sp.Piecewise):
        from .radial_conditions import simplify_radial
        # A parameter may select a geometric series with its own ROC.
        # Lift that ROC before classifying closed and pending branches.
        parts=[]
        for value,condition in result.args:
            # Only distribute an outside scalar over a single case split.
            # Folding an entire Sum could lift a bound index out of scope.
            scale=sp.S.One
            if value.is_Mul:
                factor,inner=value.as_independent(sp.Piecewise,as_Add=False)
                if isinstance(inner,sp.Piecewise) and not factor.has(sp.Piecewise):
                    scale,value=factor,inner
            choices=value.args if isinstance(value,sp.Piecewise) and value.args[-1].cond is sp.true else [(value,sp.true)]
            for branch,guard in choices:
                term=scale*branch
                active=simplify_radial(sp.And(condition,guard),Z)
                parts.append((sp.simplify(term) if not term.has(sp.Sum) else term,active))
        result=sp.Piecewise(*parts,evaluate=False)
    else:result=sp.simplify(result)
    branches=[]
    closed_values=[]
    if isinstance(result,sp.Piecewise):
        remaining=sp.true
        for value,condition in result.args:
            active=sp.And(remaining,condition)
            if remaining is not sp.true and sp.count_ops(active)<32:
                active=sp.simplify_logic(active,deep=False)
            remaining=sp.And(remaining,sp.Not(condition))
            if active is not sp.false and not value.has(sp.Sum,sp.oo,sp.zoo,sp.nan):
                branches.append({'expression':str(value),'condition':str(active)})
                closed_values.append((value,active))
    evaluated=not result.has(sp.Sum,sp.oo,sp.zoo,sp.nan) or bool(branches)
    answer={'operation':'Transformada Z algebraica','result':str(result),'branches':branches,'evaluated':evaluated,'output_variable':'z','inverse_roc_hint':'right' if lower.is_finite else 'left' if upper.is_finite else None,'scope':f'X(z)=Σ x[n] z^(−n), desde n={lower} hasta {upper}. Fuera del soporte indicado x[n]=0. Las condiciones de convergencia acompañan la expresión; no se descartan al simplificar.'}
    if pair is not None:
        from .procedure import step
        recorded=[step('Tramo '+str(i+1),'Suma de la secuencia en su soporte',sp.Sum(parse(segment['expression'])*Z**(-N),(N,parse(segment['lower']),parse(segment['upper']))),segment['transform'],conditions=segment['condition'],interpretation='Se utiliza el resultado calculado para este tramo, sin reconstruir la simplificación interna del par.',source='z_direct_pairs.interval') for i,segment in enumerate(pair['segments'])]
        recorded.append(step('Región común de convergencia','Intersección de las condiciones de los tramos',after=pair['condition'],conditions='Las condiciones de todos los tramos deben cumplirse simultáneamente.',source='z_direct_pairs.direct_pairs'))
        recorded.append(step('Resultado global','Suma de transformadas compatibles' if not pair['empty'] else 'Conservar la definición: no existe ROC abierta común',expression,result,conditions=str(pair['condition']),source='z_algebra.direct'))
        answer['procedure']=recorded
        answer['method']='table_pairs'
        if pair.get('inverse_roc_hint'):answer['inverse_roc_hint']=pair['inverse_roc_hint']
        if pair['empty']:
            answer['convergence_empty']=True;answer['evaluated']=False;answer['roc']='No existe un anillo abierto de convergencia absoluta. La convergencia de Fourier sobre |z|=1 se comprueba por separado.'
            if lower==-sp.oo and upper==sp.oo:
                from .dtft_pairs import direct as dtft_pairs,windowed_periodic_spectrum
                from .periodic_signals import ImpulseTrain,PVCot
                from .series_algebra import tone_dtft
                boundary=tone_dtft(expression,N,W,lower,upper)
                if boundary is None:boundary=windowed_periodic_spectrum(expression)
                if boundary is None:boundary=dtft_pairs(expression)
                if boundary is None and pair['periodic_tail']:
                    from .periodic_generalized import discrete_spectrum
                    boundary=discrete_spectrum(expression,N,W,Z,lower,upper)
                if boundary is None:
                    from .z_direct_pairs import ordinary_boundary
                    ordinary=ordinary_boundary(pair,W)
                    if ordinary is not None:
                        boundary,validity=ordinary
                        answer['boundary_frequency_condition']=str(validity)
                if boundary is not None:
                    answer['boundary_dtft']=str(boundary)
                    if boundary.has(ImpulseTrain,sp.DiracDelta,PVCot):answer['boundary_distribution']=True
            answer['scope']='Las colas izquierda y derecha exigen condiciones incompatibles sobre |z|. Puede existir una DTFT sobre el círculo unitario, pero eso no constituye una ROC abierta para la transformada Z.'
        else:answer['scope']+=' En cada tramo se aplican linealidad y los pares disponibles. Las identidades de Euler convierten productos y potencias trigonométricas en aportes exponenciales. Los valores completados por continuidad conservan su muestra.'
    if ((lower.is_finite and upper.is_finite) or (pair is not None and pair.get('finite_support'))) and evaluated and not branches:
        if result.free_symbols-{Z}:
            answer['roc_finite_plane']='Converge para 0<|z|<∞. La inclusión de z=0 y z=∞ depende del soporte efectivo y de los parámetros.'
        else:
            zero=sp.limit(result,Z,0).is_finite;infinity=sp.limit(result,Z,sp.oo).is_finite
            answer['roc_finite_plane']='Todo z finito' if zero is True else 'Todo z finito salvo z=0' if zero is False else 'Converge para 0<|z|<∞; z=0 no determinado'
            if infinity is not None:answer['infinity_included']=bool(infinity)
    if answer.get('convergence_empty') or not answer['evaluated']:
        return attach(answer,definition)
    if len(closed_values) > 1:
        from .cas_engine import encode
        answer['cas_piecewise_encoded']=encode(result)
        if result.has(sp.Sum):
            # Preserve the formal sum for the report. The worksheet can use
            # the closed branches on their union, with an explicit domain
            # that survives substitutions even if the formula simplifies.
            valid=sp.Or(*(guard for _,guard in closed_values))
            if sp.count_ops(valid)<32:valid=sp.simplify_logic(valid,deep=False)
            answer['cas_domain_condition']=encode(valid)
            choices=[]
            seen=sp.false
            for term,guard in closed_values:
                parameter=sp.And(*(part for part in sp.And.make_args(guard) if not part.has(Z)))
                overlap=sp.And(seen,parameter)
                if overlap is not sp.false:
                    choices=closed_values
                    break
                choices.append((term,parameter))
                seen=sp.Or(seen,parameter)
            answer['cas_closed_branches']=encode(sp.Piecewise(*choices,evaluate=False))
        return attach(answer,definition)
    value,condition=closed_values[0] if closed_values else (result,sp.true)
    if condition is not sp.true:
        from .radial_conditions import inverse_selector
        answer.update(roc=str(condition),condition=str(condition))
        selector=inverse_selector(condition,Z)
        if selector is not None:answer['inverse_roc_spec']=selector
    return attach(answer,definition,exact=value,condition=condition)


def laurent_support(value):
    """Indices of a finite sequence, or None if its inverse needs a ROC."""
    value=sp.cancel(value)
    if not value.is_rational_function(Z):
        return None
    num,den=(sp.Poly(v,Z) for v in sp.fraction(value))
    if len(den.terms()) != 1:
        return None
    return [den.monoms()[0][0]-m[0] for m,c in num.terms() if c!=0]


def inverse(request):
    from .z_inverse import inverse as rational_inverse
    from .transform_samples import NumericSamplingError
    request = dict(request)
    scope = None
    if request.get('complete_finite'):
        source=request['expression']
        support=laurent_support(source if isinstance(source,sp.Expr) else parse(source))
        if support is not None:
            request.update(start=min(support) if support else 0,
                           count=max(support)-min(support)+1 if support else 1)
            scope = 'finite_complete'
        else:
            # Output samples never restrict the existence of an algebraic inverse.
            # An infinite sequence uses the requested viewport, not a truncation
            # of its formula or a one-sample placeholder from the GUI.
            request.setdefault('start', -16)
            request.setdefault('count', 65)
            scope = 'interval'
    sampling_notice = None
    if request.get('include_samples', True):
        from .scalar_expression import integer_value
        try:
            request['start'] = integer_value(str(request.get('start', -16)))
            request['count'] = integer_value(str(request.get('count', 65)))
            if request['count'] < 1:raise ValueError('La cantidad de muestras debe ser positiva.')
        except ValueError as exc:
            sampling_notice = 'No se generó el gráfico del intervalo: '+str(exc)+' La fórmula y su ROC se conservan.'
            request.update(include_samples=False, start=0, count=1)
    else:
        request.update(start=0, count=1)
    try:
        result = rational_inverse(request)
    except NumericSamplingError as exc:
        # Keep valid algebra and ROC if only optional double-precision samples
        # fail. Invalid input, incompatible ROC and cancellation still propagate.
        result = rational_inverse(dict(request, include_samples=False))
        result['numeric_notice'] = ('La expresión algebraica y su ROC se calcularon. '
                                    'No se generó el gráfico del intervalo: '+str(exc))
    if sampling_notice:result['numeric_notice'] = sampling_notice
    if scope:
        result['sample_scope'] = scope
        if scope == 'interval':
            result['sample_scope_notice'] = ('El soporte no es finito. La fórmula describe la secuencia completa; '
                'el intervalo elegido se usa únicamente para generar muestras, sin truncar la señal original.')
        else:
            result['sample_scope_notice'] = ('Las muestras abarcan el soporte finito completo; fuera de él la secuencia es cero.'
                if result.get('numeric_samples') is not None else 'Se detectó un soporte finito; fuera de él la secuencia es cero. La fórmula completa se conserva.')
    return result
