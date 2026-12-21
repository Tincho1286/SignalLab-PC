"""Separate finite support limits from the inequalities inside a period."""

import sympy as sp
from sympy.core.relational import Relational

from .jobs import checkpoint


def axis_regions(piece, variable, domain=sp.S.Reals):
    """Only infer sets when their coordinate is the requested axis.

    SymPy infers the variable from the guards, even when their sole
    symbol is a gain parameter unrelated to the integration variable.
    """
    if any(condition.free_symbols - {variable} for _, condition in piece.args):
        raise NotImplementedError('Los tramos dependen de parámetros además del eje de cálculo.')
    return piece.as_expr_set_pairs(domain=domain)


def split_periodic_support(value, variable, *, preserve_addends=False, require_wrap=True):
    if require_wrap and not value.has(sp.Mod):
        return None
    expression = value.rewrite(sp.Piecewise)
    if not preserve_addends:
        expression = sp.piecewise_fold(expression)
    conditions = {}
    points = set()
    for condition in expression.atoms(Relational):
        if condition.free_symbols != {variable} or condition.has(sp.Mod):
            continue
        checkpoint()
        try:
            region = condition.as_set()
        except (NotImplementedError, TypeError, ValueError):
            continue
        parts = region.args if isinstance(region,sp.Union) else (region,)
        boundaries = []
        for part in parts:
            if isinstance(part,sp.Interval):
                boundaries.extend(point for point in (part.start,part.end) if point.is_finite)
            elif isinstance(part,sp.FiniteSet):
                boundaries.extend(part)
            elif part != sp.S.EmptySet:
                break
        else:
            points.update(boundaries)
            conditions[condition] = region

    if not conditions:
        return None
    endpoints = [-sp.oo,*sorted(points),sp.oo]
    discrete = variable.is_integer is True
    result = []
    for lower,upper in zip(endpoints,endpoints[1:]):
        checkpoint()
        if lower == -sp.oo:
            probe = sp.S.Zero if upper == sp.oo else upper-1
        else:
            probe = lower+1 if upper == sp.oo else (lower+upper)/2
        truth = {condition:region.contains(probe) for condition,region in conditions.items()}
        if any(flag not in (sp.true,sp.false) for flag in truth.values()):
            return None
        branch = expression.xreplace(truth)
        if not discrete:
            result.append((branch,lower,upper))
            continue
        first = lower if lower == -sp.oo else sp.floor(lower)+1
        last = upper if upper == sp.oo else sp.ceiling(upper)-1
        if first <= last:
            result.append((branch,first,last))
        if upper.is_integer is True:
            result.append((expression.subs(variable,upper),upper,upper))
    return result


def finite_periodic_correction(value, variable, *, require_wrap=True):
    """Return the shared exterior expression and finite corrections to it."""
    parts=split_periodic_support(value,variable,preserve_addends=not variable.is_integer,
                                 require_wrap=require_wrap)
    if parts is None:return None
    left=parts[0][0]
    right=parts[-1][0]
    if left!=right and sp.simplify(left-right)!=0:return None
    return left,[(sp.simplify(branch-left),start,stop) for branch,start,stop in parts
                 if start.is_finite and stop.is_finite]
