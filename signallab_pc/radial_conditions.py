"""Simplify radial constraints without flattening disjunctions into intersections."""
import sympy as sp
from sympy.core.relational import Relational


def inversion_radius(request):
    if request.get('roc')!='radius':
        return sp.S.One
    from .symbolic import parse

    source = request.get('radius','1')
    radius = sp.simplify(source if isinstance(source,sp.Expr) else parse(source))
    if radius.free_symbols or radius.is_positive is not True or radius.is_finite is not True:
        raise ValueError('El radio de la ROC debe ser real, positivo y finito.')
    return radius


def _contradictory_ratios(parts, radius):
    """Test strict geometric constraints without assigning a symbolic pole."""
    inner, outer = [], []
    for part in parts:
        if not isinstance(part, sp.StrictLessThan) or part.rhs != 1 or not part.has(radius):
            continue
        factor, radial = part.lhs.as_independent(radius, as_Add=False)
        if radial == 1/radius:
            inner.append(factor)
        elif radial == radius:
            outer.append(factor)
    # Both ratios must be strictly below one, so their product must be
    # below one as well. The radius cancels on the open annulus.
    return any((a*b - 1).is_nonnegative is True for a in inner for b in outer)


def simplify_radial(condition, coordinate):
    radius = sp.Dummy('radius', nonnegative=True)
    radial = condition.subs(sp.Abs(coordinate), radius)

    def reduce(node):
        if node.func == sp.Or:
            return sp.Or(*(reduce(part) for part in node.args))
        if not node.has(radius):
            return node
        parts = node.args if node.func == sp.And else (node,)
        if _contradictory_ratios(parts, radius):
            return sp.false
        radial_parts = [part for part in parts if isinstance(part, Relational) and part.free_symbols == {radius}]
        if not radial_parts:
            return sp.And(*(reduce(part) if part.func == sp.Or else part for part in parts))
        try:
            # Convert each predicate separately. reduce_inequalities may leave
            # equivalent bounds in different forms (r < 1 and 1/r < 1).
            # Intersecting the real sets detects the contradiction exactly.
            region = sp.Intersection(sp.Interval(0, sp.oo),
                                     *(part.as_set() for part in radial_parts))
            reduced = region.as_relational(radius)
        except (NotImplementedError, ValueError, TypeError):
            return node
        return sp.And(reduced, *(reduce(part) if part.func == sp.Or else part
                                 for part in parts if part not in radial_parts))

    return reduce(radial).xreplace({radius: sp.Abs(coordinate)})


def radius_domain(condition, coordinate):
    """Keep holes and disconnected components when checking a saved domain."""
    radius = sp.Dummy('radius', real=True)
    radial = condition.xreplace({sp.Abs(coordinate):radius})
    if radial.free_symbols - {radius}:
        return None
    try:
        domain = radial.as_set().intersect(sp.Interval.open(0,sp.oo))
    except (TypeError, ValueError, NotImplementedError):
        return None
    return domain


def radius_interval(condition, coordinate):
    """Only a single interval can select the ROC automatically."""
    domain=radius_domain(condition,coordinate)
    return domain if isinstance(domain,sp.Interval) else None


def inverse_selector(condition, coordinate):
    interval = radius_interval(condition,coordinate)
    if interval is None:
        return None
    if interval.end == sp.oo:
        return {'mode':'right'}
    if interval.start == 0:
        return {'mode':'left'}
    # The desktop selector uses decimal numbers. Check its actual decimal
    # representation before offering it for a narrow annulus.
    radius = float((interval.start+interval.end)/2)
    if 0 < radius < float('inf') and interval.contains(sp.Rational(str(radius))) is sp.true:
        return {'mode':'radius','radius':radius}
    return None
