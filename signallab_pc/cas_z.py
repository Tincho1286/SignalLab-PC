"""Select and preserve regions of convergence for worksheet Z transforms."""
import sympy as sp

from .cas_domains import bare, intrinsic_system_domain
from .cas_system_context import combine, imported, origin
from .symbolic import Z
from .transform_context import result_roc
from .z_algebra import laurent_support


def direct_context(request, result, value):
    record={'request':{**request,'expression':str(request['expression'])},'result':result}
    return imported({'variable':'z','system_roc':result_roc(record),'system_origin':origin(record)},value,[])


def remaining_domain(condition, roc_condition):
    constraints=set(sp.And.make_args(condition))
    certified=set(sp.And.make_args(roc_condition))
    return sp.And(*sorted(constraints-certified,key=sp.default_sort_key)) if certified<=constraints else condition


def _matching_context(contexts, value):
    context=combine(contexts,value,[]).get('system_context',{})
    return context if context.get('preserved') and context.get('domain')=='digital' else {}


def inverse_request(request, value, args, contexts):
    context=_matching_context(contexts,value)
    if args:
        selector=args[0]
        if selector in (sp.Symbol('right'),sp.Symbol('left')):
            spec={'mode':str(selector)}
        elif isinstance(selector,sp.Expr) and not selector.free_symbols and selector.is_positive is True and selector.is_finite is True:
            spec={'mode':'radius','radius':selector}
        else:
            raise ValueError('Elegí right, left o un radio real, positivo y finito dentro de la ROC.')
    else:
        spec=context.get('roc')
        if spec is None:
            if laurent_support(value) is None:
                raise ValueError('Indicá la ROC en el cuarto argumento (right, left o un radio interior), o usá una transformada Z de la hoja que ya tenga ROC.')
            spec={'mode':'right'}
    request.update(roc=spec['mode'],include_samples=False)
    if spec['mode']=='radius':
        request['radius']=str(spec['radius'])
    return context


def verify_inverse(value, result, context, on_axis):
    from .cas_engine import restore
    lower,upper=restore(result['roc_bounds_encoded'])
    on_axis=bare(on_axis)
    if context.get('roc_condition'):
        condition=bare(restore(context['roc_condition']))
        radius=lower+1 if upper==sp.oo else (lower+upper)/2
        typed={bare(symbol):symbol for symbol in value.free_symbols}
        at_radius=condition.xreplace({sp.Abs(Z):radius,**typed})
        agrees=at_radius is sp.true or sp.simplify(at_radius) is sp.true
        if not agrees:
            raise ValueError('La ROC elegida no coincide con la del resultado de origen. Usá la ROC guardada u otra fórmula de entrada.')
        on_axis=remaining_domain(on_axis,condition)
    if on_axis is sp.true or intrinsic_system_domain(value,on_axis,analysis=True,coordinate=Z):
        return
    # Certain nonrational pairs have a logarithmic singularity at an
    # endpoint. An exclusion can be consumed only when proved outside the
    # open annulus actually selected by the inverse engine.
    for restriction in sp.And.make_args(on_axis):
        if not isinstance(restriction,sp.Unequality):
            break
        try:
            roots=sp.solveset(restriction.lhs-restriction.rhs,Z,domain=sp.S.Complexes)
        except (TypeError,ValueError,NotImplementedError):
            break
        if roots is sp.S.EmptySet:
            continue
        if not isinstance(roots,sp.FiniteSet) or any(
            sp.Or(sp.Abs(root)<=lower,sp.Abs(root)>=upper) is not sp.true for root in roots
        ):
            break
    else:
        return
    raise ValueError('La fórmula tiene restricciones adicionales dentro de la ROC o el CAS no pudo verificarlas. Revisá el dominio antes de invertirla.')
