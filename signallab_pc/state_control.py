"""State feedback and verification of the algebraic Riccati solution."""

from dataclasses import dataclass

import numpy as np
from scipy.linalg import cho_factor, cho_solve, solve_continuous_are, solve_discrete_are

from .execution import ExecutionContext
from .jobs import checkpoint
from .resources import ResourceLimitError, ensure_working_set
from .state_modes import MAX_PBH_STATES, modal_coverage
from .state_space import StateModel

_EPS = np.finfo(float).eps
_MAX_INPUTS = 64
_RICCATI_TOL = 1e-10


@dataclass(frozen=True, slots=True)
class LQRDesign:
    gain: np.ndarray
    cost_to_go: np.ndarray
    closed_loop: StateModel
    poles: np.ndarray
    riccati_residual: float
    stability_margin: float


def _scale(matrix):
    return max(float(np.max(abs(matrix.real))), float(np.max(abs(matrix.imag))))


def _normalized(matrix, scale):
    return matrix.real / scale + 1j * (matrix.imag / scale)


def _cost_matrix(value, size, label, *, positive=False):
    matrix = np.asarray(value, dtype=complex)
    if matrix.shape != (size, size) or not np.isfinite(matrix).all():
        raise ValueError(f'{label} requiere una matriz {size} × {size} de valores finitos.')
    scale = _scale(matrix)
    normalized = _normalized(matrix, scale) if scale else matrix
    tolerance = 32 * size * _EPS
    if np.max(abs(normalized - normalized.conj().T)) > tolerance:
        raise ValueError(f'{label} debe ser hermítica.')
    hermitian = 0.5 * normalized + 0.5 * normalized.conj().T
    eigenvalues, basis = np.linalg.eigh(hermitian)
    if positive and eigenvalues[0] <= tolerance:
        raise ValueError(f'{label} debe ser definida positiva y distinguible de una matriz singular.')
    if eigenvalues[0] < 0:
        raise ValueError(f'{label} debe ser semidefinida positiva dentro de la precisión disponible.')
    return hermitian * scale, np.sqrt(eigenvalues)[:, None] * basis.conj().T


def _relative_residual(terms):
    if any(not np.isfinite(term).all() for term in terms):
        raise FloatingPointError('El residuo de Riccati excede el rango numérico.')
    scale = max(map(_scale, terms))
    if not scale:
        return 0.
    normalized = [_normalized(term, scale) for term in terms]
    return float(np.linalg.norm(sum(normalized)) / sum(np.linalg.norm(term) for term in normalized))


def design_lqr(model: StateModel, q, r, *, context: ExecutionContext | None = None):
    """Solve the infinite-horizon nominal state-feedback problem u = v − Kx."""
    if not isinstance(model, StateModel):
        raise TypeError('Se requiere un modelo de espacio de estados.')
    n, m = model.states, model.inputs
    if n < 1:
        raise ValueError('El regulador LQR requiere al menos un estado.')
    if n > MAX_PBH_STATES or m > _MAX_INPUTS:
        raise ResourceLimitError(f'El perfil LQR admite hasta {MAX_PBH_STATES} estados y {_MAX_INPUTS} actuadores.')
    ctx = context if context is not None else ExecutionContext()
    dimension = 2*n + m
    ensure_working_set(dimension**2 + model.outputs*(n+m), live_arrays=32)

    def calculate():
        Q, cost_sensor = _cost_matrix(q, n, 'Q')
        R, _ = _cost_matrix(r, m, 'R', positive=True)
        A, B = model.A, model.B
        discrete = model.dt is not None
        cost_model = StateModel(A, B, cost_sensor, np.zeros((n,m)), model.dt)
        coverage = modal_coverage(cost_model, np.linalg.eigvals(A))
        if coverage['stabilizable'] is not True:
            raise ValueError('El criterio PBH no acredita que (A, B) sea estabilizable. Revisá los modos que no decaen.')
        if coverage['detectable'] is not True:
            raise ValueError('El criterio PBH no acredita detectabilidad desde el coste Q. Revisá qué estados penalizás.')
        checkpoint(.25)
        try:
            P = (solve_discrete_are if discrete else solve_continuous_are)(A, B, Q, R)
        except np.linalg.LinAlgError as error:
            raise ValueError('No se pudo aislar una solución estabilizante de Riccati en esta precisión.') from error
        checkpoint(.65)
        if not np.isfinite(P).all():
            raise FloatingPointError('La solución de Riccati excede el rango numérico.')
        scale = _scale(P)
        if scale and np.min(np.linalg.eigvalsh(_normalized(P, scale))) < -64*n*_EPS:
            raise ValueError('La solución de Riccati no acredita un coste semidefinido positivo.')
        with np.errstate(over='ignore', invalid='ignore'):
            H = B.conj().T @ P
            if discrete:
                G, rhs = R + H @ B, H @ A
            else:
                G, rhs = R, H
            K = cho_solve(cho_factor(G), rhs)
            if discrete:
                terms = (A.conj().T @ P @ A, -P, -rhs.conj().T @ K, Q)
            else:
                terms = (A.conj().T @ P, P @ A, -rhs.conj().T @ K, Q)
            residual = _relative_residual(terms)
            closed = StateModel(A-B@K, B, model.C-model.D@K, model.D, model.dt, model.name+' · LQR')
        if residual > _RICCATI_TOL:
            raise ValueError('El residuo de Riccati supera la tolerancia del perfil LQR.')
        poles = np.linalg.eigvals(closed.A)
        separation = 1-abs(poles) if discrete else -poles.real
        margin = float(np.min(separation))
        matrix_scale = _scale(closed.A)
        tolerance = 64*n*_EPS*(max(1.,matrix_scale) if discrete else matrix_scale)
        if not np.isfinite(poles).all() or margin <= tolerance:
            raise ValueError('El lazo cerrado no queda separado de la frontera de estabilidad con esta precisión.')
        checkpoint(.95)
        return LQRDesign(K, P, closed, poles, residual, margin)

    return ctx.run(calculate, work_bytes=4096+512*(dimension**2 + model.outputs*(n+m)))
