"""Exact direct-Z pairs on disjoint integer supports, before generic summation."""
import sympy as sp
from .symbolic import N,Z
from .jobs import checkpoint
from .algebraic_carriers import exponential_expansion


def intervals(region):
    if region is sp.S.EmptySet:return []
    if region==sp.S.Reals:region=sp.Interval(-sp.oo,sp.oo)
    if isinstance(region,sp.Union):
        items=[intervals(part) for part in region.args]
        return None if any(item is None for item in items) else [pair for item in items for pair in item]
    if isinstance(region,sp.FiniteSet):
        if any(value.is_integer is None for value in region):return None
        return [(value,value) for value in region if value.is_integer]
    if not isinstance(region,sp.Interval):return None
    lo=region.start if region.start==-sp.oo else sp.ceiling(region.start)
    hi=region.end if region.end==sp.oo else sp.floor(region.end)
    if region.left_open and lo==region.start:lo+=1
    if region.right_open and hi==region.end:hi-=1
    if not (lo==-sp.oo or isinstance(lo,sp.Integer)) or not (hi==sp.oo or isinstance(hi,sp.Integer)):return None
    return [(lo,hi)] if lo<=hi else []


def pieces(expression,lower,upper,*,preserve_structure=False,index=N):
    from .periodic_support import split_periodic_support
    split=split_periodic_support(expression,index)
    if split is not None:
        clipped=[]
        for branch,left,right in split:
            start,stop=sp.Max(left,lower),sp.Min(right,upper)
            if start<=stop:clipped.append((branch if preserve_structure else sp.simplify(branch),start,stop))
        return clipped
    if expression.has(sp.Mod):
        from .periodic_signals import wrapped_period
        if wrapped_period(expression,index) is not None:
            return [(expression if preserve_structure else sp.simplify(expression),lower,upper)]
    # Keep the explicitly completed sample separate before integer identities
    # such as sin(pi*n)=0 simplify the regular branch.
    from .expression_definition import fold_discrete_gates
    value=fold_discrete_gates(expression)
    # Resolve real absolute values and signs into their actual supports before
    # looking for geometric tails. An even exponential has two different ratios.
    value=sp.piecewise_fold(value.rewrite(sp.Piecewise))
    def branch(value):return value if preserve_structure else sp.simplify(value)
    if not isinstance(value,sp.Piecewise):return [(branch(value),lower,upper)]
    from .periodic_support import axis_regions
    try:parts=axis_regions(value,index)
    except (NotImplementedError,ValueError,TypeError):return None
    result=[];support=sp.Interval(lower,upper)
    missing=intervals(support-sp.Union(*[region for _,region in parts]))
    if missing is None or missing:return None
    for amplitude,region in parts:
        bounds=intervals(region.intersect(support))
        if bounds is None:return None
        result.extend((branch(amplitude),lo,hi) for lo,hi in bounds)
    return result


def tail(r,power,start):
    """Sum k^power*r^k from a positive integer start to infinity."""
    if power>=0:
        from .resources import ensure_working_set
        ensure_working_set(power+1,bytes_per_sample=8192,live_arrays=8)
        q=sp.Dummy('q');value=q**start/(1-q)
        for _ in range(power):checkpoint();value=sp.cancel(q*sp.diff(value,q))
        return value.subs(q,r)
    if start>24:return r**start*sp.lerchphi(r,-power,start)
    base=-sp.log(1-r) if power==-1 else sp.polylog(-power,r)
    return base-sp.Add(*[r**k/sp.Integer(k)**(-power) for k in range(1,int(start))])


def half(term,start):
    """Recognize shifted polynomial/exponential pairs and reciprocal powers."""
    # Rewriting powers as exponentials and distributing products can collect a
    # common exponential into an additive denominator. Restore the separable
    # factors before inspecting the affine power; grouping is not semantics.
    term=sp.factor_terms(sp.powsimp(term));shift=sp.S.Zero;power=0
    for factor in sp.Mul.make_args(term):
        base,exponent=factor.as_base_exp()
        if not isinstance(exponent,sp.Integer):continue
        try:polynomial=sp.Poly(base,N)
        except sp.PolynomialError:continue
        if polynomial.degree()==1:
            root=sp.cancel(-polynomial.nth(0)/polynomial.nth(1))
            if root.is_real is True and root.is_finite is True:shift=root;power=int(exponent);break
    k=sp.Dummy('k',integer=True)
    shifted=term.subs(N,k+shift)
    regular=sp.powsimp(sp.cancel(shifted/k**power))
    ratio=sp.simplify(regular.subs(k,k+1)/regular)
    coefficient=sp.simplify(regular.subs(k,0))
    if ratio.has(k,sp.nan,sp.zoo,sp.oo) or coefficient.has(k,sp.nan,sp.zoo,sp.oo):return None
    # A k-independent exact successive-term ratio certifies a geometric pair.
    # Expand numeric phases to Cartesian constants rather than principal
    # fractional powers of -1, which obscure real sinusoidal pairs.
    constant,dependent=ratio.as_independent(Z,as_Add=False)
    magnitude=sp.simplify(sp.Abs(constant))*sp.Abs(dependent)
    if constant.is_number:ratio=sp.expand_complex(constant)*dependent
    interior=magnitude<1
    # Ordinary boundary convergence is certified separately from an open Z
    # annulus. Dirichlet applies to reciprocal powers off resonance; powers
    # below -1 converge absolutely even at resonance. A step is excluded.
    boundary=sp.Or(interior,sp.And(sp.Eq(magnitude,1),sp.Ne(ratio,1) if power==-1 else sp.true)) if power<0 else interior
    lo=start-shift
    if not isinstance(shift,sp.Integer):
        # A noninteger centre is not a missing integer sample. Sum from the
        # actual integer support edge with the Hurwitz/Lerch geometric pair.
        if power<0:
            amplitude=sp.simplify(regular.subs(k,lo))
            return amplitude*sp.lerchphi(ratio,-power,lo),interior,boundary
        return None
    if power<0 and lo<=0:return None
    if lo<=0:
        prefix=sp.summation(shifted,(k,lo,0));lo=sp.S.One
        if prefix.has(sp.Sum,sp.nan,sp.zoo,sp.oo):return None
    else:prefix=sp.S.Zero
    return sp.simplify(prefix+coefficient*tail(ratio,power,lo)),interior,boundary


def interval(value,lower,upper):
    if value==0:return sp.S.Zero,sp.true,sp.true
    if lower==upper:return sp.simplify(value.subs(N,lower)*Z**(-lower)),sp.true,sp.true
    if value.has(sp.Mod):
        if lower.is_finite and upper.is_finite:
            from .resources import ensure_working_set
            ensure_working_set(int(upper-lower+1),bytes_per_sample=1024,live_arrays=8)
            terms=[]
            for index in range(int(lower),int(upper+1)):
                checkpoint()
                sample=sp.simplify(value.subs(N,index))
                if sample.has(sp.nan,sp.zoo,sp.oo,-sp.oo):return None
                if sample!=0:terms.append(sample*Z**(-index))
            return sp.Add(*terms),sp.true,sp.true
        from .periodic_signals import cycle_weight,discrete_cycle
        cycle=discrete_cycle(value,N)
        if cycle is not None:
            samples=cycle[1]
            if all(sample==0 for sample in samples):return sp.S.Zero,sp.true,sp.true
            if not any(sample.is_zero is False for sample in samples):return None
            if lower==-sp.oo and upper==sp.oo:
                return sp.S.Zero,sp.false,sp.false
            period=len(samples)
            right=lower.is_finite
            first=lower if right else upper-period+1
            numerator=cycle_weight(cycle,first,lambda index:Z**(-index))
            return numerator/(1-Z**(-period if right else period)),sp.Abs(Z)>1 if right else sp.Abs(Z)<1,sp.false
    if lower.is_finite and upper.is_finite:
        result=sp.summation(value*Z**(-N),(N,lower,upper))
        return None if result.has(sp.Sum,sp.nan,sp.zoo,sp.oo) else (result,sp.true,sp.true)
    if lower==-sp.oo and upper==sp.oo:
        left=interval(value,-sp.oo,sp.S.NegativeOne);right=interval(value,sp.S.Zero,sp.oo)
        return None if left is None or right is None else (left[0]+right[0],sp.And(left[1],right[1]),sp.And(left[2],right[2]))
    if value.has(sp.sin,sp.cos,sp.exp):
        from .harmonic_measures import discrete_tones

        tones=discrete_tones(value,N)
        if tones is not None:
            if not tones:return sp.S.Zero,sp.true,sp.true
            right=upper==sp.oo
            edge=lower if right else upper
            direction=1 if right else -1
            region=sp.Abs(Z)>1 if right else sp.Abs(Z)<1
            result=sp.Add(*(weight*Z**(-edge)*sp.exp(sp.I*frequency*edge)
                            /(1-(sp.exp(sp.I*frequency)/Z)**direction) for frequency,weight in tones))
            return result,region,region
    term=value*Z**(-N)
    if lower==-sp.oo:term=term.subs(N,-N);lower=-upper
    expanded=exponential_expansion(term,N)
    if expanded is None:return None
    results=[]
    for item in sp.Add.make_args(expanded):
        checkpoint()
        if item==0:continue
        pair=half(item,lower)
        if pair is None:return None
        results.append(pair)
    return sp.Add(*[p[0] for p in results]),sp.And(*[p[1] for p in results]),sp.And(*[p[2] for p in results])


def exclude_origin_pole(expression, condition):
    """An annulus advertised for a Laurent expression cannot include its pole."""
    if condition in (sp.true,sp.false):
        return condition
    try:
        if condition.subs(Z,0) is not sp.true:
            return condition
        if expression.is_rational_function(Z):
            pole = sp.fraction(sp.cancel(expression))[1].subs(Z,0) == 0
        else:
            # A left-sided series can include a finite number of positive
            # indices even when its negative-time tail is nonrational.
            at_zero = expression.subs(Z,0)
            pole = at_zero.is_finite is not True and sp.limit(expression,Z,0).is_infinite is True
        if pole:
            return sp.And(sp.Abs(Z)>0,condition)
    except (TypeError,ValueError,NotImplementedError):
        pass
    return condition


def ordinary_boundary(pair, frequency):
    """Evaluate a table pair only where the ordinary series was certified."""
    unit = sp.exp(sp.I*frequency)
    condition = pair['boundary_condition'].subs(Z,unit)
    if condition is sp.false:
        return None
    result = sp.simplify(pair['boundary_result'].subs(Z,unit))
    if result.has(sp.Sum,sp.oo,-sp.oo,sp.zoo,sp.nan):
        return None
    return result,condition


def _grows_on_tail(value, direction):
    if value.is_polynomial(N):
        return value.is_constant(N) is False
    if value.has(sp.sin, sp.cos, sp.exp, sp.Pow):
        from .harmonic_measures import polynomial_tone_power

        # A divergent mean square rules out convergence to zero even when
        # consecutive samples have no limiting ratio. Merge aliases first.
        if polynomial_tone_power(value, N, tail=direction) is sp.oo:
            return True
    term = value if direction == 1 else value.subs(N, -N)
    ratio = sp.hypersimp(term, N)
    if ratio is None:
        return False
    # Only strict growth is decisive. Unit ratios include convergent tails.
    return (sp.Abs(sp.limit(ratio, N, sp.oo)) > 1) is sp.true


def _growing_residue(value, direction):
    """A single growing subsequence rules out ordinary DTFT convergence."""
    from .periodic_signals import wrapped_period

    phases = sp.Tuple(*value.atoms(sp.Mod))
    cycle = wrapped_period(phases, N)
    if cycle is None or cycle[0] > 256:
        return False
    period = cycle[0]
    for residue in range(int(period)):
        checkpoint()
        fixed = value.xreplace({phase: phase.subs(N, residue) for phase in phases})
        subsequence = sp.simplify(fixed.subs(N, period*N + residue))
        if subsequence.has(sp.nan, sp.zoo, sp.oo, -sp.oo):
            continue
        if _grows_on_tail(subsequence, direction):
            return True
    return False


def growing_tail(expression,lower,upper):
    """Prove unbounded growth on an infinite interval of the combined samples."""
    for value,lo,hi in pieces(expression,lower,upper) or ():
        if value == 0 or value.free_symbols != {N} or (lo.is_finite and hi.is_finite):
            continue
        # A nonconstant polynomial grows at either end even though its
        # successive-term ratio tends to one, just as for reciprocal powers.
        # A bounded additive remainder cannot cancel a growing polynomial.
        # Restrict this proof to integer residues with a fixed positive modulus.
        polynomial, remainder = value.as_independent(sp.Mod, as_Add=True)
        if (polynomial.is_polynomial(N) and polynomial.is_constant(N) is False
                and all(term.func is sp.Mod and term.args[0] == N
                        and isinstance(term.args[1], sp.Integer) and term.args[1] > 0
                        for term in sp.Add.make_args(remainder) if term != 0)):
            return True
        for edge,direction in ((hi,1),(lo,-1)):
            if edge.is_finite:
                continue
            checkpoint()
            if value.has(sp.Mod):
                if _growing_residue(value, direction):
                    return True
            elif _grows_on_tail(value, direction):
                return True
    return False


def direct_pairs(expression,lower,upper):
    parts=pieces(expression,lower,upper)
    if parts is None:return None
    results=[];segments=[];periodic_tail=False
    for value,lo,hi in parts:
        checkpoint();pair=interval(value,lo,hi)
        if pair is None:return None
        results.append(pair)
        periodic_tail|=value.has(sp.Mod) and (lo==-sp.oo or hi==sp.oo) and pair[2] is sp.false
        segments.append(dict(expression=str(value),lower=str(lo),upper=str(hi),transform=str(pair[0]),condition=str(pair[1])))
    from .radial_conditions import simplify_radial
    boundary_condition=sp.And(*[pair[2] for pair in results])
    closed=sp.simplify(sp.Add(*[pair[0] for pair in results]))
    condition = simplify_radial(exclude_origin_pole(closed,sp.And(*(pair[1] for pair in results))), Z)
    boundary={'segments':segments,'boundary_result':closed,'boundary_condition':boundary_condition,'periodic_tail':periodic_tail}
    if condition is sp.false:
        return {'result':sp.Sum(expression*Z**(-N),(N,lower,upper)),'condition':condition,'empty':True,**boundary}
    left_tail=any(value!=0 and lo==-sp.oo for value,lo,hi in parts)
    right_tail=any(value!=0 and hi==sp.oo for value,lo,hi in parts)
    support_hint=None if left_tail and right_tail else 'left' if left_tail else 'right'
    return {'result':closed,'condition':condition,'empty':False,'finite_support':not (left_tail or right_tail),
            'inverse_roc_hint':support_hint,**boundary}
