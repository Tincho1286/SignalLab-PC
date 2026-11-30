"""Scalar and small nonlinear systems with residual-based acceptance."""

from dataclasses import dataclass
import math

import numpy as np
from scipy.optimize import brentq, root

from .execution import ExecutionContext
from .jobs import checkpoint


SCALAR_ROOT_METHODS = ('bisection','brent','secant','newton','fixedpoint')
_BRACKETED = ('bisection','brent')
MAX_ROOT_ITERATIONS = 10_000
MAX_ROOT_SYSTEM_SIZE = 32
_EPS = np.finfo(float).eps


@dataclass(frozen=True, slots=True)
class RootEstimate:
    estimate: np.ndarray
    residual: np.ndarray
    converged: bool
    reason: str
    iterations: int | None
    evaluations: int
    coordinates: np.ndarray
    residual_norms: np.ndarray
    method: str
    details: str = ''


def _real_values(value, shape, context):
    raw = np.asarray(value)
    if raw.shape != shape or (np.iscomplexobj(raw) and np.any(raw.imag)):
        raise ValueError(f'{context} debe devolver valores reales con dimensiones {shape}.')
    numeric = np.asarray(raw.real,dtype=float)
    if not np.isfinite(numeric).all():
        raise FloatingPointError(f'{context} encontró valores fuera de rango o del dominio.')
    return numeric


def _tolerances(xtol, rtol, ftol, max_iterations):
    values = float(xtol),float(rtol),float(ftol)
    if not all(map(math.isfinite,values)) or values[0]<=0 or not 4*_EPS<=values[1]<1 or values[2]<=0:
        raise ValueError('Revisá las tolerancias absolutas, relativas y de residuo.')
    if type(max_iterations) is not int or not 1 <= max_iterations <= MAX_ROOT_ITERATIONS:
        raise ValueError(f'Indicá hasta {MAX_ROOT_ITERATIONS} iteraciones.')
    return values


def _different_signs(left, right):
    return np.signbit(left) != np.signbit(right)


def _bisection(evaluate, low, high, f_low, xtol, rtol, ftol, limit):
    estimate = low
    for index in range(1,limit+1):
        estimate = low/2+high/2
        residual = evaluate(estimate)
        if abs(residual) <= ftol:
            return estimate,residual,index,'residual'
        if high/2-low/2 <= xtol+rtol*abs(estimate) or estimate in (low,high):
            return estimate,residual,index,'step-with-large-residual'
        if _different_signs(f_low,residual):
            high = estimate
        else:
            low,f_low = estimate,residual
    return estimate,residual,limit,'iteration-limit'


def _point_iterate(evaluate, method, first, second, derivative, xtol, rtol, ftol, limit):
    estimate = first
    fixed = method == 'fixedpoint'
    residual,mapped = evaluate(estimate,with_mapping=True) if fixed else (evaluate(estimate),None)
    if abs(residual) <= ftol:
        return estimate,residual,0,'residual'
    if method == 'secant':
        previous,old = estimate,residual
        estimate,residual = second,evaluate(second)
        if abs(residual) <= ftol:
            return estimate,residual,0,'residual'
    for index in range(1,limit+1):
        if fixed:
            proposal = mapped
        elif method == 'secant':
            scale = max(abs(old),abs(residual))
            difference = residual/scale-old/scale
            if difference == 0:
                return estimate,residual,index-1,'singular-update'
            proposal = estimate-(residual/scale)/difference*(estimate-previous)
        else:
            if derivative is None:
                h = _EPS**(1/3)*max(1,abs(estimate))
                next_x,prev_x = estimate+h,estimate-h
                if not math.isfinite(next_x) or not math.isfinite(prev_x):
                    return estimate,residual,index-1,'out-of-range-update'
                slope = (evaluate(next_x)/2-evaluate(prev_x)/2)/h
            else:
                checkpoint()
                slope = _real_values(derivative(estimate),(),'La derivada').item()
            if not math.isfinite(slope) or slope == 0:
                return estimate,residual,index-1,'singular-update'
            proposal = estimate-residual/slope
        if not math.isfinite(proposal):
            return estimate,residual,index-1,'out-of-range-update'
        previous,old = estimate,residual
        estimate = proposal
        residual,mapped = evaluate(estimate,with_mapping=True) if fixed else (evaluate(estimate),None)
        if abs(residual) <= ftol:
            return estimate,residual,index,'residual'
        if abs(estimate-previous) <= xtol+rtol*max(abs(previous),abs(estimate)):
            return estimate,residual,index,'step-with-large-residual'
    return estimate,residual,limit,'iteration-limit'


def solve_scalar_root(function, *, method='brent', interval=None, initial=None, derivative=None,
                      xtol=1e-12, rtol=1e-10, ftol=1e-9, max_iterations=100, context=None):
    if not callable(function) or method not in SCALAR_ROOT_METHODS:
        raise ValueError('Elegí una función escalar y un método de raíces admitido.')
    xtol,rtol,ftol = _tolerances(xtol,rtol,ftol,max_iterations)
    bracketed = method in _BRACKETED
    if bracketed:
        if initial is not None or derivative is not None:
            raise ValueError('Este método sólo usa los extremos del intervalo.')
        low,high = map(float,interval)
        if not math.isfinite(low) or not math.isfinite(high) or low >= high:
            raise ValueError('El intervalo debe tener extremos finitos crecientes.')
    else:
        if interval is not None or (derivative is not None and (method != 'newton' or not callable(derivative))):
            raise ValueError('Usá estimaciones iniciales y, para Newton, una derivada opcional.')
        if method == 'secant':
            first,second = map(float,initial)
            if first == second or not math.isfinite(second):
                raise ValueError('La secante requiere dos estimaciones iniciales distintas y finitas.')
        else:
            first,second = float(initial),None
        if not math.isfinite(first):
            raise ValueError('La estimación inicial debe ser finita.')
    ctx = context if context is not None else ExecutionContext()

    def calculate():
        visited,errors = [],[]
        details = ''

        def evaluate(x, *, with_mapping=False):
            checkpoint()
            fx = _real_values(function(x),(),'La función').item()
            value = fx-x if method == 'fixedpoint' else fx
            if not math.isfinite(value):
                raise FloatingPointError('El residuo excede el rango numérico.')
            visited.append(x)
            errors.append(abs(value))
            return (value,fx) if with_mapping else value

        if bracketed:
            a,b = evaluate(low),evaluate(high)
            if abs(a) <= ftol or abs(b) <= ftol:
                candidate = (low,a,0,'residual') if abs(a) <= ftol else (high,b,0,'residual')
            elif not _different_signs(a,b):
                candidate = (low,a,0,'no-sign-change') if abs(a) <= abs(b) else (high,b,0,'no-sign-change')
            elif method == 'bisection':
                candidate = _bisection(evaluate,low,high,a,xtol,rtol,ftol,max_iterations)
            else:
                estimate,report = brentq(evaluate,low,high,xtol=xtol,rtol=rtol,maxiter=max_iterations,
                                         full_output=True,disp=False)
                residual = evaluate(estimate)
                reason = ('residual' if abs(residual) <= ftol else
                          'step-with-large-residual' if report.converged else 'iteration-limit')
                candidate = estimate,residual,report.iterations,reason
                details = report.flag
        else:
            candidate = _point_iterate(evaluate,method,first,second,derivative,xtol,rtol,ftol,max_iterations)
        estimate,residual,it,reason = candidate
        return RootEstimate(np.asarray([estimate]),np.asarray([residual]),reason=='residual',reason,it,
                            len(visited),np.asarray(visited)[:,None],np.asarray(errors),method,details)

    return ctx.run(calculate,work_bytes=4096+256*max_iterations)


def solve_system_root(function, initial, *, jacobian=None, xtol=1e-10, ftol=1e-9,
                      max_evaluations=1000, context=None):
    raw = np.asarray(initial)
    if raw.ndim != 1 or not 1 <= len(raw) <= MAX_ROOT_SYSTEM_SIZE or not callable(function):
        raise ValueError(f'El sistema requiere una función y hasta {MAX_ROOT_SYSTEM_SIZE} incógnitas.')
    coords = _real_values(raw,raw.shape,'La estimación inicial')
    xtol,_,ftol = _tolerances(xtol,1e-10,ftol,max_evaluations)
    if jacobian is not None and not callable(jacobian):
        raise TypeError('El Jacobiano debe ser una función matricial.')
    ctx = context if context is not None else ExecutionContext()

    def calculate():
        visited,values,norms = [],[],[]

        class EvaluationLimit(Exception):
            pass

        def evaluate(x):
            checkpoint()
            if len(visited) >= max_evaluations:
                raise EvaluationLimit
            point = _real_values(x,coords.shape,'El iterador')
            residual = _real_values(function(*point),coords.shape,'El sistema')
            visited.append(point.copy())
            values.append(residual.copy())
            norms.append(float(np.max(abs(residual))))
            return residual

        def jac(x):
            checkpoint()
            return _real_values(jacobian(*x),(coords.size,coords.size),'El Jacobiano')

        details = ''
        try:
            result = root(evaluate,coords,jac=jac if jacobian is not None else None,method='hybr',
                          options={'xtol':xtol,'maxfev':max_evaluations})
            estimate,residual = result.x,_real_values(result.fun,coords.shape,'El residuo')
            details = str(result.message)
            reason = 'step-with-large-residual' if result.success else 'solver-stopped'
        except EvaluationLimit:
            index = int(np.argmin(norms))
            estimate,residual,reason = visited[index],values[index],'evaluation-limit'
        converged = bool(np.max(abs(residual)) <= ftol)
        return RootEstimate(estimate,residual,converged,'residual' if converged else reason,None,len(visited),
                            np.asarray(visited),np.asarray(norms),'hybrid',details)

    return ctx.run(calculate,work_bytes=4096+256*(coords.size**2+coords.size*max_evaluations))
