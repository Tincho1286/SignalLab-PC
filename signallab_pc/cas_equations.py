"""Worksheet entry points for the shared linear initial-value solvers."""
import sympy as sp

from .cas_domains import bare
from .cas_lti import vector_arguments
from .cas_transforms import _check_laplace_domain, _complete_sequence_domain, _split_domain, bind_axes
from .jobs import checkpoint
from .symbolic import N, T, execute


COMMANDS = frozenset(('ode_solve','recurrence'))


def coordinate_scope(calculator, name):
    if name=='recurrence':
        return bind_axes(calculator,(N,),sequence=True)
    return bind_axes(calculator,(T,))


def calculate(calculator, name, args, domains, context_start):
    from .cas_engine import restore

    discrete = name=='recurrence'
    if len(args) not in ((2,3,4) if discrete else (3,)) or not isinstance(args[1],sp.Expr):
        syntax = 'recurrence(a,f[,n0[,historial]])' if discrete else 'ode_solve(a,f,iniciales)'
        raise ValueError('Usá '+syntax+'. Ingresá la excitación como una fórmula escalar.')
    coefficients,forcing = vector_arguments(args[0]),args[1]
    coordinate = N if discrete else T
    on_axis,parameters = _split_domain(domains[1],coordinate,forcing)
    if discrete:
        start = args[2] if len(args)>=3 else sp.S.Zero
        if not isinstance(start,sp.Integer):
            raise ValueError('El índice inicial n₀ debe ser un entero.')
        initial = vector_arguments(args[3],empty=True) if len(args)==4 else []
        forcing = _complete_sequence_domain(calculator,forcing,on_axis,start,sp.oo)
        request = dict(operation='difference_equation',start=start,rest=len(args)<4,include_samples=False)
    else:
        initial = vector_arguments(args[2],empty=True)
        request = dict(operation='ode')
    checkpoint()
    result = execute({**request,'coefficients':coefficients,'initial':initial,'expression':forcing})
    checkpoint()
    if not discrete and result['order']:
        _check_laplace_domain(on_axis,forcing,unilateral=True)
    elif not discrete:
        parameters = sp.And(parameters,bare(on_axis))
    value = restore(result['cas_encoded'])
    condition = restore(result['cas_domain_condition'])
    calculator.domain_restrictions.extend((domains[0],parameters,*domains[2:],condition))
    calculator.operation_notices.append(result['scope'])
    if not discrete and result['order']:
        calculator.operation_notices.append('Para evaluar el valor de arranque de la parte ordinaria, usá el límite por la derecha en t=0.')
    check = result.get('symbolic_check',{})
    if check.get('verified') is not None:
        calculator.operation_notices.append(check['status'])
    context = {'coordinate_variable':coordinate.name}
    if any(item.get('numeric_origin') for item in calculator.contexts[context_start:]):
        context['numeric_origin'] = True
    calculator.contexts[context_start:] = [context]
    return value
