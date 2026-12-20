"""Solve worksheet equations with explicit shapes and domain restrictions."""
import sympy as sp
from sympy.core.relational import Relational
from sympy.solvers.solveset import NonlinearError

from .cas_assumptions import solution_domain
from .cas_domains import solve_scalar,with_domain
from .cas_linear_cases import linear_cases,scalar_cases
from .jobs import checkpoint


_SEQUENCES=(list,tuple,sp.Tuple)
_LINEAR_ONLY='Linsolve requiere ecuaciones lineales. Para ecuaciones no lineales usá solve.'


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
            return with_domain(sp.nonlinsolve(equations,variables),variables,condition)
    if any(m.free_symbols.intersection(variables) for m in system):
        raise ValueError('Los coeficientes y el término independiente no pueden contener las incógnitas.')
    if any(m.free_symbols for m in system):
        return linear_cases(*system,variables,condition)
    return with_domain(sp.linsolve(system,variables),variables,condition)


def _scalar(source,variable,domain,command):
    checkpoint()
    if isinstance(source,(sp.And,sp.Or,sp.Not)):
        if command!='solve_real':
            raise ValueError('Para desigualdades usá solve_real(expr,x).')
        if isinstance(source,sp.Not):
            return domain-_scalar(source.args[0],variable,domain,command)
        combine=sp.Intersection if isinstance(source,sp.And) else sp.Union
        return combine(*(_scalar(term,variable,domain,command) for term in source.args))
    if isinstance(source,Relational) and not isinstance(source,sp.Equality):
        if command!='solve_real':
            raise ValueError('Para desigualdades usá solve_real(expr,x).')
        try:
            return sp.solve_univariate_inequality(source,variable,relational=False).intersect(domain)
        except NotImplementedError:
            return sp.ConditionSet(variable,source,domain)
    if source is sp.true or source is sp.false:
        return domain if source is sp.true else sp.EmptySet
    if not isinstance(source,(sp.Expr,sp.Equality)) or isinstance(source,sp.MatrixBase):
        raise ValueError('Ingresá una ecuación escalar o una lista de ecuaciones.')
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
    result=sp.Intersection(*(_scalar(eq,variables,domain,command) for eq in conditions))
    return with_domain(result,variables,condition)
