"""Convolution and correlation in the worksheet using the shared signal engines."""
import sympy as sp

from .cas_transforms import _split_domain, bind_axes
from .inverse_frequency_domain import require_inverse_domain
from .jobs import checkpoint
from .symbolic import T, TAU, execute


FORMULA_COMMANDS = frozenset(('convolve','correlate'))
SAMPLE_COMMANDS = frozenset(('convolve_samples','correlate_samples'))


def coordinate_scope(calculator, name):
    return bind_axes(calculator,(T,TAU) if name=='correlate' else (T,))


def _time_domain(values, domains, interval):
    parameters = []
    for label, value, condition in zip(('primera','segunda'),values,domains):
        on_axis, independent = _split_domain(condition,T,value)
        try:
            require_inverse_domain({'input_frequency_condition':on_axis},value,interval,T)
        except ValueError as error:
            raise ValueError(f'Definí la {label} señal por tramos, con un valor en todo el intervalo de integración. Usá cero fuera del soporte.') from error
        parameters.append(independent)
    return parameters


def formula(calculator, name, args, domains, context_start):
    from .cas_engine import restore

    correlate = name=='correlate'
    if len(args) not in (3,4) or args[2]!=T or not all(isinstance(value,sp.Expr) for value in args[:2]):
        suffix = 'T' if correlate else 'causal o bilateral'
        raise ValueError(f'Usá {name}(primera,segunda,t) con dos fórmulas. El cuarto argumento opcional es {suffix}.')
    request = {'operation':'continuous_correlation' if correlate else 'continuous_convolution',
               'left':args[0], 'right':args[1]}
    if correlate:
        duration = args[3] if len(args)==4 else None
        if duration is not None and (not isinstance(duration,sp.Expr) or duration.free_symbols or
                                     duration.is_positive is not True or duration.is_finite is not True):
            raise ValueError('El período común T debe ser un número positivo y finito en segundos.')
        if duration is not None:
            request['period'] = duration
        # Both signals must be defined under every real shift of the lag.
        interval = sp.S.Reals
    else:
        mode = args[3] if len(args)==4 else sp.Symbol('causal')
        if mode not in (sp.Symbol('causal'),sp.Symbol('bilateral')):
            raise ValueError('El cuarto argumento de convolve admite causal o bilateral.')
        request['causal'] = mode == sp.Symbol('causal')
        interval = sp.Interval(0,sp.oo) if request['causal'] else sp.S.Reals
    parameters = _time_domain(args[:2],domains[:2],interval)
    checkpoint()
    result = execute(request)
    checkpoint()
    value = restore(result['cas_encoded'])
    output = TAU if correlate else T
    inherited = calculator.contexts[context_start:]
    context = {'coordinate_variable':output.name}
    if any(origin.get('numeric_origin') for origin in inherited):
        context['numeric_origin'] = True
    calculator.contexts[context_start:] = [context]
    calculator.operation_notices.append(result['scope'])
    calculator.domain_restrictions.extend((*parameters,*domains[3:]))
    return value


def samples(calculator, name, args, domains, origins, context_start):
    from .cas_dft import input_signal, record_context, sample_table
    from .operations import linear_convolution, linear_correlation

    if len(args)!=2:
        raise ValueError(f'Usá {name}(primera,segunda) con dos listas, vectores o registros discretos.')
    if sp.And(*domains) is not sp.true:
        raise ValueError('Asigná valores finitos a los parámetros de ambas secuencias antes de operar.')
    first, second = (input_signal(value,contexts,role='time') for value,contexts in zip(args,origins))
    correlate = name=='correlate_samples'
    checkpoint()
    output = (linear_correlation if correlate else linear_convolution)(first,second)
    checkpoint()
    calculator.operation_notices.append(
        'La primera columna indica el retardo entero k. Se usa el conjugado de la segunda secuencia.' if correlate else
        'La primera columna indica el índice n. El origen es la suma de los índices iniciales.'
    )
    calculator.operation_notices.append('Cálculo numérico en doble precisión, con cero fuera de cada registro.')
    table = sample_table(output)
    calculator.contexts[context_start:] = [record_context(output,table,axis_unit='retardo k' if correlate else None)]
    return table
