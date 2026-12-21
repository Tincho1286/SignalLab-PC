"""Exact real signs and zero sets of periodic carriers in the worksheet."""
import sympy as sp

from .jobs import checkpoint


def _sine_factors(value,variable):
    """Return period and two (slope, phase) pairs in half-turns per period."""
    if not value.is_Add or len(value.args)!=2 or value.free_symbols!={variable}:
        return None
    tones = []
    for term in value.args:
        gain,wave = term.as_independent(variable,as_Add=False)
        if wave.func not in (sp.sin,sp.cos) or not (gain.is_positive or gain.is_negative):
            return None
        angle = wave.args[0]
        slope = angle.coeff(variable)
        if not slope.is_positive and not slope.is_negative:
            return None
        phase = (angle-slope*variable)/sp.pi
        if not phase.is_Rational:
            return None
        if wave.func == sp.cos:
            phase += sp.S.Half
        if gain.is_negative:
            phase += 1
        tones.append((abs(gain),slope,phase))
    (g,a,c),(h,b,d) = tones
    ratio = b/abs(a)
    if g!=h or not ratio.is_Rational:
        return None
    # x = period*u. sin(A)+sin(B) has the sign of the product
    # sin((A+B)/2) * sin((A-B)/2 + pi/2), including coincident roots.
    p,q = sp.sign(a)*ratio.q,sp.Integer(ratio.p)
    return 2*sp.pi*ratio.q/abs(a),((p+q,(c+d)/2),(p-q,(c-d+1)/2))


def harmonic_relation(source,variable,domain):
    """Solve equal-amplitude comparisons on one exact cycle, then extend."""
    pair = _sine_factors(source.lhs-source.rhs,variable)
    if pair is None:
        return None
    period,factors = pair
    if any(not slope and phase.is_integer for slope,phase in factors):
        return domain if source.func(0,0) is sp.true else sp.EmptySet
    if domain == sp.S.Complexes:
        # This path is only used for equality. Affine real sine factors
        # have no additional complex zeros.
        domain = sp.S.Reals
    if isinstance(domain,sp.FiniteSet):
        return sp.ConditionSet(variable,source,domain)
    large = sum(abs(slope) for slope,_ in factors)>128
    if isinstance(source,sp.Equality) and (domain == sp.S.Reals or large):
        k = sp.Symbol('k')
        families = sp.Union(*(sp.ImageSet(sp.Lambda(k,period*(k-phase)/slope),sp.S.Integers)
                              for slope,phase in factors if slope))
        return families if domain == sp.S.Reals else families.intersect(domain)
    if large:
        return sp.ConditionSet(variable,source,domain)
    roots = set()
    for slope,phase in factors:
        for index in range(abs(int(slope))):
            roots.add(((index-phase)/slope)%1)
    boundaries = sorted(roots|{sp.S.Zero,sp.S.One})
    parts = []
    if source.func(0,0) is sp.true:
        parts.append(sp.FiniteSet(*(period*root for root in roots)))
    for left,right in zip(boundaries,boundaries[1:]):
        checkpoint()
        middle = (left+right)/2
        parity = sum(sp.floor(slope*middle+phase) for slope,phase in factors)
        if source.func((-1)**parity,0) is sp.true:
            parts.append(sp.Interval(period*left,period*right,left in roots,True))
    return repeat_real(sp.Union(*parts),period,domain)


def repeat_real(solution,period,domain):
    """Extend a one-period inequality answer before restricting the real axis."""
    if solution is sp.EmptySet or solution == sp.S.Reals:
        return solution.intersect(domain)
    base = solution.intersect(sp.Interval.Ropen(0,period))
    if base == sp.Interval.Ropen(0,period):
        return domain
    parts = base.args if isinstance(base,sp.Union) else (base,)
    if (isinstance(domain,sp.Interval) and domain.start.is_finite and domain.end.is_finite
            and all(isinstance(part,(sp.Interval,sp.FiniteSet)) for part in parts)):
        first,last = (sp.floor(edge/period) for edge in (domain.start,domain.end))
        if first.is_Integer and last.is_Integer and last-first<=64:
            intervals = []
            for multiple in range(int(first),int(last)+1):
                checkpoint()
                offset = multiple*period
                for part in parts:
                    if isinstance(part,sp.Interval):
                        intervals.append(sp.Interval(part.start+offset,part.end+offset,
                                                     part.left_open,part.right_open))
                    else:
                        intervals.append(sp.FiniteSet(*(point+offset for point in part)))
            return sp.Union(*intervals).intersect(domain)
    k,t = sp.symbols('k t')
    repeated = sp.ImageSet(sp.Lambda((k,t),k*period+t),sp.S.Integers,base)
    return repeated if domain == sp.S.Reals else repeated.intersect(domain)
