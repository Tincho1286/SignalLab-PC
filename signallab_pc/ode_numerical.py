"""Bounded initial-value integration of ordinary differential equations."""

from dataclasses import dataclass
import math

import numpy as np
from scipy.integrate import BDF, RK45, Radau
from scipy.optimize import brentq

from .execution import ExecutionContext
from .jobs import checkpoint
from .resources import ResourceLimitError, ensure_working_set

FIXED_ORDERS = {'euler': 1, 'heun': 2, 'rk4': 4}
ADAPTIVE_METHODS = {'rk45': RK45, 'radau': Radau, 'bdf': BDF}
MAX_ODE_STATES = 64
MAX_ACCEPTED_STEPS = 50_000
MAX_EVALUATIONS = 500_000
_EPS = np.finfo(float).eps


@dataclass(frozen=True, slots=True)
class OdeEvent:
    function: object
    direction: int = 0
    terminal: bool = True

    def __post_init__(self):
        if not callable(self.function) or self.direction not in (-1,0,1) or type(self.terminal) is not bool:
            raise ValueError('El evento requiere una función real, dirección −1, 0 o 1 y modo de parada.')


@dataclass(frozen=True, slots=True)
class OdeTrajectory:
    method: str
    time: np.ndarray
    states: np.ndarray
    reason: str
    rhs_evaluations: int
    jacobian_evaluations: int
    linear_factorizations: int
    event_times: tuple[float, ...]
    estimated_final_error: np.ndarray | None


def _checked_vector(value, shape, complex_state):
    vector = np.asarray(value)
    if vector.shape != shape:
        raise ValueError('La derivada debe devolver un valor por ecuación.')
    if not complex_state and np.iscomplexobj(vector):
        if np.any(vector.imag):
            raise ValueError('La derivada es compleja. Activá estados complejos o separá las componentes.')
        vector = vector.real
    typed = np.asarray(vector, dtype=np.complex128 if complex_state else np.float64)
    if not np.isfinite(typed).all():
        raise FloatingPointError('La integración encontró un estado o derivada fuera de rango.')
    return typed


def _readonly(state):
    view = state.view()
    view.setflags(write=False)
    return view


def _fixed(method, start, stop, steps, initial, rhs, *, progress_base=0., progress_span=1.):
    time = np.linspace(start,stop,steps+1)
    if np.any(np.sign(stop-start)*np.diff(time) <= 0):
        raise ValueError('Los pasos se superponen por falta de resolución temporal.')
    states = np.empty((len(time),len(initial)),dtype=initial.dtype)
    states[0] = initial
    with np.errstate(over='ignore',invalid='ignore'):
        for index in range(steps):
            t, h, y = time[index], time[index+1]-time[index], states[index]
            k1 = rhs(t,y)
            if method == 'euler':
                next_state = y+h*k1
            elif method == 'heun':
                k2 = rhs(time[index+1],y+h*k1)
                next_state = y+(h/2)*(k1+k2)
            else:
                k2 = rhs(t+h/2,y+(h/2)*k1)
                k3 = rhs(t+h/2,y+(h/2)*k2)
                k4 = rhs(time[index+1],y+h*k3)
                next_state = y+(h/6)*(k1+2*k2+2*k3+k4)
            states[index+1] = _checked_vector(next_state,initial.shape,np.iscomplexobj(initial))
            if index % 64 == 0:
                checkpoint(progress_base + progress_span*index/steps)
    return time, states


def _event_value(event, t, y):
    checkpoint()
    value = np.asarray(event.function(float(t),_readonly(y)))
    if value.ndim or (np.iscomplexobj(value) and value.imag != 0) or not np.isfinite(value):
        raise ValueError('El evento debe devolver un escalar real finito.')
    return float(value.real)


def _event_crossed(old, new, direction):
    upward, downward = old < 0 <= new, old > 0 >= new
    return (upward and direction >= 0) or (downward and direction <= 0)


def _adaptive(method, start, stop, initial, rhs, rtol, atol, max_step, max_steps, event):
    time = np.empty(max_steps+1)
    states = np.empty((max_steps+1,len(initial)),dtype=initial.dtype)
    time[0], states[0] = start, initial
    found = []
    previous_event = _event_value(event,start,initial) if event is not None else None
    if previous_event == 0 and event.direction == 0:
        found.append(start)
        if event.terminal:
            return time[:1].copy(),states[:1].copy(),'event',tuple(found),0,0
    solver = ADAPTIVE_METHODS[method](rhs,start,initial,stop,max_step=max_step,rtol=rtol,atol=atol)
    reason = 'end'
    for index in range(1,max_steps+1):
        checkpoint()
        message = solver.step()
        if solver.status == 'failed':
            raise ValueError('El integrador no pudo continuar con la precisión pedida. '+str(message or ''))
        t, y = float(solver.t), _checked_vector(solver.y,initial.shape,np.iscomplexobj(initial))
        if event is not None:
            current = _event_value(event,t,y)
            initial_crossing = (index == 1 and previous_event == 0 and event.direction != 0
                                and event.direction * current > 0)
            if initial_crossing:
                found.append(start)
                if event.terminal:
                    return time[:1].copy(),states[:1].copy(),'event',tuple(found),solver.njev,solver.nlu
            elif _event_crossed(previous_event,current,event.direction):
                dense = solver.dense_output()
                left,right = sorted((time[index-1],t))
                root = brentq(lambda x: _event_value(event,x,dense(x)),left,right,
                              xtol=max(math.ulp(left),math.ulp(right)),rtol=4*_EPS)
                found.append(float(root))
                if event.terminal:
                    t,y = float(root),_checked_vector(dense(root),initial.shape,np.iscomplexobj(initial))
                    if t == time[index-1]:
                        return time[:index].copy(),states[:index].copy(),'event',tuple(found),solver.njev,solver.nlu
                    reason = 'event'
            previous_event = current
        time[index], states[index] = t,y
        if index % 8 == 0:
            checkpoint((t-start)/(stop-start))
        if solver.status == 'finished' or reason == 'event':
            return time[:index+1].copy(),states[:index+1].copy(),reason,tuple(found),solver.njev,solver.nlu
    raise ResourceLimitError('Se agotó el límite de pasos aceptados antes de terminar la integración.')


def integrate_ode(rhs, t_span, initial, *, method='rk45', steps=None, rtol=1e-7, atol=1e-9,
                  max_step=None, max_steps=5000, max_evaluations=100_000, complex_state=False,
                  estimate_error=False, event=None, context=None):
    """Integrate dy/dt = rhs(t,y), keeping every accepted step and termination reason."""
    if not callable(rhs):
        raise TypeError('La ecuación requiere una función derivada.')
    start, stop = map(float,t_span)
    if start == stop or not all(map(math.isfinite,(start,stop,stop-start))):
        raise ValueError('El intervalo debe tener extremos finitos distintos.')
    if not isinstance(method,str) or (method not in FIXED_ORDERS and method not in ADAPTIVE_METHODS):
        raise ValueError('Método de integración desconocido.')
    if type(complex_state) is not bool or type(estimate_error) is not bool:
        raise TypeError('Los indicadores de estado complejo y refinamiento deben ser booleanos.')
    if type(max_steps) is not int or not 1 <= max_steps <= MAX_ACCEPTED_STEPS:
        raise ValueError(f'El presupuesto admite de 1 a {MAX_ACCEPTED_STEPS} pasos.')
    if type(max_evaluations) is not int or not 1 <= max_evaluations <= MAX_EVALUATIONS:
        raise ValueError(f'El presupuesto admite de 1 a {MAX_EVALUATIONS} evaluaciones de la derivada.')
    initial_array = np.asarray(initial)
    if initial_array.ndim != 1 or not 1 <= initial_array.size <= MAX_ODE_STATES:
        raise ValueError(f'Ingresá de 1 a {MAX_ODE_STATES} estados iniciales.')
    y0 = _checked_vector(initial_array,initial_array.shape,complex_state).copy()
    fixed = method in FIXED_ORDERS
    if fixed:
        if type(steps) is not int or not 1 <= steps <= max_steps // (2 if estimate_error else 1):
            raise ValueError('Elegí pasos fijos dentro del presupuesto, incluido el refinamiento si se activó.')
        if event is not None or max_step is not None:
            raise ValueError('Los eventos y el paso máximo corresponden a los métodos adaptativos.')
        if FIXED_ORDERS[method]*steps*(3 if estimate_error else 1) > max_evaluations:
            raise ResourceLimitError('Los pasos requeridos superan el presupuesto de evaluaciones de la derivada.')
    else:
        rtol, atol = float(rtol), float(atol)
        if not all(map(math.isfinite,(rtol,atol))) or not 100*_EPS <= rtol < 1 or atol <= 0:
            raise ValueError('Ingresá atol positiva y rtol entre 100 épsilon de float64 y 1.')
        if steps is not None or estimate_error:
            raise ValueError('El número fijo de pasos y el refinamiento pertenecen a métodos de paso fijo.')
        if method == 'radau' and complex_state:
            raise ValueError('Radau admite estados reales. Separá las componentes para resolver un problema complejo.')
        if event is not None and not isinstance(event,OdeEvent):
            raise TypeError('La configuración del evento debe ser OdeEvent.')
        if max_step is not None and (not math.isfinite(max_step) or max_step <= 0):
            raise ValueError('El paso máximo debe ser positivo y finito.')
    records = ((3*steps if estimate_error else steps) if fixed else max_steps)+2
    entries = records*(1+y0.size) + 8*y0.size*y0.size
    ensure_working_set(entries,live_arrays=6)
    ctx = context if context is not None else ExecutionContext()

    def calculate():
        count = 0

        def derivative(t,state):
            nonlocal count
            checkpoint()
            if count >= max_evaluations:
                raise ResourceLimitError('Se agotó el presupuesto de evaluaciones de la derivada.')
            count += 1
            state = _checked_vector(state,y0.shape,complex_state)
            return _checked_vector(rhs(float(t),_readonly(state)),y0.shape,complex_state)

        if fixed:
            time, states = _fixed(method,start,stop,steps,y0,derivative,progress_span=.5 if estimate_error else 1.)
            error = None
            if estimate_error:
                _, refined = _fixed(method,start,stop,2*steps,y0,derivative,progress_base=.5,progress_span=.5)
                error = abs(refined[-1]-states[-1])/(1-2.**(-FIXED_ORDERS[method]))
                if not np.isfinite(error).all():
                    raise FloatingPointError('La estimación final por refinamiento excede el rango numérico.')
            return OdeTrajectory(method,time,states,'end',count,0,0,(),error)
        time,states,reason,events,jac,lus = _adaptive(method,start,stop,y0,derivative,rtol,atol,
                                                     max_step if max_step is not None else math.inf,
                                                     max_steps,event)
        return OdeTrajectory(method,time,states,reason,count,jac,lus,events,None)

    return ctx.run(calculate,work_bytes=4096+96*entries)
