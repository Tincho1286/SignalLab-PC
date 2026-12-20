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


def parameter_domain(source, coordinate=None):
    """Keep parameter restrictions before cancellation of rational factors.

    A transfer denominator may vanish at individual coordinates. Only a
    denominator that becomes the zero polynomial invalidates the whole model.
    Branch-local divisors cannot be imposed on every branch of a Piecewise.
    """
    if not source.free_symbols - {coordinate}:
        return sp.true
    restrictions = []
    nodes = sp.preorder_traversal(source)
    for node in nodes:
        if isinstance(node, sp.Piecewise):
            nodes.skip()
            continue
        if not isinstance(node, sp.Pow) or node.exp.is_negative is not True:
            continue
        if not node.base.free_symbols - {coordinate}:
            continue
        numerator = sp.cancel(node.base).as_numer_denom()[0]
        if coordinate is None or coordinate not in numerator.free_symbols:
            restrictions.append(sp.Ne(numerator, 0))
        elif numerator.is_polynomial(coordinate):
            coefficients = sp.Poly(numerator, coordinate).coeffs()
            # Rational nonzero multipliers do not change a zero set. Remove
            # them so a, 2*a, 3*a yield one condition in the worksheet.
            restrictions.append(sp.Or(*(sp.Ne(c.as_coeff_Mul()[1], 0) for c in coefficients)))
    return sp.And(*restrictions)


def retain_domain(result, condition):
    """Merge a source restriction into the shared worksheet and desktop result."""
    if condition is sp.true:
        return result
    from .cas_engine import encode, restore
    if result.get('cas_domain_condition'):
        condition = sp.And(condition, restore(result['cas_domain_condition']))
    if condition is sp.false:
        raise ValueError('El denominador es nulo para todos los valores de los parámetros.')
    result['cas_domain_condition'] = encode(condition)
    result['cas_input_domain'] = str(condition)
    names = set(result.get('parameters', ())) | {str(v) for v in condition.free_symbols}
    result['parameters'] = sorted(names)
    if names:
        result.pop('numeric_a', None)
        result.pop('numeric_b', None)
    return result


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
