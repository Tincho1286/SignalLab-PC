"""Shared algebraic conventions of rational LTI models."""
import sympy as sp


def polynomial(coefficients, variable):
    order = len(coefficients)-1
    return sp.Add(*(value*variable**(order-index if variable.name=='s' else -index)
                    for index,value in enumerate(coefficients)))


def coefficient_domain(denominator, *, digital):
    if digital:
        return sp.Ne(denominator[0],0)
    return sp.Or(*(sp.Ne(value,0) for value in denominator))


def excitation_transform(value, variable, kind):
    if kind=='impulse':
        return value
    if kind=='step':
        digital = variable.name=='z'
        transform = sp.cancel(value*(variable/(variable-1) if digital else 1/variable))
        if not digital or transform.free_symbols-{variable}:
            return transform
        # Low-order partial fractions in the delay variable let the shared Z
        # inverse group elementary sequences under a single step.
        delay = sp.Dummy('delay')
        delayed = sp.cancel(transform.subs(variable,1/delay))
        numerator,denominator = sp.fraction(delayed)
        if max(sp.degree(numerator,delay),sp.degree(denominator,delay)) <= 4:
            try:
                return sp.apart(delayed,delay).subs(delay,1/variable)
            except (sp.PolynomialError,NotImplementedError):
                return transform
        return transform
    raise ValueError('La excitación debe ser impulso o escalón.')


def step_inversion_region(lower, upper, *, digital):
    """Choose a coordinate in the overlap with the ROC of the unit step."""
    if upper == sp.oo:
        return {'roc':'right'} if digital else {'laplace_roc':'right'}
    boundary = sp.S.One if digital else sp.S.Zero
    lower = sp.Max(boundary,lower)
    if (lower < upper) is sp.false:
        raise ValueError('La ROC del sistema y la del escalón no se superponen. La convolución bilateral con el escalón no converge.')
    if lower.free_symbols or upper.free_symbols or (lower < upper) is not sp.true:
        raise ValueError('Asigná los parámetros antes de verificar que la ROC del sistema se superpone con la del escalón.')
    interior = (lower+upper)/2
    return {'roc':'radius','radius':interior} if digital else {'laplace_roc':'line','sigma':interior}
