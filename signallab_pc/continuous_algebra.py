"""Integrate ordinary and distributional signals on their actual real support."""
import sympy as sp
from sympy.integrals.transforms import IntegralTransformError

from .jobs import checkpoint
from .periodic_support import split_periodic_support
from .resources import ensure_working_set


def spans(value, variable, lower=-sp.oo, upper=sp.oo):
    parts = split_periodic_support(value,variable,preserve_addends=True,require_wrap=False)
    if parts is None:
        parts = [(value,-sp.oo,sp.oo)]
    for branch, first, last in parts:
        start, stop = sp.Max(first,lower), sp.Min(last,upper)
        if branch != 0 and (start < stop) is not sp.false:
            yield branch,start,stop


def _divergent_boundary(branch,variable,point,direction,u):
    """A positive leading term c/distance^p with p >= 1 is not integrable."""
    try:
        lead = branch.subs(variable,point+direction*u).as_leading_term(u)
        coefficient, power = lead.as_coeff_exponent(u)
    except (NotImplementedError, ValueError, TypeError):
        return False
    return not coefficient.has(u) and coefficient.is_positive is True and (power+1).is_nonpositive is True


def divergent_energy_pole(value,variable,lower,upper):
    """Reject confirmed non-integrable endpoints before numerical quadrature."""
    u=sp.Dummy('distance',positive=True)
    for branch,start,stop in spans(value,variable,lower,upper):
        checkpoint()
        if not any(p.exp.is_negative and p.base.has(variable) for p in branch.atoms(sp.Pow)):
            continue
        try:
            points=sp.singularities(branch,variable,domain=sp.S.Reals)
        except (NotImplementedError,ValueError,TypeError):
            continue
        if not isinstance(points,sp.FiniteSet):
            continue
        density=branch*sp.conjugate(branch)
        for point in points:
            if (start<=point) is not sp.true or (point<=stop) is not sp.true:
                continue
            for direction,active in ((1,point<stop),(-1,start<point)):
                if active is sp.true and _divergent_boundary(density,variable,point,direction,u):
                    return point
    return None


def nonnegative_integral(density, variable, lower, upper):
    """Check interior poles by real one-sided limits before integrating."""
    terms = []
    for branch, start, stop in spans(density,variable,lower,upper):
        checkpoint()
        definition = sp.Integral(branch,(variable,start,stop))
        try:
            points = sp.singularities(branch,variable,domain=sp.S.Reals)
        except (NotImplementedError, ValueError, TypeError):
            points = None
        if isinstance(points,sp.FiniteSet):
            internal = [p for p in points if (start < p) is sp.true and (p < stop) is sp.true]
            edges = [start,*sorted(internal,key=lambda p:float(p.evalf(25))),stop]
            u = sp.Dummy('distance',positive=True)
            for a,b in zip(edges,edges[1:]):
                for point,direction in ((a,1),(b,-1)):
                    if points.contains(point) is not sp.true:
                        continue
                    if _divergent_boundary(branch,variable,point,direction,u):
                        return sp.oo
        else:
            edges = [start,stop]
        for a,b in zip(edges,edges[1:]):
            try:
                if isinstance(points,sp.FiniteSet) and (points.contains(a) is sp.true or points.contains(b) is sp.true):
                    # Give the backend a positive distance from the pole so
                    # fractional powers stay on the correct real branch.
                    from_left = points.contains(a) is sp.true
                    local = sp.simplify(branch.subs(variable,a+u if from_left else b-u))
                    result = sp.integrate(local,(u,0,b-a))
                else:
                    result = sp.integrate(branch,(variable,a,b))
            except (IntegralTransformError,NotImplementedError,ValueError,TypeError):
                result = definition if (a,b)==(start,stop) else sp.Integral(branch,(variable,a,b))
            if result is sp.oo:
                return sp.oo
            if (result.has(sp.nan,sp.zoo) or result.is_extended_real is False
                    or result.is_extended_nonnegative is False):
                result = sp.Integral(branch,(variable,a,b))
            terms.append(result)
    return sp.Add(*terms)


def impulse_components(value, variable, *, causal=False):
    """Return ordinary part and normalized (position, derivative order, weight)."""
    from .impulse_pairs import affine_impulse, expand_real_impulses, impulse_integral

    regular, impulses = [], []
    for term in sp.Add.make_args(expand_real_impulses(value,variable)):
        atoms = term.atoms(sp.DiracDelta)
        if not atoms:
            regular.append(term)
            continue
        delta = next(iter(atoms))
        geometry = affine_impulse(delta,variable)
        order = delta.args[1] if len(delta.args)>1 else sp.S.Zero
        if len(atoms)!=1 or geometry is None or not isinstance(order,sp.Integer) or order<0:
            raise ValueError('Usá impulsos con raíces reales simples y pesos definidos en sus posiciones.')
        _,position = geometry
        for power in range(int(order)+1):
            kernel = (variable-position)**power/sp.factorial(power)
            coefficient = impulse_integral(term,variable,kernel,0 if causal else -sp.oo,sp.oo)
            if coefficient is None:
                raise ValueError('No se pudo determinar el peso o la derivada de un impulso.')
            if coefficient != 0:
                impulses.append((position,power,(-1)**power*coefficient))
    return sp.Add(*regular),impulses


def _supported_derivative(value, variable, order, causal):
    if order == 0:
        return value*sp.Heaviside(variable,1) if causal else value
    terms = []
    lower = sp.S.Zero if causal else -sp.oo
    for branch,start,stop in spans(value,variable,lower):
        checkpoint()
        gate = sp.Heaviside(variable-start,1)-sp.Heaviside(variable-stop,1)
        terms.append(sp.diff(branch,variable,order)*gate)
        for n in range(order):
            derivative = sp.diff(branch,variable,n)
            for point,direction,sign in ((start,'+',1),(stop,'-',-1)):
                if not point.is_finite:
                    continue
                weight = sp.limit(derivative,variable,point,dir=direction)
                if weight.is_finite is not True:
                    raise ValueError('La derivada distribucional requiere límites laterales finitos en los bordes del soporte.')
                if weight != 0:
                    terms.append(sign*weight*sp.DiracDelta(variable-point,order-1-n))
    return sp.Add(*terms)


def convolution(left, right, variable, *, causal=False, correlation=False, lag=None):
    left,left_impulses = impulse_components(left,variable,causal=causal)
    right,right_impulses = impulse_components(right,variable,causal=causal)
    output = lag if correlation else variable
    if correlation:
        right = sp.conjugate(right.subs(variable,-variable))
        right_impulses = [(-point,order,(-1)**order*sp.conjugate(gain))
                          for point,order,gain in right_impulses]
    lower = sp.S.Zero if causal else -sp.oo
    result = []
    x = sp.Dummy('coordinate',real=True)
    left_spans = list(spans(left,variable,lower))
    right_spans = list(spans(right,variable,lower))
    ensure_working_set(len(left_spans)*len(right_spans)+len(left_impulses)*len(right_impulses),
                       bytes_per_sample=2048,live_arrays=8)
    for a, alo, ahi in left_spans:
        for b, blo, bhi in right_spans:
            checkpoint()
            start = sp.Max(alo,output-bhi)
            stop = sp.Min(ahi,output-blo)
            inside = start < stop
            if inside is sp.false:
                continue
            integrand = sp.simplify(a.subs(variable,x)*b.subs(variable,output-x))
            area = _integrate_overlap(integrand,x,start,stop)
            result.append(area if inside is sp.true else sp.Piecewise((area,inside),(0,True)))
    for ordinary, impulses in ((right,left_impulses),(left,right_impulses)):
        if ordinary == 0:
            continue
        derivatives = {}
        for point, order, gain in impulses:
            checkpoint()
            if order not in derivatives:
                derivatives[order] = _supported_derivative(ordinary,variable,order,causal)
            result.append(gain*derivatives[order].subs(variable,output-point))
    for left_point,left_order,left_gain in left_impulses:
        for right_point,right_order,right_gain in right_impulses:
            result.append(left_gain*right_gain*sp.DiracDelta(output-left_point-right_point,left_order+right_order))
    return sp.simplify(sp.Add(*result))


def _integrate_overlap(integrand, variable, start, stop):
    from .harmonic_measures import _exponential_terms

    if integrand.has(sp.sin, sp.cos, sp.sinh, sp.cosh) and start.is_finite and stop.is_finite:
        terms = _exponential_terms(integrand, variable)
        if terms is not None and all(rate.is_zero is not None for rate, _ in terms):
            return sp.Add(*(weight * (stop-start if rate == 0 else
                          (sp.exp(rate*stop)-sp.exp(rate*start))/rate) for rate, weight in terms))
    area = sp.integrate(integrand,(variable,start,stop))
    if not area.has(sp.Integral):
        return area
    try:
        singularities = sp.singularities(integrand,variable,domain=sp.S.Reals)
    except (NotImplementedError,TypeError,ValueError):
        return area
    if not isinstance(singularities,sp.FiniteSet) or len(singularities)!=1:
        return area
    pole = next(iter(singularities))
    distance = sp.Dummy('distance',positive=True)
    # A shift to the distance from an exterior pole can expose a standard
    # primitive. The original interval excludes the pole in both cases.
    if (pole<start) is sp.true:
        value,bounds = pole+distance,(start-pole,stop-pole)
    elif (stop<pole) is sp.true:
        value,bounds = pole-distance,(pole-stop,pole-start)
    else:
        return area
    checkpoint()
    transformed = sp.factor_terms(integrand.subs(variable,value))
    candidate = sp.integrate(transformed,(distance,*bounds))
    if candidate.has(sp.Integral,sp.nan,sp.zoo,sp.oo,-sp.oo):
        return area
    return candidate


def _periodic_harmonic_correlation(left,right,variable,lag,duration):
    """Integrate equal Fourier harmonics exactly without generic quadrature."""
    from .harmonic_measures import _exponential_terms

    def coefficients(value):
        try:
            terms=_exponential_terms(value,variable)
        except (ValueError,TypeError,NotImplementedError,ArithmeticError):
            return None
        if terms is None:
            return None
        grouped={}
        for slope,weight in terms:
            checkpoint()
            index=sp.simplify(slope*duration/(2*sp.pi*sp.I))
            if not isinstance(index,sp.Integer):
                # Orthogonality is valid only when each frequency is a
                # proven integer harmonic of the selected common period.
                return None
            grouped[index]=grouped.get(index,0)+weight
        return grouped

    first,second=coefficients(left),coefficients(right)
    if first is None or second is None:
        return None
    products=[]
    for index in first.keys() & second.keys():
        checkpoint()
        products.append(first[index]*sp.conjugate(second[index])*sp.exp(2*sp.pi*sp.I*index*lag/duration))
    return sp.simplify(duration*sp.Add(*products))


def calculate(request):
    from .cas_engine import encode
    from .expression_definition import prepare
    from .periodic_signals import ImpulseTrain
    from .symbolic import N, S, T, TAU, W, Z, parse
    from .transform_status import closed

    operation = request['operation']
    correlation = operation == 'continuous_correlation'
    causal = not correlation and bool(request.get('causal',True))
    axis = TAU if correlation else T
    period = request.get('period') if correlation else None
    support = (sp.S.Zero,sp.oo) if causal else (-sp.oo,sp.oo)
    definitions = [prepare(request[name],T,'continuous',support) for name in ('left','right')]
    left, right = (item.expression for item in definitions)
    if any(value.has(TAU) for value in (left,right)):
        raise ValueError('Usá t en las dos fórmulas de entrada. La variable de retardo tau aparece en el resultado de la correlación.')
    if any(value.has(N,S,W,Z) for value in (left,right)):
        raise ValueError('Usá t como variable temporal en las dos fórmulas. La convolución y la correlación continuas operan en el tiempo.')
    duration = None
    if period not in (None,''):
        duration = sp.simplify(period if isinstance(period,sp.Expr) else parse(period))
        if duration.free_symbols or duration.is_positive is not True or duration.is_finite is not True:
            raise ValueError('El período común T debe ser una constante real, positiva y finita, en segundos.')
        for signal in (left,right):
            _require_period(signal,T,duration)
        integrand = left*sp.conjugate(right.subs(T,T-TAU))
        integral = sp.Integral(integrand,(T,0,duration))
        harmonic_pair = False
        if integrand.has(ImpulseTrain):
            result=integral
        else:
            result=_periodic_harmonic_correlation(left,right,T,TAU,duration)
            harmonic_pair=result is not None
            if not harmonic_pair:
                result=sp.simplify(integral.doit())
        scope = 'Integral sobre un período común T, sin normalizar. El retardo positivo desplaza la segunda señal hacia la derecha.'
        if harmonic_pair:scope+=' Se aplicó la ortogonalidad de armónicos exactos.'
    elif correlation:
        result = convolution(left,right,T,correlation=True,lag=TAU)
        scope = 'Integral bilateral sin normalizar. El retardo τ desplaza la segunda señal y se aplica conjugación a sus valores.'
    else:
        result = convolution(left,right,T,causal=causal)
        scope = ('Ambas entradas son cero para t<0; las fórmulas valen para t≥0.' if causal else
                 'Convolución bilateral. Cada expresión incluye su soporte temporal.')
    text = str(result)
    evaluated = closed(text)
    divergent = not evaluated and result.has(sp.oo,-sp.oo,sp.zoo,sp.nan) and not result.has(sp.Integral)
    if not evaluated:
        scope += (' La integral produjo un valor no finito o indefinido.' if divergent else
                  ' La fórmula incluye una integral pendiente. Revisá el soporte y las condiciones de convergencia.')
    response = {'operation':operation,'result':text,'evaluated':evaluated,'output_variable':axis.name,
                'scope':scope,'cas_encoded':encode(result),'period':str(duration) if duration is not None else None,
                'divergent':divergent,
                'input_definitions':{key:item.metadata() for key,item in zip(('left','right'),definitions)},
                'convention':('R(tau) = integral x(t) conjugate(h(t-tau)) dt' if correlation else
                              'integral x(tau) h(t-tau) d tau')}
    return plot_preview(response,result,axis,request.get('plot_window'))


def _require_period(signal, variable, duration):
    from .signal_period import expression_period

    known = expression_period(signal,variable)
    if known == 0 or (known is not None and (duration/known).is_integer is True):
        return
    # Deduced periods need not be fundamental. Reject only when there is an
    # exact finite counterexample to x(t+T)=x(t).
    for point in (sp.S.Zero,duration/2):
        before, after = signal.subs(variable,point), signal.subs(variable,point+duration)
        if before.is_finite is True and after.is_finite is True and sp.simplify(after-before).is_zero is False:
            raise ValueError(f'{duration} s no es un período común. La señal cambia entre t={point} y t={point+duration}.')


def plot_preview(result, value, variable, window):
    """Attach equivalent interval notation and sample it when a plot is requested."""
    if not result['evaluated']:
        return result
    from .auxiliary import optional, presentation
    from .affine_piecewise import explicit_intervals

    shown, _ = presentation('Notación por intervalos', lambda: explicit_intervals(value, variable), lambda: value)
    if shown != value:
        from .cas_engine import encode
        result = {**result, 'display_result': str(shown),'cas_encoded':encode(shown)}
    if window is None:
        return result
    from .symbolic import T, execute

    def sample():
        start, stop = window or _preview_interval(value, variable, result.get('period'))
        return execute(dict(operation='expression_grid', expression=str(shown.xreplace({variable: T})),
                            variable='t', start=start, stop=stop, count=1001, allow_distribution=True))

    grid, notice = optional('No se pudo graficar la fórmula', sample)
    if notice:
        return {**result, 'plot_notice': notice}
    return {**result, 'plot': grid}


def _preview_interval(value, variable, period):
    if period:
        from .scalar_expression import real_value
        half = real_value(period) / 2
        return -half, half
    regular, impulses = impulse_components(value, variable)
    intervals = [(first, last) for _, first, last in spans(regular, variable)]
    intervals.extend((point, point) for point, _, _ in impulses)
    if not intervals:
        return -5, 5
    first = min(a for a, _ in intervals)
    last = max(b for _, b in intervals)
    if first.is_finite and last.is_finite:
        margin = (last - first) / 10 if last > first else 1
        return float(first - margin), float(last + margin)
    if first.is_finite:
        return float(first - 1), float(first + 9)
    if last.is_finite:
        return float(last - 9), float(last + 1)
    return -5, 5
