"""Bounded complex dense linear algebra with explicit numerical rank."""

from dataclasses import dataclass
import math

import numpy as np
from scipy.linalg import cholesky, lu, qr

from .execution import ExecutionContext
from .jobs import checkpoint
from .matrix_document import finite_matrix
from .resources import ensure_working_set

MAX_DIMENSION = 512
MATRIX_OPERATIONS = {
    'diagnostics': 'Rango y condicionamiento',
    'solve': 'Resolver AX = B',
    'least_squares': 'Mínimos cuadrados',
    'lu': 'Factorización LU',
    'qr': 'Factorización QR',
    'cholesky': 'Factorización de Cholesky',
    'svd': 'Descomposición SVD',
    'eigen': 'Autovalores y autovectores',
    'pseudoinverse': 'Pseudoinversa',
    'nullspace': 'Espacio nulo',
}
RHS_OPERATIONS = ('solve', 'least_squares')
_EPS = np.finfo(float).eps


@dataclass(frozen=True, slots=True)
class MatrixStudy:
    operation: str
    shape: tuple[int, int]
    scale: float
    singular_values_scaled: np.ndarray
    rcond: float
    rank: int
    condition: float | None
    arrays: dict[str, np.ndarray]
    metrics: dict


def _scale(matrix):
    return max(float(np.max(abs(matrix.real))), float(np.max(abs(matrix.imag))))


def _divide_components(matrix, scale):
    return matrix.real / scale + 1j * (matrix.imag / scale)


def _ratio_scaled(matrix, numerator, denominator):
    """Scale each component by numerator/denominator without forming the ratio."""
    high, high_exp = math.frexp(numerator)
    low, low_exp = math.frexp(denominator)
    multiplier = high / low
    with np.errstate(over='ignore', invalid='ignore', under='ignore'):
        real, real_exp = np.frexp(matrix.real)
        imag, imag_exp = np.frexp(matrix.imag)
        result = np.empty_like(matrix, dtype=complex)
        result.real = np.ldexp(real*multiplier, real_exp+high_exp-low_exp)
        result.imag = np.ldexp(imag*multiplier, imag_exp+high_exp-low_exp)
    if not np.isfinite(result).all():
        raise FloatingPointError('El resultado excede el rango de float64. Revisá la escala del problema.')
    if (np.any((result.real == 0) & (matrix.real != 0))
            or np.any((result.imag == 0) & (matrix.imag != 0))):
        raise FloatingPointError('Un componente del resultado cae por debajo de float64; se recomienda reescalar.')
    return result


def _hermitian(matrix):
    tolerance = 16 * _EPS * len(matrix)
    if np.max(abs(matrix-matrix.conj().T)) > tolerance:
        raise ValueError('Cholesky requiere una matriz hermítica definida positiva.')
    return 0.5*matrix+0.5*matrix.conj().T


def _solve(matrix, rhs, u, s, vh, rank, scale, require_solution, tolerance):
    rhs_scale = np.maximum(np.max(abs(rhs.real),axis=0), np.max(abs(rhs.imag),axis=0))
    rhs_scale[rhs_scale == 0] = 1.
    target = _divide_components(rhs, rhs_scale)
    normalized_solution = vh[:rank].conj().T @ ((u[:,:rank].conj().T @ target)/s[:rank,None])
    error = matrix @ normalized_solution-target
    absolute = np.linalg.norm(error, axis=0)
    target_norm = np.linalg.norm(target, axis=0)
    relative = np.divide(absolute, target_norm, out=np.zeros_like(absolute), where=target_norm != 0)
    denominator = s[0]*np.linalg.norm(normalized_solution, axis=0)+target_norm
    backward = np.divide(absolute, denominator, out=np.zeros_like(absolute), where=denominator != 0)
    compatible = bool(np.max(relative) <= tolerance)
    if require_solution and not compatible:
        raise ValueError('El sistema no es compatible dentro de la tolerancia. Usá mínimos cuadrados para aproximarlo.')
    if require_solution and rank != matrix.shape[1]:
        status = 'family'
    else:
        status = 'unique' if rank == matrix.shape[1] else 'minimum_norm'
    solution = np.column_stack([_ratio_scaled(column, rhs_scale[i], scale or 1.)
                                for i,column in enumerate(normalized_solution.T)])
    arrays = {'solution': solution}
    if rank != matrix.shape[1]:
        arrays['basis'] = vh[rank:].conj().T.copy()
    return arrays, {
        'relative_residual': relative.tolist(), 'normwise_backward_error': backward.tolist(),
        'compatible': compatible, 'solution_kind': status, 'compatibility_rtol': tolerance,
    }


def study_matrix(matrix, operation='diagnostics', *, rhs=None, rcond=None, context=None):
    """Run one operation. Factored matrices reconstruct matrix / scale."""
    if not isinstance(operation,str) or operation not in MATRIX_OPERATIONS:
        raise ValueError('Operación de álgebra lineal desconocida.')
    ctx = context if context is not None else ExecutionContext()
    ctx.checkpoint()
    source = finite_matrix(matrix, 'A', MAX_DIMENSION)
    rows, cols = source.shape
    if operation in ('eigen','cholesky') and rows != cols:
        raise ValueError('Esta operación requiere una matriz A cuadrada.')
    if operation in RHS_OPERATIONS:
        vector = np.asarray(rhs)
        target = finite_matrix(vector[:,None] if vector.ndim == 1 else vector, 'B', MAX_DIMENSION)
        if target.shape[0] != rows:
            raise ValueError('A y B deben tener la misma cantidad de filas.')
    else:
        if rhs is not None:
            raise ValueError('B sólo corresponde a sistemas lineales o mínimos cuadrados.')
        target = None
    cutoff = max(rows,cols)*_EPS if rcond is None else float(rcond)
    if not math.isfinite(cutoff) or not _EPS <= cutoff < 1:
        raise ValueError('La tolerancia de rango relativa debe estar entre el épsilon de float64 y 1.')
    entries = rows*rows+cols*cols+rows*cols + (0 if target is None else (rows+cols)*target.shape[1])
    ensure_working_set(entries, live_arrays=20)

    def calculate():
        scale = _scale(source)
        normalized = _divide_components(source, scale or 1.)
        need_vectors = operation in (*RHS_OPERATIONS, 'svd', 'pseudoinverse', 'nullspace')
        if need_vectors:
            include_nullspace = operation in (*RHS_OPERATIONS, 'nullspace')
            u, s, vh = np.linalg.svd(normalized, full_matrices=include_nullspace and rows < cols)
        else:
            s = np.linalg.svd(normalized, compute_uv=False)
        threshold = cutoff*s[0]
        rank = int(np.count_nonzero(s > threshold))
        condition = float(s[0]/s[-1]) if rank == len(s) else None
        checkpoint(.45)
        arrays, metrics = {}, {}
        norm = np.linalg.norm(normalized) or 1.
        match operation:
            case 'solve' | 'least_squares':
                arrays, metrics = _solve(normalized, target, u, s, vh, rank, scale, operation=='solve',
                                         32*max(rows,cols)*_EPS)
            case 'lu':
                p, l, upper = lu(normalized)
                arrays = dict(P=p,L=l,U=upper)
                metrics['relative_reconstruction'] = float(np.linalg.norm(normalized-p@l@upper)/norm)
            case 'qr':
                q, r = qr(normalized, mode='economic')
                arrays = dict(Q=q,R=r)
                metrics['relative_reconstruction'] = float(np.linalg.norm(normalized-q@r)/norm)
                metrics['orthogonality_error'] = float(np.linalg.norm(q.conj().T@q-np.eye(q.shape[1])))
            case 'cholesky':
                try:
                    arrays = {'L':cholesky(_hermitian(normalized),lower=True)}
                except np.linalg.LinAlgError as error:
                    raise ValueError('Cholesky requiere una matriz definida positiva.') from error
                l = arrays['L']
                metrics['relative_reconstruction'] = float(np.linalg.norm(normalized-l@l.conj().T)/norm)
            case 'svd':
                arrays = dict(U=u,s=s,Vh=vh)
                metrics['relative_reconstruction'] = float(np.linalg.norm(normalized-(u*s)@vh)/norm)
            case 'eigen':
                eigenvalues, vectors = np.linalg.eig(normalized)
                arrays = dict(eigenvalues=_ratio_scaled(eigenvalues, scale or 1., 1.), eigenvectors=vectors)
                metrics['relative_eigenpair_residual'] = float(np.linalg.norm(normalized@vectors-vectors*eigenvalues)/norm)
            case 'pseudoinverse':
                inverse = (vh[:rank].conj().T/s[:rank]) @ u[:,:rank].conj().T
                arrays = {'pseudoinverse':_ratio_scaled(inverse, 1., scale or 1.)}
            case 'nullspace':
                basis = vh[rank:].conj().T.copy()
                arrays = {'basis':basis}
                metrics['relative_nullspace_residual'] = float(np.linalg.norm(normalized@basis)/norm)
        checkpoint(.95)
        return MatrixStudy(operation, source.shape, scale, s, cutoff, rank, condition, arrays, metrics)

    return ctx.run(calculate, work_bytes=4096+384*entries)
