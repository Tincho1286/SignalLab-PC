"""Stable polynomial/partial-fraction shape, including constant functions."""
import sympy as sp


def apart_list(expression,variable):
    if not expression.has(variable):return sp.S.One,sp.Poly(expression,variable),[]
    return sp.apart_list(expression,variable)


def exact_polynomial_roots(polynomial, *, prefer_radicals=False):
    """Use certified algebraic roots or a complete solution in radicals."""
    degree = polynomial.degree()
    roots = sp.roots(polynomial) if prefer_radicals else None
    if roots is not None and sum(roots.values()) == degree:
        return roots
    if degree > 2 and not (polynomial.as_expr().free_symbols-{polynomial.gen}):
        try:
            return dict(polynomial.all_roots(multiple=False, radicals=False))
        except (NotImplementedError, sp.PolynomialError):
            # Some coefficient domains, such as ZZ[pi], can still admit
            # a complete exact solution in radicals.
            pass
    if roots is None:
        roots = sp.roots(polynomial)
    if sum(roots.values()) != degree:
        raise ValueError('No se resolvieron todos los polos por métodos exactos. Probá el método numérico.')
    return roots


def coefficient_condition(values, leading=sp.S.One, *, coordinate=None):
    """Parameter values that keep the decomposition coefficients defined."""
    restrictions = [sp.Ne(leading,0)] if leading.free_symbols else []
    for value in values:
        if value.free_symbols:
            restrictions.extend(sp.Ne(power.base,0) for power in value.atoms(sp.Pow)
                                if power.exp.is_negative is True and power.base.free_symbols
                                and coordinate not in power.base.free_symbols)
    return sp.And(*restrictions)
