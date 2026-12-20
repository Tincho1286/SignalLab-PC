"""Column selection and shared clock for external delimited records."""
from decimal import Decimal, InvalidOperation
import csv
import math
import re
from uuid import uuid4

import numpy as np

from .jobs import checkpoint
from .model import Signal
from .system_clock import validate_clock_resolution


def axis_hint(header):
    """Return a unique explicit time/index header. Leave ambiguous axes to the caller."""
    candidates=[]
    for index,field in enumerate(header):
        text=field.strip().lower().replace('µ','u').replace('μ','u')
        match=re.fullmatch(r'(?:t|time|tiempo)(?:[ _\[(]+(s|ms|us)[\])]?)?',text)
        if match:
            candidates.append((index,match.group(1) or 's'))
        elif text in ('n','index','índice','indice'):
            candidates.append((index,'n'))
        elif text in ('w','ω','omega','frecuencia angular'):
            candidates.append((index,'rad/s'))
    return candidates


def numeric_header(fields,decimal_comma):
    if not fields:
        return False
    try:
        for field in fields:
            float(field.replace(',','.') if decimal_comma else field)
    except ValueError:
        return False
    return True


def clock_hint(lines,delimiter,skip,column,unit,comma):
    """A provisional rate from the visible rows. The full interval is checked on import."""
    from .uniform_axis import uniform_step
    if column<0 or unit not in ('s','ms','us'):
        return ''
    try:
        rows=list(csv.reader(lines,delimiter=delimiter))[skip:]
        times=[float(row[column].replace(',','.') if comma else row[column])
               for row in rows if any(s.strip() for s in row)]
        if len(times)<2 or not all(map(math.isfinite,times)):
            return ''
        rate={'s':1,'ms':1000,'us':1000000}[unit]/uniform_step(times)
        if math.isfinite(rate) and rate>0:
            return f'Fs estimada con {len(times)} filas · {rate:.9g} Hz. Al importar se verifica el intervalo elegido.'
    except (ValueError,IndexError,ArithmeticError,csv.Error):
        return 'Revisá el separador y la columna de tiempo. No se detectó un paso uniforme en la vista previa.'
    return ''


def column_groups(channels,axis,real,imag):
    groups=[(real,imag,'','')] if channels is None else list(channels)
    if not groups:
        raise ValueError('Seleccioná al menos un canal de la tabla.')
    used=set()
    if axis is not None:
        if type(axis)!=int or axis<0:
            raise ValueError('La columna del eje no es válida.')
        used.add(axis)
    for r,i,title,unit in groups:
        if not isinstance(title,str) or not isinstance(unit,str):
            raise ValueError('Los nombres y unidades de cada canal deben ser texto.')
        for column in ([r] if i is None else [r,i]):
            if type(column)!=int or column<0:
                raise ValueError('Elegí una columna válida para cada componente.')
            if column in used:
                raise ValueError(f'La columna {column+1} ya se usa como eje o componente de señal.')
            used.add(column)
    return groups


def finish_table(samples,groups,path,domain,units,source_units,first,step,start,count,
                 axis_column,rate,physical,origin,amplitude_units,project):
    from .project import Project
    base=dict(operation='import_csv',source_file=path.name,uniform_axis=True,source_axis_units=source_units,
              source_interval=[start,start+count],axis_column=None if axis_column is None else axis_column+1)
    if rate is not None and (type(rate) not in (int,float) or not math.isfinite(rate) or rate<=0):
        raise ValueError('La frecuencia de muestreo debe ser positiva y finita.')
    if physical:
        measured=1/step
        if rate is not None and not math.isclose(rate,measured,rel_tol=1e-8):
            raise ValueError('La frecuencia indicada no coincide con la columna de tiempo.')
        if rate is None:
            rate=measured
        base['time_start_s']=first
        try:
            index=Decimal(str(origin))
            if not index.is_finite() or not -(2**63)<=index<2**63 or index!=index.to_integral_value():
                raise ValueError
        except (InvalidOperation,ValueError) as exc:
            raise ValueError('El origen de la secuencia debe ser un índice entero de 64 bits.') from exc
        first,step,units,domain=int(index)+start,1,'n','discrete'
    if rate is not None:
        if domain!='discrete':
            raise ValueError('Fs manual solo corresponde a una secuencia discreta.')
        if not physical:
            base['time_start_s']=start/rate
        validate_clock_resolution(base['time_start_s'],rate,count)
        base['sample_rate_hz']=rate
    staged=Project() if project else None
    group=uuid4().hex
    for j,(buffer,(real,imag,title,unit)) in enumerate(zip(samples,groups,strict=True)):
        checkpoint(.97+.02*j/len(groups))
        meta=dict(base,column=real+1,imag_column=None if imag is None else imag+1)
        if unit or amplitude_units:
            meta['amplitude_units']=unit or amplitude_units
        if project:
            meta.update(channel_group=group,channel_id=uuid4().hex,channel_index=j+1,
                        channel_count=len(groups),channel_orientation='columns')
        name=title or (f'{path.stem} · columna {real+1}' if project else path.stem)
        signal=Signal(np.frombuffer(buffer,dtype=np.complex128),first,step,units,name,domain,metadata=meta)
        if project:
            staged.add(signal,operation='Importación de '+path.name)
    return staged if project else signal
