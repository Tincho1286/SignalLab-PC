"""Exact rational LTI operations in the worksheet."""
import ast

import sympy as sp

from .cas_domains import bare, intrinsic_system_domain, remaining_domain
from .cas_system_context import combine, imported
from .cas_transforms import _split_domain, bind_axes
from .jobs import checkpoint
from .symbolic import N, S, T, TAU, W, Z, execute
from .system_algebra import excitation_transform, step_inversion_region


COMMANDS = frozenset(('tf','poles','zeros_of','bibo','impulse_response','step_response'))
TEMPORAL = frozenset(('impulse_response','step_response'))
ROCS = frozenset(('bibo',*TEMPORAL))


def coordinate_scope(calculator, name, arguments):
    position = 2 if name=='tf' else 1
    axis = arguments[position] if len(arguments)>position else None
    if not isinstance(axis,ast.Name) or axis.id not in ('s','z'):
        raise ValueError('Indicá la coordenada s para H(s) o z para H(z).')
    coordinate = S if axis.id=='s' else Z
    axes = (coordinate,N if coordinate==Z else T) if name in TEMPORAL else (coordinate,)
    return bind_axes(calculator,axes)


def vector_arguments(value, *, empty=False):
    if isinstance(value,sp.MatrixBase) and 1 in value.shape:
        value = list(value)
    if not isinstance(value,(list,tuple,sp.Tuple)) or (not empty and not value) or not all(isinstance(item,sp.Expr) for item in value):
        raise ValueError('Ingresá los coeficientes o datos iniciales como una lista o vector de expresiones escalares finitas.')
    return value


def _transfer(args):
    from .cas_engine import restore

    if len(args)!=3:
        raise ValueError('Usá tf(numerador,denominador,s) o tf(numerador,denominador,z).')
    coordinate = args[2]
    domain = 'digital' if coordinate==Z else 'analog'
    result = execute(dict(operation='system_analysis',domain=domain,b=vector_arguments(args[0]),
                          a=vector_arguments(args[1]),algebra_only=True))
    value = restore(result['cas_encoded'])
    condition = bare(restore(result['cas_domain_condition'])) if result.get('cas_domain_condition') else sp.true
    context = {'coordinate_variable':coordinate.name,**imported({'variable':coordinate.name},value,[])}
    return value,condition,context


def _model(source, coordinate):
    if not isinstance(source,sp.Expr) or source.has(sp.nan,sp.zoo,sp.oo,-sp.oo):
        raise ValueError('Ingresá una función de transferencia escalar y finita.')
    reserved = {axis.name for axis in (N,S,T,TAU,W,Z) if axis!=coordinate}
    if any(axis.name in reserved for axis in source.free_symbols) or not source.is_rational_function(coordinate):
        raise ValueError(f'Ingresá una transferencia racional en {coordinate}, sin otras variables de tiempo o frecuencia.')
    # Analyze the stored numerical model without introducing a nearby decimal
    # approximation. Its output still carries the numerical provenance.
    exact = source.xreplace({value:sp.Rational(value) for value in source.atoms(sp.Float)})
    reduced = sp.cancel(exact)
    numerator,denominator = map(lambda part:sp.Poly(part,coordinate),sp.fraction(reduced))
    return reduced,numerator,denominator


def _roots(polynomial, coordinate, condition, contexts, value):
    from .cas_engine import restore
    from .cas_roots import polynomial_roots

    system = combine(contexts,value,[]).get('system_context',{})
    if system.get('preserved') and system.get('roc_condition'):
        condition = remaining_domain(condition,bare(restore(system['roc_condition'])))
    if condition is not sp.true and not intrinsic_system_domain(value,condition,coordinate=coordinate,analysis=True):
        raise ValueError('La expresión tiene restricciones adicionales al dominio de una función racional. Revisá esas condiciones antes de buscar sus polos o ceros.')
    return polynomial_roots(polynomial.as_expr(),coordinate,sp.S.Complexes,sp.true)


def _system_inverse(value, coordinate, selectors, contexts, condition):
    digital = coordinate==Z
    if digital:
        from .cas_z import inverse_request, verify_inverse
        request = {'operation':'z_inverse_expression','expression':value}
    else:
        from .cas_laplace import inverse_request, verify_inverse
        request = {'operation':'inverse_laplace','expression':value}
    system = inverse_request(request,value,selectors,contexts)
    if not digital and request['interpretation']=='unilateral':
        if not selectors and not system.get('roc') and not sp.denom(value).has(S):
            request.update(interpretation='bilateral',laplace_roc='right')
        elif selectors or system.get('roc'):
            request.update(interpretation='bilateral',laplace_roc='right')
        else:
            raise ValueError('Indicá right, left o una recta σ dentro de la ROC para determinar el soporte de la respuesta.')
    checkpoint()
    result = execute(request)
    if digital:
        verify_inverse(value,result,system,condition)
    else:
        verify_inverse(value,request,result,system,condition)
    return request,result


def calculate(calculator, name, args, domains, context_start):
    from .cas_engine import restore

    origins = calculator.contexts[context_start:]
    if name=='tf':
        value,condition,context = _transfer(args)
        calculator.domain_restrictions.extend((*domains,condition))
        calculator.operation_notices.append('Coeficientes en potencias descendentes de s.' if args[2]==S else
                                            'Coeficientes ordenados desde z⁰ en potencias de z⁻¹.')
    else:
        valid_lengths = (2,3) if name in ROCS else (2,)
        if len(args) not in valid_lengths:
            raise ValueError(f'Usá {name}(H,s) o {name}(H,z). El argumento de ROC se admite en estabilidad y respuestas temporales.')
        source,coordinate = args[:2]
        digital = coordinate==Z
        model,num,den = _model(source,coordinate)
        on_axis,parameters = _split_domain(domains[0],coordinate,model)
        on_axis = bare(on_axis)
        context = {}
        calculator.domain_restrictions.extend((parameters,*domains[2:]))
        if name in ('poles','zeros_of'):
            if name=='zeros_of' and num.is_zero:
                raise ValueError('La transferencia nula vale cero en todo su dominio y no tiene una lista finita de ceros.')
            value = _roots(den if name=='poles' else num,coordinate,on_axis,origins,model)
            calculator.operation_notices.append('Raíces y multiplicidades de la transferencia reducida. La cancelación de factores no certifica estabilidad interna.')
        elif name=='bibo' and not digital and not num.is_zero and num.degree()>den.degree():
            value = sp.false
            calculator.operation_notices.append('H(s) es impropia. La respuesta contiene derivadas ideales de impulsos y el sistema no es BIBO estable.')
        else:
            if name=='bibo' and model.free_symbols-{coordinate}:
                raise ValueError('Asigná los parámetros de H antes de comprobar estabilidad, porque sus valores pueden cambiar los polos y sus cancelaciones.')
            request,result = _system_inverse(model,coordinate,args[2:],origins,on_axis)
            lower,upper = restore(result['roc_bounds_encoded'])
            calculator.operation_notices.append('Región de convergencia de H: '+result['roc']+'.')
            if name=='bibo':
                boundary = sp.S.One if digital else sp.S.Zero
                value = sp.And(lower<boundary,boundary<upper)
                if value not in (sp.true,sp.false):
                    raise ValueError('No se pudo certificar con exactitud si la frontera de Fourier pertenece a la ROC.')
                calculator.operation_notices.append('Estabilidad entrada–salida BIBO. La frontera de Fourier debe quedar estrictamente dentro de la ROC.')
            else:
                calculator.domain_restrictions.append(bare(restore(result['cas_domain_condition'])) if result.get('cas_domain_condition') else sp.true)
                if name=='step_response':
                    region = step_inversion_region(lower,upper,digital=digital)
                    transform = excitation_transform(model,coordinate,'step')
                    result = execute({**request,**region,'expression':transform})
                    calculator.domain_restrictions.append(bare(restore(result['cas_domain_condition'])) if result.get('cas_domain_condition') else sp.true)
                    calculator.operation_notices.append('El escalón se aplica desde cero. Su región de convergencia se cruza con la del sistema antes de invertir.')
                value = restore(result['cas_encoded'])
                context['coordinate_variable'] = 'n' if digital else 't'
    if any(origin.get('numeric_origin') for origin in origins) or any(
        isinstance(arg,sp.Basic) and arg.has(sp.Float) for arg in args
    ):
        context['numeric_origin'] = True
    calculator.contexts[context_start:] = [context]
    return value
