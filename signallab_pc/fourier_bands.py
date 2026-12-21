"""Closed Fourier inverse for ideal piecewise-constant frequency bands."""
import sympy as sp


def _split_mods(value, frequency, domain, terms):
    """Unwrap affine periodic coordinates over one canonical period."""
    bounds={domain.start,domain.end}
    wraps={}
    for term in terms:
        argument,period=term.args
        if not period.is_positive or not period.is_finite or period.free_symbols:
            return None
        argument=sp.expand(argument)
        slope=argument.coeff(frequency)
        offset=argument-slope*frequency
        if (offset.free_symbols or slope.free_symbols or slope.is_real is not True
                or slope.is_zero is not False or offset.is_real is not True):
            return None
        left=(slope*domain.start+offset)/period
        right=(slope*domain.end+offset)/period
        first=sp.floor(sp.Min(left,right))+1
        last=sp.ceiling(sp.Max(left,right))-1
        if not isinstance(first,sp.Integer) or not isinstance(last,sp.Integer) or last-first>128:
            return None
        bounds.update(sp.simplify((turn*period-offset)/slope) for turn in range(int(first),int(last)+1))
        if len(bounds)>129:return None
        wraps[term]=(argument,period)
    bounds=sorted(bounds,key=lambda point:float(point.evalf(25)))
    segments=[]
    for lower,upper in zip(bounds,bounds[1:]):
        if (lower<upper) is not sp.true:return None
        middle=(lower+upper)/2
        replacements={}
        for term,(argument,period) in wraps.items():
            turns=sp.floor(argument.subs(frequency,middle)/period)
            if not isinstance(turns,sp.Integer):return None
            replacements[term]=argument-period*turns
        segments.append((value.xreplace(replacements),sp.Interval(lower,upper)))
    return segments


def _folded_segments(value, frequency, domain):
    from .jobs import checkpoint
    pending=[(value,domain)]
    segments=[]
    while pending:
        checkpoint()
        expression,interval=pending.pop()
        wraps=expression.atoms(sp.Mod)
        if not wraps:
            segments.append((expression,interval))
            continue
        terms=[term for term in wraps if not term.has(*[other for other in wraps if other!=term])]
        split=_split_mods(expression,frequency,interval,terms)
        if split is None or len(segments)+len(pending)+len(split)>128:return None
        pending.extend(split)
    return segments


def _gain_and_delay(amplitude,frequency):
    """Separate the constant gains and delays of a sum of linear phases."""
    terms=[]
    for term in sp.Add.make_args(sp.expand_mul(amplitude)):
        if not term.has(frequency):
            terms.append((term,sp.S.Zero));continue
        gain,phase=sp.powsimp(term,combine='exp').as_independent(frequency,as_Add=False)
        if phase.func is not sp.exp:return None
        exponent=sp.expand(phase.args[0]);slope=exponent.coeff(frequency)
        remainder=exponent-slope*frequency;delay=sp.simplify(sp.I*slope)
        if remainder.has(frequency) or delay.has(frequency) or delay.is_real is not True:return None
        terms.append((gain*sp.exp(remainder),delay))
    return terms


def _bounded_piecewise_intervals(piece, frequency, segment, relations, limit):
    from .jobs import checkpoint
    from .resources import ResourceLimitError
    from .trig_breakpoints import trig_breakpoints

    if segment.start.is_finite is not True or segment.end.is_finite is not True:
        return None
    cuts = {segment.start, segment.end}
    for relation in relations:
        checkpoint()
        edge = relation.lhs-relation.rhs
        if not edge.has(frequency):
            continue
        try:
            roots = trig_breakpoints(edge,frequency,segment.start,segment.end,limit=limit-1)
        except ResourceLimitError:
            return None
        if roots is None:
            reduced = edge.xreplace({node:node.args[0] for node in edge.atoms(sp.Abs)})
            if (reduced.free_symbols-{frequency} or not reduced.is_polynomial(frequency)
                    or sp.degree(reduced,frequency) > 4):
                return None
            roots = sp.solveset(edge,frequency,domain=segment)
            if roots is sp.S.EmptySet:
                continue
            if not isinstance(roots,sp.FiniteSet):
                return None
        cuts.update(roots)
        if len(cuts) > limit+1:
            return None

    ordered = sorted(cuts,key=lambda value:value.evalf(30))
    pairs = []
    for left,right in zip(ordered,ordered[1:]):
        if (right-left).is_positive is not True:
            return None
        middle = (left+right)/2
        tests = {}
        for relation in relations:
            difference = sp.simplify((relation.lhs-relation.rhs).subs(frequency,middle))
            property_name = {
                '>':'is_positive', '>=':'is_nonnegative', '<':'is_negative',
                '<=':'is_nonpositive', '==':'is_zero', '!=':'is_nonzero',
            }[relation.rel_op]
            verdict = getattr(difference,property_name)
            if verdict is not None:
                tests[relation] = sp.S.true if verdict else sp.S.false
        for amplitude,condition in piece.args:
            test = condition.xreplace(tests)
            if test is sp.true:
                if amplitude.has(sp.nan,sp.zoo,sp.oo,-sp.oo):
                    return None
                pairs.append((amplitude,left,right))
                break
            if test is not sp.false:
                return None
        else:
            return None
    return pairs


def _band_intervals(value,frequency,domain,*,limit=128):
    from sympy.core.relational import Relational
    from .jobs import checkpoint
    from .periodic_signals import ImpulseTrain, PVCot
    # Discarding isolated points is valid only for ordinary densities.
    # An impulse can carry all its mass at such a point.
    if value.has(ImpulseTrain, sp.DiracDelta, PVCot):
        return None
    segments=_folded_segments(value,frequency,domain) if domain!=sp.S.Reals else [(value,domain)]
    if segments is None:return None
    intervals=[]
    covered=[]
    for value,segment in segments:
        checkpoint()
        piece=sp.piecewise_fold(value.rewrite(sp.Piecewise) if value.has(sp.Heaviside) else value)
        if isinstance(piece,sp.Piecewise):
            relations = {relation for _, condition in piece.args for relation in condition.atoms(Relational)}
            affine = True
            for relation in relations:
                edge=relation.lhs-relation.rhs
                edge=edge.xreplace({absolute:absolute.args[0] for absolute in edge.atoms(sp.Abs)})
                if edge.free_symbols-{frequency} or not edge.is_polynomial(frequency) or sp.degree(edge,frequency)>1:
                    affine = False
                    break
            try:
                pairs = piece.as_expr_set_pairs(domain=segment) if affine else _bounded_piecewise_intervals(
                    piece,frequency,segment,relations,limit)
            except (NotImplementedError,TypeError,ValueError):return None
            if pairs is None:
                return None
            if not affine:
                intervals.extend(pairs)
                covered.append(segment)
                if len(intervals)>limit:return None
                continue
        else:pairs=[(piece,segment)]
        for amplitude,region in pairs:
            for part in region.args if isinstance(region,sp.Union) else (region,):
                if isinstance(part,sp.FiniteSet) or part is sp.S.EmptySet:continue
                if not isinstance(part,sp.Interval) or amplitude.has(sp.nan,sp.zoo,sp.oo,-sp.oo):return None
                intervals.append((amplitude,part.start,part.end))
                covered.append(sp.Interval(part.start,part.end))
                if len(intervals)>limit:return None
    coverage=sp.Union(*covered)
    return intervals if coverage==domain else None


def discrete_band_energy(value, frequency):
    """Parseval on one period for a finite sum of delayed frequency bands."""
    intervals = _band_intervals(value,frequency,sp.Interval(-sp.pi,sp.pi))
    if not intervals:
        return None
    from .jobs import checkpoint
    from .resources import ensure_working_set
    terms = []
    for amplitude,lower,upper in intervals:
        modes = _gain_and_delay(amplitude,frequency)
        if modes is None:
            return None
        ensure_working_set(len(terms)+len(modes)**2,bytes_per_sample=1024,live_arrays=8)
        for gain,delay in modes:
            checkpoint()
            for other,other_delay in modes:
                difference = sp.simplify(delay-other_delay)
                area = (upper-lower if difference==0 else
                        (sp.exp(-sp.I*difference*upper)-sp.exp(-sp.I*difference*lower))/(-sp.I*difference))
                terms.append(gain*sp.conjugate(other)*area)
    energy = sp.simplify(sp.re(sp.Add(*terms))/(2*sp.pi))
    return energy if energy.is_finite is True and energy.is_nonnegative is True else None


def inverse_bands(value, frequency, time, *, discrete, period_origin=-sp.pi,trace=None):
    domain=sp.Interval(period_origin,period_origin+2*sp.pi) if discrete else sp.S.Reals
    intervals=_band_intervals(value,frequency,domain)
    if not intervals:return None
    baseline=sp.S.Zero
    impulses=sp.S.Zero
    if not discrete:
        left=next((amplitude for amplitude,a,_ in intervals if a==-sp.oo),None)
        right=next((amplitude for amplitude,_,b in intervals if b==sp.oo),None)
        if left is None or right is None or sp.simplify(left-right)!=0:return None
        bands=_gain_and_delay(left,frequency)
        if bands is None:return None
        baseline=left
        impulses=sp.Add(*(gain*sp.DiracDelta(time-delay) for gain,delay in bands))
    from .jobs import checkpoint
    groups={}
    for amplitude,lower,upper in intervals:
        checkpoint()
        amplitude=sp.simplify(amplitude-baseline)
        if amplitude==0:continue
        if lower==-sp.oo or upper==sp.oo:return None
        bands=_gain_and_delay(amplitude,frequency)
        if bands is None:return None
        for gain,delay in bands:
            shifted=time-delay
            width=upper-lower;center=(lower+upper)/2
            origin,terms=groups.setdefault(delay,([],[]))
            origin.append(gain*width/(2*sp.pi))
            terms.append(gain*sp.exp(sp.I*center*shifted)*sp.sin(width*shifted/2))
    inverse=[]
    for delay,(origin,terms) in groups.items():
        shifted=time-delay
        numerator=sp.Add(*terms)
        at_origin=sp.simplify(sp.Add(*origin))
        if numerator==0 and discrete:
            inverse.append(at_origin*sp.KroneckerDelta(time,delay))
        else:
            inverse.append(sp.Piecewise((at_origin,sp.Eq(time,delay)),(numerator/(sp.pi*shifted),True)))
    result=sp.Add(*inverse)+impulses
    if trace is not None:
        from .procedure import step
        if baseline!=0:
            trace.append(step('Componente de fondo','Par generalizado: exponencial en frecuencia e impulso temporal',baseline,impulses,conditions='Transformada inversa en sentido de distribuciones.',source='fourier_bands.inverse_bands'))
        for amplitude,lower,upper in intervals:
            amplitude=sp.simplify(amplitude-baseline)
            if amplitude==0:continue
            trace.append(step('Banda integrada','Separación del intervalo y aplicación del núcleo inverso',sp.Integral(amplitude*sp.exp(sp.I*frequency*time),(frequency,lower,upper))/(2*sp.pi),conditions='n entero; un período de 2π.' if discrete else 'Frecuencia angular; los valores aislados tienen medida nula.',interpretation='El intervalo y la amplitud son los efectivamente identificados en la definición.',source='fourier_bands.inverse_bands'))
        trace.append(step('Expresión temporal','Reunir las bandas y completar el valor en el centro',value,result,conditions='Índice entero' if discrete else 'Tiempo real',interpretation='En el centro se usa el área de la banda dividida por 2π; fuera se conserva la expresión de seno/exponencial calculada.',source='fourier_bands.inverse_bands'))
    return result


def frequency_definition(request):
    """Keep the formula separate from samples; use only fast, certified pairs."""
    from .symbolic import parse,W,N,T,S,Z
    from .expression_dialects import to_symbolic
    from .signal_notation import source
    from .cas_engine import encode
    text=to_symbolic(request['expression'])
    value=parse(text)
    if value.has(N,T,S,Z):raise ValueError('La definición de frecuencia usa w.')
    discrete=request.get('domain')=='discrete'
    output=N if discrete else T
    origin=parse(request['period_origin']) if discrete and request.get('period_origin') is not None else -sp.pi
    if origin.is_real is not True or origin.is_finite is not True or origin.free_symbols:
        raise ValueError('El origen del período de frecuencia debe ser real, finito y numérico.')
    known_period=not discrete or 'period_origin' in request or request.get('canonical_period',True)
    records=[]
    try:
        exact=inverse_bands(value,W,output,discrete=discrete,period_origin=origin,trace=records) if known_period else None
    except (NotImplementedError, ValueError, TypeError, ArithmeticError):
        exact=None
    inverse=None
    already_periodic=not value.has(W)
    if exact is not None:
        inverse={'procedure':records,'result':source(exact),'output_variable':str(output),'evaluated':True,'cas_encoded':encode(exact),
                 'scope':'Inversa de la definición algebraica completa. Los valores aislados de la frecuencia tienen medida nula.'}
    elif discrete and known_period and not value.has(sp.Piecewise) and sp.count_ops(value)<48:
        from .inverse_dtft_algebra import rational_z
        equivalent=rational_z(value)
        already_periodic=equivalent is not None
        if equivalent is not None and not equivalent.free_symbols-{Z}:
            num,den=sp.fraction(equivalent)
            if max(sp.degree(num,Z),sp.degree(den,Z))<=6:
                from .z_inverse import inverse as inverse_z
                try:
                    result=inverse_z({'expression':str(equivalent),'roc':'radius','radius':'1','include_samples':False})
                except ValueError:result=None
                if result and result.get('evaluated',True):
                    inverse={**result,'output_variable':'n','evaluated':True}
    scope='Definición algebraica en frecuencia, separada de su rejilla numérica.'
    if discrete and known_period:
        if not already_periodic and sp.count_ops(value)<48:
            from sympy.calculus.util import periodicity
            try:
                fundamental=periodicity(value,W)
                already_periodic=fundamental==0 or fundamental is not None and (2*sp.pi/fundamental).is_integer is True
            except (NotImplementedError,TypeError,ValueError,ArithmeticError):pass
        if not already_periodic:
            value=value.xreplace({W:sp.Mod(W-origin,2*sp.pi)+origin})
            text=source(value)
        scope+=' En discreto se extiende cada 2π la definición desde el origen '+str(origin)+' rad/muestra.'
    return {'definition':{'result':text,'output_variable':'w','frequency_units':'rad/muestra' if discrete else 'rad/s',
                          'evaluated':True,'cas_encoded':encode(value),'scope':scope},
            'inverse':inverse}
