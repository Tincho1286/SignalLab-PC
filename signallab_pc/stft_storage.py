"""Versioned STFT snapshots with immutable numeric blocks and a source reference."""
import base64
from copy import deepcopy
from hashlib import sha256
import json
import math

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


def _calibration(meta, signal):
    from .stft_tools import analysis_clock, analysis_window, NORMALIZATION, PHASE_REFERENCE
    n, length = meta['input_length'], meta['window_length']
    end = (meta['frames']-1)*meta['hop'] - meta['left_padding'] + length
    clock = analysis_clock(signal.get('metadata', {}), n)
    if (meta.get('input_clock') != clock or
            any(type(v) not in (int, float) for v in meta['input_clock'].values()) or
            meta.get('operation') != 'stft' or meta.get('normalization') != NORMALIZATION or
            meta.get('phase_reference') != PHASE_REFERENCE or
            meta.get('time_units') != signal['units'] or
            meta.get('frequency_units') != ('rad/s' if signal['domain']=='continuous' else 'rad/muestra') or
            type(meta.get('last_frame_zeros')) is not int or meta['last_frame_zeros'] != max(0, end-n)):
        raise ValueError('El reloj, los extremos o las convenciones de la STFT son incompatibles.')
    beta = meta.get('beta')
    if meta['window'] == 'kaiser':
        if type(beta) not in (int, float) or not 0 <= beta < math.inf:
            raise ValueError('Parámetro β de la STFT inválido.')
    elif beta is not None:
        raise ValueError('La ventana de la STFT no utiliza β.')
    weights, gain, energy = analysis_window(meta['window'], beta, length)
    for key, expected in (('window_gain', gain), ('window_energy', energy)):
        if type(meta.get(key)) not in (float, int) or not math.isclose(meta[key], expected, rel_tol=1e-13):
            raise ValueError('La ganancia o la energía no corresponde a la ventana de la STFT.')
    return weights


def _check_vector(name, values, start, meta, weights):
    if name == 'weights':
        expected = weights[start:start+len(values)]
        matches = np.allclose(values, expected, rtol=1e-13, atol=2e-15)
    else:
        indices = np.arange(start, start+len(values))
        if name == 'frequency':
            dt = meta['input_step'] if meta['input_domain']=='continuous' else 1.
            size = meta['nfft']
            expected = (indices-size//2)*(1./(size*dt))*math.tau
        else:
            offsets = indices*meta['hop']-meta['left_padding']+(meta['window_length']-1)/2
            expected = meta['input_origin']+offsets*meta['input_step']
        matches = np.array_equal(values, expected)
    if not matches:
        raise ValueError('Los ejes o los pesos de la STFT no coinciden con sus parámetros.')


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
    weights = _calibration(meta, signal)
    for name, dtype, shape in geometry:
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
            values = np.frombuffer(block, dtype=dtype)
            if not np.isfinite(values).all():
                raise ValueError('La STFT contiene datos no finitos.')
            if name != 'values':
                _check_vector(name, values, start//values.itemsize, meta, weights)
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
