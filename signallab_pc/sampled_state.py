"""Discrete propagation of a physical state under a specified input hold."""

from dataclasses import dataclass

import numpy as np
from scipy.linalg import expm

from .jobs import checkpoint
from .resources import ensure_working_set


@dataclass(frozen=True, slots=True)
class SampledStateStep:
    A: np.ndarray
    left: np.ndarray
    right: np.ndarray | None
    step: float

    def realization(self, model):
        """Represent the sampled flow with the current input as the only input."""
        from .state_space import StateModel

        if self.right is None and model.dt is not None:
            return model
        if self.right is None:
            B,D = self.left,model.D
        else:
            B = self.left+self.A@self.right
            D = model.D+model.C@self.right
        return StateModel(self.A,B,model.C,D,self.step,model.name+' discreto')


def state_step(model, step, interpolation='hold'):
    if interpolation not in ('hold','linear'):
        raise ValueError('Elegí retención constante o interpolación lineal.')
    step = float(step)
    if not np.isfinite(step) or step <= 0:
        raise ValueError('Indicá un paso temporal positivo y finito.')
    if model.dt is not None:
        if interpolation != 'hold' or not np.isclose(step,model.dt,rtol=1e-12,atol=0):
            raise ValueError('El modelo discreto exige su período y una entrada por muestra.')
        return SampledStateStep(model.A,model.B,None,model.dt)
    if interpolation == 'hold':
        discrete = model.discretize(step,'zoh')
        return SampledStateStep(discrete.A,discrete.B,None,step)
    n,m = model.states,model.inputs
    if not n:
        return SampledStateStep(model.A,model.B,model.B,step)
    dimension = n+2*m
    ensure_working_set(dimension**2,live_arrays=16)
    augmented = np.zeros((dimension,dimension),dtype=complex)
    with np.errstate(over='ignore',invalid='ignore'):
        augmented[:n,:n] = step*model.A
        augmented[:n,n:n+m] = step*model.B
    augmented[n:n+m,n+m:] = np.eye(m)
    if not np.isfinite(augmented).all():
        raise FloatingPointError('El paso y el modelo superan el rango de la propagación FOH.')
    checkpoint()
    with np.errstate(over='ignore',invalid='ignore'):
        block = expm(augmented)[:n].copy()
    checkpoint()
    if not np.isfinite(block).all():
        raise FloatingPointError('La exponencial de la propagación FOH excede el rango numérico.')
    right = block[:,n+m:]
    left = block[:,n:n+m]-right
    return SampledStateStep(block[:,:n],left,right,step)


def propagate_samples(model, transition, values, initial, *, progress_base=0., progress_span=1.):
    """Use the original C,D and return the unshifted state at every sample."""
    count = values.shape[0]
    states = np.empty((count,model.states),dtype=complex)
    output = np.empty((count,model.outputs),dtype=complex)
    state = initial
    with np.errstate(over='ignore',invalid='ignore'):
        for k,value in enumerate(values):
            if k%256 == 0:
                checkpoint(progress_base+progress_span*k/count)
            states[k] = state
            output[k] = model.C@state+model.D@value
            if k+1 < count:
                state = transition.A@state+transition.left@value
                if transition.right is not None:
                    state += transition.right@values[k+1]
    if not np.isfinite(states).all() or not np.isfinite(output).all():
        raise FloatingPointError('La simulación excedió el rango numérico y se descartó la trayectoria.')
    checkpoint(progress_base+progress_span)
    return output,states
