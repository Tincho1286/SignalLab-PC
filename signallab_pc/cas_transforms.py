"""Worksheet commands using the shared symbolic transform engines."""
import sympy as sp

from .cas_assumptions import solution_domain, symbol
from .cas_domains import bare, intrinsic_system_domain
from .inverse_frequency_domain import exclusions, require_inverse_domain
from .jobs import checkpoint
from .symbolic import N, S, T, W, Z, execute


COMMANDS = {
    'fourier_transform': ('fourier_angular', T, W, 'rad/s'),
    'inverse_fourier_transform': ('inverse_fourier_angular', W, T, 'rad/s'),
    'dtft': ('dtft_expression', N, W, 'rad/muestra'),
    'inverse_dtft': ('inverse_dtft_expression', W, N, 'rad/muestra'),
    'z_transform': ('z_expression', N, Z, None),
    'inverse_z_transform': ('z_inverse_expression', Z, N, None),
    'laplace': ('laplace', T, S, None),
    'inverse_laplace': ('inverse_laplace', S, T, None),
}
SEQUENCE_ARGUMENT = sp.Symbol('n', real=True)


def coordinate_scope(calculator, name):
    _, source, target, _ = COMMANDS[name]
    return bind_axes(calculator,(source,target),sequence=source==N)


def bind_axes(calculator, axes, *, sequence=False):
    for axis in axes:
        if axis.name in calculator.variables or (axis.name in calculator.locals and calculator.locals[axis.name] not in (axis, SEQUENCE_ARGUMENT)):
            raise ValueError(f'Liberá {axis} con purge({axis}) o cambiá el nombre del parámetro antes de calcular la transformada.')
        if axis.name in calculator.assumptions:
            required = sp.S.Integers if axis.is_integer else sp.S.Complexes if axis in (S,Z) else sp.S.Reals
            allowed = solution_domain(symbol(axis.name, calculator.assumptions), calculator.assumptions)
            if required.is_subset(allowed) is not True:
                raise ValueError(f'El supuesto de {axis} restringe la coordenada de la transformada. Definí el soporte o la ROC en el cálculo.')
    # Delay integer identities until removable samples have been completed.
    return {axis.name:SEQUENCE_ARGUMENT if axis==N and sequence else axis for axis in axes}


def _split_domain(condition, axis, expression):
    axis_terms, parameters = [], []
    for term in sp.And.make_args(condition):
        (axis_terms if any(s.name == axis.name for s in term.free_symbols) else parameters).append(term)
    on_axis = sp.And(*axis_terms)
    symbols={}
    for parameter in expression.free_symbols:
        # A parameter can justify an axis condition, while its original
        # assumption stays on the output as a worksheet restriction.
        symbols.setdefault(parameter.name,set()).add(parameter)
    replacements={name:next(iter(matches)) for name,matches in symbols.items() if len(matches)==1}
    replacements[axis.name]=axis
    on_axis = on_axis.xreplace({s:replacements[s.name] for s in on_axis.free_symbols if s.name in replacements})
    return on_axis, sp.And(*parameters)


def _complete_sequence_domain(calculator, expression, condition, lower, upper):
    if condition is sp.true:
        return expression
    if not condition.free_symbols - {N}:
        try:
            real_index=SEQUENCE_ARGUMENT
            omitted = exclusions(condition.xreplace({N:real_index}),sp.Interval(lower,upper),real_index).intersect(sp.S.Integers)
        except (ValueError, TypeError, NotImplementedError):
            omitted = None
        if omitted is sp.S.EmptySet:
            return expression
        if isinstance(omitted, sp.FiniteSet):
            from .singularities import finite_extension
            extensions = []
            for point in omitted:
                checkpoint()
                if expression.subs(SEQUENCE_ARGUMENT, point).has(sp.nan, sp.zoo, sp.oo, -sp.oo):
                    try:
                        sample = finite_extension(expression, SEQUENCE_ARGUMENT, point)
                    except (ValueError, NotImplementedError) as error:
                        raise ValueError(f'La secuencia tiene un polo o carece de una extensión finita verificable en n={point}. Definí esa muestra por tramos.') from error
                    extensions.append((sample,sp.Eq(SEQUENCE_ARGUMENT,point)))
                    calculator.operation_notices.append(f'Muestra completada por límite bilateral en n={point}: {sample}.')
            return sp.Piecewise(*extensions,(expression,True)) if extensions else expression
    raise ValueError('La secuencia debe estar definida en el soporte indicado. Especificá por tramos las muestras fuera del dominio.')


def _check_time_domain(condition, expression):
    try:
        require_inverse_domain({'input_frequency_condition':condition}, expression, sp.S.Reals, T)
    except ValueError as error:
        raise ValueError('La señal debe estar definida en todo el tiempo. Usá tramos para indicar su soporte y sus valores fuera de él.') from error
    if condition is not sp.true:
        missing = exclusions(condition, sp.S.Reals, T)
        if isinstance(missing, sp.FiniteSet):
            from .singularities import finite_extension
            for point in missing:
                if expression.subs(T, point).has(sp.zoo, sp.nan, sp.oo, -sp.oo):
                    try:
                        finite_extension(expression, T, point)
                    except ValueError as error:
                        raise ValueError(f'La señal no tiene un valor finito por continuidad en t={point}. Un polo requiere un tratamiento generalizado explícito.') from error


def _check_laplace_domain(condition, expression, *, unilateral):
    # Individual undefined samples are immaterial for an ordinary integral.
    # Keep the distribution check and let the Laplace engine establish local
    # integrability, including singularities such as 1/sqrt(t) at t=0.
    if condition.free_symbols - {T} and intrinsic_system_domain(expression,bare(condition),coordinate=T):
        return
    interval = sp.Interval(0,sp.oo) if unilateral else sp.S.Reals
    try:
        require_inverse_domain({'input_frequency_condition':condition},expression,interval,T)
    except ValueError as error:
        scope = 't≥0' if unilateral else 'todo el eje temporal'
        raise ValueError(f'Definí por tramos la señal para {scope} y conservá el peso de cualquier impulso en ese intervalo.') from error


def _pending_formula(operation, definition):
    from .cas_engine import restore
    value = restore(definition['encoded_expression'])
    if operation in ('dtft_expression','z_expression'):
        from .symbolic import parse
        bounds = definition['support']
        kernel=Z**(-N) if operation=='z_expression' else sp.exp(-sp.I*W*N)
        return sp.Sum(value*kernel, (N, parse(bounds['lower']), parse(bounds['upper'])))
    if operation == 'fourier_angular':
        return sp.Integral(value*sp.exp(-sp.I*W*T), (T, -sp.oo, sp.oo))
    if operation == 'inverse_fourier_angular':
        return sp.Integral(value*sp.exp(sp.I*W*T), (W, -sp.oo, sp.oo))/(2*sp.pi)
    if operation == 'z_inverse_expression':
        raise ValueError('La inversa Z no obtuvo una expresión que se pueda guardar en el CAS.')
    if operation == 'laplace':
        return sp.Integral(value*sp.exp(-S*T),(T,-sp.oo,sp.oo))
    return sp.Integral(value*sp.exp(sp.I*W*N), (W, -sp.pi, sp.pi))/(2*sp.pi)


def calculate(calculator, name, args, domains, context_start):
    from .cas_engine import encode, restore
    operation, source, target, units = COMMANDS[name]
    valid_extra = {'dtft':5,'z_transform':5,'inverse_z_transform':4,'laplace':4,'inverse_laplace':4}
    valid_arity = len(args) in (3,valid_extra.get(name,3))
    input_coordinate = SEQUENCE_ARGUMENT if source == N else source
    if not valid_arity or args[1:3] != [input_coordinate, target] or not isinstance(args[0], sp.Expr):
        suffix = {'dtft':' o dtft(expr,n,w,inicio,fin)',
                  'z_transform':' o z_transform(expr,n,z,inicio,fin)',
                  'inverse_z_transform':' con una ROC de origen o un cuarto argumento right, left o un radio interior',
                  'laplace':' con unilateral o bilateral como cuarto argumento opcional',
                  'inverse_laplace':' con unilateral, right, left o una línea σ como cuarto argumento opcional'}.get(name,'')
        raise ValueError(f'Usá {name}(expr,{source},{target}){suffix} con una expresión escalar.')
    expression = args[0]
    source_contexts = calculator.contexts[context_start:]
    on_axis, parameters = _split_domain(domains[0], source, expression)
    if parameters is sp.false:
        raise ValueError('La entrada de la transformada no está definida. Revisá sus denominadores y condiciones.')
    request = {'operation':operation, 'expression':expression,
               'input_conditions':[] if parameters is sp.true else [str(parameters)]}
    if source == Z:
        from .cas_z import inverse_request
        system_context=inverse_request(request,expression,args[3:],source_contexts)
    elif source == S:
        from .cas_laplace import inverse_request
        system_context = inverse_request(request,expression,args[3:],source_contexts)
    elif source == W:
        incoming_units = {c.get('frequency_units') for c in source_contexts} - {None, ''}
        if incoming_units - {units}:
            raise ValueError(f'Este comando espera una frecuencia en {units}. Usá la inversa que corresponde al espectro original.')
        request['input_frequency_condition'] = on_axis
        for context in source_contexts:
            original = context.get('periodic_fourier_pair')
            if isinstance(original,dict) and original.get('spectrum')==encode(expression):
                try:
                    request['periodic_fourier_source'] = restore(original['signal'])
                    break
                except (KeyError, SyntaxError, TypeError, ValueError):
                    continue
    elif source == T:
        if operation == 'laplace':
            from .cas_laplace import direct_interpretation
            request['interpretation'] = direct_interpretation(args[3:])
            _check_laplace_domain(on_axis,expression,unilateral=request['interpretation']=='unilateral')
        else:
            _check_time_domain(on_axis, expression)
    else:
        lower, upper = args[3:] if len(args) == 5 else (-sp.oo, sp.oo)
        if not (lower is -sp.oo or isinstance(lower, sp.Integer)) or not (upper is sp.oo or isinstance(upper, sp.Integer)) or lower > upper:
            raise ValueError('El soporte de la transformada requiere límites enteros ordenados. Usá -oo u oo para un extremo infinito.')
        request.update(expression=_complete_sequence_domain(calculator, expression, on_axis, lower, upper),
                       lower=str(lower), upper=str(upper))

    checkpoint()
    result = execute(request)
    checkpoint()
    if result['calculation_status']['code'] == 'no_convergence':
        extra = ''
        if result.get('boundary_dtft') and target==Z:
            extra = ' Podés consultar el espectro con dtft(expr,n,w).'
        elif result.get('boundary_fourier') and target==S:
            extra = ' Podés calcular el espectro generalizado con fourier_transform(expr,t,w).'
        raise ValueError(result['scope']+extra)
    if source == Z:
        from .cas_z import verify_inverse
        verify_inverse(expression,result,system_context,on_axis)
        calculator.operation_notices.append('Región de convergencia de la expresión en z: '+result['roc']+'.')
    elif source == S:
        from .cas_laplace import verify_inverse
        verify_inverse(expression,request,result,system_context,on_axis)
    if S in (source,target) and result.get('roc'):
        calculator.operation_notices.append('Región de convergencia en s: '+result['roc']+'.')
    condition = restore(result['cas_domain_condition']) if result.get('cas_domain_condition') else sp.true
    calculator.domain_restrictions.extend((parameters, *domains[3:], bare(condition)))
    context = {'coordinate_variable':target.name}
    calculator.frequency_axis_removed = target != W
    if target == W:
        context['frequency_units'] = units
    if target == Z:
        roc=result.get('roc',result.get('roc_finite_plane'))
        if roc:
            calculator.operation_notices.append('Región de convergencia: '+roc+'.')
    if result.get('periodic_fourier_source') and result.get('cas_encoded') and target == W:
        context['periodic_fourier_pair'] = {'signal':encode(expression), 'spectrum':result['cas_encoded']}
    for origin in source_contexts:
        if origin.get('numeric_origin'):
            context['numeric_origin'] = True
        calculator.operation_notices.extend(
            notice for notice in origin.get('origin_conditions', ()) if notice not in calculator.operation_notices
        )
    calculator.contexts[context_start:] = [context]
    calculator.operation_notices.append(result['scope'])
    if result.get('cas_encoded') and (result.get('evaluated') or operation=='inverse_laplace'):
        try:
            value=restore(result['cas_encoded'])
        except ValueError:
            context.pop('periodic_fourier_pair', None)
            calculator.operation_notices.append('La forma obtenida incluye una función que la hoja no admite. Se conserva la definición de la transformada.')
        else:
            if target == Z:
                from .cas_z import direct_context
                context.update(direct_context(request,result,value))
            elif target == S:
                from .cas_laplace import direct_context
                context.update(direct_context(request,result,value))
            return value
    elif not result.get('cas_piecewise_encoded'):
        calculator.operation_notices.append('El motor no obtuvo una forma cerrada. Se conserva la definición de la transformada.')
    if result.get('condition') not in (None, 'True'):
        calculator.operation_notices.append('Condición informada por el motor: '+result['condition']+'.')
    if result.get('cas_piecewise_encoded'):
        calculator.operation_notices.append('Cada rama conserva su condición. Elegí la región aplicable antes de invertir el resultado.')
        value=restore(result.get('cas_closed_branches',result['cas_piecewise_encoded']))
        if target==Z:
            from .cas_z import direct_context
            context.update(direct_context(request,result,value))
        return value
    if operation == 'laplace' and request['interpretation']=='unilateral':
        return sp.LaplaceTransform(expression,T,S)
    if operation == 'inverse_laplace':
        return sp.InverseLaplaceTransform(expression,S,T,sp.Symbol('sigma'))
    return _pending_formula(operation, result['input_definition'])
