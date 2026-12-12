"""Exact interval notation for real functions with affine Min/Max switches."""

from functools import cache
from itertools import combinations, product

import sympy as sp
from sympy.core.relational import Relational

from .jobs import checkpoint


def explicit_intervals(value, variable):
    """Rewrite small, decidable branch partitions without sampling the result."""
    extrema = value.atoms(sp.Min, sp.Max)
    if (not extrema or not value.has(sp.Piecewise) or variable.is_real is not True
            or variable.is_integer is True or len(extrema) > 8
            or sum(1 for _ in sp.preorder_traversal(value)) > 500
            or value.has(sp.DiracDelta, sp.KroneckerDelta, sp.Integral, sp.Derivative, sp.Sum)):
        return value

    @cache
    def leaves(term):
        if term in extrema:
            children = [leaves(arg) for arg in term.args]
            if any(child is None for child in children):
                return None
            return frozenset().union(*children)
        slope = term.coeff(variable)
        offset = term - slope*variable
        if slope.is_Rational and offset.is_Rational:
            return frozenset({(slope, offset)})
        return None

    relations = value.atoms(Relational)
    if len(relations) > 12:
        return value
    # Include both order changes inside the extrema and zeros of the guards.
    # On each remaining open interval the signs of all these affine
    # differences are fixed, so one exact probe determines the branch.
    sites = set()
    for term in extrema:
        choices = leaves(term)
        if choices is None or len(choices) > 8:
            return value
        sites.update(_crossings(combinations(choices, 2)))
    for relation in relations:
        lhs, rhs = leaves(relation.lhs), leaves(relation.rhs)
        if lhs is None or rhs is None:
            return value
        sites.update(_crossings(product(lhs, rhs)))
    if not sites or len(sites) > 12:
        return value

    edges = [-sp.oo, *sorted(sites), sp.oo]
    ordered_extrema = sorted(extrema, key=sp.count_ops)
    branches = []
    for lower, upper in zip(edges, edges[1:]):
        checkpoint()
        if lower == -sp.oo:
            point = upper - 1
        elif upper == sp.oo:
            point = lower + 1
        else:
            point = (lower + upper)/2
        chosen = {}
        for term in ordered_extrema:
            args = tuple(arg.xreplace(chosen) for arg in term.args)
            select = min if term.func is sp.Min else max
            chosen[term] = select(args, key=lambda arg: arg.subs(variable, point))
        guards = {test: test.xreplace(chosen).subs(variable, point).doit() for test in relations}
        if any(flag not in (sp.true, sp.false) for flag in guards.values()):
            return value
        branches.append(value.xreplace({**chosen, **guards}))

    groups = {}
    # Keep discontinuities and isolated defined points. Where its value
    # agrees exactly, attach a boundary to an adjacent open segment.
    left_closed = [False]*len(branches)
    right_closed = [False]*len(branches)
    for index, edge in enumerate(edges[1:-1]):
        checkpoint()
        actual = value.subs(variable, edge)
        if branches[index].subs(variable, edge) == actual:
            right_closed[index] = True
        elif branches[index+1].subs(variable, edge) == actual:
            left_closed[index+1] = True
        else:
            groups.setdefault(actual, []).append(sp.FiniteSet(edge))
    for index, branch in enumerate(branches):
        interval = sp.Interval(edges[index], edges[index+1],
                               left_open=not left_closed[index], right_open=not right_closed[index])
        groups.setdefault(branch, []).append(interval)

    default = branches[-1]
    regions = [(branch, sp.Union(*intervals).as_relational(variable))
               for branch, intervals in groups.items() if branch != default]
    if len(regions) > 6:
        return value
    return sp.Piecewise(*regions, (default, sp.true), evaluate=False)


def _crossings(pairs):
    for (a, b), (c, d) in pairs:
        if a != c:
            yield (d - b)/(a - c)
