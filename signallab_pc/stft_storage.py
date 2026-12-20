"""Versioned STFT snapshots with immutable numeric blocks and a source reference."""
import base64
from copy import deepcopy
from hashlib import sha256
import json

import numpy as np

from .input_files import decode_base64_exact
from .jobs import checkpoint


FORMAT = 'signallab-stft'
BLOCK = 1024 * 1024


def is_stft(data):
    return isinstance(data, dict) and data.get('format') == FORMAT


def layout(data):
    from .experimental_time_frequency import STFT_WINDOWS, stft_frame_count
    try:
        if type(data['schema']) is not int or data['schema'] != 1:
            raise ValueError('Versión de STFT incompatible.')
        meta = data['calculated_data']['metadata']
        n, length, size = meta['input_length'], meta['window_length'], meta['nfft']
        if type(n) is not int or not 0 < n <= 2**63-1:
            raise ValueError('Longitud de entrada STFT inválida.')
        frames = stft_frame_count(n, length, meta['overlap'], size, boundary=meta['boundary'])
        if (meta['window'] not in STFT_WINDOWS or type(meta['frames']) is not int
                or type(meta['hop']) is not int or type(meta['left_padding']) is not int
                or frames != meta['frames'] or meta['hop'] != length - meta['overlap']
                or meta['left_padding'] != (length//2 if meta['boundary']=='centered' else 0)):
            raise ValueError('La geometría STFT no coincide con el registro.')
    except (KeyError, TypeError) as exc:
        raise ValueError('Cabecera de STFT incompleta.') from exc
    return (('values', '<c16', (size, frames)), ('frequency', '<f8', (size,)),
            ('centers', '<f8', (frames,)), ('weights', '<f8', (length,)))


def payload_size(data):
    return sum(int(np.prod(shape)) * np.dtype(dtype).itemsize for _, dtype, shape in layout(data))


def _digest(data):
    header = json.dumps(data['calculated_data']['metadata'], sort_keys=True, allow_nan=False)
    return sha256(header.encode('utf-8'))


def pack(result):
    from .operation_provenance import content_digest
    data = dict(format=FORMAT, schema=1, calculated_data={'metadata':deepcopy(result['metadata'])},
                source_digest=content_digest(result['source'], checkpoint))
    digest = _digest(data)
    blocks = []
    for name, dtype, shape in layout(data):
        values = np.asarray(result[name], dtype=dtype, order='C')
        if values.shape != shape:
            raise ValueError('Dimensiones de STFT incompatibles.')
        raw = memoryview(values).cast('B')
        for start in range(0, len(raw), BLOCK):
            checkpoint()
            block = bytes(raw[start:start+BLOCK])
            digest.update(block)
            blocks.append(block)
    data.update(blocks=blocks, checksum=digest.hexdigest())
    return data


def attach(data, source_id, report):
    calculated = dict(data['calculated_data'], source={'result_id':source_id})
    return dict(data, report=report, calculated_data=calculated)


def validate(data, parents, records, check=checkpoint):
    """Normalize JSON blocks on import. Binary blocks are immutable and shared."""
    geometry = layout(data)
    source = data['calculated_data'].get('source')
    if not parents or source != {'result_id':parents[0]}:
        raise ValueError('Falta la entrada original de la STFT.')
    parent = records.get(parents[0])
    if parent is None or parent['kind'] != 'signal':
        raise ValueError('La entrada de la STFT debe ser una señal registrada.')
    meta = data['calculated_data']['metadata']
    signal = parent['data']
    from .operation_provenance import encoded_digest
    if data.get('source_digest') != encoded_digest('signal', signal, check):
        raise ValueError('La señal original de la STFT cambió.')
    if not isinstance(data.get('report'), str):
        raise ValueError('Falta el informe de la STFT.')
    if (len(signal['values']) != meta['input_length'] or
            any(signal[k] != meta.get('input_'+k) for k in ('origin','step','domain','units'))):
        raise ValueError('El eje de la señal original no corresponde a la STFT.')
    blocks = data.get('blocks')
    if not isinstance(blocks, list):
        raise ValueError('Faltan los bloques de la STFT.')
    digest = _digest(data)
    index = 0
    for _, dtype, shape in geometry:
        size = int(np.prod(shape)) * np.dtype(dtype).itemsize
        for start in range(0, size, BLOCK):
            check()
            length = min(BLOCK, size-start)
            if index >= len(blocks):
                raise ValueError('Faltan muestras de la STFT.')
            block = blocks[index]
            if isinstance(block, str):
                block = blocks[index] = decode_base64_exact(block, length)
            if type(block) is not bytes or len(block) != length:
                raise ValueError('Tamaño de bloque STFT incorrecto.')
            if not np.isfinite(np.frombuffer(block, dtype=dtype)).all():
                raise ValueError('La STFT contiene datos no finitos.')
            digest.update(block)
            index += 1
    if len(blocks) != index or digest.hexdigest() != data.get('checksum'):
        raise ValueError('Falló la integridad de la STFT.')


def json_data(data):
    return dict(data, blocks=[base64.b64encode(block).decode('ascii') for block in data['blocks']])


def restore(project, key):
    """Recover independent arrays for plotting, frame extraction and synthesis."""
    from .execution import ExecutionContext
    record = project.snapshot()
    row = record._records[key]
    data = row['data']
    if row['kind'] != 'calculation' or not is_stft(data):
        raise ValueError('Elegí una STFT guardada con sus coeficientes.')
    source = record.get(row['parents'][0])
    meta = data['calculated_data']['metadata']
    result = dict(source=source, metadata=deepcopy(meta))
    blocks = iter(data['blocks'])
    with ExecutionContext().reserve(payload_size(data)):
        for name, dtype, shape in layout(data):
            array = np.empty(shape, dtype=dtype)
            raw = memoryview(array).cast('B')
            for start in range(0, len(raw), BLOCK):
                checkpoint()
                raw[start:start+BLOCK] = next(blocks)
            result[name] = array
    return result
