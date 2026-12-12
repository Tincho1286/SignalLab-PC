"""Exact real crossings of a guard built from one affine trigonometric carrier."""
import sympy as sp

from .jobs import checkpoint
from .resources import ResourceLimitError


def _carrier_roots(guard, carrier, domain):
    if any(power.base.has(carrier) and (power.exp.is_Integer is not True or abs(power.exp) > 4)
           for power in guard.atoms(sp.Pow)):
        return None
    roots = set()
    numerator, denominator = sp.fraction(sp.cancel(guard))
    for part in (numerator, denominator):
        if not part.is_polynomial(carrier) or sp.degree(part, carrier) > 4:
            return None
        if not part.has(carrier):
            continue
        zeros = sp.solveset(part, carrier, domain=domain)
        if zeros is sp.S.EmptySet:
            continue
        if not isinstance(zeros, sp.FiniteSet):
            return None
        roots.update(zeros)
    return roots


def _floor_real(value):
    # Direct symbolic floor can round inverse trig constants to a nearby
    # integer. Propose a candidate at high precision and verify its bounds.
    candidate = sp.floor(value.evalf(60))
    if not isinstance(candidate, sp.Integer):
        return None
    for integer in (candidate, candidate-1, candidate+1):
        fraction = sp.simplify(value-integer)
        if fraction.is_nonnegative is True and (1-fraction).is_positive is True:
            return integer
    return None


def _principal_angle(root, sine):
    margin = sp.simplify(1-sp.Abs(root))
    if (sp.Rational(1,2**52)-margin).is_positive is not True:
        return sp.asin(root) if sine else sp.acos(root)
    # Near a carrier peak integrate the small angle explicitly. Evaluating
    # acos after rounding its argument near ±1 loses the width of the band.
    small = 2*sp.asin(sp.sqrt(margin/2))
    if sine:
        return sp.sign(root)*(sp.pi/2-small)
    return sp.pi-small if root.is_negative is True else small


def trig_breakpoints(guard, variable, lower, upper, *, limit):
    """Find all interior crossings and poles on a finite real interval."""
    carriers = {term for term in guard.atoms(sp.sin, sp.cos, sp.tan) if term.has(variable)}
    if len(carriers) != 1 or guard.free_symbols-{variable}:
        return None
    carrier, = carriers
    phase = carrier.args[0]
    slope = sp.diff(phase,variable)
    if (slope.has(variable) or slope.is_real is not True or slope.is_zero is not False
            or slope.is_finite is not True):
        return None
    shift = phase.subs(variable,0)
    if shift.is_real is not True or shift.is_finite is not True:
        return None
    q = sp.Dummy('carrier_value', real=True)
    reduced = guard.xreplace({carrier:q})
    if reduced.has(variable):
        return None
    tangent = carrier.func == sp.tan
    domain = sp.S.Reals if tangent else sp.Interval(-1, 1)
    absolute = reduced.atoms(sp.Abs)
    if absolute == {sp.Abs(q)}:
        negative = _carrier_roots(reduced.xreplace({sp.Abs(q):-q}),q,domain.intersect(sp.Interval(-sp.oo,0)))
        positive = _carrier_roots(reduced.xreplace({sp.Abs(q):q}),q,domain.intersect(sp.Interval(0,sp.oo)))
        roots = None if negative is None or positive is None else negative | positive
    else:
        roots = _carrier_roots(reduced,q,domain)
    if roots is None:
        return None

    cycle = sp.pi if tangent else 2*sp.pi
    phases = {sp.pi/2} if tangent else set()
    for root in roots:
        if tangent:
            phases.add(sp.atan(root))
        elif carrier.func == sp.sin:
            angle = _principal_angle(root, sine=True)
            phases.update((angle, sp.pi-angle))
        else:
            angle = _principal_angle(root, sine=False)
            phases.update((angle, -angle))

    first, last = slope*lower+shift, slope*upper+shift
    if slope.is_negative is True:
        first,last = last,first
    elif slope.is_positive is not True:
        return None
    cuts = set()
    for base in phases:
        floor_left = _floor_real((first-base)/cycle)
        floor_negated_right = _floor_real((base-last)/cycle)
        if floor_left is None or floor_negated_right is None:
            return None
        start,stop = floor_left+1,-floor_negated_right-1
        if stop-start+1 > limit:
            raise ResourceLimitError('La cantidad de cruces trigonométricos excede la capacidad de integración. Reducí el intervalo o la frecuencia.')
        for k in range(int(start), int(stop)+1):
            checkpoint()
            cuts.add(sp.expand_mul((base+k*cycle-shift)/slope))
        if len(cuts) > limit:
            raise ResourceLimitError('La cantidad de cruces trigonométricos excede la capacidad de integración. Reducí el intervalo o la frecuencia.')
    return cuts
