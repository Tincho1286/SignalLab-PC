"""Square-root balanced truncation of a stable, numerically minimal realization."""

from dataclasses import dataclass
import warnings

import numpy as np
from scipy.linalg import solve_continuous_lyapunov,solve_discrete_lyapunov

from .execution import ExecutionContext
from .jobs import checkpoint
from .resources import ResourceLimitError,ensure_working_set
from .state_space import StateModel

MAX_BALANCED_STATES=32
_EPS=np.finfo(float).eps


@dataclass(frozen=True,slots=True)
class BalancedReduction:
    reduced: StateModel
    hankel_values: np.ndarray
    lift: np.ndarray
    project: np.ndarray
    theoretical_error_bound: float
    lyapunov_residuals: tuple[float,float]
    projection_residual: float


def _stable(a,discrete):
    scale=np.max(abs(a),initial=0.)
    tolerance=64*_EPS*len(a)*(max(1.,scale) if discrete else scale)
    poles=np.linalg.eigvals(a)
    return bool(np.isfinite(poles).all() and np.all((1-abs(poles) if discrete else -poles.real)>tolerance))


def _lyapunov_factor(a,b,discrete):
    # Form the Gramian with normalized input or output coefficients. Squaring
    # their physical scale first can overflow even when its factor is finite.
    amplitude=float(max(np.max(abs(b.real)),np.max(abs(b.imag))))
    if not amplitude:
        raise ValueError('El gramiano es singular. Revisá la realización mínima.')
    scaled=b.real/amplitude+1j*(b.imag/amplitude)
    adjoint=a.conj().T
    q=scaled@scaled.conj().T
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',RuntimeWarning)
            warnings.simplefilter('error',UserWarning)
            x=solve_discrete_lyapunov(a,q) if discrete else solve_continuous_lyapunov(a,-q)
    except (RuntimeWarning,UserWarning,np.linalg.LinAlgError) as error:
        raise ValueError('No se pudo verificar el gramiano con la precisión disponible.') from error
    with np.errstate(over='ignore',invalid='ignore'):
        x=.5*x+.5*x.conj().T
        left=a@x
        terms=(left@adjoint,-x,q) if discrete else (left,left.conj().T,q)
    if not all(np.isfinite(term).all() for term in terms):
        raise FloatingPointError('El residuo de Lyapunov excede el rango disponible.')
    scale=max(max(np.max(abs(term.real)),np.max(abs(term.imag))) for term in terms)
    reduced=[term.real/scale+1j*(term.imag/scale) for term in terms]
    residual=float(np.linalg.norm(sum(reduced))/sum(np.linalg.norm(term) for term in reduced))
    x_scale=max(np.max(abs(x.real)),np.max(abs(x.imag)))
    if not x_scale:
        raise ValueError('El gramiano es singular o queda fuera del rango disponible.')
    normalized=x.real/x_scale+1j*(x.imag/x_scale)
    spectrum=np.linalg.eigvalsh(normalized)
    if spectrum[0]<=64*_EPS*len(a)*spectrum[-1] or residual>1e-10:
        raise ValueError('El gramiano es singular, cerca de singular o su residuo no se pudo acreditar. Revisá la realización mínima.')
    with np.errstate(over='ignore',invalid='ignore',under='ignore'):
        factor=(np.linalg.cholesky(normalized)*np.sqrt(x_scale))*amplitude
    if not np.isfinite(factor).all():
        raise FloatingPointError('El factor del gramiano excede el rango disponible.')
    return factor,residual


def balanced_truncation(model,order,*,context=None):
    if not isinstance(model,StateModel) or type(order) is not int or not 1<=order<model.states:
        raise ValueError('El orden reducido debe ser entero, positivo y menor al número de estados.')
    n,m,p=model.states,model.inputs,model.outputs
    if n>MAX_BALANCED_STATES or max(m,p)>64:
        raise ResourceLimitError(f'La reducción balanceada admite hasta {MAX_BALANCED_STATES} estados y 64 canales por lado.')
    ctx=context if context is not None else ExecutionContext()
    entries=n*n+n*(m+p)+m*p
    ensure_working_set(entries,live_arrays=24)

    def calculate():
        A,B,C,D=model.A,model.B,model.C,model.D
        discrete=model.dt is not None
        if not _stable(A,discrete):
            raise ValueError('La reducción balanceada requiere estabilidad interna asintótica acreditada.')
        reach,rc=_lyapunov_factor(A,B,discrete)
        checkpoint(.35)
        observe,ro=_lyapunov_factor(A.conj().T,C.conj().T,discrete)
        checkpoint(.65)
        with np.errstate(over='ignore',invalid='ignore',under='ignore'):
            cross=observe.conj().T@reach
        if not np.isfinite(cross).all():
            raise FloatingPointError('Los factores balanceados exceden el rango disponible.')
        u,s,vh=np.linalg.svd(cross)
        if not np.isfinite(s).all():
            raise FloatingPointError('Los valores de Hankel exceden el rango disponible.')
        significant=64*n*_EPS*s[0]
        if s[-1]<=significant or s[order-1]-s[order]<=significant:
            raise ValueError('El corte no separa modos de Hankel distinguibles. Elegí otro orden o revisá el condicionamiento.')
        lift=(reach@vh[:order].conj().T)/np.sqrt(s[:order])[None,:]
        project=(u[:,:order].conj().T@observe.conj().T)/np.sqrt(s[:order])[:,None]
        residual=float(np.linalg.norm(project@lift-np.eye(order),ord=2))
        if not np.isfinite(residual) or residual>1e-9:
            raise ValueError('La proyección reducida no conserva las coordenadas con la precisión disponible.')
        reduced=StateModel(project@A@lift,project@B,C@lift,D,model.dt,model.name+' · reducido')
        if not _stable(reduced.A,discrete):
            raise ValueError('No se pudo verificar la estabilidad interna de la realización reducida.')
        bound=2*sum(map(float,s[order:]))
        if not np.isfinite(bound):
            raise FloatingPointError('La cota nominal de error excede el rango disponible.')
        checkpoint(.95)
        return BalancedReduction(reduced,s,lift,project,bound,(rc,ro),residual)

    return ctx.run(calculate,work_bytes=64_000+384*entries)
