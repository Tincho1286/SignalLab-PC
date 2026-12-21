"""Exact interval searches and multiplicities for the isolated CAS engine."""

import sympy as sp

from .cas_algebra import check_polynomial_size
from .cas_domains import bare, solve_scalar, with_domain
from .jobs import checkpoint
from .resources import ensure_working_set


def _root_residual(expr, point):
    """Relative backward error using the additive terms and local variation."""
    def size(term):
        value = term.evalf(60, subs=point)
        if value.is_number is not True or value.is_finite is not True:
            raise ValueError('No se pudo verificar una raíz finita en la ecuación original.')
        return abs(value).evalf(50)

    residual = size(expr)
    if residual.is_zero:
        return sp.S.Zero
    scale = sum(size(term) for term in sp.Add.make_args(expr))
    for variable in expr.free_symbols:
        derivative = expr.diff(variable)
        if not derivative.has(sp.Derivative):
            # A large coordinate alone cannot certify a zero. An unbounded
            # weight would make exp(-x) pass this test at very large x.
            scale += min(sp.S.One, abs(point[variable])) * size(derivative)
    return residual / scale if scale else sp.oo


def _zero_factors(expr):
    """Discard factors that cannot vanish at any finite point in the domain."""
    keep = []
    for term in sp.Mul.make_args(expr):
        if term.func == sp.exp:
            continue
        if term.is_Pow and term.exp.is_negative:
            continue
        if term.is_Pow and term.base.is_number and term.base.is_zero is False and term.base.is_finite:
            continue
        keep.append(term)
    return sp.Mul(*keep)


def local_root(arguments, seed, condition):
    """Find a local root and check each equation independently of its units."""
    source = arguments[0]
    containers = (list, tuple, sp.Tuple, sp.MatrixBase)
    system = isinstance(source, containers)
    equations = list(source) if system else [source]
    equations = [eq.lhs-eq.rhs if isinstance(eq, sp.Equality) else eq for eq in equations]
    if not equations or not all(isinstance(eq, sp.Expr) for eq in equations):
        raise ValueError('Ingresá ecuaciones o expresiones escalares para buscar una raíz.')
    symbols = set().union(*(eq.free_symbols for eq in equations))
    if len(arguments) == 1:
        if system or len(symbols) != 1:
            raise ValueError('Indicá las incógnitas para la búsqueda numérica.')
        unknowns = list(symbols)
    else:
        unknowns = list(arguments[1]) if isinstance(arguments[1], containers) else [arguments[1]]
    if (not unknowns or not all(isinstance(v, sp.Symbol) for v in unknowns)
            or len(set(unknowns)) != len(unknowns) or set(unknowns) != symbols
            or (not system and len(unknowns) != 1)):
        raise ValueError('Indicá una vez cada incógnita libre de la ecuación.')
    normalized = []
    for eq in equations:
        checkpoint()
        target = _zero_factors(eq)
        if target.is_number and target.is_zero is False:
            raise ValueError('La expresión no tiene raíz finita en su dominio.')
        factor, reduced = target.as_independent(*unknowns, as_Add=False)
        if factor.is_zero is not False or factor.is_finite is not True:
            reduced = target
        # Repeated roots can satisfy an absolute residual test far from the
        # solution. Remove exact multiplicities for the iteration only.
        if not system and reduced.is_polynomial(unknowns[0]):
            if check_polynomial_size(reduced, unknowns[0]) <= 128:
                poly = sp.Poly(reduced, unknowns[0])
                if poly.domain.is_ZZ or poly.domain.is_QQ:
                    reduced = poly.sqf_part().as_expr()
        # SymPy distributes a numeric multiplier over sums. Rescale each row
        # separately so a small unit cannot disappear beside a much larger one.
        largest = max(abs(term.as_coeff_Mul()[0]) for term in sp.Add.make_args(reduced))
        normalized.append(reduced / largest if largest else reduced)
    args = (normalized, unknowns) if system else (normalized[0], unknowns[0])
    if not system and not isinstance(seed,tuple) and seed and abs(seed) < sp.Rational(1,10**8):
        # The default secant offset of 0.25 can dwarf a physical time constant.
        seed = (seed, seed*sp.Rational(5,4))
    try:
        result = sp.nsolve(*args, seed, prec=50, maxsteps=120)
    except ValueError as error:
        raise ValueError('La búsqueda numérica no convergió a una raíz verificable. Probá otra aproximación inicial.') from error
    values = list(result) if isinstance(result, sp.MatrixBase) else [result]
    point = dict(zip(unknowns, values, strict=True))
    for eq in equations:
        checkpoint()
        if any(_root_residual(check, point) > sp.Rational(1,10**20) for check in {eq, _zero_factors(eq)}):
            raise ValueError('La búsqueda numérica no verificó la raíz en la ecuación original. Probá otra aproximación inicial.')
    # A rounded irrational zero of a cancelled denominator can pass Ne(...,0).
    coordinates = {bare(v):value for v,value in point.items()}
    for term in sp.And.make_args(condition):
        if isinstance(term, sp.Unequality) and term.free_symbols and term.free_symbols <= coordinates.keys():
            difference = term.lhs-term.rhs
            if _root_residual(difference, coordinates) < sp.Rational(1,10**35):
                raise ValueError('La raíz numérica coincide con una exclusión del dominio o está demasiado cerca para distinguirla.')
    return result.evalf(15)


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
