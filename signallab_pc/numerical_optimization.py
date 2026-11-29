"""Small real optimization problems with feasibility and termination diagnostics."""

from dataclasses import dataclass
import math

import numpy as np
from scipy.optimize import least_squares,minimize,minimize_scalar

from .execution import ExecutionContext
from .jobs import checkpoint


OPTIMIZATION_METHODS = {
    'bounded':'Escalar con intervalo','gradient':'Descenso por gradiente','newton':'Newton',
    'bfgs':'BFGS','lbfgsb':'L-BFGS-B con límites','slsqp':'SLSQP con restricciones',
    'least_squares':'Mínimos cuadrados no lineales',
}
MAX_OPTIMIZATION_DIMENSION=32
_EPS = np.finfo(float).eps


@dataclass(frozen=True,slots=True)
class Constraint:
    function: object
    kind: str

    def __post_init__(self):
        if not callable(self.function) or self.kind not in ('eq','ineq'):
            raise ValueError('Una restricción requiere una función y tipo de igualdad o desigualdad.')


@dataclass(frozen=True,slots=True)
class OptimizationStudy:
    method: str
    point: np.ndarray
    objective: float
    feasible: bool
    violation: float
    stationarity: float | None
    converged: bool
    reason: str
    evaluations: int
    history: np.ndarray
    residual: np.ndarray | None
    history_kind: str
    minimum_curvature: float | None
    dual_violation: float | None
    complementarity: float | None


def _real(value,shape,label):
    raw=np.asarray(value)
    if raw.shape!=shape or (np.iscomplexobj(raw) and np.any(raw.imag)):
        raise ValueError(f'{label} requiere valores reales con dimensiones {shape}.')
    answer=np.asarray(raw.real,dtype=float)
    if not np.isfinite(answer).all():
        raise FloatingPointError(f'{label} tiene valores fuera de rango o del dominio.')
    return answer


def _limits(spec,size):
    if spec is None:
        return np.full(size,-np.inf),np.full(size,np.inf)
    if len(spec)!=size or any(len(pair)!=2 for pair in spec):
        raise ValueError('Cargá un límite inferior y superior por variable.')
    lb,ub=map(np.asarray,zip(*[(float(lo) if lo is not None else -np.inf,
                             float(hi) if hi is not None else np.inf) for lo,hi in spec],strict=True))
    if np.isnan(lb).any() or np.isnan(ub).any() or np.any(lb>=ub):
        raise ValueError('El límite inferior debe ser menor que el superior.')
    return lb,ub


def _finite_gradient(evaluate,point,lo,hi):
    result=np.empty_like(point)
    for i,x in enumerate(point):
        checkpoint()
        span=_EPS**(1/3)*max(1,abs(x))
        left,right=max(lo[i],x-span),min(hi[i],x+span)
        if left==right or not all(map(math.isfinite,(left,right))):
            raise ValueError('La escala no permite estimar una pendiente en esa coordenada.')
        a,b=point.copy(),point.copy()
        a[i],b[i]=left,right
        result[i]=(evaluate(b)-evaluate(a))/(right-left)
    return _real(result,point.shape,'La pendiente estimada')


def _descent(evaluate,grad,point,lo,hi,tolerance,limit,history):
    score=evaluate(point)
    for iteration in range(limit):
        checkpoint(iteration/limit)
        gradient=grad(point)
        projected=np.clip(point-gradient,lo,hi)-point
        if np.linalg.norm(projected,np.inf)<=tolerance:
            return point,score,True,'Gradiente proyectado dentro de tolerancia.'
        for j in range(32):
            candidate=np.clip(point-(.5**j)*gradient,lo,hi)
            delta=candidate-point
            if not np.any(delta):continue
            new_score=evaluate(candidate)
            if new_score<=score+1e-4*float(gradient@delta):
                point,score=candidate,new_score
                history.append((float(iteration+1),score))
                break
        else:
            return point,score,False,'La búsqueda lineal no encontró descenso suficiente.'
    return point,score,False,'Se agotó el límite de iteraciones.'


def optimize(function, *, method='bfgs', initial=None, bounds=None, gradient=None, hessian=None,
             constraints=(), tolerance=1e-7, feasibility_tolerance=1e-8,
             max_iterations=500, max_evaluations=20_000, context=None):
    """Estimate a local minimizer and report separate feasibility and stationarity."""
    if not callable(function) or not isinstance(method,str) or method not in OPTIMIZATION_METHODS:
        raise ValueError('Elegí una función objetivo y un método admitido.')
    if type(max_iterations) is not int or not 1<=max_iterations<=5000:
        raise ValueError('Ingresá hasta 5.000 iteraciones.')
    if type(max_evaluations) is not int or not 2<=max_evaluations<=100_000:
        raise ValueError('Ingresá entre 2 y 100.000 evaluaciones.')
    tolerance,feasibility_tolerance=float(tolerance),float(feasibility_tolerance)
    if not all(math.isfinite(value) and value>0 for value in (tolerance,feasibility_tolerance)):
        raise ValueError('Las tolerancias de optimización deben ser positivas y finitas.')
    if method=='bounded':
        if initial is not None or gradient is not None or hessian is not None:
            raise ValueError('El método escalar sólo usa el intervalo.')
        x0=np.zeros(1)
    else:
        value=np.asarray(initial)
        if value.ndim!=1 or not 1<=len(value)<=MAX_OPTIMIZATION_DIMENSION:
            raise ValueError('Cargá una estimación de hasta 32 variables.')
        x0=_real(value,value.shape,'La estimación inicial')
    lo,hi=_limits(bounds,len(x0))
    if method=='bounded' and not np.isfinite([lo[0],hi[0],hi[0]-lo[0]]).all():
        raise ValueError('El mínimo escalar requiere un intervalo finito y representable.')
    if method in ('bfgs','newton') and bounds is not None:
        raise ValueError('Para límites usá L-BFGS-B, SLSQP o descenso proyectado.')
    if method!='bounded' and np.any((x0<lo)|(x0>hi)):
        raise ValueError('La estimación inicial está fuera de los límites.')
    constraints=tuple(constraints)
    if len(constraints)>32 or any(not isinstance(item,Constraint) for item in constraints) or (constraints and method!='slsqp'):
        raise ValueError('SLSQP admite hasta 32 restricciones de igualdad o desigualdad.')
    if method=='newton':
        if not callable(gradient) or not callable(hessian):
            raise ValueError('Newton requiere un gradiente y un Hessiano explícitos.')
    elif hessian is not None or (method=='least_squares' and gradient is not None):
        raise ValueError('El Hessiano sólo corresponde a Newton. Mínimos cuadrados estima el Jacobiano de los residuos.')
    if gradient is not None and not callable(gradient):
        raise TypeError('El gradiente debe ser una función.')
    ctx=context if context is not None else ExecutionContext()

    def calculate():
        history=[]
        calls=0
        residual=None
        stationarity=None
        multipliers=None
        curvature=None
        dual_violation=None
        complementarity=None
        kind='iteration'
        recorded=[]

        class EvaluationBudget(Exception):
            pass

        def consume():
            nonlocal calls
            checkpoint()
            if calls>=max_evaluations:
                raise EvaluationBudget
            calls+=1

        def evaluate(point):
            consume()
            score=_real(function(*point),(),'La función objetivo').item()
            recorded.append((score,point.copy()))
            if method=='bounded':
                history.append((float(calls),score))
            return score

        def residuals(point):
            consume()
            value=np.asarray(function(*point))
            if value.ndim!=1 or not 1<=len(value)<=4096:
                raise ValueError('Mínimos cuadrados requiere un vector de residuos de hasta 4.096 entradas.')
            answer=_real(value,value.shape,'Los residuos')
            score=float(answer@answer/2)
            if not math.isfinite(score):
                raise FloatingPointError('La suma cuadrática de residuos excede el rango numérico.')
            recorded.append((score,point.copy()))
            history.append((float(calls),score))
            return answer

        def grad(point):
            checkpoint()
            return (_finite_gradient(evaluate,point,lo,hi) if gradient is None
                    else _real(gradient(*point),point.shape,'El gradiente'))

        def hess(point):
            checkpoint()
            matrix=_real(hessian(*point),(point.size,point.size),'El Hessiano')
            if not np.allclose(matrix,matrix.T,rtol=1e-12,atol=0):
                raise ValueError('El Hessiano debe ser simétrico.')
            return matrix

        def condition(item,point):
            checkpoint()
            return _real(item.function(*point),(),'La restricción').item()

        ordered=tuple(item for code in ('eq','ineq') for item in constraints if item.kind==code)
        wrapped=[{'type':item.kind,'fun':lambda point,item=item:condition(item,point)} for item in ordered]
        try:
            if method=='bounded':
                kind='evaluation'
                left,right=float(lo[0]),float(hi[0])
                candidates=[(evaluate(np.array([x])),x) for x in (left,right)]
                solved=minimize_scalar(lambda x:evaluate(np.array([x])),bounds=(left,right),method='bounded',
                                      options={'xatol':tolerance,'maxiter':max_iterations})
                candidates.append((float(solved.fun),float(solved.x)))
                score,x=min(candidates)
                point,success,reason=np.array([x]),solved.success,str(solved.message)
            elif method=='least_squares':
                kind='evaluation'
                solved=least_squares(residuals,x0,bounds=(lo,hi),max_nfev=max_iterations,
                                     ftol=max(tolerance,_EPS*2),xtol=max(tolerance,_EPS*2),gtol=max(tolerance,_EPS*2))
                point,score,residual=solved.x,solved.cost,solved.fun
                success,reason=solved.success,str(solved.message)
                stationarity=float(np.linalg.norm(np.clip(point-solved.grad,lo,hi)-point,np.inf))
            elif method=='gradient':
                point,score,success,reason=_descent(evaluate,grad,x0,lo,hi,tolerance,max_iterations,history)
            else:
                selected={'bfgs':'BFGS','lbfgsb':'L-BFGS-B','slsqp':'SLSQP','newton':'trust-exact'}[method]
                with_bounds=list(zip(lo,hi,strict=True)) if method in ('lbfgsb','slsqp') and bounds is not None else None
                options={'maxiter':max_iterations,'ftol' if method=='slsqp' else 'gtol':tolerance}
                def callback(point):
                    history.append((float(len(history)+1),evaluate(point)))
                solved=minimize(evaluate,x0,method=selected,jac=grad,hess=hess if method=='newton' else None,
                                bounds=with_bounds,constraints=wrapped,callback=callback,options=options)
                point,score,success,reason=solved.x,solved.fun,solved.success,str(solved.message)
                multipliers=getattr(solved,'multipliers',None)
                if method=='newton':
                    curvature=float(np.linalg.eigvalsh(hess(point))[0])
            if method not in ('bounded','least_squares'):
                slope=grad(point)
                if ordered:
                    if multipliers is None or len(multipliers)!=len(ordered):
                        slope=None
                    else:
                        for item,multiplier in zip(ordered,multipliers,strict=True):
                            slope-=multiplier*_finite_gradient(lambda x:condition(item,x),point,lo,hi)
                if slope is not None:
                    stationarity=float(np.linalg.norm(np.clip(point-slope,lo,hi)-point,np.inf))
        except EvaluationBudget:
            score,point=min(recorded,key=lambda sample:sample[0])
            success,reason=False,'Se agotó el presupuesto de evaluaciones.'

        values=[condition(item,point) for item in ordered]
        violation=max(0.,float(np.max(lo-point)),float(np.max(point-hi)),
                      *[abs(value) if item.kind=='eq' else max(0.,-value)
                        for item,value in zip(ordered,values,strict=True)])
        feasible=violation<=feasibility_tolerance
        if multipliers is not None and len(multipliers)==len(ordered):
            inequalities=[(lambda_value,value) for item,lambda_value,value in zip(ordered,multipliers,values,strict=True)
                          if item.kind=='ineq']
            dual_violation=float(max([0.,*(-lambda_value for lambda_value,_ in inequalities)]))
            complementarity=float(max([0.,*(abs(lambda_value*value) for lambda_value,value in inequalities)]))
        if stationarity is not None and not math.isfinite(stationarity):
            raise FloatingPointError('El diagnóstico de estacionariedad excede el rango numérico.')
        if any(not math.isfinite(value) for value in (curvature,dual_violation,complementarity) if value is not None):
            raise FloatingPointError('El diagnóstico de curvatura o multiplicadores excede el rango numérico.')
        accredited=bool(success and feasible and (stationarity is None or stationarity<=10*tolerance))
        if not feasible:
            reason+=' La violación de restricciones supera la tolerancia.'
        elif stationarity is not None and stationarity>10*tolerance:
            reason+=' El residuo de estacionariedad supera la tolerancia del perfil.'
        if curvature is not None and curvature < -10*tolerance:
            accredited=False
            reason+=' El Hessiano tiene una dirección de curvatura negativa.'
        if dual_violation is not None and max(dual_violation,complementarity)>10*tolerance:
            accredited=False
            reason+=' Los multiplicadores no satisfacen los criterios de signo o complementariedad.'
        return OptimizationStudy(method,point,float(score),bool(feasible),float(violation),stationarity,
                                 accredited,reason,calls,np.asarray(history,dtype=float).reshape(-1,2),residual,kind,
                                 curvature,dual_violation,complementarity)

    return ctx.run(calculate,work_bytes=8192+128*(len(x0)*max_evaluations+max_iterations))
