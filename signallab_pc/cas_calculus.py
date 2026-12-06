"""Checked symbolic multivariable calculus and matrix operations for the worksheet."""

import sympy as sp

from .cas_domains import bare
from .resources import ensure_working_set


def _variables(values):
    if not isinstance(values,(tuple,list,sp.Tuple)) or not 1<=len(values)<=32:
        raise ValueError('Ingresá una lista de 1 a 32 variables de derivación.')
    if not all(isinstance(value,sp.Symbol) for value in values) or len(set(values))!=len(values):
        raise ValueError('Usá símbolos libres y distintos; purgá valores asignados antes de derivar.')
    return tuple(values)


def gradient(expression,variables):
    variables=_variables(variables)
    if not isinstance(expression,sp.Expr):raise ValueError('El gradiente requiere una expresión escalar.')
    return sp.Matrix([sp.diff(expression,var) for var in variables])


def hessian(expression,variables):
    variables=_variables(variables)
    if not isinstance(expression,sp.Expr):raise ValueError('La hessiana requiere una expresión escalar.')
    ensure_working_set(len(variables)**2,bytes_per_sample=2048,live_arrays=8)
    return sp.hessian(expression,variables)


def jacobian(expressions,variables):
    variables=_variables(variables)
    if isinstance(expressions,sp.MatrixBase) and 1 in expressions.shape:
        expressions=list(expressions)
    if (not isinstance(expressions,(list,tuple,sp.Tuple)) or not 1<=len(expressions)<=64
            or not all(isinstance(value,sp.Expr) for value in expressions)):
        raise ValueError('El jacobiano requiere una lista o un vector de 1 a 64 expresiones escalares.')
    ensure_working_set(len(variables)*len(expressions),bytes_per_sample=2048,live_arrays=8)
    return sp.Matrix(expressions).jacobian(variables)


def characteristic(matrix,variable):
    if not isinstance(matrix,sp.MatrixBase) or matrix.rows!=matrix.cols or not isinstance(variable,sp.Symbol):
        raise ValueError('Usá charpoly(matriz_cuadrada,variable_libre).')
    if variable in matrix.free_symbols:
        raise ValueError('Elegí una variable espectral que no aparezca en los coeficientes de la matriz.')
    ensure_working_set(matrix.rows**2,bytes_per_sample=1024,live_arrays=8)
    # Compute with a private variable since SymPy may rename symbols.
    result=matrix.charpoly(sp.Dummy('spectral'))
    return result.as_expr().subs(result.gen,variable)


def eigenvectors(matrix):
    if not isinstance(matrix,sp.MatrixBase) or not matrix.rows or matrix.rows!=matrix.cols:
        raise ValueError('Usá eigenvectors(A) con una matriz cuadrada no vacía.')
    if matrix.free_symbols or any(entry.is_finite is not True for entry in matrix):
        raise ValueError('Asigná valores finitos a la matriz antes de obtener las bases de sus autoespacios.')
    ensure_working_set(matrix.rows**2,bytes_per_sample=2048,live_arrays=12)
    from .jobs import checkpoint
    checkpoint()
    modes=matrix.eigenvects()
    checkpoint()
    if sum(multiplicity for _,multiplicity,_ in modes)!=matrix.rows:
        raise ValueError('El motor no determinó todas las multiplicidades. Probá con coeficientes exactos.')
    return modes


def linear_solve(matrix,rhs):
    if isinstance(rhs,(list,tuple,sp.Tuple)):rhs=sp.Matrix(rhs)
    if (not isinstance(matrix,sp.MatrixBase) or not isinstance(rhs,sp.MatrixBase)
            or not min(matrix.shape) or rhs.shape!=(matrix.rows,1)):
        raise ValueError('Usá linear_solve(A,b) con una matriz no vacía y un vector columna de la misma altura.')
    if matrix.free_symbols or rhs.free_symbols:
        raise ValueError('Este comando requiere coeficientes y términos independientes sin parámetros libres. Usá linsolve con ecuaciones y revisá sus condiciones para un sistema simbólico.')
    if any(entry.has(sp.oo,-sp.oo,sp.zoo,sp.nan) for entry in (*matrix,*rhs)):
        raise ValueError('La matriz y el vector deben tener valores finitos.')
    ensure_working_set(matrix.rows*matrix.cols,bytes_per_sample=1024,live_arrays=8)
    return sp.linsolve((matrix,rhs))


def numeric_root_seed(value):
    """Evaluate exact constants before handing starting points to mpmath."""
    if isinstance(value, (list, tuple, sp.Tuple, sp.MatrixBase)):
        return tuple(numeric_root_seed(item) for item in value)
    if not isinstance(value, sp.Expr) or value.is_number is not True:
        raise ValueError('La aproximación inicial debe ser un número finito sin variables libres.')
    seed = value.evalf()
    if seed.is_finite is not True:
        raise ValueError('La aproximación inicial debe ser un número finito sin variables libres.')
    return seed


def matrix_rank_condition(matrix,pivots):
    if not pivots or not matrix.free_symbols:
        return sp.true
    basis=matrix[:,list(pivots)]
    _,rows=basis.T.rref()
    return sp.Ne(bare(basis.extract(rows,range(len(pivots))).det()),0)


def compare(left,right):
    if isinstance(left,sp.MatrixBase) and isinstance(right,sp.MatrixBase):
        if left.shape!=right.shape:return sp.false
        return sp.And(*(compare(a,b) for a,b in zip(left,right)))
    if not isinstance(left,sp.Expr) or not isinstance(right,sp.Expr):
        raise ValueError('Compare requiere dos expresiones escalares o dos matrices.')
    difference=sp.simplify(left-right)
    if difference.has(sp.zoo,sp.nan):return sp.Eq(left,right,evaluate=False)
    return sp.Eq(difference,0)
