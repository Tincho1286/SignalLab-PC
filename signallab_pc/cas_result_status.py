"""Classify worker results without evaluating unresolved expressions."""

import re

LABELS={
    'exact':'Resultado exacto',
    'approximate':'Resultado aproximado',
    'conditioned':'Resultado sujeto a condiciones',
    'pending':'Resultado simbólico pendiente',
    'unevaluated':'Expresión sin evaluar por solicitud',
    'asymptotic':'Desarrollo asintótico con resto',
    'undefined':'Resultado indefinido',
    'extended':'Resultado en el dominio extendido',
}

UNAVAILABLE_FOR_REUSE = frozenset(('pending','unevaluated','asymptotic','undefined','extended'))


def result_can_be_reused(answer):
    encoded=answer.get('encoded_value') or ''
    # Older sheets may have labelled expansions with an O term as exact.
    return (answer.get('result_status') not in UNAVAILABLE_FOR_REUSE
            and isinstance(encoded,str) and 'Order(' not in encoded)


def reusable_expression(answer):
    return answer.get('expression') if result_can_be_reused(answer) else None


def _values(value,sp):
    if isinstance(value,dict):
        for key,item in value.items():
            yield from _values(key,sp)
            yield from _values(item,sp)
    elif isinstance(value,(list,tuple,sp.MatrixBase)):
        for item in value:yield from _values(item,sp)
    elif isinstance(value,sp.Basic):
        yield value


def explicit_function(term):
    """Recognize the dependent function in an explicit equation, including recalled cells."""
    import sympy as sp
    from sympy.core.function import AppliedUndef

    if not isinstance(term, sp.Equality) or not isinstance(term.lhs, AppliedUndef):
        return None
    lhs = term.lhs
    if (lhs.args and all(isinstance(arg, sp.Symbol) for arg in lhs.args)
            and len(set(lhs.args)) == len(lhs.args) and not term.rhs.has(lhs.func)):
        return lhs
    return None


def _extended_value(term, sp):
    # Infinity as an open interval endpoint is not a member of the solution.
    if not term.has(sp.oo, -sp.oo):
        return False
    nodes = sp.preorder_traversal(term)
    for node in nodes:
        if isinstance(node, sp.Interval):
            nodes.skip()
        elif node is sp.oo or node is -sp.oo:
            return True
    return False


def classify(value,*,conditioned=False,source='',approximate=False):
    import sympy as sp
    from sympy.core.function import AppliedUndef

    unresolved=(sp.Integral,sp.Sum,sp.Product,sp.Derivative,sp.Limit,
                sp.LaplaceTransform,sp.InverseLaplaceTransform)
    pending=undefined=extended=unknown=asymptotic=False
    for term in _values(value,sp):
        approximate=approximate or term.has(sp.Float)
        pending=pending or term.has(*unresolved)
        for group in term.atoms(sp.ConditionSet):
            if group.condition.free_symbols.intersection(group.bound_symbols):
                pending=True
            else:
                conditioned=True
        asymptotic=asymptotic or term.has(sp.Order)
        undefined=undefined or term.has(sp.zoo,sp.nan)
        extended=extended or _extended_value(term, sp)
        if term.has(AppliedUndef):
            unknown=unknown or explicit_function(term) is None or term.rhs.has(AppliedUndef)
    constructor=re.match(r'\s*(integral|derivative)\s*\(',source,re.IGNORECASE)
    if undefined:primary='undefined'
    elif pending:primary='unevaluated' if constructor else 'pending'
    elif unknown:primary='pending'
    elif asymptotic:primary='asymptotic'
    elif conditioned:primary='conditioned'
    elif approximate:primary='approximate'
    elif extended:primary='extended'
    else:primary='exact'
    qualifiers=[]
    if conditioned and primary!='conditioned':qualifiers.append('conditioned')
    if approximate and primary!='approximate':qualifiers.append('approximate')
    return primary,qualifiers
