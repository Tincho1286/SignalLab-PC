"""Expressions for interpolation of computed records, within their domain."""

from .finite_formula import MAX_ALGEBRA_SOURCE, literal


def linear_piece(variable, start, stop, left, right):
    duration = float(stop)-float(start)
    fraction = f'(({variable}-({literal(start)}))/({literal(duration)}))'
    return f'(1-{fraction})*({literal(left)})+{fraction}*({literal(right)})'


def linear_record(axis, values, *, variable, only_segment=None):
    """Show the whole interpolant for short records, or one selected piece."""
    start = float(axis[0])
    stop = float(axis[-1])
    if len(axis)==1:
        return f'Piecewise(({literal(values[0])},Eq({variable},{literal(start)})))'
    segments = range(len(axis)-1) if only_segment is None else (only_segment,)
    cases = []
    for segment in segments:
        lower, upper = float(axis[segment]), float(axis[segment+1])
        value = linear_piece(variable,lower,upper,values[segment],values[segment+1])
        relation = '<=' if segment==len(axis)-2 or only_segment is not None else '<'
        cases.append(f'({value},{literal(lower)}<={variable}{relation}{literal(upper)})')
    expression = 'Piecewise('+','.join(cases)+')'
    return expression if len(expression)<=MAX_ALGEBRA_SOURCE else None


def bilinear_cell(x, other, values, *, column, row, variable):
    lower, upper = float(x[column]),float(x[column+1])
    start, stop = float(other[row]),float(other[row+1])
    bottom = linear_piece('x',lower,upper,values[row,column],values[row,column+1])
    top = linear_piece('x',lower,upper,values[row+1,column],values[row+1,column+1])
    fraction = f'(({variable}-({literal(start)}))/({literal(stop-start)}))'
    value = f'(1-{fraction})*({bottom})+{fraction}*({top})'
    domain = (f'({literal(lower)}<=x<={literal(upper)}) and '
              f'({literal(start)}<={variable}<={literal(stop)})')
    return f'Piecewise(({value},{domain}))'
