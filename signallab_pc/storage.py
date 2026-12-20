"""Persistencia de intercambio: JSON preserva complejos, eje y metadatos."""

import math
import csv
import json
from threading import Lock
from pathlib import Path

from .model import Signal
from .atomic_file import atomic_text_file,write_json


_CSV_HEADER_LOCK=Lock()
_CSV_V1 = '# SignalLab CSV v1'
_CSV_V2 = '# SignalLab CSV v2'


def native_csv(line):
    return line.startswith('# SignalLab CSV v')


def _csv_expression(version, fields, metadata):
    """Read the formula as data. Never evaluate an imported definition here."""
    import ast
    from .engine import _FUNCS, _PERIODIC
    from .math_source import normalize

    if not isinstance(metadata, dict):
        raise ValueError('Los metadatos del CSV deben ser un diccionario.')
    active = [metadata[key] for key in ('full_axis_definition', 'periodic_definition') if key in metadata]
    if version == _CSV_V1:
        expression = active[0] if active else ''
    else:
        if 'expression' not in fields:
            raise ValueError('Falta la expresión en la cabecera CSV v2.')
        expression = json.loads(fields['expression'])
    if not isinstance(expression, str) or any(value != expression for value in active):
        raise ValueError('La definición de la señal no coincide con la expresión del CSV.')
    if not active:
        return expression
    try:
        tree = ast.parse(normalize(expression), mode='eval')
    except (SyntaxError, RecursionError, ValueError) as error:
        raise ValueError('La definición matemática del CSV está incompleta.') from error
    functions = _FUNCS.keys() | _PERIODIC | {
        'mod', 'min', 'max', 'where', 'piecewise', 'kroneckerdelta', 'eq', 'ne', 'conjugate'}
    names = functions | {'pi', 'e', 'i', 'j', 'n', 't', 'x', 'k', 'w'}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id.lower() in names:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, (float, complex, int)):
            continue
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords and node.func.id.lower() in functions:
            continue
        if not isinstance(node, (ast.Expression, ast.Load, ast.BinOp, ast.UnaryOp, ast.Compare,
                                 ast.BoolOp, ast.IfExp, ast.Tuple, ast.operator, ast.unaryop,
                                 ast.boolop, ast.cmpop)):
            raise ValueError('La definición matemática del CSV contiene sintaxis no admitida.')
    return expression


def _read_own_csv_header(reader,size):
    from .resources import ensure_working_set
    ensure_working_set(size,bytes_per_sample=1,live_arrays=5)
    with _CSV_HEADER_LOCK:
        previous=csv.field_size_limit()
        try:
            csv.field_size_limit(max(previous,min(size,2**31-1)))
            return next(reader)
        finally:csv.field_size_limit(previous)


def save_json(signal: Signal, path: str | Path, *, execution=None) -> None:
    from .execution import ExecutionContext
    ctx = execution if execution is not None else ExecutionContext()
    document = {
        "format": "signallab-signal", "schema_version": 1,
        "name": signal.name, "domain": signal.domain, "origin": signal.origin,
        "step": signal.step, "units": signal.units, "expression": signal.expression,
        "metadata": signal.metadata,
        "samples": [],
    }
    with ctx.reserve(160 * signal.values.size):
        for start in range(0, signal.values.size, 4096):
            ctx.checkpoint()
            document['samples'].extend([float(value.real), float(value.imag)] for value in signal.values[start:start + 4096])
        write_json(path, document, before_commit=ctx.checkpoint, checkpoint=ctx.checkpoint if execution is not None else None)


def load_json(path: str | Path, *, checkpoint=None) -> Signal:
    from .input_files import read_json
    return signal_from_document(read_json(path, checkpoint=checkpoint), checkpoint=checkpoint)


def signal_from_document(doc, *, checkpoint=None) -> Signal:
    from .input_files import complex_pairs
    if isinstance(doc, dict) and type(doc.get('schema_version')) is not int:
        raise ValueError("Versión de señal incompatible.")
    if not isinstance(doc,dict) or doc.get("format") != "signallab-signal" or doc.get("schema_version") != 1:
        raise ValueError("El JSON no tiene un formato SignalLab compatible.")
    missing=[key for key in ('samples','origin','step','units','name','domain') if key not in doc]
    if missing:raise ValueError('La señal está incompleta. Faltan: '+', '.join(missing)+'.')
    try:
        samples = complex_pairs(doc['samples'], checkpoint=checkpoint)
        return Signal(samples, doc["origin"], float(doc["step"]), doc["units"],
                      doc["name"], doc["domain"], doc.get("expression", ""), doc.get("metadata", {}))
    except (TypeError,ValueError,OverflowError) as exc:raise ValueError('Definición de señal inválida: '+str(exc)) from exc


def save_csv(signal: Signal, path: str | Path, *, execution=None) -> None:
    from .execution import ExecutionContext
    ctx = execution if execution is not None else ExecutionContext()
    ctx.checkpoint()
    with atomic_text_file(path,newline="",encoding="utf-8-sig",before_commit=ctx.checkpoint) as stream:
        writer = csv.writer(stream)
        writer.writerow([_CSV_V2, f"name={signal.name}", f"domain={signal.domain}",
                        "expression=" + json.dumps(signal.expression, ensure_ascii=False),
                        "origin=" + (str(signal.origin) if signal.domain == "discrete" else format(signal.origin, ".17g")), f"step={signal.step:.17g}", f"units={signal.units}", "metadata="+json.dumps(signal.metadata,ensure_ascii=False,allow_nan=False)])
        writer.writerow(["axis", "real", "imag"])
        for index,value in enumerate(signal.values):
            if index % 4096 == 0:
                ctx.checkpoint()
            axis=signal.origin+index if signal.domain=="discrete" else signal.origin+index*signal.step
            if not math.isfinite(axis):raise ValueError("El eje excede el rango numérico; no se modificó el archivo de destino.")
            writer.writerow([str(int(axis)) if signal.domain == "discrete" else f"{axis:.17g}", f"{value.real:.17g}", f"{value.imag:.17g}"])


def save_signal_file(signal: Signal, path, *, execution=None):
    """Export one signal with the writer selected by its filename."""
    suffix = Path(path).suffix.lower()
    if suffix == '.json':
        return save_json(signal, path, execution=execution)
    if suffix == '.csv':
        return save_csv(signal, path, execution=execution)
    if suffix == '.slbin':
        from .scientific_storage import save_binary_signal
        return save_binary_signal(signal, path, execution)
    if suffix == '.npy':
        from .numpy_exchange import save_numpy_signal
        return save_numpy_signal(signal, path, execution)
    raise ValueError('Usá la extensión .json, .csv, .slbin o .npy para exportar una señal.')


def load_csv(path,*,domain='discrete',delimiter=',',skip_rows=1,axis_column=0,real_column=1,imag_column=None,
             decimal_comma=False,origin=0,step=1,axis_units=None,channels=None,interval=None,rate=None,amplitude_units=''):
    """Importa CSV propio o columnas explícitas; no remuestrea ejes irregulares."""
    from array import array
    import os
    import numpy as np
    from .jobs import checkpoint
    from decimal import Decimal,InvalidOperation
    from .resources import ensure_working_set
    if delimiter not in (',',';','\t'):raise ValueError('Separador no admitido.')
    if decimal_comma and delimiter==',':raise ValueError('Para coma decimal elegí punto y coma o tabulación como separador.')
    expression = ''
    path=Path(path);metadata={};name=path.stem;units={'discrete':'n','continuous':'s','frequency':'rad/s'}.get(domain,'n')
    from .table_channels import column_groups,finish_table
    start,stop=(0,None) if interval is None else interval
    if type(start)!=int or start<0 or (stop is not None and (type(stop)!=int or stop<=start)):
        raise ValueError('El intervalo debe incluir al menos una muestra.')
    if type(skip_rows)!=int or skip_rows<0:
        raise ValueError('La cantidad de filas de encabezado debe ser un entero no negativo.')
    coordinates = array('d')
    first = spacing = previous = None
    axis_scale = 1
    count = 0
    checkpoint(0)
    source_units=axis_units or units
    with path.open('r',newline='',encoding='utf-8-sig') as stream:
        initial=os.fstat(stream.fileno())
        size = max(initial.st_size, 1)
        first_line=stream.readline(100);stream.seek(0)
        own=native_csv(first_line)
        if own and (channels is not None or interval is not None or rate is not None or amplitude_units):
            raise ValueError('Importá el CSV de SignalLab completo para conservar su definición y su reloj.')
        reader=csv.reader(stream,delimiter=',' if own else delimiter)
        if own:
            header = _read_own_csv_header(reader, path.stat().st_size)
            if header[0] not in (_CSV_V1, _CSV_V2):
                raise ValueError('Versión CSV de SignalLab no admitida.')
            fields = dict(cell.split('=', 1) for cell in header[1:] if '=' in cell)
            if len(fields) != len(header)-1 or 'domain' not in fields:
                raise ValueError('Cabecera CSV incompleta o con campos duplicados.')
            domain=fields['domain'];name=fields.get('name',name);units=fields.get('units',units);metadata=json.loads(fields.get('metadata','{}'))
            expression = _csv_expression(header[0], fields, metadata)
            origin=fields.get('origin','0');step=float(fields.get('step','1'));axis_column=0;real_column=1;imag_column=2;decimal_comma=False
            if next(reader,None)!=['axis','real','imag']:raise ValueError('Encabezado de columnas SignalLab inválido.')
        else:
            for index in range(skip_rows):
                if index % 4096 == 0:
                    checkpoint()
                if next(reader,None) is None:
                    break
        if domain not in ('discrete','continuous','frequency'):raise ValueError('Dominio CSV no admitido.')
        groups=column_groups(channels,axis_column,real_column,imag_column)
        samples=[array('d') for _ in groups]
        physical=not own and domain=='discrete' and source_units in ('s','ms','us')
        if physical:
            if axis_column is None:
                raise ValueError('Elegí una columna de tiempo o usá índices con Fs manual.')
            domain='continuous'
        if not own:
            choices={'discrete':{'n':('n',1)},'continuous':{'s':('s',1),'ms':('s',1e-3),'us':('s',1e-6)},'frequency':{'rad/s':('rad/s',1),'rad/sample':('rad/muestra',1),'rad/muestra':('rad/muestra',1)}}
            if source_units not in choices[domain]:raise ValueError('Las unidades no corresponden al dominio elegido.')
            units,axis_scale=choices[domain][source_units]
        def number(value):
            value=value.strip().replace(',','.') if decimal_comma else value.strip()
            result=float(value)
            if not math.isfinite(result):raise ValueError('Los datos deben ser finitos.')
            return result
        def coordinate(value):
            if domain!='discrete':return number(str(value))
            parsed=Decimal(str(value).strip().replace(',','.') if decimal_comma else str(value).strip())
            if not parsed.is_finite() or parsed!=parsed.to_integral_value():raise ValueError('Una secuencia requiere índices enteros. Para tiempos medidos elegí segundos, ms o µs.')
            if not -(2**63)<=parsed<2**63:raise ValueError('El índice excede el rango de 64 bits.')
            return int(parsed)
        def supplied_step():
            value=number(str(step))
            if value==0 or (value<0 and not own) or (domain=='discrete' and value!=1):
                raise ValueError('El paso debe ser positivo; en secuencias discretas debe ser 1. Un CSV propio conserva también su eje descendente.')
            return value
        generated_origin=coordinate(origin) if own or axis_column is None else None
        declared_step=supplied_step() if own or axis_column is None else None
        descending=own and declared_step<0
        skipped=0
        for row_index, row in enumerate(reader):
            if row_index % 4096 == 0:
                checkpoint(min(.95, .95 * stream.buffer.tell() / size))
                ensure_working_set((count+4096)*(1+len(groups)),bytes_per_sample=64,live_arrays=2)
            if not row or all(not cell.strip() for cell in row):continue
            if skipped<start:
                skipped+=1
                continue
            column = real_column
            try:
                for buffer,(column,imaginary,_,_) in zip(samples,groups):
                    buffer.append(number(row[column]))
                    if imaginary is not None:
                        column=imaginary
                        buffer.append(number(row[column]))
                    else:
                        buffer.append(0.)
                column = axis_column
                axis=coordinate(row[axis_column]) if axis_column is not None else generated_origin+(start+count)*(1 if domain=='discrete' else declared_step)
                if domain!='discrete' and not math.isfinite(axis):raise ValueError('El eje excede el rango numérico finito.')
                if first is None:first=axis
                else:
                    delta=axis-previous
                    if delta==0 or (delta>0 if descending else delta<0):raise ValueError('El eje no conserva la dirección indicada; no se reordenan las muestras.')
                    if own and domain!='discrete':
                        expected=first+count*declared_step
                        tolerance=min(abs(declared_step)/4,max(abs(declared_step)*1e-7,math.ulp(expected)))
                        if abs(axis-expected)>tolerance:raise ValueError('El eje no coincide con el paso declarado.')
                    if domain=='discrete' and delta!=1:raise ValueError('El eje discreto requiere índices consecutivos.')
                if not own and domain!='discrete' and axis_column is not None:coordinates.append(axis)
                previous = axis
                count += 1
                if stop is not None and start+count==stop:break
            except (ValueError,IndexError,InvalidOperation) as exc:
                field = f'columna {column+1}' if column is not None else 'eje generado'
                raise ValueError(f'Fila CSV {reader.line_num}, {field}: {exc}') from exc
        final=os.fstat(stream.fileno())
        if (initial.st_size,initial.st_mtime_ns)!=(final.st_size,final.st_mtime_ns):
            raise ValueError('La tabla cambió durante la importación. Volvé a abrirla.')
    checkpoint(.96)
    if not count:raise ValueError('No hay muestras para importar. Revisá encabezados y columnas.')
    if stop is not None and start+count!=stop:
        raise ValueError('El intervalo termina después de la última muestra.')
    if physical and rate is not None and (type(rate) not in (int,float) or not math.isfinite(rate) or rate<=0):
        raise ValueError('Fs debe ser positiva y finita.')
    if len(coordinates)>1:
        from .uniform_axis import uniform_step
        spacing=uniform_step(coordinates,declared_step=1/rate/axis_scale if physical and rate is not None else None)
    if physical and count==1:
        if rate is None:raise ValueError('Para una sola muestra temporal indicá la frecuencia de muestreo en Hz.')
        actual_step=1/rate/axis_scale
    elif domain=='discrete':actual_step=1
    elif spacing is not None:actual_step=spacing
    else:actual_step=declared_step if declared_step is not None else supplied_step()
    if own and (first!=generated_origin or not math.isclose(actual_step,declared_step,rel_tol=1e-7,abs_tol=0)):
        raise ValueError('El eje del CSV no coincide con su encabezado SignalLab.')
    if not own and domain!='discrete':
        first*=axis_scale;actual_step*=axis_scale
        if not math.isfinite(first) or not math.isfinite(actual_step) or actual_step<=0:raise ValueError('El eje convertido excede la precisión numérica disponible.')
    if own:
        result=Signal(np.frombuffer(samples[0],dtype=np.complex128),first,actual_step,units,name,domain,expression,metadata)
    else:
        result=finish_table(samples,groups,path,domain,units,source_units,first,actual_step,start,count,
                            axis_column,rate,physical,origin,amplitude_units,channels is not None)
    checkpoint(1.)
    return result
