"""Exact interval searches and multiplicities for the isolated CAS engine."""

import sympy as sp

from .cas_algebra import check_polynomial_size
from .cas_domains import bare, solve_scalar, with_domain
from .jobs import checkpoint
from .resources import ensure_working_set


def in_interval(expression, variable, lower, upper, domain, condition):
    if not isinstance(expression, (sp.Expr, sp.Equality)):
        raise ValueError('Ingresá una ecuación o expresión escalar igualada a cero.')
    if not all(isinstance(edge, sp.Expr) and edge.is_number and edge.is_finite and edge.is_real
               for edge in (lower, upper)) or (lower < upper) is not sp.true:
        raise ValueError('Ingresá dos extremos reales finitos, con el extremo inicial menor que el final.')
    region = domain.intersect(sp.Interval(lower, upper))
    from .cas_linear_cases import scalar_cases
    cases = scalar_cases([expression], variable, region, condition)
    if cases is not None:
        return cases
    return with_domain(solve_scalar(expression, variable, region), variable, condition)


def polynomial_roots(expression, variable, domain, condition):
    """Return the multiplicity of each admissible exact polynomial root."""
    if isinstance(expression, sp.Equality):
        expression = expression.lhs - expression.rhs
    if not isinstance(expression, sp.Expr) or expression.free_symbols - {variable}:
        raise ValueError('Ingresá un polinomio en la incógnita y asigná valores a sus coeficientes.')
    if expression.has(sp.Float):
        raise ValueError('Para acreditar multiplicidades usá coeficientes exactos, como 1/3 o sqrt(2).')
    check_polynomial_size(expression, variable)
    try:
        polynomial = sp.Poly(expression, variable, extension=True)
    except sp.PolynomialError as error:
        raise ValueError('La expresión debe ser un polinomio. Para otras ecuaciones usá solve o solve_in.') from error
    if polynomial.is_zero:
        raise ValueError('El polinomio nulo tiene infinitas raíces. Usá solve para obtener su dominio.')
    if not all(coefficient.is_finite is True for coefficient in polynomial.coeffs()):
        raise ValueError('Los coeficientes del polinomio deben ser finitos.')
    degree = int(polynomial.degree())
    ensure_working_set(degree + 1, bytes_per_sample=2048, live_arrays=8)
    try:
        roots = polynomial.all_roots(multiple=False)
    except (NotImplementedError, sp.PolynomialError):
        # Explicit low-degree roots can exist even without algebraic coefficients.
        roots = list(sp.roots(polynomial).items())
    if sum(multiplicity for _, multiplicity in roots) != degree:
        raise ValueError('El motor no pudo certificar todas las raíces y multiplicidades para estos coeficientes. Probá solve.')
    accepted = {}
    symbol = bare(variable)
    for root, multiplicity in roots:
        checkpoint()
        allowed = sp.And(domain.contains(root), condition.xreplace({symbol: root}).doit())
        if allowed is sp.true:
            accepted[root] = sp.Integer(multiplicity)
        elif allowed is not sp.false:
            raise ValueError('No se pudo comprobar el dominio de todas las raíces. Revisá los supuestos o usá solve.')
    return accepted
