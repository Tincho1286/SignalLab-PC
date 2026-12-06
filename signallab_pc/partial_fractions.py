"""Stable polynomial/partial-fraction shape, including constant functions."""
import sympy as sp


def apart_list(expression,variable):
    if not expression.has(variable):return sp.S.One,sp.Poly(expression,variable),[]
    return sp.apart_list(expression,variable)


def coefficient_condition(values, leading=sp.S.One, *, coordinate=None):
    """Parameter values that keep the decomposition coefficients defined."""
    restrictions = [sp.Ne(leading,0)] if leading.free_symbols else []
    for value in values:
        if value.free_symbols:
            restrictions.extend(sp.Ne(power.base,0) for power in value.atoms(sp.Pow)
                                if power.exp.is_negative is True and power.base.free_symbols
                                and coordinate not in power.base.free_symbols)
    return sp.And(*restrictions)
