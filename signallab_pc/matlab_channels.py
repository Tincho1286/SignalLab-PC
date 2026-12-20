"""MATLAB selection, shared clock discovery and transactional channel import."""
from dataclasses import dataclass
from math import isclose, isfinite, prod
from uuid import uuid4

import numpy as np

from .jobs import checkpoint
from .matlab_import import MatlabFile, make_signal
from .resources import ensure_working_set
from .system_clock import validate_clock_resolution
from .uniform_axis import uniform_step


_SAMPLES={'x','y','signal','audio','data','samples','channels'}
_TIME={'t','time','time_s','tiempo'}
_RATE={'fs','sample_rate','sample_rate_hz','samplerate'}
_PERIOD={'ts','dt','sample_period','sample_period_s'}


def _key(name):
    return name.split('/')[-1].casefold()


def _unique(names):
    return names[0] if len(names)==1 else None


@dataclass(frozen=True)
class Suggestion:
    variable: str | None
    time: str | None = None
    rows: bool | None = None
    rate: float | None = None
    start: float | None = None
    note: str = ''
    rate_declared: bool = False


def dimensions(shape, rows=False):
    if len(shape)<2 or 1 in shape:
        return prod(shape),1
    return (shape[1],shape[0]) if rows else shape


def clock_from_time(values,rate=None):
    axis=np.asarray(values).reshape(-1)
    if len(axis)<2 or np.any(axis.imag) or not np.isfinite(axis).all():
        raise ValueError('Se necesita un eje temporal real y finito con al menos dos muestras.')
    if rate is not None and (isinstance(rate,bool) or not isfinite(rate) or rate<=0):
        raise ValueError('Fs debe ser positiva y finita.')
    step=uniform_step(axis.real,declared_step=1/rate if rate is not None else None)
    if rate is None:
        rate=1/step
    start=float(axis.real[0])
    validate_clock_resolution(start,rate,len(axis))
    return rate,start


def suggest(data):
    entries=data.entries
    candidates=[k for k,v in entries.items() if prod(v)>1 and _key(k) not in _TIME|_RATE|_PERIOD|{'n'}]
    variable=_unique([k for k in candidates if _key(k) in _SAMPLES]) or _unique(candidates)
    if variable is None:
        return Suggestion(_unique(list(entries)),note='' if len(entries)==1 else 'Elegí la variable que contiene las muestras.')
    shape=entries[variable]
    times=[k for k,v in entries.items() if _key(k) in _TIME and dimensions(v)[1]==1 and prod(v)>1]
    time=_unique(times)
    rows=False if dimensions(shape)[1]==1 else None
    if time is not None:
        count=prod(entries[time])
        if count not in shape:
            return Suggestion(variable,rows=rows,note='El vector de tiempo no coincide con las dimensiones de la señal.')
        if rows is None and shape[0]!=shape[1]:
            rows=shape[1]==count
    elif times:
        return Suggestion(variable,rows=rows,note='Hay varios ejes temporales posibles. Elegí uno.')
    elif rows is None and shape[0]!=shape[1] and any(
            _key(k)=='n' and dimensions(v)[1]==1 and prod(v) in shape for k,v in entries.items()):
        rows=any(_key(k)=='n' and prod(v)==shape[1] for k,v in entries.items())
    elif rows is None and max(shape)>=8*min(shape):
        rows=shape[1]>shape[0]
    rate=start=None
    try:
        clocks=[name for name,v in entries.items() if prod(v)==1 and _key(name) in _RATE|_PERIOD]
        if len(clocks)>4:
            return Suggestion(variable,rows=rows,note='Hay varios relojes. Seleccioná el eje o ingresá Fs.')
        for name in clocks:
            value=data.load(name).item()
            if value.imag or not isfinite(value.real) or value.real<=0:
                raise ValueError('El reloj declarado debe ser real, positivo y finito.')
            declared=float(value.real) if _key(name) in _RATE else 1/float(value.real)
            if not isfinite(declared):
                raise ValueError('El período declarado da una frecuencia fuera del rango numérico.')
            if rate is not None and not isclose(rate,declared,rel_tol=1e-9):
                raise ValueError('Los relojes del archivo no coinciden. Elegí el eje o ingresá Fs.')
            rate=declared
        if time is not None:
            try:
                rate,start=clock_from_time(data.load(time),rate)
            except ValueError as exc:
                if rate is not None:
                    raise ValueError(f'Los relojes del archivo no coinciden. {exc}') from exc
                raise
    except ValueError as exc:
        return Suggestion(variable,rows=rows,note=str(exc))
    return Suggestion(variable,time,rows,rate,start,rate_declared=bool(clocks))


def inspect_matlab(path):
    data=MatlabFile(path,preview=True)
    data.suggestion=suggest(data)
    return data


def _selected_clock(data,axis,rate):
    # Reuse the validated clock only for the exact inspected file revision.
    info=getattr(data,'suggestion',None)
    if info and info.time==axis and info.rate is not None and data.script is None:
        from .matlab_process import file_identity
        if file_identity(data.path)!=data._identity:
            raise ValueError('El archivo MAT cambió desde la inspección. Volvé a abrirlo.')
        if rate is not None and rate!=info.rate:
            if not info.rate_declared:
                return clock_from_time(data.load(axis),rate)
            if not isclose(rate,info.rate,rel_tol=1e-9):
                raise ValueError('Fs no coincide con el vector de tiempo seleccionado.')
        return info.rate,info.start
    if rate is None and info and info.time==axis:
        rate=info.rate
    return clock_from_time(data.load(axis),rate)


def sample_preview(data,variable,rows=False,first=0,stop=None):
    """Display a bounded excerpt, using the same isolated reader as the import."""
    values=data.load(variable)
    count,total=dimensions(values.shape,rows)
    grid=values.reshape(count,1) if total==1 else (values.T if rows else values)
    lines=[f'{values.dtype} · primeras {min(6,total)} columnas de canales']
    for offset in range(first,min(first+5,count,stop if stop is not None else count)):
        lines.append(f'{offset+1}   '+ '   '.join(f'{v:.7g}' for v in grid[offset,:6]))
    return '\n'.join(lines)


class _Loaded:
    """Keep decoded arrays only for the duration of a single import."""
    def __init__(self,data):
        self.path=data.path
        self.data=data
        self.arrays={}

    def load(self,name):
        if name not in self.arrays:
            self.arrays[name]=self.data.load(name)
        return self.arrays[name]


def read_channels(data, variable, channels, domain, axis=None, origin=0, step=None, units=None,
                  *, rows=False, time_axis=False, rate=None, amplitude_units='', interval=None,
                  project=False):
    from .project import Project
    if not variable:
        raise ValueError('Seleccioná la variable de señal.')
    count,total=dimensions(data.entries[variable],rows)
    if axis and (axis==variable or dimensions(data.entries[axis])!=(count,1)):
        raise ValueError('El eje debe ser otro vector con una coordenada por muestra.')
    first,stop=interval if interval is not None else (0,count)
    if not 0<=first<stop<=count:
        raise ValueError('El intervalo de muestras está fuera del registro.')
    channels=range(total) if channels is None else channels
    if not channels or any(not 0<=index<total for index in channels):
        raise ValueError('Elegí al menos un canal válido.')
    if len(channels)>1 and not project:
        raise ValueError('Importá los canales juntos desde el proyecto.')
    ensure_working_set(count*total+count+(stop-first+64)*len(channels),live_arrays=6)
    if len(set(channels))!=len(channels):
        raise ValueError('No repitas un canal en la selección.')
    cache=_Loaded(data)
    matrix=cache.load(variable)
    if rows:
        cache.arrays[variable]=matrix.T
    start=None
    if time_axis:
        if not axis or domain=='frequency':
            raise ValueError('Seleccioná una variable de tiempo compatible.')
        rate,start=_selected_clock(data,axis,rate)
        if domain=='continuous':
            origin,step=start,1/rate
    if rate is not None:
        if domain=='frequency':
            raise ValueError('Una frecuencia de muestreo requiere una señal temporal.')
        validate_clock_resolution(start or 0.,rate,count)
        if domain=='continuous' and step is None:
            step=1/rate
    if step is None:
        step=1
    group=uuid4().hex
    staged=Project() if project else None
    for order,index in enumerate(channels):
        checkpoint(order/len(channels))
        signal=make_signal(cache,variable,index,domain,None if time_axis else axis,origin,step,units)
        if first or stop!=count:
            offset=first if domain=='discrete' else first*signal.step
            signal=signal.copy_with(values=signal.values[first:stop],origin=signal.origin+offset)
        if domain=='continuous' and signal.units=='s':
            actual=1/signal.step
            validate_clock_resolution(signal.origin,actual,len(signal.values))
            if rate is not None and not isclose(rate,actual,rel_tol=1e-9):
                raise ValueError('El paso del eje en segundos no coincide con Fs.')
            signal.metadata.update(sample_rate_hz=actual,time_start_s=signal.origin)
        if domain=='discrete' and rate is not None:
            signal.metadata['sample_rate_hz']=rate
            if start is not None:
                signal.metadata['time_start_s']=start+first/rate
        if amplitude_units:
            signal.metadata['amplitude_units']=amplitude_units
        if rows:
            signal.metadata.pop('column')
            signal.metadata['row']=index+1
        signal.metadata.update(axis_variable=axis,source_interval=[first,stop])
        if total>1:
            signal.name=f'{variable} · canal {index+1}'
            signal.metadata.update(channel_group=group,channel_id=uuid4().hex,channel_index=index+1,
                                   channel_count=total,channel_orientation='rows' if rows else 'columns')
        if not project:
            return signal
        staged.add(signal,operation='Importación MATLAB')
    checkpoint(1.)
    return staged
