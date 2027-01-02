"""Validated SigMF Core metadata for single-channel, conforming recordings."""

from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import re

from .experimental_signal import ExperimentalClock, ExperimentalContext, MAX_INDEX, _finite, _index, _json_document
from .iq_encoding import IQEncoding


SIGMF_VERSION = '1.2.6'
EXTENSION_VERSION = '1.0.0'
MAX_METADATA = 4 * 1024**2
MAX_SEGMENTS = 4096
_KEY = re.compile(r'[A-Za-z_][A-Za-z_0-9]*:[A-Za-z_][A-Za-z_0-9]*\Z')
_VERSION = re.compile(r'[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}\Z')
_SHA512 = re.compile(r'[a-fA-F0-9]{128}\Z')
_UTC = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\Z')


class MissingSampleRate(ValueError):
    """A conforming recording without a declared sample clock."""


@dataclass(frozen=True, slots=True)
class Capture:
    offset: int
    context: ExperimentalContext
    first_index: int
    discontinuity: str
    lost_before: int | None


@dataclass(frozen=True, slots=True)
class SigmfIndex:
    document_json: str
    encoding: IQEncoding
    count: int
    offset: int
    captures: tuple[Capture, ...]
    declared_hash: str | None

    @property
    def document(self):
        return json.loads(self.document_json)


def _fields(document):
    if not isinstance(document, dict) or any(not isinstance(key, str) or not _KEY.fullmatch(key) for key in document):
        raise ValueError('SigMF requiere campos de la forma espacio:nombre.')
    return document


def _integer(value, label, *, minimum=0, maximum=MAX_INDEX):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f'{label} está fuera del intervalo de índices de SigMF.')
    return value


def _extension(global_fields):
    extensions = global_fields.get('core:extensions', [])
    if not isinstance(extensions, list) or len(extensions) > 256:
        raise ValueError('La declaración de extensiones SigMF es inválida.')
    names = set()
    recognized = False
    for extension in extensions:
        if (not isinstance(extension, dict) or not isinstance(extension.get('name'), str)
                or not isinstance(extension.get('version'), str) or type(extension.get('optional')) is not bool):
            raise ValueError('Cada extensión SigMF necesita nombre, versión y obligatoriedad.')
        name = extension['name']
        if name in names:
            raise ValueError('SigMF contiene una extensión repetida.')
        names.add(name)
        compatible = name == 'signallab' and extension['version'] == EXTENSION_VERSION
        if not compatible and not extension['optional']:
            raise ValueError(f'La extensión SigMF obligatoria {name} no está disponible.')
        recognized |= compatible
    return recognized


def _capture(row, file_offset, sample_rate, encoding, previous, global_fields, extension):
    fields = _fields(row)
    if 'core:header_bytes' in fields:
        raise ValueError('Se admiten datasets SigMF conformes, sin cabeceras entre muestras.')
    position = _integer(fields.get('core:sample_start'), 'Inicio de captura', minimum=file_offset)
    offset = position - file_offset
    center = fields.get('core:frequency')
    if center is not None:
        center = _finite(center, 'Frecuencia central SigMF')
    timestamp = fields.get('core:datetime')
    if timestamp is not None and (not isinstance(timestamp, str) or not _UTC.fullmatch(timestamp)):
        raise ValueError('La marca SigMF debe ser ISO 8601 en UTC con Z.')
    first = _integer(fields.get('core:global_index', position), 'Índice original')
    if extension:
        first = _index(fields.get('signallab:first_index', first), 'Inicio científico')
    representation = 'iq' if encoding.complex else 'real'
    device = global_fields.get('core:hw', 'recorded')
    units = global_fields.get('signallab:amplitude_units', encoding.default_units) if extension else encoding.default_units
    clock = ExperimentalClock(sample_rate, first, source='recorded', timestamp_utc=timestamp)
    basis = 'sample_clock'
    discontinuity = 'continuous'
    lost = 0
    if previous is not None:
        # A new SigMF capture can change clock anchor, RF center or source settings.
        delta = first - (previous.first_index + offset - previous.offset)
        discontinuity = 'restart'
        lost = delta if delta >= 0 else None
    if extension and 'signallab:context' in fields:
        supplied = ExperimentalContext.from_document(fields['signallab:context'])
        if supplied.clock.sample_rate_hz != sample_rate or supplied.center_hz != center or supplied.representation != representation:
            raise ValueError('El contexto SignalLab contradice Fs, representación o frecuencia central de SigMF.')
        context = replace(supplied, sample_format=encoding.datatype, scale=encoding.scale)
    else:
        if lost is None:
            basis = 'observed'
        context = ExperimentalContext(clock, representation, center_hz=center, device=device, amplitude_units=units,
                                      sample_format=encoding.datatype, scale=encoding.scale, index_basis=basis,
                                      configuration_json=_json_document({'sigmf_capture_index': position}))
    if extension:
        discontinuity = fields.get('signallab:discontinuity', discontinuity)
        lost = fields.get('signallab:lost_before', lost)
    if (discontinuity not in ('continuous', 'gap', 'restart') or lost is not None and (type(lost) is not int or not 0 <= lost <= MAX_INDEX)
            or discontinuity == 'continuous' and lost != 0 or discontinuity == 'gap' and lost == 0):
        raise ValueError('La discontinuidad declarada en SigMF es incoherente.')
    return Capture(offset, context, first, discontinuity, lost)


def validate_metadata(document, data_bytes, *, rate_override=None):
    if not isinstance(document, dict) or set(document) != {'global', 'captures', 'annotations'}:
        raise ValueError('SigMF requiere las secciones global, captures y annotations.')
    global_fields = _fields(document['global'])
    version = global_fields.get('core:version')
    if not isinstance(version, str) or not _VERSION.fullmatch(version) or int(version.split('.')[0]) != 1:
        raise ValueError('La versión de SigMF no es compatible.')
    if (_integer(global_fields.get('core:num_channels', 1), 'Cantidad de canales', minimum=1) != 1 or
            any(key in global_fields for key in ('core:dataset', 'core:trailing_bytes')) or global_fields.get('core:metadata_only', False)):
        raise ValueError('Se admite un canal de un dataset SigMF conforme y con muestras disponibles.')
    extension = _extension(global_fields)
    encoding = IQEncoding(global_fields.get('core:datatype'),
                          global_fields.get('signallab:scale', 1.) if extension else 1.,
                          global_fields.get('signallab:code_offset', 0.) if extension else 0.)
    if type(data_bytes) is not int or data_bytes < encoding.frame_bytes or data_bytes % encoding.frame_bytes:
        raise ValueError('El tamaño del dataset SigMF no es un número entero de muestras completas.')
    count = data_bytes//encoding.frame_bytes
    file_offset = _integer(global_fields.get('core:offset', 0), 'Índice inicial del dataset')
    last = _integer(file_offset+count-1, 'Último índice del dataset')
    declared_rate = global_fields.get('core:sample_rate')
    if rate_override is not None:
        rate_override = _finite(rate_override, 'Fs indicada', positive=True)
    if rate_override is not None and declared_rate is not None and rate_override != declared_rate:
        raise ValueError('El reloj indicado contradice la tasa de muestreo de SigMF.')
    if declared_rate is None and rate_override is None:
        raise MissingSampleRate('El archivo SigMF no declara Fs. Ingresá la tasa medida o indicada por la fuente.')
    sample_rate = _finite(rate_override if declared_rate is None else declared_rate, 'Fs de SigMF', positive=True)
    if sample_rate > 1e12:
        raise ValueError('La tasa de muestreo excede el rango de SigMF.')

    captures = document['captures']
    if not isinstance(captures, list) or len(captures) > MAX_SEGMENTS:
        raise ValueError('La lista de capturas SigMF es inválida o excede el límite.')
    segments = []
    if not captures or _fields(captures[0]).get('core:sample_start') != file_offset:
        segments.append(_capture({'core:sample_start': file_offset}, file_offset, sample_rate, encoding, None, global_fields, extension))
    for entry in captures:
        capture = _capture(entry, file_offset, sample_rate, encoding, segments[-1] if segments else None, global_fields, extension)
        if capture.offset >= count or segments and capture.offset <= segments[-1].offset:
            raise ValueError('Los inicios de captura deben ser crecientes y estar dentro del dataset.')
        segments.append(capture)
    for i, capture in enumerate(segments):
        end = segments[i+1].offset if i+1 < len(segments) else count
        capture.context.clock.validate(capture.first_index, end-capture.offset)
        if capture.lost_before is None:
            clock = capture.context.clock
            if (capture.context.index_basis != 'observed' or clock.anchor_time_s is not None and
                    (capture.discontinuity != 'restart' or clock.anchor_index != capture.first_index)):
                raise ValueError('Una pérdida de tamaño desconocido requiere iniciar un reloj coherente.')
        if i and capture.discontinuity != 'restart':
            previous = segments[i-1]
            if (previous.context != capture.context or capture.lost_before is None or
                    capture.first_index-previous.first_index != capture.offset-previous.offset+capture.lost_before):
                raise ValueError('Los índices originales no coinciden con la continuidad declarada.')

    annotations = document['annotations']
    if not isinstance(annotations, list) or len(annotations) > MAX_SEGMENTS:
        raise ValueError('La lista de anotaciones SigMF es inválida o excede el límite.')
    start = file_offset
    for entry in annotations:
        fields = _fields(entry)
        start = _integer(fields.get('core:sample_start'), 'Índice de anotación', minimum=start, maximum=last)
        if 'core:sample_count' in fields:
            _integer(fields['core:sample_count'], 'Longitud de anotación', minimum=1, maximum=last-start+1)
    digest = global_fields.get('core:sha512')
    if digest is not None and (not isinstance(digest, str) or not _SHA512.fullmatch(digest)):
        raise ValueError('La huella SHA-512 declarada no tiene un formato válido.')
    try:
        snapshot = json.dumps(document, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError, RecursionError) as error:
        raise ValueError('La metadata SigMF debe contener valores JSON finitos.') from error
    if len(snapshot.encode('utf-8')) > MAX_METADATA:
        raise ValueError('Los metadatos SigMF exceden el tamaño permitido.')
    return SigmfIndex(snapshot, encoding, count, file_offset, tuple(segments), digest.lower() if digest is not None else None)


def capture_document(block, start):
    clock = block.context.clock
    entry = {'core:sample_start': start, 'signallab:first_index': block.first_index,
             'signallab:context': block.context.document(), 'signallab:discontinuity': block.discontinuity,
             'signallab:lost_before': block.lost_before}
    if block.first_index >= 0:
        entry['core:global_index'] = block.first_index
    if block.context.center_hz is not None:
        entry['core:frequency'] = block.context.center_hz
    if clock.timestamp_utc is not None and clock.anchor_index == block.first_index:
        stamp = datetime.fromisoformat(clock.timestamp_utc)
        entry['core:datetime'] = stamp.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')
    return entry
