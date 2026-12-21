"""Validity conditions for algebraic operations in a CAS worksheet."""
import sympy as sp


def bare(value):
    # Conditions must remain meaningful after a worksheet assumption changes.
    return value.xreplace({s:sp.Symbol(s.name) for s in value.free_symbols})


def remaining_domain(condition, certified):
    constraints = set(sp.And.make_args(condition))
    known = set(sp.And.make_args(certified))
    return sp.And(*sorted(constraints-known,key=sp.default_sort_key)) if known <= constraints else condition


def substitute(value, pairs):
    if isinstance(value, list):
        return [substitute(item, pairs) for item in value]
    if isinstance(value, tuple):
        return tuple(substitute(item, pairs) for item in value)
    if isinstance(value, dict):
        result={substitute(key,pairs):substitute(item,pairs) for key,item in value.items()}
        if len(result)!=len(value):
            raise ValueError('La sustitución hace coincidir claves distintas.')
        return result
    if not pairs or not hasattr(value,'subs'):return value
    if isinstance(value,sp.MatrixBase):return value.applyfunc(lambda entry:substitute(entry,pairs))
    introduced={symbol for _,replacement in pairs for symbol in replacement.free_symbols}
    if introduced and any(introduced.intersection(getattr(node,'bound_symbols',())) for node in sp.preorder_traversal(value)):
        value=value.as_dummy()
        canonical={s for s in value.atoms(sp.Symbol) if s.name.startswith('_') and s.name[1:].isdigit()}
        value=value.xreplace({s:sp.Dummy('bound') for s in canonical})
    if isinstance(value, sp.ConditionSet):
        bound = set(value.bound_symbols)
        condition_pairs = [(old, new) for old, new in pairs if not old.free_symbols & bound]
        condition=substitute(value.condition, condition_pairs)
        if condition is sp.false:
            return sp.EmptySet
        return sp.ConditionSet(value.sym, condition, substitute(value.base_set, pairs))
    if isinstance(value, (sp.Union, sp.Intersection, sp.Complement)) and value.has(sp.ConditionSet):
        return value.func(*(substitute(part, pairs) for part in value.args))
    return value.subs(pairs, simultaneous=True)


def function_domain(command, args):
    if not args or not isinstance(args[0],sp.Expr):return sp.true
    from .hyperbolic import ALIASES
    command=ALIASES.get(command,command)
    value=bare(args[0])
    if command=='arg':return sp.Ne(value,0)
    if command in {'mod','atan2'} and len(args)==2 and isinstance(args[1],sp.Expr):
        second=bare(args[1])
        if command=='mod':return sp.Ne(second,0)
        return sp.Or(sp.Ne(value,0),sp.Ne(second,0))
    if command=='tan':return sp.Ne(sp.cos(value),0)
    if command in {'tanh','sech'}:return sp.Ne(sp.cosh(value),0)
    if command in {'csch','coth'}:return sp.Ne(sp.sinh(value),0)
    if command in {'asech','acsch'}:return sp.Ne(value,0)
    if command in {'log','ln'}:
        if len(args)==2 and isinstance(args[1],sp.Expr):
            base=bare(args[1]);return sp.And(sp.Ne(value,0),sp.Ne(base,0),sp.Ne(base,1))
        return sp.Ne(value,0)
    if command=='atan':return sp.Ne(value**2+1,0)
    if command in {'atanh','acoth'}:return sp.Ne(value**2-1,0)
    if command in {'gamma','factorial'}:
        pole=sp.And(sp.Eq(sp.im(value),0),sp.Eq(sp.re(value),sp.floor(sp.re(value))),
                    sp.re(value)<=(0 if command=='gamma' else -1))
        return sp.Not(pole)
    return sp.true


def with_domain(result, variables, condition):
    if condition is sp.true or result is sp.S.EmptySet:
        return result
    if isinstance(variables, tuple):
        symbols=tuple(bare(v) for v in variables)
        variable=sp.Tuple(*symbols)
    else:
        symbols=(bare(variables),)
        variable=symbols[0]
    if isinstance(result, sp.FiniteSet):
        accepted=[]
        pending=[]
        for item in result:
            values=tuple(item) if isinstance(variables,tuple) else (item,)
            check=condition.xreplace(dict(zip(symbols,map(bare,values))))
            if check is sp.true:
                accepted.append(item)
            elif check is not sp.false:
                pending.append(item)
        if not pending:
            return sp.FiniteSet(*accepted)
        return sp.Union(sp.FiniteSet(*accepted),sp.ConditionSet(variable,condition,sp.FiniteSet(*pending)))
    if not isinstance(variables, tuple):
        pending=[]
        for term in sp.And.make_args(condition):
            if isinstance(term,sp.Contains) and term.args[0]==variable:
                if result.is_subset(term.args[1]) is not True:
                    result=result.intersect(term.args[1])
            elif isinstance(term,(sp.Equality,sp.Unequality)) and term.free_symbols=={variable}:
                domain=sp.S.Reals if result.is_subset(sp.S.Reals) is True else sp.S.Complexes
                zeros=sp.solveset(term.lhs-term.rhs,variable,domain=domain)
                intersection=result.intersect(zeros)
                if isinstance(term,sp.Equality):result=intersection
                elif intersection is not sp.S.EmptySet:result=result-intersection
            elif isinstance(term,sp.logic.boolalg.Boolean) and term.free_symbols=={variable} and result.is_subset(sp.S.Reals) is True:
                try:result=result.intersect(term.as_set())
                except NotImplementedError:pending.append(term)
            else:
                pending.append(term)
        condition=sp.And(*pending)
    return sp.ConditionSet(variable, condition, result)


def _isolated_real_solutions(value, variable, domain):
    """Avoid complex radical cancellation for exact real algebraic roots."""
    from .cas_algebra import check_polynomial_size
    from .jobs import checkpoint
    if not isinstance(value, sp.Expr) or value.free_symbols != {variable} or value.has(sp.Float):
        return None
    real_only = domain.is_subset(sp.S.Reals) is True
    if not real_only and domain != sp.S.Complexes:
        return None
    try:
        degree = check_polynomial_size(value, variable)
    except ValueError:
        return None
    if degree < 3 or (not real_only and degree > 4):
        return None
    polynomial = sp.Poly(value, variable)
    if not (polynomial.domain.is_ZZ or polynomial.domain.is_QQ) or polynomial.degree() < 3:
        return None
    checkpoint()
    roots = polynomial.real_roots()
    checkpoint()
    # Count multiplicities before forming the set. A complex solve must not
    # lose even a single conjugate pair, however small its imaginary part.
    if not real_only and len(roots) != polynomial.degree():
        return None
    result = sp.FiniteSet(*roots)
    return result if domain in (sp.S.Reals, sp.S.Complexes) else result.intersect(domain)


def _solve_branch(expression, variable, domain):
    """A symbolic leading coefficient can vanish after worksheet substitution."""
    from .cas_algebra import check_polynomial_size
    from .jobs import checkpoint
    value=expression.lhs-expression.rhs if isinstance(expression,sp.Equality) else expression
    if isinstance(value,sp.Add) and value.has(sp.sin,sp.cos):
        from .cas_trig_sets import harmonic_relation
        roots=harmonic_relation(sp.Eq(value,0,evaluate=False),variable,domain)
        if roots is not None:
            return roots
    if not isinstance(value,sp.Expr) or not (value.free_symbols-{variable}):
        isolated = _isolated_real_solutions(value,variable,domain)
        if isolated is not None:
            return isolated
        return sp.solveset(expression,variable,domain=domain)
    try:
        check_polynomial_size(value,variable)
    except ValueError:
        return sp.solveset(expression,variable,domain=domain)
    polynomial=sp.Poly(value,variable,domain='EX')
    guard=sp.true
    cases=[]
    while polynomial.degree()>0:
        checkpoint()
        if len(cases)>=16:
            cases.append(sp.ConditionSet(variable,sp.And(guard,sp.Eq(polynomial.as_expr(),0)),domain))
            return sp.Union(*cases)
        lead=polynomial.LC()
        numerator=lead.as_numer_denom()[0]
        regular=sp.And(guard,sp.Ne(numerator,0))
        if regular is not sp.false:
            roots=sp.solveset(polynomial.as_expr(),variable,domain=domain)
            cases.append(with_domain(roots,variable,regular))
        guard=sp.And(guard,sp.Eq(numerator,0))
        if guard is sp.false:
            return sp.Union(*cases)
        polynomial=polynomial-sp.Poly(lead*variable**polynomial.degree(),variable,domain='EX')
    cases.append(with_domain(domain,variable,sp.And(guard,sp.Eq(polynomial.as_expr(),0))))
    return sp.Union(*cases)


def solve_scalar(expression, variable, domain):
    if not isinstance(expression, (sp.Expr, sp.Equality)) or not expression.has(sp.Piecewise):
        return _solve_branch(expression,variable,domain)
    if isinstance(expression,sp.Equality):
        expression=expression.lhs-expression.rhs
    folded=sp.piecewise_fold(expression)
    if not isinstance(folded,sp.Piecewise):
        return _solve_branch(folded,variable,domain)
    # Resolve branches in their original order. SymPy's Piecewise solver
    # otherwise uses real intervals for complex equality guards.
    remaining=sp.true
    solutions=[]
    for value,test in folded.args:
        branch=sp.And(remaining,bare(test))
        solutions.append(with_domain(_solve_branch(value,variable,domain),variable,branch))
        remaining=sp.And(remaining,sp.Not(bare(test)))
    return sp.Union(*solutions)


def intrinsic_system_domain(value, condition, *, analysis=False, coordinate=None):
    if not isinstance(value,sp.Expr):return False
    symbols=bare(value).free_symbols | condition.free_symbols
    if coordinate is None and len(symbols)!=1:return False
    variable=bare(coordinate) if coordinate is not None else next(iter(symbols))
    if coordinate is None and variable.name not in {'s','z'}:
        return False
    restrictions=sp.And.make_args(condition)
    if not all(isinstance(term,sp.Unequality) and variable in term.free_symbols and
               (coordinate is not None or term.free_symbols=={variable}) for term in restrictions):
        return False
    try:
        denominator=sp.cancel(bare(value)).as_numer_denom()[1]
        # The origin is outside the unit circle. A Laurent spelling can
        # exclude it while the rational continuation has a value there.
        if analysis and variable.name=='z':denominator*=variable
        poles=sp.Poly(denominator,variable,domain='EX')
        for term in restrictions:
            num,den=sp.cancel(term.lhs-term.rhs).as_numer_denom()
            excluded=sp.Poly(num*den,variable,domain='EX').sqf_part()
            if excluded.is_zero or not poles.rem(excluded).is_zero:return False
        return True
    except sp.PolynomialError:
        return False


def index_support(lower, upper):
    """Integer indices actually visited under the reversed-sum convention."""
    if lower == sp.oo or upper == -sp.oo:
        raise ValueError('Usá −oo como límite inferior y oo como límite superior.')
    for endpoint in (lower, upper):
        if endpoint in (-sp.oo,sp.oo):
            continue
        if not isinstance(endpoint,sp.Expr) or endpoint.is_integer is False or (
                endpoint.is_number and endpoint.is_integer is not True):
            raise ValueError('Los límites finitos de sumas y productos deben ser enteros.')
    if lower.free_symbols or upper.free_symbols:
        return None
    if lower>upper:
        # sum(f, a, b) = -sum(f, b+1, a-1). Products use the reciprocal.
        return sp.Range(upper+1,lower)
    return sp.Range(lower,upper+1)


def _index_exclusions(term, variable, lower, upper):
    """Carry exclusions to an enclosing sum or a later worksheet substitution."""
    if not isinstance(term,sp.Unequality):
        return None
    if term.free_symbols!={variable}:
        expr=term.lhs-term.rhs
        slope=expr.coeff(variable)
        offset=expr-slope*variable
        if slope.is_zero is not False or variable in (slope.free_symbols | offset.free_symbols):
            return None
        root=-offset/slope
        outside=sp.Equivalent(lower<=sp.re(root),upper<sp.re(root))
        return bare(sp.Or(sp.Not(sp.Contains(root,sp.S.Integers)),outside))
    excluded=sp.solveset(term.lhs-term.rhs,variable,domain=sp.S.Integers)
    if excluded is sp.EmptySet:
        return sp.true
    if not isinstance(excluded,sp.FiniteSet):
        return None
    # An index occurs in either orientation iff it is on opposite sides
    # of the two half-open boundaries lower and upper+1.
    return bare(sp.And(*(sp.Equivalent(lower<=root,upper<root) for root in excluded)))


def _continuous_scope(terms, variable):
    """Separate parameter guards from exclusions that can remove whole intervals."""
    from .cas_algebra import check_polynomial_size
    guards, required = [], []
    for term in terms:
        if not isinstance(term, sp.Unequality):
            required.append(term)
            continue
        factor, expr = (term.lhs-term.rhs).as_independent(variable, as_Add=False)
        if factor.free_symbols:
            guards.append(sp.Ne(factor, 0))
        if expr.is_polynomial(variable):
            # A nonzero polynomial can only remove isolated points. After
            # parameter substitution it must not become identically zero.
            if expr.free_symbols - {variable}:
                check_polynomial_size(expr, variable)
                poly = sp.Poly(expr, variable, domain='EX')
                guards.append(sp.Or(*(sp.Ne(c, 0) for c in poly.coeffs())))
        elif expr.has(sp.Abs, sp.Max, sp.Min, sp.sign, sp.Piecewise, sp.Heaviside,
                      sp.floor, sp.ceiling):
            required.append(sp.Ne(expr, 0))
    return guards, required


def scoped_result(command, args, domains):
    if command=='nsolve':
        return ()
    if command not in {'limit','integrate','int','sum','summation','prod','product','integral'} or len(args)<2:
        return domains
    # A pointwise exclusion at the bound variable is not an exclusion on the
    # returned scalar. For instance lim sin(x)/x at zero is defined.
    if command=='limit':
        if len(args)<3 or not isinstance(args[1],sp.Symbol):return domains
        variable=bare(args[1]);point=args[2]
        terms=sp.And.make_args(domains[0])
        guards,required=_continuous_scope([term for term in terms if variable in term.free_symbols],variable)
        if required:
            allowed=with_domain(sp.S.Reals,variable,sp.And(*required))
            left=point is sp.oo or point != -sp.oo and len(args)>3 and str(args[3])=='left'
            try:
                half=sp.Interval.open(-sp.oo,point) if left else sp.Interval.open(point,sp.oo)
                approach=allowed.intersect(half)
                edge=approach.sup if left else approach.inf
            except (TypeError,ValueError,NotImplementedError):edge=None
            if edge!=point:
                raise ValueError('El dominio de la expresión no permite verificar el límite por ese lado.')
        return guards+[term for domain in domains for term in sp.And.make_args(domain) if variable not in term.free_symbols]
    limits=[tuple(args[1:])] if len(args)==4 and isinstance(args[1],sp.Symbol) else args[1:]
    restrictions=list(sp.And.make_args(domains[0]))
    discrete=command in {'sum','summation','prod','product'}
    endpoint_conditions=list(domains[1:])
    for position,item in enumerate(limits):
        if position:
            restrictions.extend(sp.And.make_args(endpoint_conditions[position-1]))
        if not isinstance(item,(tuple,list,sp.Tuple)) or len(item)!=3:
            continue
        variable,lower,upper=item
        if not isinstance(variable,sp.Symbol):
            continue
        support=None
        if discrete:
            support=index_support(lower,upper)
            for bound in (lower,upper):
                if bound.free_symbols and bound.is_integer is not True:
                    endpoint_conditions[position]=sp.And(endpoint_conditions[position],sp.Contains(bare(bound),sp.S.Integers))
        local=[term for term in restrictions if bare(variable) in term.free_symbols]
        if not local:
            continue
        # Continuous definite integrals allow isolated point exclusions. The
        # interval still has to satisfy restrictions used to simplify its integrand.
        guards,required=([],local.copy()) if discrete else _continuous_scope(local,bare(variable))
        if discrete:
            for term in tuple(required):
                if support is not None and term.free_symbols=={bare(variable)}:
                    continue
                guard=_index_exclusions(term,bare(variable),lower,upper)
                if guard is not None:
                    endpoint_conditions[position]=sp.And(endpoint_conditions[position],guard)
                    required.remove(term)
        if required:
            if support is not None:
                interval=support
            else:
                start,stop=sp.Min(lower,upper),sp.Max(lower,upper)
                interval=sp.Interval(start,stop,left_open=not discrete,right_open=not discrete)
            allowed=with_domain(interval,variable,sp.And(*required))
            if (interval!=allowed and interval.is_subset(allowed) is not True
                    and (discrete or (interval-allowed).is_finite_set is not True)):
                raise ValueError('El intervalo del cálculo incluye puntos fuera del dominio de la expresión o no se pudo verificar.')
        restrictions=[term for term in restrictions if term not in local]+guards
    return [*restrictions,*endpoint_conditions[len(limits)-1:]]
