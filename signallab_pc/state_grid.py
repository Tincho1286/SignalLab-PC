"""Validate temporal input axes and clocks for MIMO simulations."""

from dataclasses import dataclass
import math

import numpy as np
from .model import Signal

from .resources import ensure_working_set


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
    if step<=0 or not math.isfinite(step):raise ValueError('El paso de entrada debe ser positivo y finito.')
    starts=[]
    for channel,source in enumerate(sources,1):
        if source['count']!=count:raise ValueError(f'u{channel}: todos los canales deben tener la misma cantidad de muestras ({count}).')
        if discrete:
            if source['origin']!=origin:raise ValueError(f'u{channel}: el primer índice debe coincidir con el de u1 ({origin}). No se recortan ni desplazan canales automáticamente.')
            rate=source.get('sample_rate_hz')
            if rate is not None:
                rate=float(rate)
                if not math.isfinite(rate) or rate<=0 or not np.isclose(1/rate,step,rtol=1e-12,atol=0):raise ValueError(f'u{channel}: su tasa de muestreo no coincide con el período T={step:g} s del modelo. Revisá T o cambiá la tasa de la señal.')
            start=source.get('time_start_s')
            if start is not None:
                start=float(start)
                if not math.isfinite(start):raise ValueError(f'u{channel}: el inicio del reloj debe ser finito.')
                starts.append(start)
        else:
            if source['units']!='s':raise ValueError(f'u{channel}: se requiere un eje temporal en segundos.')
            if not np.isclose(source['step'],step,rtol=1e-12,atol=0) or source['origin']!=origin:raise ValueError(f'u{channel}: todos los canales deben usar el mismo inicio y paso temporal. No se interpola automáticamente la entrada.')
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


def prepare_inputs(model,sources):
    if len(sources)!=model.inputs:raise ValueError('Se requiere una señal por cada canal de entrada del modelo.')
    discrete=model.dt is not None;kind='discrete' if discrete else 'continuous'
    if any(source.domain!=kind for source in sources):raise ValueError('Las entradas deben tener el mismo dominio que el modelo.')
    from .distributions import regular_only
    from .signal_semantics import require_temporal
    for source in sources:
        require_temporal(source)
        if not discrete:
            regular_only(source,'La simulación de estados')
    axes=[{'count':len(source.values),'origin':source.origin,'step':source.step,'units':source.units,
           'sample_rate_hz':source.metadata.get('sample_rate_hz'),'time_start_s':source.metadata.get('time_start_s')}
          for source in sources]
    step,origin,time_start=validate_input_axes(model.dt,axes)
    first=sources[0]
    ensure_working_set(len(first.values)*(model.inputs+model.outputs+model.states),live_arrays=8)
    return SimulationInputs(tuple(sources),np.column_stack([source.values for source in sources]),first.axis,step,origin,time_start,discrete)
