"""Solve worksheet equations with explicit shapes and domain restrictions."""
import sympy as sp
from sympy.core.relational import Relational
from sympy.solvers.solveset import NonlinearError

from .cas_assumptions import solution_domain
from .cas_domains import bare,solve_scalar,substitute,with_domain
from .cas_linear_cases import linear_cases,scalar_cases
from .jobs import checkpoint


_SEQUENCES=(list,tuple,sp.Tuple)
_LINEAR_ONLY='Linsolve requiere ecuaciones lineales. Para ecuaciones no lineales usá solve.'


def _reduce_coordinates(expressions, variables):
    """Eliminate explicit coordinates without dividing by unknown parameters."""
    remaining = list(variables)
    coordinates = sp.Tuple(*variables)
    while len(remaining)>1:
        checkpoint()
        candidates = []
        for i,expr in enumerate(expressions):
            for variable in remaining:
                if variable not in expr.free_symbols:
                    continue
                coefficient = expr.coeff(variable)
                if not coefficient.is_Rational or not coefficient:
                    continue
                rest = expr-coefficient*variable
                if variable not in rest.free_symbols:
                    candidates.append((rest.count_ops(),i,variable,-rest/coefficient))
        if not candidates:
            return None
        _,index,variable,value = min(candidates,key=lambda entry:entry[0])
        remaining.remove(variable)
        pairs = [(variable,value)]
        coordinates = substitute(coordinates,pairs)
        expressions = [substitute(expr,pairs) for i,expr in enumerate(expressions) if i!=index]
        if sum(expr.count_ops() for expr in (*expressions,*coordinates))>2048:
            return None
    variable = remaining[0]
    domain = None
    for expr in expressions:
        checkpoint()
        if expr == 0:
            continue
        roots = solve_scalar(expr,variable,sp.S.Complexes)
        domain = roots if domain is None else domain.intersect(roots)
        if domain is sp.EmptySet:
            return domain
    if domain is None or domain == sp.S.Complexes:
        return sp.FiniteSet(coordinates)
    if isinstance(domain,sp.FiniteSet):
        # Reject poles before SymPy tries to order tuples containing NaN.
        points = (substitute(coordinates,[(variable,root)]) for root in domain)
        return sp.FiniteSet(*(point for point in points if not point.has(sp.nan,sp.zoo,sp.oo,-sp.oo)))
    # One shared parameter keeps correlated periodic coordinates together.
    return sp.ImageSet(sp.Lambda(variable,coordinates),domain)


def _nonlinear(equations,variables,condition):
    """Keep the original equations when radical elimination introduces roots."""
    residuals = [eq.lhs-eq.rhs if isinstance(eq,sp.Equality) else eq for eq in equations]
    expressions = []
    for residual in residuals:
        checkpoint()
        if residual.is_rational_function(*variables):
            numerator,denominator = residual.as_numer_denom()
            condition = sp.And(condition,sp.Ne(bare(denominator),0))
            residual = numerator
        expressions.append(residual)
    result = _reduce_coordinates(residuals,variables)
    if result is None and all(len(expr.free_symbols.intersection(variables))==1 for expr in residuals):
        # Independent scalar equations retain principal branches. Do not let
        # the Cartesian product expand an arbitrarily large worksheet.
        axes = []
        size = 1
        for variable in variables:
            axis = _reduce_coordinates([e for e in residuals if variable in e.free_symbols],(variable,))
            if axis is sp.EmptySet:
                return axis
            if not isinstance(axis,sp.FiniteSet):
                break
            axes.append(sp.FiniteSet(*(item[0] for item in axis)))
            size *= len(axis)
        else:
            product = sp.ProductSet(*axes)
            result = sp.FiniteSet(*product) if size<=1024 else product
    if result is None:
        result = sp.nonlinsolve(expressions,variables)
        if not isinstance(result,sp.FiniteSet) or any(item.has(sp.Set) for item in result):
            if result is sp.EmptySet and all(expr.is_polynomial(*variables) for expr in expressions):
                return result
            space = sp.ProductSet(*([sp.S.Complexes]*len(variables)))
            constraints = [sp.Eq(bare(expr),0) for expr in residuals]
            return sp.ConditionSet(sp.Tuple(*map(bare,variables)),sp.And(condition,*constraints),space)
    if not isinstance(result,sp.FiniteSet):
        return with_domain(result,variables,condition)
    # Recheck each tuple before displaying it. The original expressions include
    # principal roots and poles lost when a solver clears powers or fractions.
    checked = []
    for candidate in result:
        checkpoint()
        if candidate.has(sp.zoo,sp.oo,-sp.oo,sp.nan):
            continue
        restrictions = [condition]
        for coordinate in candidate:
            if coordinate.free_symbols:
                restrictions.append(sp.Ne(bare(coordinate.as_numer_denom()[1]),0))
        pairs = list(zip(variables,candidate,strict=True))
        for residual in residuals:
            value = substitute(residual,pairs)
            if value.count_ops()<=64 and value.is_zero is None:
                if not value.free_symbols and value.has(sp.I) and value.is_algebraic is True:
                    value = sp.sqrtdenest(value)
                value = sp.simplify(value)
            if value.is_zero is False and not value.free_symbols:
                break
            if value.is_zero is not True:
                restrictions.append(sp.Eq(bare(residual),0))
        else:
            checked.append(with_domain(sp.FiniteSet(candidate),variables,sp.And(*restrictions)))
    return sp.Union(*checked)


def _system(source,variables,linear,condition):
    """Return tuples in the declared order, including free coordinates."""
    if not variables or not all(isinstance(v,sp.Symbol) for v in variables):
        raise ValueError('Indicá una lista no vacía de símbolos libres. Si tienen valores asignados, usá purge(nombre).')
    if len(set(variables))!=len(variables):
        raise ValueError('Cada incógnita debe aparecer una sola vez en la lista.')
    if linear and isinstance(source,sp.MatrixBase):
        if source.rows<1 or source.cols!=len(variables)+1:
            raise ValueError('La matriz ampliada necesita una columna por incógnita y una columna de términos independientes.')
        system=source[:,:-1],source[:,-1:]
    elif (linear and isinstance(source,_SEQUENCES) and len(source)==2
          and all(isinstance(m,sp.MatrixBase) for m in source)):
        a,b=source
        if a.rows<1 or a.cols!=len(variables) or b.shape!=(a.rows,1):
            raise ValueError('Para A·x=b, A necesita una columna por incógnita y b una columna con tantas filas como A.')
        system=a,b
    else:
        equations=list(source) if isinstance(source,_SEQUENCES) else [source]
        if not equations:
            raise ValueError('Ingresá al menos una ecuación.')
        if not all(isinstance(eq,(sp.Expr,sp.Equality)) and not isinstance(eq,sp.MatrixBase) for eq in equations):
            raise ValueError('El sistema requiere ecuaciones escalares. Para desigualdades usá solve_real con una incógnita.')
        try:
            system=sp.linear_eq_to_matrix(equations,variables)
        except NonlinearError as exc:
            if linear:
                raise ValueError(_LINEAR_ONLY) from exc
            return _nonlinear(equations,variables,condition)
    if any(m.free_symbols.intersection(variables) for m in system):
        raise ValueError('Los coeficientes y el término independiente no pueden contener las incógnitas.')
    if any(m.free_symbols for m in system):
        return linear_cases(*system,variables,condition)
    return with_domain(sp.linsolve(system,variables),variables,condition)


def _repeat_real(solution,period,domain):
    """Extend a one-period inequality answer before restricting the real axis."""
    if solution is sp.EmptySet or solution == sp.S.Reals:
        return solution.intersect(domain)
    base = solution.intersect(sp.Interval.Ropen(0,period))
    if base == sp.Interval.Ropen(0,period):
        return domain
    parts = base.args if isinstance(base,sp.Union) else (base,)
    if (isinstance(domain,sp.Interval) and domain.start.is_finite and domain.end.is_finite
            and all(isinstance(part,(sp.Interval,sp.FiniteSet)) for part in parts)):
        first,last = (sp.floor(edge/period) for edge in (domain.start,domain.end))
        if first.is_Integer and last.is_Integer and last-first<=64:
            intervals = []
            for multiple in range(int(first),int(last)+1):
                checkpoint()
                offset = multiple*period
                for part in parts:
                    if isinstance(part,sp.Interval):
                        intervals.append(sp.Interval(part.start+offset,part.end+offset,
                                                     part.left_open,part.right_open))
                    else:
                        intervals.append(sp.FiniteSet(*(point+offset for point in part)))
            return sp.Union(*intervals).intersect(domain)
    k,t = sp.symbols('k t')
    repeated = sp.ImageSet(sp.Lambda((k,t),k*period+t),sp.S.Integers,base)
    return repeated if domain == sp.S.Reals else repeated.intersect(domain)


def _real_relation(source,variable,domain):
    if source.has(sp.Piecewise):
        folded = sp.piecewise_fold(source.lhs-source.rhs)
        if isinstance(folded,sp.Piecewise):
            branches = []
            remaining = domain
            for value,test in folded.args:
                checkpoint()
                active = remaining if test is sp.true else _scalar(test,variable,remaining,'solve_real')
                if active is not sp.EmptySet:
                    branches.append(_scalar(source.func(value,0),variable,active,'solve_real'))
                    if test is sp.true:
                        break
                    remaining = remaining-active
                if remaining is sp.EmptySet:
                    break
            return sp.Union(*branches)
        return _scalar(source.func(folded,0),variable,domain,'solve_real')
    if isinstance(source,sp.Unequality):
        return domain-solve_scalar(source.lhs-source.rhs,variable,domain)
    try:
        period = sp.periodicity(source,variable)
        if period is not None and period.is_positive and isinstance(domain,sp.FiniteSet):
            return sp.ConditionSet(variable,source,domain)
        solution = sp.solve_univariate_inequality(source,variable,relational=False)
    except (NotImplementedError,TypeError):
        return sp.ConditionSet(variable,source,domain)
    if period is not None and period.is_positive and period.is_number:
        return _repeat_real(solution,period,domain)
    return solution.intersect(domain)


def _conjunction(conditions,variable,domain,command):
    # Resolve simple bounds first, independent of the order used in the cell.
    if command!='solve_real':
        return sp.Intersection(*(_scalar(eq,variable,domain,command) for eq in conditions))
    for term in sorted(conditions,key=lambda eq:isinstance(eq,sp.Basic) and eq.has(sp.Function)):
        domain = _scalar(term,variable,domain,command)
        if domain is sp.EmptySet:
            break
    return domain


def _scalar(source,variable,domain,command):
    checkpoint()
    if isinstance(source,(sp.And,sp.Or,sp.Not)):
        if command!='solve_real':
            raise ValueError('Para desigualdades usá solve_real(expr,x).')
        if isinstance(source,sp.Not):
            return domain-_scalar(source.args[0],variable,domain,command)
        if isinstance(source,sp.And):
            return _conjunction(source.args,variable,domain,command)
        return sp.Union(*(_scalar(term,variable,domain,command) for term in source.args))
    if isinstance(source,Relational) and (not isinstance(source,sp.Equality) or
                                          command=='solve_real' and source.has(sp.Piecewise)):
        if command!='solve_real':
            raise ValueError('Para desigualdades usá solve_real(expr,x).')
        return _real_relation(source,variable,domain)
    if source is sp.true or source is sp.false:
        return domain if source is sp.true else sp.EmptySet
    if not isinstance(source,(sp.Expr,sp.Equality)) or isinstance(source,sp.MatrixBase):
        raise ValueError('Ingresá una ecuación escalar o una lista de ecuaciones.')
    if command=='solve_real' and isinstance(source,sp.Expr) and source.has(sp.Piecewise):
        return _real_relation(sp.Eq(source,0,evaluate=False),variable,domain)
    if command=='linsolve':
        try:
            sp.linear_eq_to_matrix([source],[variable])
        except NonlinearError as exc:
            raise ValueError(_LINEAR_ONLY) from exc
    return solve_scalar(source,variable,domain)


def solve(command,args,domains,assumptions):
    if len(args)!=2:
        raise ValueError('Indicá ecuación e incógnita, por ejemplo solve(x^2-4,x).')
    source,variables=args
    condition=sp.And(*domains)
    if isinstance(variables,_SEQUENCES):
        if command=='solve_real':
            raise ValueError('Solve_real resuelve una variable real. Para sistemas usá solve o linsolve.')
        variables=tuple(variables)
        return _system(source,variables,command=='linsolve',condition)
    if not isinstance(variables,sp.Symbol):
        raise ValueError('La incógnita debe ser un símbolo libre. Usá purge(nombre) si tiene un valor asignado.')
    domain=solution_domain(variables,assumptions)
    if command=='solve_real':
        domain=domain.intersect(sp.S.Reals)
    conditions=source if isinstance(source,_SEQUENCES) else [source]
    if not conditions:
        raise ValueError('Ingresá al menos una ecuación.')
    cases=scalar_cases(conditions,variables,domain,condition)
    if cases is not None:
        return cases
    result=_conjunction(conditions,variables,domain,command)
    return with_domain(result,variables,condition)
