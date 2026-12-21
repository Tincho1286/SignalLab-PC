"""Validate temporal input axes and clocks for MIMO simulations."""

from dataclasses import dataclass
import math

import numpy as np
from .model import Signal

from .resources import ensure_working_set
from .system_clock import _clock_number, require_uniform_grid


@dataclass
class SimulationInputs:
    sources:tuple[Signal, ...]
    values:np.ndarray
    axis:np.ndarray
    step:float
    origin:float
    time_start:float | None
    discrete:bool


def validate_input_axes(period,sources):
    """Validate complete axis descriptions without decoding or allocating samples."""
    discrete=period is not None
    first=sources[0];count=first['count'];origin=first['origin'];step=period if discrete else first['step']
    if step<=0 or not math.isfinite(step):
        raise ValueError('El paso de entrada debe ser positivo y finito.')
    starts=[]
    for channel,source in enumerate(sources,1):
        require_uniform_grid(source)
        if source['count']!=count:
            raise ValueError(f'u{channel}: todos los canales deben tener la misma cantidad de muestras ({count}).')
        if discrete:
            if source['origin']!=origin:
                raise ValueError(f'u{channel}: el primer índice debe coincidir con el de u1 ({origin}). No se recortan ni desplazan canales automáticamente.')
            rate=source.get('sample_rate_hz')
            if rate is not None:
                rate=_clock_number(rate,f'u{channel}: tasa de muestreo',positive=True)
                if not math.isclose(1/rate,step,rel_tol=1e-12):
                    raise ValueError(f'u{channel}: su tasa de muestreo no coincide con el período T={step:g} s del modelo. Revisá T o cambiá la tasa de la señal.')
            start=source.get('time_start_s')
            if start is not None:
                starts.append(_clock_number(start,f'u{channel}: inicio del reloj'))
        else:
            if source['units']!='s':
                raise ValueError(f'u{channel}: se requiere un eje temporal en segundos.')
            if not math.isclose(source['step'],step,rel_tol=1e-12) or source['origin']!=origin:
                raise ValueError(f'u{channel}: todos los canales deben usar el mismo inicio y paso temporal. No se interpola automáticamente la entrada.')
    from .system_clock import validate_time_step
    if discrete:
        for start in starts:
            tolerance = min(step/4, max(1e-9*step, math.ulp(starts[0])+math.ulp(start)))
            if abs(start-starts[0]) > tolerance:
                raise ValueError('Los canales tienen distintos tiempos físicos para su primer índice. Revisá sus relojes antes de simular.')
            validate_time_step(start,step,count)
        time_start = starts[0] if len(starts) == len(sources) else None
    else:
        time_start = float(origin)
    validate_time_step(time_start if time_start is not None else 0.,step,count)
    return step,origin,time_start


def validate_sources(model,sources):
    """Check all channels before copying samples or sizing work from channel one."""
    if len(sources)!=model.inputs:
        raise ValueError('Se requiere una señal por cada canal de entrada del modelo.')
    discrete=model.dt is not None;kind='discrete' if discrete else 'continuous'
    if any(source.domain!=kind for source in sources):
        raise ValueError('Las entradas deben tener el mismo dominio que el modelo.')
    from .distributions import regular_only
    from .signal_semantics import require_temporal
    for source in sources:
        require_temporal(source)
        if not discrete:
            regular_only(source,'La simulación de estados')
    axes=[{'count':len(source.values),'origin':source.origin,'step':source.step,'units':source.units,
           'irregular_time_grid':source.metadata.get('irregular_time_grid'),
           'sample_rate_hz':source.metadata.get('sample_rate_hz'),'time_start_s':source.metadata.get('time_start_s')}
          for source in sources]
    return validate_input_axes(model.dt,axes)


def prepare_inputs(model,sources):
    step,origin,time_start=validate_sources(model,sources)
    discrete=model.dt is not None
    first=sources[0]
    ensure_working_set(len(first.values)*(model.inputs+model.outputs+model.states),live_arrays=8)
    return SimulationInputs(tuple(sources),np.column_stack([source.values for source in sources]),first.axis,step,origin,time_start,discrete)
