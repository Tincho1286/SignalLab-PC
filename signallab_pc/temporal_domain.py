"""Keep a certified lower bound when transferring a temporal expression."""
import sympy as sp


def cas_coordinate(answer):
    coordinate = answer.get('coordinate_variable')
    if coordinate is not None:
        return coordinate
    symbols = set(answer.get('symbols', ())) | set(answer.get('domain_symbols', ()))
    return next(iter(symbols)) if symbols in ({'n'}, {'t'}) else None


def record_condition(record):
    if not isinstance(record,dict):
        return None,None
    answer = record.get('cas_answer')
    if isinstance(answer,dict):
        return cas_coordinate(answer),answer.get('domain_condition')
    result = record.get('result',{})
    return (result.get('output_variable'),result.get('cas_domain_condition')) if isinstance(result,dict) else (None,None)


def lower_bound(coordinate, encoded):
    if coordinate not in ('n','t') or not encoded:
        return None
    from .cas_context import coordinate_domain
    from .cas_domains import bare
    from .cas_engine import restore

    variable = sp.Symbol(coordinate)
    domain = coordinate_domain(coordinate)
    bounds = []
    for restriction in sp.And.make_args(bare(restore(encoded))):
        strict = False
        if isinstance(restriction, sp.Contains) and restriction.args[0] == variable:
            interval = restriction.args[1]
            if interval == domain or interval is sp.S.Reals:
                continue
            if isinstance(interval, sp.Interval) and interval.end == sp.oo:
                limit, strict = interval.start, interval.left_open
            elif isinstance(interval, sp.Range) and coordinate == 'n' and interval.step == 1 and interval.stop == sp.oo:
                limit = interval.start
            else:
                return None
        elif isinstance(restriction, (sp.GreaterThan, sp.StrictGreaterThan)) and restriction.lhs == variable:
            limit, strict = restriction.rhs, isinstance(restriction, sp.StrictGreaterThan)
        elif isinstance(restriction, (sp.LessThan, sp.StrictLessThan)) and restriction.rhs == variable:
            limit, strict = restriction.lhs, isinstance(restriction, sp.StrictLessThan)
        else:
            return None
        if not limit.is_Rational:
            return None
        if coordinate == 'n':
            limit = sp.floor(limit) + 1 if strict else sp.ceiling(limit)
        elif strict:
            return None
        bounds.append(limit)
    if not bounds:
        return None
    return max(bounds)


def validate_start(field, *, repeated=False, default=None):
    reference=getattr(field,'_expression_origin',None)
    if not reference or reference[0]!=field.expression.text() or not reference[1] or not field.project_window:
        return
    record=field.project_window.project.get(reference[1])
    coordinate,condition=record_condition(record)
    lower=lower_bound(coordinate,condition)
    if lower is None:
        return
    target=field.period_origin if repeated else field.origin
    expected='n' if field.kind=='discrete' else 't'
    from .validation import invalid
    if coordinate!=expected:
        invalid(field.expression,'la fórmula de origen pertenece al eje '+coordinate+'.')
    from .scalar_expression import exact_constant
    text=target.text().strip()
    if not text and default is not None and not repeated:
        text=str(default)
    start=exact_constant(text)
    if (start>=lower) is not sp.true:
        invalid(target,f'{start} queda fuera del dominio de la fórmula.',
                f'Ingresá un inicio mayor o igual a {lower}.')


def validate_forcing(window, parents, editor, start_field, start, coordinate):
    from .result_expressions import destination_bound
    from .validation import invalid

    for key in parents:
        record=window.project.get(key)
        axis,_=record_condition(record)
        if axis and axis!=coordinate:
            invalid(editor,f'la entrada guardada pertenece al eje {axis}.')
        try:
            bound=destination_bound(record,'signal')
        except ValueError:
            invalid(editor,'la fórmula cargada tiene condiciones pendientes.',
                    'Resolvé las condiciones de dominio en CAS antes de usarla como entrada.')
        if bound is not None and start<bound:
            invalid(start_field,f'la entrada guardada está definida desde {coordinate}={bound}.',
                    'Elegí un inicio válido o definí los tramos que faltan.')
