"""Worksheet interpretation and convergence for Laplace pairs."""
import sympy as sp

from .cas_domains import bare, intrinsic_system_domain, remaining_domain
from .cas_system_context import combine, imported, origin
from .symbolic import S
from .transform_context import result_roc


def direct_context(request, result, value):
    record = {'request':{**request, 'expression':str(request['expression'])}, 'result':result}
    return imported({'variable':'s','system_roc':result_roc(record),'system_origin':origin(record)}, value, [])


def direct_interpretation(args):
    selector = args[0] if args else sp.Symbol('unilateral')
    if selector not in (sp.Symbol('unilateral'), sp.Symbol('bilateral')):
        raise ValueError('Elegí unilateral o bilateral como cuarto argumento de laplace.')
    return str(selector)


def inverse_request(request, value, args, contexts):
    from .cas_engine import restore

    system = combine(contexts,value,[]).get('system_context',{})
    context = system if system.get('preserved') and system.get('domain') == 'analog' else {}
    source = context.get('source_calculation',{})
    original = source.get('request',{})
    bounds = source.get('result',{}).get('roc_bounds_encoded')
    selector = args[0] if args else None
    if selector is None and original.get('operation') == 'laplace':
        if original.get('interpretation') != 'bilateral':
            selector = sp.Symbol('unilateral')
        elif bounds:
            lower, upper = restore(bounds)
            if upper is sp.oo:
                selector = sp.Symbol('right')
            elif lower is -sp.oo:
                selector = sp.Symbol('left')
            elif not (lower.free_symbols or upper.free_symbols):
                selector = (lower + upper)/2
        if selector is None:
            raise ValueError('Asigná los parámetros y elegí una línea real dentro de la ROC de la transformada bilateral.')
    if selector is None and context.get('roc'):
        spec = context['roc']
        selector = sp.Rational(str(spec['sigma'])) if spec['mode']=='line' else sp.Symbol(spec['mode'])
    if selector is None or selector == sp.Symbol('unilateral'):
        if original.get('interpretation') == 'bilateral':
            raise ValueError('La fórmula viene de una Laplace bilateral. Usá la ROC guardada o indicá una línea dentro de ella.')
        request['interpretation'] = 'unilateral'
    elif selector in (sp.Symbol('right'), sp.Symbol('left')):
        request.update(interpretation='bilateral',laplace_roc=str(selector))
    elif isinstance(selector,sp.Expr) and not selector.free_symbols and selector.is_real is True and selector.is_finite is True:
        request.update(interpretation='bilateral',laplace_roc='line',sigma=selector)
    else:
        raise ValueError('Elegí unilateral, right, left o una línea σ real y finita dentro de la ROC.')
    return context


def verify_inverse(value, request, result, context, condition):
    from .cas_engine import restore
    from .laplace_algebra import rational_shift

    condition = bare(condition)
    if context.get('roc_condition'):
        region = bare(restore(context['roc_condition']))
        if request['interpretation']=='bilateral':
            from .laplace_algebra import require_source_roc
            require_source_roc(value,result,region)
        condition = remaining_domain(condition,region)
    if condition is sp.true or intrinsic_system_domain(value,condition,coordinate=S):
        return
    if value.has(sp.exp):
        shifted = rational_shift(value)
        denominator = result.get('component_denominator_encoded')
        # A shifted sum can remove a singularity of one of its terms. The
        # inversion already checked the actual poles and the selected ROC.
        certificate = 1/restore(denominator) if denominator else shifted[1] if shifted is not None else None
        if certificate is not None and _shifted_domain(certificate, condition, rational_shift):
            return
    # The unilateral table also accepts principal branches, e.g. 1/sqrt(s).
    # Consume only exclusions proved to be genuine singularities of the input.
    if request['interpretation']=='unilateral' and _at_singularities(value,condition):
        return
    raise ValueError('La expresión tiene restricciones adicionales a las de sus polos. Revisá el dominio antes de invertirla.')


def _shifted_domain(certificate, condition, rational_shift):
    restrictions = []
    for term in sp.And.make_args(condition):
        if isinstance(term, sp.Unequality):
            # Divide out only a certified exponential, which has no zeros
            # in the finite plane. Keep all other restrictions intact.
            shifted = rational_shift(term.lhs-term.rhs)
            if shifted is not None:
                term = sp.Ne(shifted[1], 0)
        restrictions.append(term)
    remaining = sp.And(*restrictions)
    return remaining is sp.true or intrinsic_system_domain(certificate, remaining, coordinate=S)


def _at_singularities(value, condition):
    for term in sp.And.make_args(condition):
        if not isinstance(term,sp.Unequality) or term.free_symbols != {S}:
            return False
        try:
            zeros = sp.solveset(term.lhs-term.rhs,S,domain=sp.S.Complexes)
        except (TypeError,ValueError,NotImplementedError):
            return False
        if zeros is sp.S.EmptySet:
            continue
        if not isinstance(zeros,sp.FiniteSet) or any(
            not value.subs(S,zero).has(sp.nan,sp.zoo,sp.oo,-sp.oo) for zero in zeros
        ):
            return False
    return True
