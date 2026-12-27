"""Forward constant-coefficient recurrences with explicit prehistory."""
import sympy as sp
from .symbolic import N,Z,T,S,W
from .resources import ensure_working_set
from .jobs import checkpoint


class NoRationalTransform(ValueError):pass


def intervals(region):
    if region is sp.S.EmptySet:return []
    if region is sp.S.Reals:return [(-sp.oo,sp.oo)]
    if isinstance(region,sp.Union):return [pair for item in region.args for pair in intervals(item)]
    if isinstance(region,sp.FiniteSet):
        if any(v.free_symbols or v.is_integer is None for v in region):
            raise NoRationalTransform('Bordes de tramos con parámetros pendientes.')
        return [(int(v),int(v)) for v in region if v.is_integer is True]
    if isinstance(region,sp.Interval):
        a,b=region.start,region.end
        lower=-sp.oo if a==-sp.oo else sp.floor(a)+1 if region.left_open else sp.ceiling(a)
        upper=sp.oo if b==sp.oo else sp.ceiling(b)-1 if region.right_open else sp.floor(b)
        if lower.free_symbols or upper.free_symbols:raise NoRationalTransform('Bordes de tramos con parámetros pendientes.')
        return [] if lower>upper else [(lower,upper)]
    raise NoRationalTransform('Los tramos requieren condiciones de intervalo sobre n.')


def segments(value,lower,upper):
    """Disjoint intervals for Piecewise; products intersect their supports."""
    if value==0:return []
    if not value.has(sp.Piecewise,sp.Heaviside,sp.KroneckerDelta):return [(value,lower,upper)]
    if value.is_Add:return [part for term in value.args for part in segments(term,lower,upper)]
    if value.is_Mul:
        result=[(sp.S.One,lower,upper)]
        for factor in value.args:
            checkpoint()
            spans=segments(factor,lower,upper)
            ensure_working_set(len(result)*len(spans),bytes_per_sample=4096,live_arrays=8)
            result=[(a*b,max(l,ll),min(u,uu)) for a,l,u in result for b,ll,uu in spans if max(l,ll)<=min(u,uu)]
        return result
    if isinstance(value,sp.Piecewise):
        result=[];covered=sp.S.EmptySet
        for amplitude,condition in value.args:
            if condition.free_symbols-{N}:
                raise NoRationalTransform('La condición depende de parámetros externos al índice.')
            try:valid=condition.as_set()
            except (NotImplementedError,ValueError,TypeError) as exc:raise NoRationalTransform('Condición de tramo no reducible a intervalos.') from exc
            region=(valid-covered).intersect(sp.Interval(lower,upper));covered=covered.union(valid)
            for l,u in intervals(region):result.extend(segments(amplitude,l,u))
        if intervals(sp.Interval(lower,upper)-covered):
            raise ValueError('La entrada por tramos deja índices sin definir desde n₀. Agregá un tramo final que complete f[n].')
        return result
    if value.func in (sp.Heaviside,sp.KroneckerDelta):
        argument=value.args[0] if value.func==sp.Heaviside else value.args[0]-value.args[1]
        try:poly=sp.Poly(sp.expand(argument),N)
        except sp.PolynomialError as exc:raise NoRationalTransform('El escalón o impulso debe tener argumento lineal.') from exc
        if poly.degree()!=1:raise NoRationalTransform('El escalón o impulso debe tener argumento lineal.')
        slope=poly.coeff_monomial(N);root=sp.cancel(-poly.coeff_monomial(1)/slope)
        if root.free_symbols or root.is_real is not True:raise NoRationalTransform('El desplazamiento debe ser real y numérico.')
        if root.is_integer is None:raise NoRationalTransform('No se pudo decidir si el desplazamiento coincide con una muestra.')
        if value.func==sp.KroneckerDelta:
            return [(sp.S.One,root,root)] if root.is_integer is True and lower<=root<=upper else []
        result=[]
        if slope.is_positive is True:l,u=max(lower,sp.floor(root)+1),upper
        elif slope.is_negative is True:l,u=lower,min(upper,sp.ceiling(root)-1)
        else:raise NoRationalTransform('La pendiente del escalón debe tener signo conocido.')
        if l<=u:result.append((sp.S.One,l,u))
        if root.is_integer is True and lower<=root<=upper:result.append((value.args[1],root,root))
        return result
    raise NoRationalTransform('Entrada no reducible a tramos polinómico-exponenciales.')


def tail_transform(amplitude,start):
    """Transform of amplitude[start+k], k>=0, by geometric derivatives."""
    if amplitude.has(sp.Mod):
        from .periodic_signals import wrapped_period, discrete_cycle, cycle_weight
        period = wrapped_period(amplitude, N)
        if period is not None:
            # Larger expansions can require a high-degree symbolic inversion.
            # Preserve the exact convolution in that case.
            if period[0] > 16:
                raise NoRationalTransform('Período extenso para la inversión simbólica.')
            cycle = discrete_cycle(amplitude, N)
            return cycle_weight(cycle, start, lambda n: Z**(start-n))/(1-Z**(-period[0]))
    k=sp.Dummy('k',integer=True,nonnegative=True);u=sp.Dummy('u')
    value=sp.expand_mul(sp.expand_power_exp(amplitude.subs(N,k+start).rewrite(sp.exp)))
    result=sp.S.Zero
    for term in sp.Add.make_args(value):
        polynomial=sp.S.One;constant=sp.S.One;ratio=sp.S.One
        for factor in sp.Mul.make_args(term):
            if not factor.has(k):constant*=factor;continue
            if factor.func==sp.exp:base=sp.E;exponent=factor.args[0]
            elif factor.is_Pow and not factor.base.has(k):base=factor.base;exponent=factor.exp
            else:polynomial*=factor;continue
            slope=sp.diff(exponent,k);offset=sp.expand(exponent-slope*k)
            if slope.has(k) or offset.has(k):raise NoRationalTransform('Exponente no lineal.')
            constant*=base**offset;ratio*=base**slope
        try:poly=sp.Poly(polynomial,k)
        except sp.PolynomialError as exc:raise NoRationalTransform('Entrada no polinómico-exponencial.') from exc
        degree=max(0,int(poly.degree()))
        ensure_working_set((degree+1)**2,bytes_per_sample=2048,live_arrays=8)
        geometric=1/(1-u);sums=[geometric]
        for _ in range(degree):geometric=sp.cancel(u*sp.diff(geometric,u));sums.append(geometric)
        result+=constant*sum(coefficient*sums[power[0]].subs(u,ratio/Z) for power,coefficient in poly.terms())
    return sp.cancel(result)


def unilateral(value,start,parts=False):
    from .z_direct_pairs import pieces
    prepared=pieces(value,sp.Integer(start),sp.oo)
    if prepared is None:prepared=segments(sp.expand_mul(value),sp.Integer(start),sp.oo)
    terms=[]
    for amplitude,lower,upper in prepared:
        checkpoint()
        if amplitude==0:continue
        if lower==upper:
            sample=amplitude.subs(N,lower)
            if sample.has(sp.nan,sp.zoo,sp.oo,-sp.oo):
                raise ValueError(f'f[n] no tiene valor finito en n={lower}.')
            terms.append(sample*Z**(-(lower-start)));continue
        try:
            leading=Z**(-(lower-start))*tail_transform(amplitude,lower)
            trailing=None if upper==sp.oo else -Z**(-(upper+1-start))*tail_transform(amplitude,upper+1)
        except NoRationalTransform:
            # Any finite forcing is a weighted sum of delayed impulses, even
            # when the corresponding infinite tail has no rational transform.
            if upper==sp.oo or upper-lower>=64:
                raise
            for index in range(int(lower),int(upper)+1):
                checkpoint()
                sample=sp.simplify(amplitude.subs(N,index))
                if sample.has(sp.nan,sp.zoo,sp.oo,-sp.oo):
                    raise ValueError(f'f[n] no tiene valor finito en n={index}.')
                if sample!=0:
                    terms.append(sample*Z**(start-index))
        else:
            terms.append(leading)
            if trailing is not None:
                terms.append(trailing)
    return terms if parts else sp.cancel(sum(terms,sp.S.Zero))


def forward_inverse(expression):
    value,numeric,_ = _invert_forward(expression)
    return value,numeric


def _zero_on_prefix(value,index,stop):
    for point in range(int(stop)):
        checkpoint()
        if sp.simplify(value.subs(index,point))!=0:
            return False
    return True


def _join_initial_branch(value,index):
    if not isinstance(value,sp.Piecewise) or len(value.args)!=2:
        return value
    (regular,active),(initial,otherwise)=value.args
    if otherwise is not sp.true or not isinstance(active,sp.GreaterThan) or active.lhs!=index:
        return value
    stop=active.rhs
    if isinstance(stop,sp.Integer) and _zero_on_prefix(regular-initial,index,stop):
        return regular
    return value


def _invert_forward(expression):
    from .z_inverse import inverse
    from .cas_engine import restore
    expression=sp.cancel(expression)
    if expression==0:return sp.S.Zero,False,sp.true
    numerator,denominator=map(lambda v:sp.Poly(v,Z),sp.fraction(expression))
    delay=max(0,int(denominator.degree()-numerator.degree()))
    # Decompose X(z)/z, then advance the inverse one index. This avoids
    # artificial delta[n] + delayed geometric terms for a plain exponential.
    rational=sp.cancel(expression*Z**delay/Z)
    result=inverse({'expression':rational,'roc':'right','include_samples':False,'start':0,'count':1})
    k=sp.Dummy('m',integer=True,nonnegative=True)
    value=restore(result['cas_encoded']).subs(N,k+1)
    # The same quadratic factor may come from a higher-order partial fraction
    # expansion and from a degree-two one. Use identical exact bases before
    # adding the free and forced responses or checking the starting samples.
    value=value.xreplace({root:sp.rootof(root.expr,root.index)
                          for root in value.atoms(sp.CRootOf) if root.poly.degree()==2})
    terms=[]
    for term in sp.Add.make_args(sp.expand_mul(value)):
        for gate in list(term.atoms(sp.Heaviside)):
            if gate.args[1]!=1:continue
            argument=sp.expand(gate.args[0])
            if argument.coeff(k)!=1:continue
            bound=sp.simplify(k-argument)
            if not bound.is_Integer:continue
            amplitude=term.xreplace({gate:sp.S.One})
            # For repeated poles the binomial factor already vanishes on
            # the excluded initial indices, so the step is redundant.
            if _zero_on_prefix(amplitude,k,bound):term=amplitude
        terms.append(term)
    value=sp.Add(*terms)
    if not value.has(sp.CRootOf,sp.Sum) and sp.count_ops(value)<250:
        value=_join_initial_branch(sp.factor_terms(sp.simplify(value)),k)
    value=value.subs(k,N-delay)
    if delay:value*=sp.Heaviside(N-delay,1)
    condition=restore(result['cas_domain_condition']) if result.get('cas_domain_condition') else sp.true
    return value,bool(result.get('display_numeric')),condition


def _input(request):
    from .scalar_expression import exact_constant,integer_value
    from .expression_definition import prepare
    coefficients=[exact_constant(v,parameters=True) for v in request['coefficients']]
    if any(v.has(N,T,Z,S,W) or v.has(sp.nan,sp.zoo,sp.oo,-sp.oo) for v in coefficients):raise ValueError('Los coeficientes deben ser constantes finitas, independientes de n.')
    while coefficients and coefficients[-1]==0:coefficients.pop()
    if not coefficients:raise ValueError('La ecuación no determina y[n]: todos sus coeficientes son cero.')
    if coefficients[0]==0:raise ValueError('a₀ no puede ser cero: debe permitir despejar y[n].')
    order=len(coefficients)-1;start=integer_value(request.get('start',0));count=integer_value(request.get('count',64))
    if count<1:raise ValueError('La cantidad de muestras debe ser positiva.')
    history=[] if order==0 else [sp.S.Zero]*order if request.get('rest',True) else [exact_constant(v,parameters=True) for v in request['initial']]
    if len(history)!=order:raise ValueError('Cargá '+str(order)+' valores: y['+str(start-1)+'], y['+str(start-2)+'], …, y['+str(start-order)+'].')
    if any(v.has(N,T,Z,S,W,sp.nan,sp.zoo,sp.oo,-sp.oo) for v in history):raise ValueError('Las condiciones iniciales deben ser constantes finitas.')
    definition=prepare(request['expression'],N,'discrete',(sp.Integer(start),sp.oo),
                       conditions=request.get('input_conditions',()),support_kind='recurrence_input')
    forcing=definition.expression
    if forcing.has(sp.DiracDelta) or any(axis.name in {T.name,Z.name,S.name,W.name,'tau'} for axis in forcing.free_symbols):
        raise ValueError('Usá n en f[n] e impulse(n−k) para impulsos discretos. Las variables t, z, s y w tienen otros dominios.')
    return coefficients,history,start,count,definition


def _wide_component(value):
    """Keep rational input digits and bound the history of long IIR records."""
    from fractions import Fraction
    # The expression editor preserves unevaluated powers such as 10**100.
    if value.is_Pow and value.base.is_Rational and value.exp.is_Integer:
        return _wide_component(value.base) ** int(value.exp)
    if value.is_Rational:
        return Fraction(int(value.p), int(value.q))
    # A binary64 conversion here can erase the entire residual before feedback.
    # Keep the full decimal range of a finite sample plus guard digits.
    return Fraction(str(value.evalf(384)))


def _bounded_component(value):
    exponent = value.numerator.bit_length() - value.denominator.bit_length()
    if value.denominator.bit_length() <= 8192:
        return value
    from fractions import Fraction
    shift = max(0, 4096 - exponent)
    return Fraction(round(value * (1 << shift)), 1 << shift)


def _wide_recurrence(coefficients, initial, forcing, start, count):
    """Rebuild from source before any rounding of nearly cancelling terms."""
    from collections import deque
    import numpy as np
    from .rational_frequency import mul, sub, real_float
    from .transform_samples import NumericSamplingError

    def parts(value):
        return tuple(map(_wide_component, value.as_real_imag()))

    ensure_working_set(len(coefficients), bytes_per_sample=8192, live_arrays=2)
    leading = coefficients[0]
    taps = [parts(sp.cancel(v/leading)) for v in coefficients[1:]]
    history = deque(map(parts, initial), maxlen=len(taps))
    output = np.empty(count, dtype=complex)
    for i in range(count):
        if i % 64 == 0:
            checkpoint()
        value = parts(sp.cancel(forcing.subs(N,start+i)/leading))
        for j, (coef, previous) in enumerate(zip(taps, history, strict=True)):
            if j and j % 256 == 0:
                checkpoint()
            value = sub(value, mul(coef, previous))
        output[i] = complex(real_float(value[0]), real_float(value[1]))
        if not np.isfinite(output[i]):
            raise NumericSamplingError('Una componente de la recurrencia queda fuera del rango numérico.')
        history.appendleft(tuple(map(_bounded_component, value)))
    return output


def _recurrence(coefficients, history, forcing, start, count):
    import numpy as np
    from scipy.signal import lfilter,lfiltic
    from .transform_samples import sample_pair,sample_budget,NumericSamplingError

    sample_budget(count,bytes_per_sample=2048,live_arrays=12)
    a=np.array([complex(*sample_pair(sp.cancel(v/coefficients[0]))) for v in coefficients])
    initial=np.array([complex(*sample_pair(v)) for v in history])
    inputs=[]
    for i in range(count):
        if i%64==0:checkpoint(i/max(count,1))
        exact_input=forcing.subs(N,start+i)
        if exact_input.is_finite is False:
            raise ValueError('f[n] no tiene valor finito en n='+str(start+i)+'.')
        inputs.append(complex(*sample_pair(sp.cancel(exact_input/coefficients[0]))))
    b=np.array([1.+0j])
    from .repeated_filter import RepeatedFilter
    from .equation_checks import ordinary_recurrence_range
    inputs=np.asarray(inputs)
    wide = len(a)>1 and any(
        max(abs(int(r.p)), int(r.q)) >= 2**53
        for expr in (*coefficients, *history, forcing) for r in expr.atoms(sp.Rational)
    )
    cascade=None if wide else RepeatedFilter.build(b,a)
    with np.errstate(all='ignore'):
        if wide:
            values=_wide_recurrence(coefficients,history,forcing,start,count)
        elif cascade is None:
            values=lfilter(b,a,inputs,zi=lfiltic(b,a,initial))[0]
        else:
            try:
                values,_=cascade.process(np.asarray(inputs),cascade.from_history(outputs=initial))
            except FloatingPointError as exc:
                raise NumericSamplingError(str(exc)) from exc
        if not wide and len(a)>1:
            # A regular-sized result can still lose most of its significant bits
            # when the input and delayed terms cancel at just one sample.
            unsafe=not np.isfinite(values).all() or not ordinary_recurrence_range(a,initial,inputs,values)
            if not unsafe:
                past=np.concatenate((initial[::-1],values))
                feedback=lfilter(abs(a[1:]),[1.],abs(past[:-1]))[len(initial)-1:]
                unsafe=np.any(abs(values)<(abs(inputs)+feedback)*2.**-20)
            if unsafe:
                values=_wide_recurrence(coefficients,history,forcing,start,count)
    if not np.isfinite(values).all():
        raise NumericSamplingError('La recurrencia excede el rango numérico en el intervalo elegido.')
    numeric=[sample_pair(v) for v in values]
    numeric_trace={'coefficients':[sample_pair(v) for v in a], 'history':[sample_pair(v) for v in initial], 'forcing_over_a0':[sample_pair(v) for v in inputs], 'normalization':str(coefficients[0])}
    return numeric,numeric_trace,(a,initial,values,np.asarray(inputs))


def numerical(request):
    if request.get('input_conditions'):
        raise ValueError('La recurrencia numérica requiere que sus condiciones estén resueltas.')
    coefficients,history,start,count,definition=_input(request)
    forcing=definition.expression
    if forcing.free_symbols-{N} or any(value.free_symbols for value in (*coefficients,*history)):
        raise ValueError('Asigná valores numéricos a los parámetros antes de resolver la recurrencia.')
    samples,trace,arrays=_recurrence(coefficients,history,forcing,start,count)
    from .equation_checks import difference
    checked=difference(request,{'origin':start,'numeric_samples':samples},arrays=arrays)
    return {'origin':start,'numeric_samples':samples,'recurrence_trace':trace,
            'residual_check':checked,'scope':f'Recurrencia desde n={start} con el historial indicado.'}


def _cycle_response(forcing, coefficients, start):
    """Propagate complete cycles and the unfinished prefix without root finding."""
    if len(coefficients)!=2 or not forcing.has(sp.Mod):
        return None
    from .periodic_signals import wrapped_period, discrete_cycle
    period = wrapped_period(forcing, N)
    if period is None or period[0]>16:
        return None
    ratio = sp.cancel(-coefficients[1]/coefficients[0])
    gain = sp.simplify(ratio**period[0])
    resonant = (gain-1).is_zero
    if resonant is None:
        return None
    origin, samples = discrete_cycle(forcing, N)
    size = len(samples)
    prefix = [sp.S.Zero]
    for k in range(size):
        sample = samples[(start+k-origin) % size]
        prefix.append(sp.cancel(ratio*prefix[-1]+sample/coefficients[0]))
    cycles = sp.floor((N+1)/size)
    remainder = sp.Mod(N+1,size)
    weight = cycles if resonant else (1-gain**cycles)/(1-gain)
    return sp.Piecewise(*(
        (ratio**k*prefix[-1]*weight+prefix[k], sp.Eq(remainder,k) if k<size-1 else True)
        for k in range(size)))


def _forced_response(forcing,coefficients,start,denominator):
    """Parameter-only guards select entire responses, never time intervals."""
    if (isinstance(forcing,sp.Piecewise) and forcing.args[-1].cond is sp.true
            and all(not guard.has(N) for _,guard in forcing.args)):
        transforms=[];responses=[];validities=[];numeric=False;remaining=sp.true
        for branch,guard in forcing.args:
            checkpoint()
            transform,response,display,valid=_forced_response(branch,coefficients,start,denominator)
            transforms.append((transform,guard))
            responses.append((response,guard))
            validities.append(sp.Implies(sp.And(remaining,guard),valid))
            remaining=sp.And(remaining,sp.Not(guard))
            numeric|=display
        return sp.Piecewise(*transforms),sp.Piecewise(*responses),numeric,sp.And(*validities)
    parts=unilateral(forcing,start,parts=True)
    transformed=sp.cancel(sum(parts,sp.S.Zero))
    response=_cycle_response(forcing,coefficients,start)
    if response is not None:return transformed,response,False,sp.true
    response=sp.S.Zero;numeric=False;conditions=[]
    for part in parts:
        checkpoint()
        component,display,valid=_invert_forward(sp.cancel(part/denominator))
        conditions.append(valid);response+=component;numeric|=display
    return transformed,response,numeric,sp.And(*conditions)


def solve(request):
    from .signal_notation import source
    from .cas_engine import encode
    from .cas_domains import bare
    coefficients,history,start,count,definition=_input(request)
    order=len(coefficients)-1
    forcing=definition.expression
    ensure_working_set(order*order,bytes_per_sample=2048,live_arrays=12)
    denominator=sum(a*Z**(-j) for j,a in enumerate(coefficients))
    correction=-sum(coefficients[j]*sum(history[r-1]*Z**(-(j-r)) for r in range(1,j+1)) for j in range(1,order+1))
    transformed=None;closed=True;conditions=[N>=start,sp.Ne(coefficients[0],0)]
    if order==0:
        zero_input=sp.S.Zero;zero_state=sp.cancel(forcing/coefficients[0]);numeric_display=False
    else:
        zero_input,numeric_display,valid=_invert_forward(sp.cancel(correction/denominator))
        conditions.append(valid)
        try:
            transformed,zero_state,display,valid=_forced_response(forcing,coefficients,start,denominator)
            conditions.append(valid);numeric_display|=display
        except NoRationalTransform:
            kernel,display,valid=_invert_forward(sp.cancel(1/denominator))
            conditions.append(valid);numeric_display|=display
            k=sp.Dummy('k',integer=True)
            zero_state=sp.Sum(kernel.subs(N,N-k)*forcing.subs(N,start+k),(k,0,N));closed=False
    def shift(value):return value.subs(N,N-start) if start and order else value
    exact=shift(zero_input+zero_state)
    if not exact.has(sp.CRootOf,sp.Sum) and sp.count_ops(exact)<250:exact=sp.factor_terms(sp.simplify(exact))
    validity=sp.And(*conditions)
    condition=str(validity)
    parameters=sorted(str(v) for v in forcing.free_symbols.union(*(a.free_symbols for a in [*coefficients,*history]))-{N})
    numeric=None;numeric_trace=None;numeric_notice='';residual_check={'status':'Sin muestras numéricas: residuo de registro no disponible.'}
    if request.get('include_samples',True) and not parameters:
        from .transform_samples import NumericSamplingError
        try:
            numeric,numeric_trace,arrays=_recurrence(coefficients,history,forcing,start,count)
            from .equation_checks import difference
            from .auxiliary import optional
            checked,check_notice=optional('Comprobación del residuo',lambda:difference(request,{'origin':start,'numeric_samples':numeric},arrays=arrays))
            if checked is not None:
                residual_check=checked
            elif check_notice:residual_check['status']=check_notice
        except NumericSamplingError as exc:
            numeric=None
            numeric_notice='La solución algebraica se conserva. No se generaron muestras: '+str(exc)
    def text(value):
        if numeric_display:
            from .numeric_modes import expression_source
            return expression_source(sp.N(value,17))
        return source(value)
    from .procedure import step
    from .equation_checks import difference_symbolic
    procedure=[]
    if order==0:
        procedure.append(step('Despeje sin memoria','División por a₀',str(coefficients[0])+'*y[n] = '+str(forcing),'y[n] = '+str(exact),conditions=condition,source='difference_equations.solve'))
    elif transformed is not None:
        procedure.extend([step('Transformar la entrada desde n₀','Transformada Z unilateral de f[n₀+k]',forcing,transformed,conditions='k >= 0; n₀ = '+str(start),source='difference_equations.unilateral'),
            step('Incorporar la prehistoria','Identidad unilateral de los retardos',str(denominator)+'*Y0(z) = F0(z) + C(z)','C(z) = '+str(correction),conditions=condition,interpretation='Y₀ transforma y[n₀+k]; los valores y[n₀−j] son datos independientes.',source='difference_equations.solve'),
            step('Despejar la salida transformada','División por el operador de la recurrencia',str(transformed+correction),sp.cancel((transformed+correction)/denominator),conditions=str(sp.Ne(denominator,0)),source='difference_equations.solve')])
    else:
        procedure.append(step('Entrada no racional','Convolución finita con el núcleo calculado',forcing,zero_state,conditions='n >= n₀',interpretation='La suma se conserva exacta; no se presenta como una forma cerrada.',source='difference_equations.solve'))
    procedure.append(step('Solución y dominio','Suma de entrada cero y estado cero',str(shift(zero_input))+' + '+str(shift(zero_state)),'y[n] = '+str(exact),conditions=condition,source='difference_equations.solve'))
    result = {'procedure':procedure,'input_definition':definition.metadata(),'calculation_notes':list(definition.extensions),'residual_check':residual_check,'operation':'Ecuación en diferencias','result':source(exact),'display_result':text(exact),'display_numeric':numeric_display,'cas_encoded':encode(exact),'cas_domain_condition':encode(bare(validity)),'evaluated':closed,'closed_form':closed,'output_variable':'n','condition':condition,
            'equation_lhs':str(sum(a*sp.IndexedBase('y')[N-j] for j,a in enumerate(coefficients))),'order':order,'origin':start,'numeric_samples':numeric,'numeric_notice':numeric_notice,'recurrence_trace':numeric_trace,'parameters':parameters,'coefficients':[str(v) for v in coefficients],'initial':[str(v) for v in history],
            'zero_input':text(shift(zero_input)),'zero_state':text(shift(zero_state)),'system_expression':str(sp.cancel(1/denominator)),
            'unilateral_output':str(sp.cancel((transformed+correction)/denominator)) if transformed is not None else None,
            'scope':'La ecuación se impone desde n='+str(start)+'. Los valores anteriores indicados son condiciones iniciales; no se supone ni se reconstruye una historia infinita. La fórmula se aplica sólo en ese dominio. La cantidad de muestras controla el gráfico y la tabla, no trunca la solución algebraica.',
            'method':'Despeje algebraico de una ecuación sin memoria' if order==0 else 'Transformada Z unilateral y propiedades racionales' if closed else 'Respuesta de entrada cero más convolución discreta finita; no se obtuvo forma cerrada para la entrada'}

    from .auxiliary import optional
    check,notice=optional('Comprobación exacta de la recurrencia',
                          lambda:difference_symbolic(request,result,expressions=(exact,forcing,coefficients,history)))
    result['symbolic_check']=check or {'verified':None,'status':notice}
    return result


def summary(request,result):
    from .result_summary import Summary,Section,Formula
    start=result['origin']
    equation=result['equation_lhs']+' = '+request['expression']
    sections=[Section('Solución',paragraphs=[] if result['closed_form'] else ['La solución exacta queda expresada como una suma finita de convolución.'],formulas=[Formula('y[n] = '+result['display_result'],'y[n] = '+result['display_result'],numeric=result['display_numeric'])]),
        Section('Ecuación y condiciones iniciales',rows=[('Índice inicial n₀',str(start)),('Orden',str(result['order'])),*[(f'y[{start-k}]',value) for k,value in enumerate(result['initial'],1)]],formulas=[Formula(equation.replace(' = ',' == '),equation,numeric=True)]),
        Section('Aportes de la memoria y la entrada',paragraphs=['y_ic es la respuesta a la memoria inicial. y_f es la respuesta a la entrada desde reposo.'],formulas=[Formula('y_ic[n] = '+result['zero_input'],'y_ic[n] = '+result['zero_input'],numeric=result['display_numeric']),Formula('y_f[n] = '+result['zero_state'],'y_f[n] = '+result['zero_state'],numeric=result['display_numeric'])]),
        Section('Transferencia con condiciones iniciales nulas',formulas=[Formula('H(z) = '+result['system_expression'],'H(z) = '+result['system_expression'])]),
        Section('Dominio y método',rows=[('Validez',result['condition']),('Método',result['method'])],paragraphs=[result['scope']])]
    if result.get('symbolic_check'):
        check=result['symbolic_check'];sections.append(Section('Comprobación exacta de la fórmula',paragraphs=[check['status'],check.get('method','')],rows=[('Dominio',check.get('domain',result['condition']))],formulas=[Formula('r[n] = '+check['tail_residual'],'r[n] = '+check['tail_residual'])] if 'tail_residual' in check else []))
    if result.get('numeric_notice'):sections.append(Section('Muestras numéricas',paragraphs=[result['numeric_notice']]))
    if result.get('parameters'):sections.append(Section('Parámetros por asignar',paragraphs=[', '.join(result['parameters'])+'. La expresión se conserva; asigná valores para obtener muestras.']))
    if result.get('residual_check'):
        from .equation_checks import section
        sections.append(section(result['residual_check'],discrete=True))
    return Summary('Ecuación en diferencias',sections)
