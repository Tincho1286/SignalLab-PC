"""Finite Fourier records in the worksheet, backed by the DSP application."""
from copy import deepcopy
from hashlib import sha256
import json
from math import isfinite

import sympy as sp

from .jobs import checkpoint
from .model import Signal
from .resources import ensure_working_set


COMMANDS = frozenset(('dft','idft','dfs','idfs'))
RECORD_FIELDS = (
    'operation','N','dft_order','dft_phase_reference','input_origin','source_origin',
    'input_length','input_action','input_clock','dft_provenance','core_provenance',
    'original_origin','input_dft_phase_reference','convention','sample_rate_hz',
    'time_start_s','time_mapping','amplitude_units','communications_representation',
    'symbol_rate_hz','samples_per_symbol','center_frequency_hz',
    'period_samples','period_s','period_exact','period_start_s','cells','harmonics_each_side',
)


def describe(signal, *, axis_unit=None):
    from .operations import is_centered_dft
    domain=signal.domain
    centered=is_centered_dft(signal)
    kind=signal.data_kind
    operation=signal.metadata.get('operation')
    if centered or domain=='discrete' and kind=='dft_bins':
        role='bins'
    elif domain=='discrete' and operation in ('discrete_fourier_series','continuous_fourier_series'):
        role='series_discrete' if operation=='discrete_fourier_series' else 'series_continuous'
    elif domain=='discrete' and kind=='temporal':
        role='time'
    else:
        return None
    metadata={field:deepcopy(signal.metadata[field]) for field in RECORD_FIELDS if field in signal.metadata}
    return dict(version=1,role=role,
                axis_unit=axis_unit or signal.units,
                header=dict(origin=signal.origin,step=signal.step,units=signal.units,name=signal.name,
                            domain=domain,metadata=metadata))


def _digest(value, encoded=None):
    if encoded is None:
        from .cas_engine import encode
        encoded=encode(value)
    return sha256(encoded.encode('utf-8')).hexdigest()


def _matches(record,digest):
    return isinstance(record,dict) and record.get('version')==1 and record.get('digest')==_record_signature(record,digest)


def _record_signature(record,digest):
    descriptor={key:value for key,value in record.items() if key!='digest'}
    text=json.dumps(descriptor,sort_keys=True,separators=(',',':'),allow_nan=False)
    return sha256((digest+text).encode('utf-8')).hexdigest()


def bind_record(value, description, *, encoded=None):
    return {**description,'digest':_record_signature(description,_digest(value,encoded))}


def matching_record(value, contexts, *, encoded=None):
    if not isinstance(value,sp.MatrixBase):
        return None
    records=[context['sample_record'] for context in contexts if 'sample_record' in context]
    if not records:
        return None
    digest=_digest(value,encoded)
    matches=[record for record in records if _matches(record,digest)]
    return matches[0] if matches and all(record==matches[0] for record in matches) else None


def _samples(values):
    ensure_working_set(len(values),bytes_per_sample=2048)
    result=[]
    for index,value in enumerate(values,1):
        if index%256==1:
            checkpoint()
        if not isinstance(value,sp.Expr) or not value.is_number:
            raise ValueError(f'La muestra {index} debe ser un número real o complejo finito.')
        try:
            real,imag=value.as_real_imag(deep=False)
            sample=complex(float(real),float(imag))
        except (TypeError,ValueError,OverflowError) as error:
            raise ValueError(f'No se pudo evaluar la muestra {index} como número finito.') from error
        if not isfinite(sample.real) or not isfinite(sample.imag):
            raise ValueError(f'La muestra {index} está fuera del rango numérico finito.')
        result.append(sample)
    return result


def _signal(value, record):
    if not isinstance(value,sp.MatrixBase) or value.cols!=2:
        raise ValueError('El registro guardado requiere dos columnas con su eje y sus valores.')
    return Signal(_samples(value[:,1]), **deepcopy(record['header']))


def input_signal(value, contexts, *, origin=None, role):
    record=matching_record(value,contexts)
    if record:
        if origin is not None:
            raise ValueError('El registro ya incluye su índice inicial. Para asignar un origen distinto, ingresá una lista de muestras.')
        if record['role']!=role:
            message={'bins':'La IDFT requiere bins de una DFT.',
                     'series_discrete':'La síntesis discreta requiere coeficientes de una serie discreta de Fourier.',
                     'time':'Esta operación requiere una secuencia temporal.'}[role]
            raise ValueError(message)
        return _signal(value,record)
    if isinstance(value,sp.MatrixBase) and value.cols==2 and any(c.get('sample_record') for c in contexts):
        raise ValueError('La tabla cambió o tiene referencias incompatibles. Volvé a usar el registro original o ingresá una lista que indique el orden de los valores.')
    if isinstance(value,sp.MatrixBase) and 1 in value.shape:
        value=list(value)
    if not isinstance(value,(tuple,list,sp.Tuple)) or not value:
        raise ValueError('Ingresá una lista ordenada, un vector o la referencia rN a un registro compatible de la hoja.')
    values=_samples(value)
    if role=='series_discrete':
        return Signal(values,units='k',name='c[k]',metadata={
            'operation':'discrete_fourier_series','period_samples':len(values),'input_origin':0})
    return Signal(values,origin=0 if origin is None else origin,
                  units='bin k' if role=='bins' else 'n',name='X[k]' if role=='bins' else 'x[n]')


def sample_table(signal, *, centered=False):
    size=signal.values.size
    first=-(size//2) if centered else signal.origin
    rows=[]
    for offset,sample in enumerate(signal.values):
        if offset%256==0:
            checkpoint()
        number=sp.Float(float(sample.real),17)+sp.I*sp.Float(float(sample.imag),17)
        rows.append((sp.Integer(first+offset),number))
    return sp.Matrix(rows)


def record_context(signal, table, *, axis_unit=None):
    return {'sample_record':bind_record(table,describe(signal,axis_unit=axis_unit)),'numeric_origin':True}


def calculate(calculator,name,args,domains,context_start):
    limit={'dft':3,'dfs':2,'idft':1,'idfs':1}[name]
    if not 1<=len(args)<=limit:
        syntax={'dft':'dft(muestras[,N[,n0]])','idft':'idft(bins)','dfs':'dfs(muestras[,n0])','idfs':'idfs(coeficientes)'}[name]
        raise ValueError('Usá '+syntax+'.')
    if sp.And(*domains) is not sp.true:
        raise ValueError('Asigná valores que cumplan las condiciones de las muestras y de los índices antes de calcular.')
    length=args[1] if name=='dft' and len(args)>1 else None
    origin=args[-1] if len(args)==limit and name in ('dft','dfs') else None
    if length is not None and (not isinstance(length,sp.Integer) or length<1):
        raise ValueError('La longitud N debe ser un entero positivo.')
    if origin is not None and not isinstance(origin,sp.Integer):
        raise ValueError('El índice inicial n0 debe ser entero.')
    if origin is not None and not -(1<<63) <= origin < (1<<63):
        raise ValueError('El índice inicial n0 debe estar en el rango de enteros de 64 bits.')
    role={'idft':'bins','idfs':'series_discrete'}.get(name,'time')
    source=input_signal(args[0],calculator.contexts[context_start:],
                        origin=None if origin is None else int(origin),role=role)
    ensure_working_set(source.values.size if length is None else int(length),bytes_per_sample=2048)
    if name in ('dfs','idfs'):
        from . import fourier
        direct=name=='dfs'
        output=(fourier.discrete_series if direct else fourier.synthesize_discrete)(source)
        calculator.operation_notices.append(f'Período de {output.values.size} muestras. '+(
            'La tabla muestra los armónicos k y sus coeficientes c[k], con el factor 1/N aplicado.' if direct else
            'La tabla muestra los índices n y las muestras reconstruidas.'))
    elif name=='idft':
        from .dsp_application import IDFTRequest,calculate_idft
        output=calculate_idft(IDFTRequest(source))
        calculator.operation_notices.append('La primera columna muestra el índice temporal n. Se aplicó la normalización 1/N y se restauró el origen cuando estaba registrado.')
    else:
        from .dft_application import DFTRequest,calculate_dft
        output=calculate_dft(DFTRequest(source,None if length is None else int(length))).spectrum
        calculator.operation_notices.append('La primera columna muestra el índice k centrado. La segunda muestra X[k] en doble precisión sin normalización de amplitud.')
        if output.values.size != source.values.size:
            action='se agregaron ceros al final' if output.values.size>source.values.size else 'se usaron las primeras N muestras'
            calculator.operation_notices.append(f'Con N = {output.values.size} y un registro de {source.values.size} muestras, {action}.')
    table=sample_table(output,centered=name=='dft')
    calculator.contexts[context_start:]=[
        record_context(output,table,axis_unit='bin k' if name=='dft' else None)
    ]
    return table


def export_record(request):
    from .cas_engine import restore
    from .project import encode
    value=restore(request['encoded_value'])
    record=request['sample_record']
    if not _matches(record,_digest(value)):
        raise ValueError('La tabla cambió respecto del registro original. Volvé a calcular antes de reutilizarla.')
    kind,data=encode(_signal(value,record))
    return {'type':kind,'data':data}
