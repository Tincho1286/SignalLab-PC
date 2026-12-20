"""Bounded Euler identities for the exact transform and integration tables."""
from functools import reduce
from itertools import islice
from math import comb

import sympy as sp

from .jobs import checkpoint


_CARRIERS = (sp.sin, sp.cos, sp.sinh, sp.cosh)
_MAX_TERMS = 256
_MAX_NODES = 1024


def continuous_envelope(value,variable):
    """Only multiply a continuous extension by a factor finite at the holes."""
    try:
        return sp.calculus.util.continuous_domain(value,variable,sp.S.Reals)==sp.S.Reals
    except (ValueError,NotImplementedError,TypeError):
        return False


def _harmonic_degree(node,q):
    if node==q:
        return 1
    if not node.has(q):
        return 0
    if node.is_Pow and node.exp.is_Integer:
        return abs(node.exp)*_harmonic_degree(node.base,q)
    if node.is_Add or node.is_Mul:
        return sum(_harmonic_degree(child,q) for child in node.args)
    return _MAX_TERMS+1


def cancel_harmonic_quotient(value, variable):
    """Cancel commensurate carriers before restricting a real identity to integers.

    Write q = exp(i*base*x). Only a Laurent polynomial in q is safe to
    evaluate at every phase. A remaining non-monomial denominator can have
    genuine poles and must go through the ordinary support checks.
    """
    if sum(1 for _ in islice(sp.preorder_traversal(value),_MAX_NODES+1))>_MAX_NODES:
        return None
    carriers,envelope=[],[]
    for factor in sp.Mul.make_args(value):
        (carriers if factor.has(sp.sin,sp.cos) else envelope).append(factor)
    wave=sp.Mul(*carriers)
    if not any(p.exp.is_negative and p.base.has(variable) for p in wave.atoms(sp.Pow)):
        return None
    amplitude=sp.Mul(*envelope)
    if not continuous_envelope(amplitude,variable):
        return None
    angles={}
    for node in wave.atoms(sp.sin,sp.cos):
        if not node.has(variable):
            continue
        arg=sp.expand(node.args[0])
        rate=arg.coeff(variable)
        offset=arg-rate*variable
        ratio=sp.cancel(rate/sp.pi)
        if not ratio.is_Rational or not ratio or offset.free_symbols or offset.is_real is not True:
            return None
        angles[node]=(ratio,offset)
    if not angles:
        return None
    base=reduce(sp.gcd,(abs(ratio) for ratio,_ in angles.values()))
    q=sp.Dummy('harmonic',nonzero=True)
    substitutions={}
    for node,(ratio,offset) in angles.items():
        order=ratio/base
        if not order.is_Integer or abs(order)>_MAX_TERMS:
            return None
        carrier=sp.exp(sp.I*offset)*q**order
        substitutions[node]=((carrier-1/carrier)/(2*sp.I) if node.func==sp.sin
                             else (carrier+1/carrier)/2)
    wave=wave.xreplace(substitutions)
    if wave.has(variable) or _harmonic_degree(wave,q)>_MAX_TERMS or not wave.is_rational_function(q):
        return None
    numerator,denominator=sp.fraction(wave)
    if max(_term_bound(numerator),_term_bound(denominator))>_MAX_TERMS:
        return None
    checkpoint()
    try:
        numerator,denominator=sp.fraction(sp.cancel(wave))
        divisor=sp.Poly(denominator,q)
        if not divisor.is_monomial or divisor.is_zero:
            return None
        coefficients={degree-divisor.degree():weight/divisor.LC()
                      for (degree,),weight in sp.Poly(numerator,q).terms()}
    except sp.PolynomialError:
        return None
    result=coefficients.get(0,sp.S.Zero)
    for order in sorted({abs(k) for k in coefficients if k}):
        positive=coefficients.get(order,sp.S.Zero)
        negative=coefficients.get(-order,sp.S.Zero)
        angle=order*base*sp.pi*variable
        result+=(positive+negative)*sp.cos(angle)+sp.I*(positive-negative)*sp.sin(angle)
    return amplitude*result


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
