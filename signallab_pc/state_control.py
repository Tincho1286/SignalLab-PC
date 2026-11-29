"""State feedback and verification of the algebraic Riccati solution."""

from dataclasses import dataclass
import warnings

import numpy as np
from scipy.linalg import cho_factor, cho_solve, solve_continuous_are, solve_discrete_are
from scipy.optimize import linear_sum_assignment
from scipy.signal import place_poles

from .execution import ExecutionContext
from .jobs import checkpoint
from .resources import ResourceLimitError, ensure_working_set
from .state_modes import MAX_PBH_STATES, modal_coverage
from .state_space import StateModel

_EPS = np.finfo(float).eps
_MAX_INPUTS = 64
_RICCATI_TOL = 1e-10
MAX_PLACEMENT_STATES = 32


@dataclass(frozen=True, slots=True)
class LQRDesign:
    gain: np.ndarray
    cost_to_go: np.ndarray
    closed_loop: StateModel
    poles: np.ndarray
    riccati_residual: float
    stability_margin: float


@dataclass(frozen=True, slots=True)
class PlacementDesign:
    gain: np.ndarray
    realization: StateModel
    requested_poles: np.ndarray
    poles: np.ndarray
    pole_residual: float
    rank_ratio: float
    stability_margin: float
    method: str
    iterations: int | None
    observer: bool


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


def _reachable_basis(a, b):
    blocks=[b]
    for _ in range(1,len(a)):
        checkpoint()
        blocks.append(a@blocks[-1])
    return np.concatenate(blocks,axis=1)


def _ackermann(a, basis, poles):
    coefficients=np.poly(poles).real
    identity=np.eye(len(a))
    polynomial=identity
    for coefficient in coefficients[1:]:
        polynomial=a@polynomial+coefficient*identity
    selector=identity[-1]
    return np.linalg.solve(basis.T,selector)[None,:]@polynomial


def design_placement(model: StateModel, poles, *, observer=False, context: ExecutionContext | None = None):
    """Assign poles to a real plant or to the error dynamics of a full-order observer."""
    if not isinstance(model,StateModel) or type(observer) is not bool:
        raise TypeError('Se requiere un modelo y un modo de diseño válido.')
    n,m,p=model.states,model.inputs,model.outputs
    if not 1<=n<=MAX_PLACEMENT_STATES or max(m,p)>_MAX_INPUTS:
        raise ResourceLimitError(f'La asignación admite de 1 a {MAX_PLACEMENT_STATES} estados y hasta {_MAX_INPUTS} canales por lado.')
    targets=np.asarray(poles,dtype=complex)
    if targets.shape!=(n,) or not np.isfinite(targets).all():
        raise ValueError(f'Ingresá {n} polos objetivo finitos.')
    targets=targets.copy()
    if sorted(targets[targets.imag>0],key=lambda pole:(pole.real,pole.imag))!=sorted(
            targets[targets.imag<0].conj(),key=lambda pole:(pole.real,pole.imag)):
        raise ValueError('Los polos complejos deben ingresarse en pares conjugados para una ganancia real.')
    if any(np.any(matrix.imag) for matrix in (model.A,model.B,model.C,model.D)):
        raise ValueError('El perfil de asignación y observación requiere matrices reales.')
    ctx=context if context is not None else ExecutionContext()

    def calculate():
        plant_a=model.A.real
        a_original=plant_a.T if observer else plant_a
        channels=model.C.real.T if observer else model.B.real
        scale=max(_scale(a_original),_scale(targets)) or 1.
        coupling_scale=_scale(channels)
        rank_error=('La observabilidad completa' if observer else 'La controlabilidad completa')+' no se puede acreditar con las escalas de este modelo.'
        if not coupling_scale:
            raise ValueError(rank_error)
        a,b,wanted=a_original/scale,channels/coupling_scale,targets/scale
        basis=_reachable_basis(a,b)
        singular=np.linalg.svd(basis,compute_uv=False)
        ratio=float(singular[-1]/singular[0])
        if ratio<=32*max(basis.shape)*_EPS:
            raise ValueError(rank_error)
        checkpoint(.25)
        if b.shape[1]==1 and len(np.unique(wanted))<n:
            normalized=_ackermann(a,basis,wanted)
            method,iterations='ackermann',None
        else:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('error',UserWarning)
                    placed=place_poles(a,b,wanted,rtol=1e-6,maxiter=100)
            except (ValueError,UserWarning,np.linalg.LinAlgError) as error:
                raise ValueError('No se pudo acreditar la asignación. Revisá la multiplicidad de los polos y el rango de los canales.') from error
            normalized=placed.gain_matrix
            method,iterations='yang-tits',int(placed.nb_iter) if np.isfinite(placed.nb_iter) else None
        with np.errstate(over='ignore',under='ignore',divide='ignore',invalid='ignore'):
            gain=normalized/coupling_scale*scale if coupling_scale>=scale else normalized*scale/coupling_scale
            if not np.isfinite(gain).all():
                raise FloatingPointError('La ganancia requerida excede el rango numérico.')
            if observer:
                gain=gain.T
                closed=plant_a-gain@model.C.real
                realization=StateModel(closed,np.column_stack((model.B-gain@model.D,gain)),
                                       np.eye(n),np.zeros((n,m+p)),model.dt,model.name+' · observador')
            else:
                closed=plant_a-model.B.real@gain
                realization=StateModel(closed,model.B,model.C-model.D@gain,model.D,model.dt,model.name+' · realimentado')
        achieved=np.linalg.eigvals(realization.A/scale)
        difference=abs(wanted[:,None]-achieved[None,:])
        _,order=linear_sum_assignment(difference)
        assigned=achieved[order]*scale
        error=float(np.max(difference[np.arange(n),order]))
        if not np.isfinite(assigned).all() or error>1e-7:
            raise ValueError('Los polos calculados no reproducen los objetivos con la precisión de este perfil.')
        margin=float(np.min(-assigned.real if model.dt is None else 1-abs(assigned)))
        if not np.isfinite(margin):
            raise FloatingPointError('El margen de estabilidad excede el rango numérico.')
        checkpoint(.95)
        return PlacementDesign(gain,realization,targets,assigned,error,ratio,margin,method,iterations,observer)

    size=n*n*(m+p+1)+n*(m+p)+m*p
    ensure_working_set(size,live_arrays=12)
    return ctx.run(calculate,work_bytes=4096+192*size)
