"""Regular-grid heat, wave and Dirichlet Poisson solvers."""

from dataclasses import dataclass
import math

import numpy as np
from scipy.fft import dstn,idstn

from .execution import ExecutionContext
from .jobs import checkpoint
from .resources import ResourceLimitError, ensure_working_set

MAX_SPACE_NODES = 4097
MAX_TIME_STEPS = 50_000
MAX_RECORDED_VALUES = 2_000_000
MAX_POISSON_AXIS = 512


@dataclass(frozen=True, slots=True)
class FieldEvolution:
    equation: str
    space: np.ndarray
    time: np.ndarray
    values: np.ndarray
    boundary: str
    cfl: float
    cfl_limit: float
    dt: float
    mass: np.ndarray | None


@dataclass(frozen=True, slots=True)
class PoissonField:
    x: np.ndarray
    y: np.ndarray
    values: np.ndarray
    residual_max: float
    residual_relative: float


def _real_values(value, label):
    raw = np.asarray(value)
    if np.iscomplexobj(raw) and np.any(raw.imag):
        raise ValueError(f'{label} requiere valores reales.')
    array = np.asarray(raw.real,dtype=float)
    if not np.isfinite(array).all():
        raise ValueError(f'{label} requiere valores finitos.')
    return array


def _positive(value, label):
    value = float(value)
    if not math.isfinite(value) or value<=0:
        raise ValueError(f'{label} debe ser positivo y finito.')
    return value


def _check_edges(values, edges, label):
    limit = 64*np.finfo(float).eps*max(1,float(np.max(abs(values))),*map(abs,edges))
    if np.any(abs(values[[0,-1]]-edges)>limit):
        raise ValueError(f'{label} no es compatible con el contorno Dirichlet.')


def _wave_difference(values, neumann):
    delta = np.zeros_like(values)
    delta[1:-1] = (values[2:]-values[1:-1])+(values[:-2]-values[1:-1])
    if neumann:
        delta[[0,-1]] = 2*(values[[1,-2]]-values[[0,-1]])
    return delta


def _heat_step(values, ratio, edges, neumann):
    next_values = np.empty_like(values)
    next_values[1:-1] = ((1-2*ratio)*values[1:-1] + ratio*values[:-2] + ratio*values[2:])
    if neumann:
        next_values[[0,-1]] = (1-2*ratio)*values[[0,-1]]+2*ratio*values[[1,-2]]
    else:
        next_values[[0,-1]] = edges
    return next_values


def evolve_field(equation, initial, *, length, coefficient, dt, steps, boundary='dirichlet',
                 boundary_values=(0.,0.), velocity=None, record_every=1, context=None):
    """Integrate u_t = αu_xx or u_tt = c²u_xx on [0,L]."""
    if equation not in ('heat','wave') or boundary not in ('dirichlet','neumann'):
        raise ValueError('Elegí calor u ondas y borde Dirichlet o Neumann homogéneo.')
    if type(steps) is not int or not 1 <= steps <= MAX_TIME_STEPS:
        raise ValueError(f'Ingresá de 1 a {MAX_TIME_STEPS} pasos en el tiempo.')
    if type(record_every) is not int or not 1 <= record_every <= steps:
        raise ValueError('El intervalo de registro debe ser un entero entre uno y el total de pasos.')
    field = _real_values(initial,'El campo inicial')
    if field.ndim!=1 or not 3 <= len(field) <= MAX_SPACE_NODES:
        raise ValueError(f'La malla requiere entre 3 y {MAX_SPACE_NODES} nodos.')
    length,dt,coefficient = (_positive(value,name) for value,name in (
        (length,'La longitud'),(dt,'El paso temporal'),(coefficient,'El coeficiente de la ecuación')
    ))
    dx = _positive(length/(len(field)-1),'El paso espacial')
    _positive(steps*dt,'El tiempo final')
    edges = _real_values(boundary_values,'El contorno')
    neumann = boundary=='neumann'
    if edges.shape!=(2,) or (neumann and np.any(edges)):
        raise ValueError('Ingresá dos valores de borde. El modo Neumann sólo admite flujo nulo.')
    if not neumann:
        _check_edges(field,edges,'El campo inicial')
    speed = None
    if equation=='wave':
        speed = _real_values(velocity,'La velocidad inicial')
        if speed.shape!=field.shape:
            raise ValueError('La onda requiere una velocidad por nodo.')
        if not neumann:
            _check_edges(speed,(0.,0.),'La velocidad inicial')
    elif velocity is not None:
        raise ValueError('La velocidad inicial sólo corresponde a la ecuación de onda.')
    if equation=='heat':
        factor = (math.sqrt(coefficient)/dx)*math.sqrt(dt)
        limit = .5
        ratio = factor*factor
    else:
        limit = 1.
        ratio = (coefficient/dx)*dt
    if not math.isfinite(ratio) or ratio<=0 or ratio>limit*(1+8*np.finfo(float).eps):
        raise ValueError(f'La relación de estabilidad vale {ratio:g} y debe estar en (0, {limit:g}]. Reducí Δt o ajustá la malla.')
    ratio=min(ratio,limit)
    kept = (*range(0,steps,record_every),steps)
    entries = len(kept)*len(field)
    if entries>MAX_RECORDED_VALUES:
        raise ResourceLimitError('El registro supera dos millones de valores. Guardá menos cuadros.')
    ensure_working_set(entries,live_arrays=5)
    ctx = context if context is not None else ExecutionContext()

    def calculate():
        indices = np.asarray(kept)
        time = indices*dt
        position = np.linspace(0,length,len(field))
        if np.any(np.diff(time)<=0) or np.any(np.diff(position)<=0):
            raise ValueError('La escala impide distinguir las coordenadas de la malla.')
        frames = np.empty((len(kept),len(field)))
        present = field.copy()
        if not neumann:
            present[[0,-1]] = edges
        frames[0],before = present,None
        slot = 1
        with np.errstate(over='ignore',invalid='ignore'):
            for index in range(1,steps+1):
                if index%64 == 1:
                    checkpoint((index-1)/steps)
                if equation=='heat':
                    future = _heat_step(present,ratio,edges,neumann)
                else:
                    increment = ratio**2*_wave_difference(present,neumann)
                    future = present+dt*speed+increment/2 if before is None else 2*present-before+increment
                    if not neumann:
                        future[[0,-1]] = edges
                if not np.isfinite(future).all():
                    raise FloatingPointError('El campo dejó de ser finito durante la evolución.')
                before,present = present,future
                if index==kept[slot]:
                    frames[slot] = present
                    slot += 1
        mass = np.trapezoid(frames,x=position,axis=1) if equation=='heat' else None
        if mass is not None and not np.isfinite(mass).all():
            raise FloatingPointError('La medida de masa térmica excede el rango numérico.')
        return FieldEvolution(equation,position,time,frames,boundary,ratio,limit,dt,mass)

    return ctx.run(calculate,work_bytes=4096+48*(entries+steps+len(field)))


def solve_poisson(forcing, boundary_values, *, width, height, context=None):
    """Solve Δu=f on a rectangle with Dirichlet data at its Y × X edges."""
    f,g = _real_values(forcing,'La fuente'),_real_values(boundary_values,'El contorno')
    if f.shape!=g.shape or f.ndim!=2 or min(f.shape)<3 or max(f.shape)>MAX_POISSON_AXIS:
        raise ValueError(f'Fuente y borde requieren matrices Y × X del mismo tamaño, entre 3 y {MAX_POISSON_AXIS} nodos por eje.')
    nx,ny = f.shape[1],f.shape[0]
    width,height = _positive(width,'El ancho'),_positive(height,'El alto')
    dx,dy = _positive(width/(nx-1),'Δx'),_positive(height/(ny-1),'Δy')
    with np.errstate(over='ignore',divide='ignore'):
        inv_x,inv_y = (1/np.array([dx,dy]))**2
    if not np.isfinite([inv_x,inv_y]).all() or min(inv_x,inv_y)<=0:
        raise ValueError('La escala de la malla excede el rango del operador de Laplace.')
    ctx = context if context is not None else ExecutionContext()
    ensure_working_set(f.size,live_arrays=20)

    def calculate():
        rhs = f[1:-1,1:-1].copy()
        rhs[0] -= inv_y*g[0,1:-1]
        rhs[-1] -= inv_y*g[-1,1:-1]
        rhs[:,0] -= inv_x*g[1:-1,0]
        rhs[:,-1] -= inv_x*g[1:-1,-1]
        if not np.isfinite(rhs).all():
            raise FloatingPointError('La fuente y el contorno exceden el rango de la malla.')
        kx,ky = np.arange(1,nx-1),np.arange(1,ny-1)
        eigen_x = -4*np.sin(np.pi*kx/(2*(nx-1)))**2*inv_x
        eigen_y = -4*np.sin(np.pi*ky/(2*(ny-1)))**2*inv_y
        spectrum = eigen_y[:,None]+eigen_x
        if not np.isfinite(spectrum).all() or np.any(spectrum==0):
            raise FloatingPointError('Los autovalores de la malla exceden el rango numérico.')
        checkpoint(.25)
        transformed = dstn(rhs,type=1,norm='ortho')
        checkpoint(.6)
        field = g.copy()
        field[1:-1,1:-1] = idstn(transformed/spectrum,type=1,norm='ortho')
        inside = field[1:-1,1:-1]
        with np.errstate(over='ignore',invalid='ignore'):
            laplacian = (((field[1:-1,:-2]-inside)+(field[1:-1,2:]-inside))*inv_x
                         + ((field[:-2,1:-1]-inside)+(field[2:,1:-1]-inside))*inv_y)
            residual = float(np.max(abs(laplacian-f[1:-1,1:-1])))
        if not np.isfinite(field).all() or not math.isfinite(residual):
            raise FloatingPointError('La solución o el residuo exceden el rango numérico.')
        source_scale = max(float(np.max(abs(rhs))),1.)
        return PoissonField(np.linspace(0,width,nx),np.linspace(0,height,ny),field,residual,residual/source_scale)

    return ctx.run(calculate,work_bytes=4096+192*f.size)
