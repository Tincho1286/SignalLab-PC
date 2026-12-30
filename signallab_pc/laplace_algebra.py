"""Bilateral Laplace: intersect half-plane ROCs, invert rational modes by support."""
import sympy as sp
from .partial_fractions import apart_list, exact_polynomial_roots
from .symbolic import parse, T, S, N, Z, W
from .jobs import checkpoint
from .resources import ensure_working_set
from .signal_notation import source


def roc_text(lower, upper):
    if lower == -sp.oo and upper == sp.oo:
        return 'Todo el plano s finito'
    if upper == sp.oo:
        return 'Re(s) > ' + str(lower)
    if lower == -sp.oo:
        return 'Re(s) < ' + str(upper)
    return str(lower) + ' < Re(s) < ' + str(upper)


def roc_fields(lower, upper):
    from .cas_engine import encode

    return {'roc':roc_text(lower,upper), 'roc_lower':str(lower), 'roc_upper':str(upper),
            'roc_bounds_encoded':encode(sp.Tuple(lower,upper))}


def convergence_condition(lower, upper):
    limits = []
    if lower != -sp.oo:
        limits.append(lower < sp.re(S))
    if upper != sp.oo:
        limits.append(sp.re(S) < upper)
    return sp.And(*limits)


def require_source_roc(expression, result, region):
    from .cas_domains import bare
    from .cas_engine import restore

    lower, upper = restore(result['roc_bounds_encoded'])
    if upper is sp.oo:
        sigma = sp.S.Zero if lower is -sp.oo else lower + 1
    else:
        sigma = upper - 1 if lower is -sp.oo else (lower + upper)/2
    typed = {bare(symbol):symbol for symbol in expression.free_symbols}
    check = bare(region).xreplace({sp.re(S):sigma, **typed})
    if sp.simplify(check) is not sp.true:
        raise ValueError('La ROC elegida no coincide con la de origen. Usá la ROC guardada o revisá la línea de inversión.')


def divergent_pole(definition,value,error,*,bilateral):
    from .expression_definition import attach

    lower = -sp.oo if bilateral else sp.S.Zero
    return attach({'operation':'Laplace bilateral' if bilateral else 'Laplace unilateral',
                   'result':str(sp.Integral(value*sp.exp(-S*T),(T,lower,sp.oo))),
                   'condition':'False','evaluated':False,'convergence_empty':True,
                   'output_variable':'s','scope':str(error)},definition)


def direct(request):
    from .expression_definition import prepare
    from .cas_integrals import NonintegrablePole
    definition=prepare(request['expression'],T,'continuous',(-sp.oo,sp.oo),request.get('input_conditions',()),'integration_interval')
    value = definition.integral_expression()
    if value.has(S, N, Z, W):
        raise ValueError('Laplace directa: ingresá x(t) usando t.')
    try:
        return _direct(definition,value)
    except NonintegrablePole as error:
        return divergent_pole(definition,value,error,bilateral=True)


def _direct(definition,value):
    from .expression_definition import attach
    from .periodic_signals import affine_train_term
    from .periodic_fourier import finite_laplace_piece,periodic_fourier_pair,periodic_integral,periodic_laplace
    from .periodic_support import split_periodic_support
    from .impulse_pairs import expand_real_impulses, fourier_pairs, ordinary_laplace

    periodic = periodic_fourier_pair(value,T,W) if value.has(sp.Mod) else None
    if (periodic is not None and periodic[0] != 0) or affine_train_term(value,T) is not None:
        spectrum = periodic[0] if periodic is not None else fourier_pairs(value,T,W)[0]
        return attach({'operation':'Laplace bilateral','output_variable':'s','evaluated':False,
            'result':str(sp.Integral(value*sp.exp(-S*T),(T,-sp.oo,sp.oo))),'condition':'False',
            'convergence_empty':True,'roc':'Vacía por persistencia en ambos semiejes',
            'roc_lower':'0','roc_upper':'0','boundary_fourier':str(spectrum),'boundary_distribution':True,
            'periodic_fourier_source':definition.source if periodic is not None else None,
            'scope':'La cola derecha requiere Re(s) > 0 y la izquierda requiere Re(s) < 0. En el eje imaginario la transformada de Fourier está definida como espectro de líneas.'},definition)
    # Distributions at t=0 belong to the full transform once, not to both
    # unilateral halves. Integrate singular additive terms separately.
    from .periodic_signals import ImpulseTrain
    regular = []; singular = []; trains = []
    lower_bound,upper_bound=-sp.oo,sp.oo
    base=value
    if value.has(ImpulseTrain):
        from .gated_impulse_trains import laplace_spans,partition_trains

        spans,base=partition_trains(value,T,require_roc=True)
        if spans:
            integral,lower_bound,upper_bound=laplace_spans(spans,S)
            trains.append(integral)
    for term in sp.Add.make_args(sp.expand_mul(expand_real_impulses(base,T))):
        (singular if term.has(sp.DiracDelta) else regular).append(term)
    from .procedure import step
    records=[];impulse = sp.S.Zero
    for term in singular:
        checkpoint()
        from .impulse_pairs import impulse_integral
        pair=impulse_integral(term,T,sp.exp(-S*T))
        current=pair if pair is not None else sp.integrate(term * sp.exp(-S*T), (T, -sp.oo, sp.oo))
        impulse+=current
        records.append(step('Aporte de impulso','Integración distribucional sobre toda la recta',term,current,conditions='El peso se incorpora una sola vez, también en t=0.',source='impulse_pairs.impulse_integral'))
    regular = sp.Add(*regular).rewrite(sp.Piecewise)
    split = split_periodic_support(regular,T,preserve_addends=True)
    if split is None:regular = sp.piecewise_fold(regular)
    try:
        if split is not None:
            regions=[(branch,sp.Interval(start,stop)) for branch,start,stop in split]
        else:
            from .periodic_support import axis_regions
            regions = axis_regions(regular, T) if isinstance(regular, sp.Piecewise) else [(regular, sp.S.Reals)]
    except (NotImplementedError, ValueError) as exc:
        if isinstance(regular,sp.Piecewise):
            pending=set().union(*(guard.free_symbols for _,guard in regular.args))-{T}
            if pending:
                names=', '.join(sorted(map(str,pending)))
                raise ValueError(f'Para determinar el soporte real, asigná los parámetros de las condiciones de tramo ({names}).') from exc
        raise ValueError('No se pudo determinar el soporte real de los tramos. Usá bordes temporales reales y condiciones sobre t.') from exc
    lower = lower_bound; upper = upper_bound; conditions = []; pieces = [impulse,*trains]
    u = sp.Dummy('u', positive=True)
    def half(value):
        if value == 0:return sp.S.Zero,-sp.oo,sp.true
        extension=periodic_laplace(value.xreplace({u:T}),T,S) if value.has(sp.Mod) else None
        if extension is not None:return extension,sp.S.Zero if extension!=0 else -sp.oo,sp.true
        return ordinary_laplace(value, u, S)
    for amplitude, region in regions:
        if amplitude == 0:
            continue
        intervals = region.args if isinstance(region, sp.Union) else [region]
        for interval in intervals:
            if isinstance(interval, sp.FiniteSet):
                continue  # Isolated ordinary values have zero integral.
            if not isinstance(interval, sp.Interval):
                raise ValueError('No se pudo expresar el soporte como intervalos reales.')
            a, b = interval.start, interval.end
            checkpoint()
            if a != -sp.oo and b != sp.oo:
                # A bounded time interval has no tail convergence restriction.
                # Applying a unilateral table to a clipped exponential can
                # otherwise report its un-clipped exponent as a false bound.
                period_area=periodic_integral(amplitude,T,a,b,laplace_variable=S) if amplitude.has(sp.Mod) else None
                pieces.append(period_area if period_area is not None else finite_laplace_piece(amplitude,T,S,a,b))
                records.append(step('Tramo temporal acotado','Integración en el intervalo real registrado',sp.Integral(amplitude*sp.exp(-S*T),(T,a,b)),pieces[-1],conditions='No se agregan restricciones de cola infinita a un tramo acotado.',source='laplace_algebra.direct'))
                continue
            if b == sp.oo:
                start = sp.S.Zero if a == -sp.oo else a
                part, plane, condition = half(amplitude.subs(T, u+start))
                pieces.append(sp.exp(-start*S)*part); lower = sp.Max(lower, plane); conditions.append(condition)
                records.append(step('Cola derecha','Traslación t=u+t₀ y Laplace unilateral',sp.Integral(amplitude*sp.exp(-S*T),(T,start,sp.oo)),pieces[-1],conditions='Re(s) > '+str(plane)+'; '+str(condition),source='laplace_algebra.direct'))
            if a == -sp.oo:
                end = sp.S.Zero if b == sp.oo else b
                part, plane, condition = half(amplitude.subs(T, end-u))
                pieces.append(sp.exp(-end*S)*part.subs(S, -S)); upper = sp.Min(upper, -plane); conditions.append(condition)
                records.append(step('Cola izquierda','Inversión t=t₀−u y sustitución s→−s',sp.Integral(amplitude*sp.exp(-S*T),(T,-sp.oo,end)),pieces[-1],conditions='Re(s) < '+str(-plane)+'; '+str(condition),source='laplace_algebra.direct'))
    condition = sp.simplify(sp.And(*conditions, lower < upper))
    evaluated = not sp.Add(*pieces).has(
        sp.LaplaceTransform, sp.Integral, sp.oo, sp.zoo, sp.nan)
    if condition == sp.false:
        result = sp.Integral(value*sp.exp(-S*T), (T, -sp.oo, sp.oo))
        evaluated = False
    else:
        result = sp.factor_terms(sp.Add(*pieces))
    hint = None
    if evaluated and not condition.free_symbols and condition == sp.true:
        if upper == sp.oo:
            hint = {'interpretation': 'bilateral', 'laplace_roc': 'right'}
        elif lower == -sp.oo:
            hint = {'interpretation': 'bilateral', 'laplace_roc': 'left'}
        elif not (lower.free_symbols or upper.free_symbols):
            hint = {'interpretation': 'bilateral', 'laplace_roc': 'line', 'sigma': str((lower+upper)/2)}
    answer={
        'operation': 'Laplace bilateral', 'result': str(result), 'output_variable': 's',
        'evaluated': bool(evaluated), 'condition': str(condition), 'convergence_empty': condition == sp.false,
        'roc': 'Vacía: las dos mitades no tienen una zona común de convergencia' if condition == sp.false else roc_text(lower, upper),
        'roc_lower': str(lower), 'roc_upper': str(upper), 'inverse_laplace_hint': hint,
        'scope': ('No existe una ROC abierta común. No se presenta la cancelación formal de las dos mitades como una transformada válida.' if condition == sp.false else
                  'Se integra sobre toda la recta temporal. La ROC es la intersección de las convergencias de t≥0 y t≤0; sus bordes están excluidos. Los impulsos se integran una sola vez. Las condiciones adicionales también deben cumplirse.')}
    if not evaluated and condition is not sp.false:
        answer.update(roc='No determinada', roc_lower=None, roc_upper=None,
                      scope='Quedó una integral pendiente. Los tramos resueltos no bastan para determinar la ROC.')
    if condition is sp.false:
        from .periodic_fourier import windowed_periodic_fourier
        from .periodic_generalized import continuous_spectrum
        spectrum=continuous_spectrum(value,T,W) if split is not None or trains else None
        if spectrum is None and split is not None:spectrum=windowed_periodic_fourier(value,T,W)
        if spectrum is None and not value.has(sp.Mod,ImpulseTrain):
            lines, remainder=fourier_pairs(value,T,W)
            if remainder==0 and lines.has(sp.DiracDelta):spectrum=lines
        if spectrum is not None:
            answer.update(boundary_fourier=str(spectrum),boundary_distribution=True,
                          periodic_fourier_source=definition.source)

    records.append(step('Franja común','Intersección de las convergencias',after=answer['roc'],conditions=condition,source='laplace_algebra.direct'))
    records.append(step('Resultado','Suma de los aportes compatibles' if condition is not sp.false else 'La definición queda sin evaluar por convergencia vacía',value,result,conditions=condition,source='laplace_algebra.direct'))
    answer['procedure']=records
    from .cas_engine import encode

    region = convergence_condition(lower,upper)
    if answer['evaluated']:
        answer.update(roc_fields(lower,upper),roc_condition_encoded=encode(region))
    return attach(answer,definition,exact=result,condition=sp.And(condition,region))


class PoleOnInversionLine(ValueError):
    """A vertical line cannot be certified within the convergence strip."""


def _right_of(pole, sigma, values):
    """Prove the selected vertical line is strictly to the right of a pole."""
    approximation = values.value(pole)
    sigma_numeric = values.value(sigma).real
    if abs(sigma_numeric-approximation.real) <= values.context.mpf('1e-65')*max(1, abs(approximation), abs(sigma_numeric)):
        raise PoleOnInversionLine('La línea coincide con la parte real de un polo o queda demasiado cerca para distinguirla con precisión. Elegí otro σ dentro de la ROC.')
    if isinstance(pole, sp.CRootOf):
        interval = pole._get_interval()
        for _ in range(256):
            lo, hi = (interval.a, interval.b) if pole.is_real else (interval.ax, interval.bx)
            if (sigma-sp.Rational(hi)).is_positive is True:
                return True
            if (sp.Rational(lo)-sigma).is_positive is True:
                return False
            interval = interval.refine()
    else:
        distance = sp.simplify(sigma-sp.re(pole))
        if distance.is_positive is True:
            return True
        if distance.is_negative is True:
            return False
    raise PoleOnInversionLine('La línea coincide con la parte real de un polo o no puede separarse de ella. Elegí otro valor de σ dentro de la ROC.')


def _shifted_product(expression):
    delay, rational = sp.S.Zero, sp.S.One
    for factor in sp.Mul.make_args(sp.factor_terms(expression)):
        if factor.func == sp.exp and factor.has(S):
            argument = sp.expand(factor.args[0])
            slope = argument.coeff(S)
            rest = sp.simplify(argument-slope*S)
            if rest.has(S) or slope.is_real is not True or slope.is_finite is not True:
                return None
            delay -= slope
            rational *= sp.exp(rest)
        else:
            rational *= factor
    return delay, rational


def rational_shift(expression):
    if not expression.has(sp.exp):
        rational = sp.cancel(expression)
        return (sp.S.Zero, rational) if rational.is_rational_function(S) else None
    numerator, denominator = expression.as_numer_denom()
    left, right = _shifted_product(numerator), _shifted_product(denominator)
    if left is None or right is None:
        return None
    delay = left[0]-right[0]
    rational = sp.cancel(left[1]/right[1])
    return (delay, rational) if rational.is_rational_function(S) else None


def inverse_shifted_sum(expression, request, mode, sigma, values):
    groups = {}
    for term in sp.Add.make_args(expression):
        numerator, denominator = term.as_numer_denom()
        # Distribute the numerator only. Expanding the reciprocal can hide
        # a shared exponential inside an additive denominator.
        for piece in sp.Add.make_args(sp.expand_mul(numerator)):
            checkpoint()
            pair = rational_shift(piece/denominator)
            if pair is None:
                return None
            delay, rational = pair
            groups[delay] = groups.get(delay, sp.S.Zero)+rational
    groups = {d: simplified for d, r in groups.items() if (simplified:=sp.cancel(r)) != 0}
    denominators = [sp.fraction(term)[1] for term in groups.values()]
    common = sp.Poly(sp.lcm(denominators,S),S)
    degree = max(0,common.degree())
    ensure_working_set(max(1,int(degree)**2),bytes_per_sample=1024,live_arrays=8)
    if mode=='line' and expression.free_symbols-{S}:
        raise ValueError('Asigná los parámetros antes de elegir una línea dentro de la ROC.')
    # Explicit roots help check cancellation across different time shifts.
    roots = exact_polynomial_roots(common, prefer_radicals=True)
    numerator = sp.Add(*(sp.exp(-delay*S)*sp.cancel(term*common.as_expr())
                         for delay,term in groups.items()))
    right,left = [],[]
    for pole,order in roots.items():
        checkpoint()
        if all(sp.simplify(sp.diff(numerator,S,k).subs(S,pole))==0 for k in range(order)):
            continue
        side = mode=='right' or (mode=='line' and _right_of(pole,sigma,values))
        (right if side else left).append(sp.re(pole))
    lower = sp.Max(*right) if right else -sp.oo
    upper = sp.Min(*left) if left else sp.oo
    # A canceled pole can lie on the requested line. Move the component
    # integrals to a line in the same region before adding them.
    if mode=='line' and any(sp.simplify(sp.re(pole)-sigma)==0 for pole in roots):
        distances = [d for pole in roots if (d:=sp.simplify(sp.re(pole)-sigma)).is_positive is True]
        sigma += sp.Min(*distances)/2 if distances else 1
    from .cas_engine import encode, restore
    components = []
    conditions = []
    for delay,term in groups.items():
        checkpoint()
        piece = inverse(dict(request,expression=sp.exp(-delay*S)*term,sigma=sigma),split_shifts=False)
        components.append(restore(piece['cas_encoded']))
        if piece.get('cas_domain_condition'):
            conditions.append(restore(piece['cas_domain_condition']))
    exact = sp.Add(*components)
    return {'operation':'Laplace inversa bilateral','result':str(exact),'cas_encoded':encode(exact),
            'cas_domain_condition':encode(sp.And(*conditions)),
            'component_denominator_encoded':encode(common.as_expr()),
            'output_variable':'t','evaluated':True,'method':'shifted_rational_sum',
            **roc_fields(lower,upper),
            'scope':'Se invierte cada componente racional con su desplazamiento. La región de convergencia corresponde a los polos que permanecen al sumar las componentes.'}


def inverse(request, *, split_shifts=True):
    from .numeric_modes import PoleValues, modal_expression, expression_source
    source_expression = request['expression']
    from .symbolic import scalar_formula
    expression = sp.powsimp(scalar_formula(source_expression))
    if expression.has(T, N, Z, W, sp.zoo, sp.nan, sp.oo):
        raise ValueError('Laplace inversa: ingresá X(s) usando s, con constantes finitas.')
    mode = request.get('laplace_roc', 'right')
    if mode not in ('right', 'left', 'line'):
        raise ValueError('Elegí una ROC derecha, izquierda o una línea interior.')
    line = request.get('sigma','0')
    sigma = sp.simplify(line if isinstance(line,sp.Expr) else parse(line)) if mode == 'line' else sp.S.Zero
    if mode == 'line' and (sigma.free_symbols or sigma.is_real is not True or sigma.is_finite is not True):
        raise ValueError('σ debe ser una constante real finita; admite pi, fracciones y notación científica.')
    from .laplace_impulse_inverse import inverse_impulse_laplace

    train = inverse_impulse_laplace(expression,S,T,mode=mode,sigma=sigma)
    if train is not None:
        from .cas_engine import encode

        waveform,lower,upper=train
        return {'operation':'Laplace inversa bilateral','result':str(waveform),'cas_encoded':encode(waveform),
                'output_variable':'t','evaluated':True,'method':'impulse_geometric_series',
                **roc_fields(lower,upper),
                'scope':'La serie geométrica de desplazamientos se desarrolla hacia el semieje que permite la ROC elegida. Cada término aporta un impulso con su área exacta.'}
    pair = rational_shift(expression)
    if pair is None:
        if split_shifts and expression.has(sp.exp):
            summed = inverse_shifted_sum(expression,request,mode,sigma,PoleValues())
            if summed is not None:
                return summed
        raise ValueError('La inversa bilateral admite términos racionales con desplazamientos reales o trenes geométricos de impulsos.')
    delay,rational = pair
    try:
        num, den = [sp.Poly(v, S) for v in sp.fraction(rational)]
        ensure_working_set(max(1, int(den.degree())**2), bytes_per_sample=1024, live_arrays=8)
        common, polynomial, parts = apart_list(rational, S)
    except (sp.PolynomialError, NotImplementedError) as exc:
        raise ValueError('La inversa bilateral admite X(s) racional con un desplazamiento global exp(-d*s), o sumas geométricas de trenes de impulsos.') from exc
    parameters = sorted(map(str, rational.free_symbols-{S}))
    if mode == 'line' and parameters:
        raise ValueError('Asigná los parámetros antes de elegir una línea dentro de la ROC.')
    numeric = not parameters
    values = PoleValues(); roots_cache = {}; poles = {}; terms = []; alias = False
    for factor, coefficient, denominator, order in parts:
        if coefficient.expr == 0:
            continue
        dummy = denominator.variables[0]
        if sp.expand(denominator.expr-(S-dummy)) != 0:
            raise ValueError('No se pudo normalizar la descomposición de X(s).')
        key = factor.as_expr()
        if key not in roots_cache:
            checkpoint()
            roots = [pole for pole, multiplicity in exact_polynomial_roots(factor).items() for _ in range(multiplicity)]
            roots_cache[key] = roots
            if numeric:
                values.values.update(values.match(factor, roots))
        for pole in roots_cache[key]:
            checkpoint()
            if pole not in poles:
                poles[pole] = mode == 'right' or (mode == 'line' and _right_of(pole, sigma, values))
            c = common*coefficient(pole)
            if c == 0:
                continue
            alias |= pole.has(sp.CRootOf) or sp.count_ops(pole) > 20
            if numeric:
                p = values.value(pole)
                point = sp.Float(str(p.real), 85)+sp.I*sp.Float(str(p.imag), 85)
                nc = values.value(common*coefficient(point))
            else:
                p = nc = None
            terms.append((pole, int(order), c, p, nc, poles[pole]))
    def real_part(pole):
        return pole if pole.is_real is True else sp.re(pole, evaluate=not pole.has(sp.CRootOf))
    right = [real_part(p) for p, side in poles.items() if side]
    left = [real_part(p) for p, side in poles.items() if not side]
    lower = sp.Max(*right, evaluate=not alias) if right else -sp.oo
    upper = sp.Min(*left, evaluate=not alias) if left else sp.oo
    tau = T-delay
    impulses = [common*c*sp.DiracDelta(tau, power) for (power,), c in polynomial.terms() if c]
    groups = {}
    for pole, order, c, _, _, side in terms:
        groups.setdefault(side, []).append(c*tau**(order-1)*sp.exp(pole*tau)/sp.factorial(order-1))
    exact = sp.Add(*impulses, *[(1 if side else -1)*sp.Heaviside(tau if side else -tau)*sp.Add(*items) for side, items in groups.items()])
    approximate = bool(numeric and alias)
    display_terms = []
    if approximate:
        numeric_terms = [{'pole': p, 'coefficient': c, 'order': m, 'right': side} for _, m, _, p, c, side in terms]
        real = all(c.is_real is True for c in num.all_coeffs()+den.all_coeffs())
        modes, fragments = modal_expression(numeric_terms, T, values, 'laplace', real, with_terms=True)
        display = sp.Add(*impulses, modes.subs(T, tau))
        text = expression_source(display)
        display_terms = [expression_source(v.subs(T, tau)) for v in fragments]+[source(v) for v in impulses]
        # RootOf bounds remain exact in the record; readable ROC uses evaluated numbers.
        lower_display = max((values.value(p).real for p, side in poles.items() if side), default=None)
        upper_display = min((values.value(p).real for p, side in poles.items() if not side), default=None)
        display_roc = roc_text(values.number(lower_display) if lower_display is not None else -sp.oo,
                               values.number(upper_display) if upper_display is not None else sp.oo)
    else:
        text = source(exact); display_roc = roc_text(lower, upper)
    decomposition=[str(common*polynomial.as_expr())] if not polynomial.is_zero else []
    for pole,order,c,point,nc,side in terms:
        p=str(values.complex_number(point)) if numeric else str(pole)
        coefficient=str(values.complex_number(nc)) if numeric else str(c)
        decomposition.append('('+coefficient+')/(s-('+p+'))^'+str(order))
    decomposition='+'.join(decomposition) or '0'
    if delay:decomposition='exp(-('+str(delay)+')*s)*('+decomposition+')'
    from .cas_engine import encode
    from .partial_fractions import coefficient_condition

    valid = coefficient_condition((term[2] for term in terms),den.LC())
    return {'decomposition':decomposition,'time_shift':('Se desplaza la señal completa en d='+str(delay)+'. La ROC se conserva.' if delay else ''),
        'cas_encoded': encode(exact), 'operation': 'Laplace inversa bilateral', 'result': str(exact), 'display_result': text,
        'cas_domain_condition': encode(valid),
        'display_terms': display_terms, 'display_numeric': approximate, 'display_precision': 17 if approximate else None,
        'output_variable': 't', 'evaluated': True, 'parameters': parameters,
        **roc_fields(lower,upper), 'roc':display_roc,
        'scope': 'La ROC determina el soporte de cada término: los polos a su izquierda generan términos derechos y los polos a su derecha generan términos izquierdos. Los polos repetidos añaden potencias del tiempo a las exponenciales. Los términos polinómicos generan impulsos o sus derivadas.'
                 + (' El factor exp(−d·s) desplaza toda la señal en d='+str(delay)+', sin cambiar la ROC.' if delay else '')
                 + (' La fórmula visible evalúa polos y coeficientes con al menos 17 cifras; la descomposición algebraica exacta se conserva en el resultado.' if approximate else '')}
