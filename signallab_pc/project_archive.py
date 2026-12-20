"""Optional transactional project or session with binary signals and RF networks."""

import base64
from hashlib import sha256
from hmac import compare_digest
import json
from pathlib import Path
from shutil import disk_usage
import struct

import numpy as np

from .atomic_file import atomic_binary_file
from .execution import ExecutionContext
from .input_files import decode_base64_exact, decode_finite_json, regular_binary_file
from .jobs import checkpoint as check_job
from .project import Project, _record_without_samples
from .resources import ResourceLimitError, ensure_working_set
from .rf_storage import is_rf_data, payload_size
from . import stft_storage


MAGIC = b'SLPROJ\x00\x01'
MAGIC_RF = b'SLPROJ\x00\x02'
MAGIC_STFT = b'SLPROJ\x00\x03'
CHANNEL_MAGIC = b'SLPCBIN\x02'
_MAX_HEADER = 16 * 1024**2
_MAX_RECORDS = 10000
_CHUNK = 1024**2
_DTYPE = np.dtype('<c16')


def _stored_rf(row):
    return row.get('kind') == 'calculation' and is_rf_data(row.get('data'))


def _stored_stft(row):
    return row.get('kind') == 'calculation' and stft_storage.is_stft(row.get('data'))


def _manifest_record(row):
    if _stored_stft(row):
        return {**row, 'data':{k:v for k,v in row['data'].items() if k != 'blocks'}}
    if not _stored_rf(row):
        return _record_without_samples(row)
    return {**row, 'data':{key:value for key,value in row['data'].items() if key != 'data_base64'}}


def _stored_bytes(row, count):
    return count * _DTYPE.itemsize if row.get('kind')=='signal' else count


def save(path, project, workspace=None, *, before_commit=None, checkpoint=None, channel_bundle=False):
    check = checkpoint or check_job
    check()
    records = project._stable_records()
    if len(records) > _MAX_RECORDS:
        raise ResourceLimitError('El proyecto científico supera 10 000 registros.')
    counts=[]
    largest_rf=0
    has_stft = False
    for row in records:
        check()
        if row['kind']=='signal':
            counts.append(len(row['data']['values']))
        elif _stored_stft(row):
            counts.append(stft_storage.payload_size(row['data']))
            has_stft = True
        elif _stored_rf(row):
            count=payload_size(row['data'])
            largest_rf=max(largest_rf,count)
            counts.append(count)
        else:
            counts.append(0)
    header = json.dumps({
        'project': {'format': 'signallab-project', 'schema_version': 2,
                    'records': [_manifest_record(row) for row in records]},
        'workspace': workspace, 'counts': counts,
    }, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    if len(header) > _MAX_HEADER:
        raise ResourceLimitError('Los metadatos del proyecto científico superan 16 MiB.')
    magic = MAGIC_STFT if has_stft else MAGIC_RF if largest_rf else MAGIC
    if channel_bundle:
        if workspace is not None or not project.channel_headers():
            raise ValueError('SLBIN multicanal requiere canales y no admite una sesión.')
        magic=CHANNEL_MAGIC
    prefix = magic + struct.pack('<I', len(header))
    size = len(prefix) + len(header) + sum(_stored_bytes(row,count) for row,count in zip(records,counts,strict=True)) + 32
    if size > disk_usage(Path(path).parent).free:
        raise ResourceLimitError('El proyecto científico requiere más espacio disponible en disco.')

    def commit_check():
        check()
        if before_commit is not None:
            before_commit()

    digest = sha256(prefix + header)
    with ExecutionContext().reserve(8*len(header) + _CHUNK + 5*largest_rf), atomic_binary_file(path, before_commit=commit_check) as file:
        file.write(prefix)
        file.write(header)
        for row, count in zip(records, counts, strict=True):
            if _stored_stft(row):
                for block in row['data']['blocks']:
                    check()
                    digest.update(block)
                    file.write(block)
                continue
            if count:
                if row['kind']=='signal':
                    values = memoryview(np.asarray(row['data']['values'], dtype=_DTYPE)).cast('B')
                else:
                    values = memoryview(decode_base64_exact(row['data'].get('data_base64'),count))
                for offset in range(0, len(values), _CHUNK):
                    check()
                    block = values[offset:offset+_CHUNK]
                    digest.update(block)
                    file.write(block)
        file.write(digest.digest())


def _read_manifest(file, size, *, channel_bundle=False):
    prefix = file.read(len(MAGIC) + 4)
    signatures=(CHANNEL_MAGIC,) if channel_bundle else (MAGIC,MAGIC_RF,MAGIC_STFT)
    if len(prefix) != len(MAGIC) + 4 or not prefix.startswith(signatures):
        raise ValueError('Formato de proyecto científico desconocido.')
    length = struct.unpack('<I', prefix[len(MAGIC):])[0]
    if not 0 < length <= _MAX_HEADER or len(prefix) + length + 32 > size:
        raise ValueError('Tamaño de manifiesto de proyecto inválido.')
    budget = ensure_working_set(length, bytes_per_sample=1, live_arrays=8)
    with ExecutionContext().reserve(budget):
        header = file.read(length)
        if len(header) != length:
            raise ValueError('El manifiesto del proyecto científico está incompleto.')
        manifest = decode_finite_json(header.decode('utf-8'))
    if not isinstance(manifest, dict) or set(manifest) != {'project', 'workspace', 'counts'}:
        raise ValueError('Manifiesto de proyecto científico inválido.')
    document, workspace, counts = (manifest[key] for key in ('project', 'workspace', 'counts'))
    if channel_bundle and workspace is not None:
        raise ValueError('Un lote de canales no puede incluir una sesión.')
    records = document.get('records') if isinstance(document, dict) else None
    if (not isinstance(records, list) or not isinstance(counts, list)
            or len(records) != len(counts) or len(records) > _MAX_RECORDS):
        raise ValueError('El catálogo del proyecto científico está incompleto.')
    for row, count in zip(records, counts, strict=True):
        if not isinstance(row, dict) or type(count) is not int or count < 0:
            raise ValueError('Referencia de muestras inválida.')
        if row.get('kind') == 'signal':
            if not count or not isinstance(row.get('data'), dict) or 'values' in row['data']:
                raise ValueError('La señal requiere una referencia binaria no vacía.')
        elif _stored_stft(row):
            if not prefix.startswith((MAGIC_STFT,CHANNEL_MAGIC)) or stft_storage.payload_size(row['data']) != count or 'blocks' in row['data']:
                raise ValueError('Referencia binaria STFT inválida.')
        elif prefix.startswith((MAGIC_RF, MAGIC_STFT, CHANNEL_MAGIC)) and _stored_rf(row):
            if payload_size(row['data'])!=count or 'data_base64' in row['data']:
                raise ValueError('La red RF requiere una referencia binaria válida.')
        elif count:
            raise ValueError('Sólo los registros de señal admiten referencias binarias.')
    data_bytes = sum(_stored_bytes(row,count) for row,count in zip(records,counts,strict=True))
    if len(prefix) + length + data_bytes + 32 != size:
        raise ValueError('El tamaño de las muestras no coincide con el manifiesto.')
    return document, workspace, counts, sha256(prefix + header), 3*data_bytes + 8*length


def _read_samples(file, document, counts, digest, check):
    for row, count in zip(document['records'], counts, strict=True):
        if not count:
            continue
        check()
        if _stored_stft(row):
            blocks = []
            for _, dtype, shape in stft_storage.layout(row['data']):
                size = int(np.prod(shape)) * np.dtype(dtype).itemsize
                for start in range(0, size, stft_storage.BLOCK):
                    check()
                    length = min(stft_storage.BLOCK, size-start)
                    block = file.read(length)
                    if len(block) != length:
                        raise ValueError('Muestras STFT incompletas.')
                    digest.update(block)
                    blocks.append(block)
            row['data']['blocks'] = blocks
            continue
        signal = row['kind']=='signal'
        data = np.empty(count, dtype=_DTYPE if signal else np.uint8)
        payload = memoryview(data).cast('B')
        for offset in range(0, len(payload), _CHUNK):
            check()
            block = payload[offset:offset+_CHUNK]
            if file.readinto(block) != len(block):
                raise ValueError('Muestras incompletas en el proyecto científico.')
            digest.update(block)
        if signal:
            row['data']['values'] = data
        else:
            row['data']['data_base64'] = base64.b64encode(payload).decode('ascii')
    if not compare_digest(file.read(32), digest.digest()) or file.read(1):
        raise ValueError('Falló la integridad del proyecto científico.')


def load(path, *, checkpoint=None, channel_bundle=False):
    check = checkpoint or check_job
    check()
    with regular_binary_file(path, 'El proyecto científico requiere un archivo regular.') as (file, info):
        document, workspace, counts, digest, footprint = _read_manifest(file, info.st_size,channel_bundle=channel_bundle)
        with ExecutionContext().reserve(footprint):
            _read_samples(file, document, counts, digest, check)
            check()
            project = Project.from_document(document, checkpoint=check)
            if channel_bundle and not project.channel_headers():
                raise ValueError('El lote SLBIN no contiene canales activos.')
    check()
    return project, workspace
