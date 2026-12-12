"""Bounded Euler identities for the exact transform and integration tables."""
from itertools import islice
from math import comb

import sympy as sp

from .jobs import checkpoint


_CARRIERS = (sp.sin, sp.cos, sp.sinh, sp.cosh)
_MAX_TERMS = 256
_MAX_NODES = 1024


def euler_form(value, variable, *, quotients=False):
    """Rewrite only the carriers, without rewriting powers or changing support."""
    carriers = _CARRIERS + (sp.tan,sp.cot,sp.sec,sp.csc,sp.tanh,sp.coth,sp.sech,sp.csch) if quotients else _CARRIERS
    if not value.has(*carriers):
        return value
    if sum(1 for _ in islice(sp.preorder_traversal(value), _MAX_NODES + 1)) > _MAX_NODES:
        return value

    def rewrite(node):
        if node.func in carriers and node.has(variable):
            return node.rewrite(sp.exp)
        if node.func in (sp.Add, sp.Mul, sp.Pow):
            args = tuple(rewrite(arg) for arg in node.args)
            if args != node.args:
                return node.func(*args)
        return node

    return rewrite(value)


def _term_bound(value):
    if value.is_Add:
        count = sum(_term_bound(arg) for arg in value.args)
    elif value.is_Mul:
        count = 1
        for arg in value.args:
            count *= _term_bound(arg)
            if count > _MAX_TERMS:
                break
    elif value.is_Pow and value.exp.is_Integer and value.exp > 0:
        terms = _term_bound(value.base)
        if terms <= 1:
            return 1
        if max(value.exp, terms) > _MAX_TERMS:
            return _MAX_TERMS + 1
        count = comb(int(value.exp) + terms - 1, terms - 1)
    else:
        return 1
    return min(count, _MAX_TERMS + 1)


def exponential_expansion(value, variable):
    """Expose additive carriers, including products and positive integer powers."""
    checkpoint()
    if sum(1 for _ in islice(sp.preorder_traversal(value), _MAX_NODES + 1)) > _MAX_NODES:
        return None
    candidate = euler_form(value, variable)
    if _term_bound(candidate) > _MAX_TERMS:
        return None
    # Expand only the outer algebraic expression. In particular, a negative
    # power retains its denominator and the same singularities.
    def expand(node):
        if node.is_Add or node.is_Mul:
            node = node.func(*(expand(arg) for arg in node.args))
        elif node.is_Pow and node.exp.is_Integer and node.exp > 0:
            node = expand(node.base)**node.exp
        else:
            return node
        return sp.expand(node, deep=False, basic=False, power_base=False,
                         power_exp=False, log=False)

    return expand(candidate)
