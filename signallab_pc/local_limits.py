"""One-sided real neighborhoods for worksheet limits and distribution weights."""
import sympy as sp

from .jobs import checkpoint


def _right_branch(piece, h):
    # h is a positive distance. Membership of h=0 itself is irrelevant.
    if not any(condition.has(h) for _, condition in piece.args):
        return piece
    try:
        for branch, region in piece.as_expr_set_pairs(domain=sp.Interval.open(0, sp.oo)):
            for part in sp.Union.make_args(region):
                if isinstance(part, sp.Interval) and part.start == 0:
                    return branch
    except (NotImplementedError, TypeError, ValueError, sp.PolynomialError) as exc:
        # Periodic inequalities may not have a global interval decomposition.
        # A constant, nonzero limiting sign still selects a local branch.
        for branch, condition in piece.args:
            if condition is sp.true:
                return branch
            if not condition.is_Relational:
                break
            try:
                sign = sp.limit(sp.sign(condition.lhs-condition.rhs), h, 0, dir='+')
            except (TypeError, ValueError, NotImplementedError):
                break
            if sign not in (-1, 1):
                break
            if condition.func(sign, 0) is sp.true:
                return branch
        raise ValueError('No se pudo verificar qué tramo corresponde al límite lateral.') from exc
    raise ValueError('Falta un tramo válido en el lado solicitado del límite.')


def _local(expression, variable, point, direction, h):
    offset = point + direction*h if point not in (sp.oo, -sp.oo) else sp.sign(point)/h
    value = expression.xreplace({variable: offset})
    # Decide each step on the requested side before taking a limit of the
    # sum. Opposing steps can otherwise recurse in symbolic order analysis.
    if value.has(sp.Heaviside):
        value = value.replace(lambda term: term.func is sp.Heaviside and term.has(h),
                              lambda term: term.rewrite(sp.Piecewise))
    if value is sp.nan:
        raise ValueError('Falta un tramo válido en el lado solicitado del límite.')
    if value.has(sp.Piecewise):
        value = value.replace(lambda term: isinstance(term, sp.Piecewise),
                              lambda term: _right_branch(term, h))
    return value


def directional_limit(expression, variable, point, side='+'):
    if not expression.has(sp.Piecewise, sp.Heaviside) or side not in ('+', '-'):
        return sp.limit(expression, variable, point, dir=side)
    h = sp.Dummy('distance', positive=True)
    local = _local(expression, variable, point, 1 if side == '+' else -1, h)
    return sp.limit(local, h, 0, dir='+')


def needs_local_check(weight):
    return weight.has(sp.Piecewise, sp.Heaviside, sp.sign, sp.Abs, sp.Min, sp.Max,
                      sp.floor, sp.ceiling, sp.Mod, sp.frac, sp.log, sp.arg,
                      sp.asin, sp.acos, sp.atan, sp.asinh, sp.acosh, sp.atanh) or any(
                          power.exp.is_integer is not True for power in weight.atoms(sp.Pow))


def _smooth_side(value, h):
    # Differentiate the selected side, not a global expression containing
    # artificial delta derivatives at other discontinuities.
    if value.has(sp.Max, sp.Min):
        value = value.replace(lambda v: v.func in (sp.Max, sp.Min) and v.has(h),
                              lambda v: v.rewrite(sp.Piecewise))
        value = value.replace(lambda v: isinstance(v, sp.Piecewise), lambda v: _right_branch(v,h))
    if value.has(sp.Mod, sp.frac):
        value = value.replace(lambda v: v.func in (sp.Mod, sp.frac) and v.has(h),
                              lambda v: v.rewrite(sp.floor))

    def reduce(term):
        if term.func is sp.Abs and term.args[0].is_real:
            arg = term.args[0]
            sign = sp.limit(sp.sign(arg), h, 0, dir='+')
            if sign in (-1, 1):
                return sign*arg
        if term.func in (sp.floor, sp.ceiling, sp.sign, sp.Heaviside) and term.is_real:
            constant = sp.limit(term, h, 0, dir='+')
            if constant.is_finite is True and constant.is_number:
                return constant
        return term
    return value.replace(lambda term: term.func in (sp.Abs, sp.floor, sp.ceiling,
                                                   sp.sign, sp.Heaviside) and term.has(h), reduce)


def local_weight(weight, variable, position, order=0, *, removable=False):
    """Return the common value and derivatives certified from both sides."""
    h = sp.Dummy('distance', positive=True)
    at = weight.subs(variable, position)
    derivatives = []
    try:
        left, right = (_local(weight, variable, position, direction, h) for direction in (-1, 1))
        if order:
            left, right = (_smooth_side(expr, h) for expr in (left, right))
        for level in range(order + 1):
            checkpoint()
            if level:
                left, right = -sp.diff(left, h), sp.diff(right, h)
            lval, rval = (sp.limit(expr, h, 0, dir='+') for expr in (left, right))
            if (lval.is_finite is not True or rval.is_finite is not True
                    or lval.has(sp.AccumBounds, sp.Limit, sp.Derivative)
                    or rval.has(sp.AccumBounds, sp.Limit, sp.Derivative)
                    or sp.simplify(lval-rval) != 0):
                if level:
                    raise ValueError('El factor de Dirac no es suficientemente suave en su posición.')
                raise ValueError('El peso del impulso de Dirac es discontinuo o no finito en su posición.')
            if not level:
                if not (removable and at.has(sp.nan, sp.zoo, sp.oo, -sp.oo)) and sp.simplify(rval-at) != 0:
                    raise ValueError('El valor puntual del peso del impulso de Dirac difiere del límite o es discontinuo.')
            derivatives.append(rval)
    except (TypeError, NotImplementedError, sp.PolynomialError) as exc:
        raise ValueError('No se pudo comprobar la continuidad del peso del impulso de Dirac.') from exc
    return tuple(derivatives)
