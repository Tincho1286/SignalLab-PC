"""Incremental SigMF I/O with bounded admission and atomic archive publication."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from hashlib import sha256, sha512
from io import BytesIO
import json
import math
import os
from pathlib import Path, PurePosixPath
from shutil import disk_usage
import tarfile
from tempfile import TemporaryFile

from .atomic_file import atomic_binary_file
from .execution import ExecutionContext
from .experimental_generation import MAX_RECORD_SAMPLES
from .experimental_signal import ExperimentalContext, MAX_BLOCK_SAMPLES, SampleBlock, concatenate_blocks
from .experimental_stream import StreamContinuity
from .input_files import decode_finite_json, regular_binary_file
from .iq_encoding import IQEncoding
from .resources import ResourceLimitError
from .sigmf_metadata import (
    EXTENSION_VERSION, MAX_METADATA, MAX_SEGMENTS, SIGMF_VERSION, SigmfIndex, capture_document, validate_metadata,
)


DEFAULT_MAX_BYTES = 64 * 1024**3
_CHUNK = 1024**2


def _max_bytes(value):
    if type(value) is not int or not 1 <= value <= DEFAULT_MAX_BYTES:
        raise ValueError('El presupuesto de archivo debe ser un entero entre 1 byte y 64 GiB.')
    return value


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def _read_exact(stream, size):
    block = stream.read(size)
    if len(block) != size:
        raise ValueError('La grabación cambió de tamaño o está incompleta.')
    return block


def _hash_dataset(stream, position, size, ctx):
    stream.seek(position)
    digest = sha512()
    chunks = []
    for off in range(0, size, _CHUNK):
        ctx.checkpoint()
        block = _read_exact(stream, min(size-off, _CHUNK))
        digest.update(block)
        chunks.append(sha256(block).digest())
    return digest.hexdigest(), tuple(chunks)


class _VerifiedSlices:
    def __init__(self, stream, recording, ctx):
        self.stream = stream
        self.recording = recording
        self.ctx = ctx
        self._recent = -1
        self._buffer = b''

    def _chunk(self, number):
        if number != self._recent:
            self.ctx.checkpoint()
            offset = number*_CHUNK
            self.stream.seek(self.recording.data_position+offset)
            payload = _read_exact(self.stream, min(_CHUNK, self.recording.data_size-offset))
            if sha256(payload).digest() != self.recording.chunk_digests[number]:
                raise ValueError('El dataset SigMF cambió después de la verificación.')
            self._buffer, self._recent = payload, number
        return memoryview(self._buffer)

    def read(self, offset, size):
        blocks = []
        while size:
            number, within = divmod(offset, _CHUNK)
            count = min(_CHUNK-within, size)
            blocks.append(self._chunk(number)[within:within+count])
            size -= count
            offset += count
        return blocks[0] if len(blocks) == 1 else b''.join(blocks)


class _ArchiveReader:
    """Bound single header/pax reads before tarfile can allocate their payload."""
    def __init__(self, stream):
        self.stream = stream

    def read(self, size=-1):
        if not 0 <= size <= MAX_METADATA + tarfile.RECORDSIZE:
            raise ValueError('La cabecera del archivo SigMF excede el límite de lectura.')
        return self.stream.read(size)

    def tell(self):
        return self.stream.tell()

    def seek(self, *args):
        return self.stream.seek(*args)


def _archive_layout(stream, size, limit, ctx):
    if size > limit + MAX_METADATA + 1024**2:
        raise ResourceLimitError('El archivo SigMF excede el presupuesto de bytes indicado.')
    meta = data = None
    try:
        with tarfile.open(fileobj=_ArchiveReader(stream), mode='r:') as archive:
            for position, item in enumerate(archive):
                ctx.checkpoint()
                name = PurePosixPath(item.name)
                if position >= 32 or name.is_absolute() or '..' in name.parts or '\\' in item.name or ':' in item.name:
                    raise ValueError('La estructura del archivo SigMF no está admitida.')
                if item.isdir():
                    continue
                if item.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or item.sparse is not None or item.offset_data+item.size > size:
                    raise ValueError('El archivo SigMF contiene enlaces, miembros especiales o datos fuera de sus límites.')
                if name.suffix == '.sigmf-meta' and meta is None:
                    meta = item
                elif name.suffix == '.sigmf-data' and data is None:
                    data = item
                else:
                    raise ValueError('Se admite un solo par de archivos SigMF conformes en el archivo.')
    except (tarfile.TarError, RecursionError) as error:
        raise ValueError('Archivo SigMF TAR inválido o comprimido.') from error
    if meta is None or data is None or PurePosixPath(meta.name).with_suffix('') != PurePosixPath(data.name).with_suffix(''):
        raise ValueError('Los nombres del par SigMF no coinciden.')
    if not 1 <= meta.size <= MAX_METADATA or not 1 <= data.size <= limit:
        raise ResourceLimitError('Los metadatos o el dataset SigMF exceden los límites de importación.')
    stream.seek(meta.offset_data)
    return _read_exact(stream, meta.size), data.offset_data, data.size


@dataclass(frozen=True, slots=True)
class SigmfRecording:
    """A checked index. Each reader reopens the same file identity for partial access."""
    path: Path
    data_path: Path
    data_position: int
    data_size: int
    data_identity: tuple
    index: SigmfIndex
    dataset_sha512: str
    metadata_sha256: str
    chunk_digests: tuple[bytes, ...]

    @property
    def hash_declared(self):
        return self.index.declared_hash is not None

    def reference(self):
        return {'format': 'sigmf', 'path_hint': self.path.name, 'samples': self.index.count,
                'sample_rate_hz': self.index.captures[0].context.clock.sample_rate_hz,
                'dataset_sha512': self.dataset_sha512, 'metadata_sha256': self.metadata_sha256,
                'hash_declared': self.hash_declared}

    def iter_blocks(self, *, start=0, stop=None, block_size=8192, execution=None):
        stop = self.index.count if stop is None else stop
        if type(start) is not int or type(stop) is not int or not 0 <= start < stop <= self.index.count:
            raise ValueError('El intervalo de lectura SigMF está fuera del archivo.')
        if type(block_size) is not int or not 1 <= block_size <= MAX_BLOCK_SAMPLES:
            raise ValueError('El tamaño de bloque de lectura SigMF es inválido.')
        ctx = execution or ExecutionContext()
        ctx.checkpoint()
        with regular_binary_file(self.data_path, 'Se requiere el dataset SigMF como archivo regular.') as (stream, info):
            if _identity(info) != self.data_identity:
                raise ValueError('El dataset SigMF cambió. Volvé a abrirlo para verificarlo.')
            encoding = self.index.encoding
            frame = encoding.frame_bytes
            verified = _VerifiedSlices(stream, self, ctx)
            segments = self.index.captures
            for position, capture in enumerate(segments):
                last = segments[position+1].offset if position+1 < len(segments) else self.index.count
                begin, end = max(capture.offset, start), min(last, stop)
                if begin >= end:
                    continue
                for offset in range(begin, end, block_size):
                    ctx.checkpoint()
                    count = min(block_size, end-offset)
                    with ctx.reserve(count*(64+frame) + min(self.data_size, 2*_CHUNK)):
                        values = encoding.decode(verified.read(offset*frame, count*frame))
                        first = capture.first_index + offset-capture.offset
                        at_start = offset == capture.offset
                        block = SampleBlock(values, first, capture.context,
                                            capture.discontinuity if at_start else 'continuous',
                                            capture.lost_before if at_start else 0)
                        if _identity(os.fstat(stream.fileno())) != self.data_identity:
                            raise ValueError('El dataset SigMF cambió durante la lectura.')
                        ctx.checkpoint()
                    yield block

    def read_signal(self, *, start=0, stop=None, execution=None):
        stop = self.index.count if stop is None else stop
        if type(start) is not int or type(stop) is not int or not 0 <= start < stop <= self.index.count:
            raise ValueError('El intervalo de lectura SigMF está fuera del archivo.')
        if stop-start > MAX_RECORD_SAMPLES:
            raise ResourceLimitError('Seleccioná un intervalo más corto para cargarlo como Signal.')
        ctx=execution or ExecutionContext()
        result = concatenate_blocks(self.iter_blocks(start=start, stop=stop, execution=ctx), name=self.path.stem,
                                    context=ctx, max_samples=stop-start)
        # Keep a source-relative metadata projection alongside the interval.
        # Full-document copying remains a separate operation so that unknown
        # extension coordinates are never rewritten as new capture metadata.
        lower,upper=self.index.offset+start,self.index.offset+stop
        with ctx.reserve(len(self.index.document_json.encode('utf-8'))*12):
            document=self.index.document
            active=None
            captures=[]
            for capture in document['captures']:
                position=capture['core:sample_start']
                if position<=lower:active=capture
                elif position<upper:captures.append(capture)
            if active is not None:captures.insert(0,active)
            annotations=[]
            for annotation in document['annotations']:
                position=annotation['core:sample_start']
                length=annotation.get('core:sample_count')
                if position<upper and (length is None or position+length>lower):
                    annotations.append(annotation)
            result.metadata.update(sigmf_reference=self.reference(),sigmf_interval=[start,stop],
                sigmf_source_metadata={'global':document['global'],'captures':captures,'annotations':annotations,
                                       'source_sample_interval':[lower,upper]})
            ctx.checkpoint()
        return result


def open_sigmf(path, *, rate_override=None, max_bytes=DEFAULT_MAX_BYTES, execution=None):
    """Open a .sigmf archive or the derived pair of a selected .sigmf-meta file."""
    ctx = execution or ExecutionContext()
    ctx.checkpoint()
    limit = _max_bytes(max_bytes)
    path = Path(path).resolve()
    suffix = path.suffix.lower()
    if suffix not in ('.sigmf', '.sigmf-meta'):
        raise ValueError('Elegí un archivo .sigmf o .sigmf-meta.')
    if suffix == '.sigmf-meta':
        data_path = path.with_suffix('.sigmf-data')
        if data_path.is_symlink() or data_path.resolve().parent != path.parent:
            raise ValueError('El dataset SigMF debe estar junto a la metadata, sin enlaces externos.')
        with regular_binary_file(path, 'La metadata SigMF debe ser un archivo regular.') as (meta_stream, info):
            if not 1 <= info.st_size <= MAX_METADATA:
                raise ResourceLimitError('Los metadatos SigMF exceden el tamaño permitido.')
            meta_bytes = _read_exact(meta_stream, info.st_size)
    else:
        data_path = path
    with regular_binary_file(data_path, 'El dataset SigMF debe ser un archivo regular.') as (stream, info):
        if suffix == '.sigmf':
            meta_bytes, position, size = _archive_layout(stream, info.st_size, limit, ctx)
        else:
            position, size = 0, info.st_size
        if size > limit:
            raise ResourceLimitError('El dataset SigMF excede el presupuesto de bytes indicado.')
        chunk_count = (size+_CHUNK-1)//_CHUNK
        with ctx.reserve(len(meta_bytes)*12 + 2*_CHUNK + chunk_count*112):
            document = decode_finite_json(meta_bytes.decode('utf-8'))
            index = validate_metadata(document, size, rate_override=rate_override)
            digest, chunk_digests = _hash_dataset(stream, position, size, ctx)
        if index.declared_hash is not None and index.declared_hash != digest:
            raise ValueError('El SHA-512 del dataset no coincide con la metadata SigMF.')
        identity = _identity(info)
        if _identity(os.fstat(stream.fileno())) != identity:
            raise ValueError('El dataset SigMF cambió mientras se verificaba.')
    ctx.checkpoint()
    return SigmfRecording(path, data_path, position, size, identity, index, digest, sha256(meta_bytes).hexdigest(), chunk_digests)


def is_sigmf_reference(reference):
    def digest(value,length):
        return isinstance(value,str) and len(value)==length and all(c in '0123456789abcdef' for c in value)
    if not isinstance(reference,dict) or reference.get('format')!='sigmf':
        return False
    size,rate,hint=(reference.get(key) for key in ('samples','sample_rate_hz','path_hint'))
    return (type(size) is int and 1<=size<=DEFAULT_MAX_BYTES and type(rate) in (int,float)
            and 0<rate<=1e12 and math.isfinite(rate) and isinstance(hint,str) and bool(hint)
            and len(hint)<=1024 and not any(c in hint for c in '/\\:\x00')
            and digest(reference.get('dataset_sha512'),128) and digest(reference.get('metadata_sha256'),64)
            and type(reference.get('hash_declared')) is bool)


def verify_sigmf_reference(reference, selected_path, *, rate_override=None, execution=None):
    """Verify a user-selected (possibly moved) file against a saved project reference."""
    if not is_sigmf_reference(reference):
        raise ValueError('El proyecto no contiene una referencia SigMF válida.')
    if rate_override is None:rate_override=reference['sample_rate_hz']
    recording = open_sigmf(selected_path, rate_override=rate_override, execution=execution)
    if any(reference.get(key) != value for key, value in recording.reference().items() if key != 'path_hint'):
        raise ValueError('El archivo elegido no coincide con las huellas y dimensiones guardadas.')
    return recording


def read_raw_iq(path, encoding: IQEncoding, context: ExperimentalContext, *, first_index=0, block_size=8192,
                max_bytes=DEFAULT_MAX_BYTES, execution=None):
    if not isinstance(encoding, IQEncoding) or not isinstance(context, ExperimentalContext):
        raise TypeError('Para I/Q sin metadata indicá codificación, escala y reloj explícitos.')
    if type(block_size) is not int or not 1 <= block_size <= MAX_BLOCK_SAMPLES:
        raise ValueError('El tamaño de bloque I/Q es inválido.')
    if context.representation != ('iq' if encoding.complex else 'real'):
        raise ValueError('El formato I/Q no coincide con la representación indicada.')
    context = replace(context, sample_format=encoding.datatype, scale=encoding.scale)
    limit = _max_bytes(max_bytes)
    ctx = execution or ExecutionContext()
    with regular_binary_file(path, 'Se requiere un archivo I/Q regular.') as (stream, info):
        frame = encoding.frame_bytes
        count = _raw_layout(info,encoding,context,first_index,limit)
        identity = _identity(info)
        for position in range(0, count, block_size):
            samples = min(block_size, count-position)
            with ctx.reserve(samples*(64+frame)):
                block = SampleBlock(encoding.decode(_read_exact(stream, samples*frame)), first_index+position, context)
                if _identity(os.fstat(stream.fileno())) != identity:
                    raise ValueError('El registro I/Q cambió durante la lectura.')
                ctx.checkpoint()
            yield block


def _raw_layout(info, encoding, context, first_index, limit):
    frame = encoding.frame_bytes
    if not 1 <= info.st_size <= limit or info.st_size % frame:
        raise ValueError('Tamaño de archivo incompatible con el presupuesto y la codificación I/Q.')
    count = info.st_size//frame
    context.clock.validate(first_index, count)
    return count


def _verify_dataset_identity(stream, identity):
    if _identity(os.fstat(stream.fileno()))!=identity:
        raise ValueError('El archivo de entrada cambió durante la copia.')


def _archive_metadata(encoding, captures, size, digest, *, annotations=(), global_metadata=None):
    global_fields = dict(global_metadata or {})
    extensions = list(global_fields.get('core:extensions', []))
    extensions = [entry for entry in extensions if not isinstance(entry, dict) or entry.get('name') != 'signallab']
    extensions.append({'name': 'signallab', 'version': EXTENSION_VERSION, 'optional': True})
    original = captures[0]['signallab:context']
    rate=original['clock']['sample_rate_hz']
    global_fields.update({'core:version': SIGMF_VERSION, 'core:datatype': encoding.datatype,
                          'core:num_channels': 1, 'core:offset': 0, 'core:sample_rate': rate,
                          'core:sha512': digest, 'core:extensions': extensions,
                          'core:recorder': 'SignalLab PC', 'core:hw': original['device'],
                          'signallab:amplitude_units': original['amplitude_units'],
                          'signallab:scale': encoding.scale, 'signallab:code_offset': encoding.code_offset})
    return validate_metadata({'global': global_fields, 'captures': captures, 'annotations': list(annotations)}, size)


def _archive_receipt(path, index, metadata):
    return {'format':'sigmf', 'path_hint':path.name,'samples':index.count,
            'sample_rate_hz':index.captures[0].context.clock.sample_rate_hz,
            'dataset_sha512':index.declared_hash,'metadata_sha256':sha256(metadata).hexdigest(),'hash_declared':True}


def import_raw_iq(source, destination, encoding: IQEncoding, context: ExperimentalContext, *,
                  first_index=None, block_size=8192, max_bytes=DEFAULT_MAX_BYTES, execution=None):
    """Wrap explicitly described raw I/Q codes in SigMF without requantization.

    Scan every sample for a valid finite decoding, then archive the original
    bytes from the same open file. The second pass verifies the digest before
    atomic publication. No stage retains the full record in memory.
    """
    source,destination=Path(source),Path(destination)
    if (destination.suffix.lower()!='.sigmf' or source.resolve()==destination.resolve()
            or source.exists() and destination.exists() and source.samefile(destination)):
        raise ValueError('Elegí un destino .sigmf distinto del archivo de entrada.')
    if not isinstance(encoding,IQEncoding) or not isinstance(context,ExperimentalContext):
        raise TypeError('Para I/Q sin metadata indicá codificación, escala y reloj explícitos.')
    if context.representation!=('iq' if encoding.complex else 'real'):
        raise ValueError('El formato I/Q no coincide con la representación indicada.')
    if type(block_size) is not int or not 1<=block_size<=MAX_BLOCK_SAMPLES:
        raise ValueError('El tamaño de bloque I/Q es inválido.')
    first_index=context.clock.anchor_index if first_index is None else first_index
    context=replace(context,sample_format=encoding.datatype,scale=encoding.scale)
    ctx=execution or ExecutionContext()
    ctx.checkpoint()
    # Use an unbuffered descriptor so that the second pass cannot reuse
    # bytes cached by the verification pass after a concurrent edit.
    with regular_binary_file(source,'Se requiere un archivo I/Q regular.',buffering=0) as (stream,info):
        count=_raw_layout(info,encoding,context,first_index,_max_bytes(max_bytes))
        if disk_usage(destination.parent).free<info.st_size+MAX_METADATA+tarfile.RECORDSIZE:
            raise ResourceLimitError('Espacio insuficiente para importar sin perder el archivo anterior.')
        identity=_identity(info)
        digest=sha512()
        first=None
        for position in range(0,count,block_size):
            samples=min(block_size,count-position)
            with ctx.reserve(samples*(64+encoding.frame_bytes)):
                payload=_read_exact(stream,samples*encoding.frame_bytes)
                values=encoding.decode(payload)
                digest.update(payload)
                if first is None:
                    first=capture_document(SampleBlock(values[:1],first_index,context),0)
                if _identity(os.fstat(stream.fileno()))!=identity:
                    raise ValueError('El archivo I/Q cambió durante la verificación.')
                ctx.checkpoint()
        index=_archive_metadata(encoding,[first],info.st_size,digest.hexdigest(),
                                global_metadata={'signallab:raw_import':True})
        meta=index.document_json.encode('utf-8')
        stream.seek(0)
        _emit_archive(destination,meta,info.st_size,stream,index.declared_hash,ctx,
                      verify_source=lambda:_verify_dataset_identity(stream,identity))
    return _archive_receipt(destination,index,meta)


class _CopyWithCheckpoints:
    def __init__(self, stream, ctx):
        self.stream, self.ctx = stream, ctx
        self.digest = sha512()

    def read(self, size):
        self.ctx.checkpoint()
        data = self.stream.read(size)
        self.digest.update(data)
        return data


def _emit_archive(path, metadata, size, dataset, expected_digest, ctx, *, verify_source=None):
    # Copy the recorded codes without decoding and verify the bytes before promotion.
    source = _CopyWithCheckpoints(dataset, ctx)

    def commit():
        ctx.checkpoint()
        if verify_source is not None:verify_source()
        if source.digest.hexdigest() != expected_digest:
            raise ValueError('El dataset cambió durante la copia del archivo SigMF.')

    with ctx.reserve(len(metadata)*2 + 128*1024), atomic_binary_file(path, before_commit=commit) as output:
        with tarfile.open(mode='w:', fileobj=output, format=tarfile.PAX_FORMAT) as archive:
            stem = path.stem if path.stem not in ('','.','..') and ':' not in path.stem and '\\' not in path.stem else 'recording'
            directory = tarfile.TarInfo(stem)
            directory.type = tarfile.DIRTYPE
            directory.mode = 0o755
            archive.addfile(directory)
            metadata_item = tarfile.TarInfo(f'{stem}/{stem}.sigmf-meta')
            metadata_item.size = len(metadata)
            archive.addfile(metadata_item, BytesIO(metadata))
            data_item = tarfile.TarInfo(f'{stem}/{stem}.sigmf-data')
            data_item.size = size
            archive.addfile(data_item, source)


class SigmfWriter:
    """Stream to an unpublished spool and replace the destination only on finish."""
    def __init__(self, path, encoding: IQEncoding, *, max_bytes=DEFAULT_MAX_BYTES, execution=None):
        self.path = Path(path)
        if self.path.suffix.lower() != '.sigmf' or not isinstance(encoding, IQEncoding):
            raise ValueError('Se requiere una salida .sigmf y una codificación explícita.')
        self.encoding = encoding
        self.limit = _max_bytes(max_bytes)
        self.ctx = execution or ExecutionContext()
        self._file = None
        self._digest = sha512()
        self._size = 0
        self._rate = None
        self._last_context = None
        self._captures = []
        self._continuity = StreamContinuity()
        self._finished = False
        self._failed = False

    def __enter__(self):
        if self._file is not None or self._finished or self._failed:
            raise ValueError('La grabación ya se usó o no puede continuar.')
        self.ctx.checkpoint()
        self._file = TemporaryFile('w+b', dir=self.path.parent)
        return self

    def __exit__(self, *exc):
        if self._file is not None:
            self._file.close()
            self._file = None
        if not self._finished:
            self._failed = True

    def write(self, block):
        if self._file is None or self._finished or self._failed:
            raise ValueError('La grabación SigMF está cerrada o debe descartarse.')
        if not isinstance(block, SampleBlock):
            raise TypeError('Se requiere un bloque para grabar SigMF.')
        rate = block.context.clock.sample_rate_hz
        if self._rate is not None and rate != self._rate:
            raise ValueError('Una grabación SigMF requiere una sola Fs. Abrí otra grabación para la nueva tasa.')
        representation = 'iq' if self.encoding.complex else 'real'
        if block.context.representation != representation:
            raise ValueError('La representación del bloque no coincide con la codificación de grabación.')
        new_capture = self._last_context != block.context or block.discontinuity != 'continuous'
        if new_capture and len(self._captures) >= MAX_SEGMENTS:
            raise ResourceLimitError('La grabación alcanzó el límite de segmentos SigMF.')
        progress = self._continuity.progress
        next_size = self._size + len(block.values)*self.encoding.frame_bytes
        if next_size > self.limit:
            raise ResourceLimitError('La grabación alcanzó su límite de bytes.')
        # Keep space for the archive copy, headers and pending data.
        if disk_usage(self.path.parent).free < 2*next_size-self._size + MAX_METADATA + tarfile.RECORDSIZE:
            raise ResourceLimitError('Espacio insuficiente para finalizar sin perder la grabación anterior.')
        with self.ctx.reserve(len(block.values)*(96+self.encoding.frame_bytes)):
            encoded = self.encoding.encode(block.values)
            entry = capture_document(block, progress.received_samples) if new_capture else None
            self._continuity.accept(block)
            try:
                if self._file.write(encoded) != len(encoded):
                    raise OSError('Escritura incompleta de muestras SigMF.')
                self._digest.update(encoded)
                self._size = next_size
                self._rate = rate
                self._last_context = block.context
                if entry is not None:
                    self._captures.append(entry)
                self.ctx.checkpoint()
            except BaseException:
                self._failed = True
                raise

    def finish(self, *, annotations=(), global_metadata=None):
        if self._file is None or self._finished or self._failed or not self._captures:
            raise ValueError('Se necesita una grabación activa con muestras completas.')
        index = _archive_metadata(self.encoding,self._captures,self._size,self._digest.hexdigest(),
                                  annotations=annotations,global_metadata=global_metadata)
        meta = index.document_json.encode('utf-8')
        self._file.seek(0)
        _emit_archive(self.path, meta, self._size, self._file, index.declared_hash, self.ctx)
        self._finished = True
        return _archive_receipt(self.path,index,meta)


def save_sigmf(source, path, encoding: IQEncoding, *, block_size=8192, execution=None):
    if type(block_size) is not int or not 1 <= block_size <= MAX_BLOCK_SAMPLES:
        raise ValueError('El tamaño de bloque de grabación SigMF es inválido.')
    if not isinstance(encoding, IQEncoding):
        raise TypeError('Elegí una codificación explícita para la grabación.')
    first = SampleBlock.from_signal(source, stop=1)
    context = replace(first.context, representation='iq' if encoding.complex else 'real')
    with SigmfWriter(path, encoding, execution=execution) as writer:
        for begin in range(0, len(source.values), block_size):
            writer.write(SampleBlock.from_signal(source, context=context, start=begin, stop=min(begin+block_size, len(source.values))))
        return writer.finish()


def copy_sigmf(recording: SigmfRecording, path, *, execution=None):
    """Repackage a selected recording, preserving metadata and extension fields."""
    if not isinstance(recording, SigmfRecording):
        raise TypeError('Abrí una grabación SigMF antes de copiarla.')
    path = Path(path)
    if path.suffix.lower() != '.sigmf' or path.resolve() in (recording.path, recording.data_path):
        raise ValueError('Usá una ruta distinta a la de entrada para copiar SigMF.')
    meta = recording.index.document_json.encode('utf-8')
    if disk_usage(path.parent).free < recording.data_size + len(meta) + tarfile.RECORDSIZE:
        raise ResourceLimitError('Espacio insuficiente para el archivo SigMF de salida.')
    ctx = execution or ExecutionContext()
    with regular_binary_file(recording.data_path, 'El dataset SigMF debe ser un archivo regular.') as (stream, info):
        if _identity(info) != recording.data_identity:
            raise ValueError('El dataset SigMF cambió. Volvé a abrirlo para verificarlo.')
        stream.seek(recording.data_position)
        _emit_archive(path, meta, recording.data_size, stream, recording.dataset_sha512, ctx,
                      verify_source=lambda:_verify_dataset_identity(stream,recording.data_identity))
    return dict(recording.reference(), path_hint=path.name, metadata_sha256=sha256(meta).hexdigest())
