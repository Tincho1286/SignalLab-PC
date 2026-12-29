"""Bounded, read-only SCPI transactions for explicit instrument profiles."""

from dataclasses import dataclass
import re
from time import monotonic
from typing import Protocol

from .execution import ExecutionContext
from .resources import ResourceLimitError
from .assets.native_visa import InstrumentError, ID_QUERY, READ_CHUNK


MAX_TEXT_BYTES = 4096
MAX_BLOCK_BYTES = 8*1024**2
QUERY = re.compile(r'(?:\*[A-Z][A-Z0-9]*|:?[A-Z][A-Z0-9_]*(?::[A-Z][A-Z0-9_]*)*)\?\Z')


@dataclass(frozen=True, slots=True)
class InstrumentIdentity:
    manufacturer: str
    model: str
    serial: str
    firmware: str

    @classmethod
    def parse(cls, response):
        parts = [part.strip() for part in response.split(',')]
        if len(parts) != 4 or not parts[0] or not parts[1] or any(len(part) > 128 for part in parts):
            raise InstrumentError('response', 'La identificación SCPI requiere fabricante, modelo, serie y firmware.')
        return cls(*parts)


class MessageTransport(Protocol):
    """One already opened message channel. Implementations may return short reads."""
    endpoint: str
    simulated: bool

    def send(self, query: str, timeout_ms: int) -> None:
        raise NotImplementedError('El transporte debe implementar el envío de consultas.')

    def read(self, size: int, timeout_ms: int, *, text=False) -> bytes:
        raise NotImplementedError('El transporte debe implementar la lectura de respuestas.')

    def close(self) -> None:
        raise NotImplementedError('El transporte debe implementar el cierre de la conexión.')


class ReadOnlyScpi:
    """Only exact, profile-owned queries can reach the instrument.

    A transport failure or malformed frame retires the connection because an
    unread payload might otherwise be mistaken for the next reply.
    """
    def __init__(self, transport: MessageTransport, queries, *, timeout_ms=3000, execution=None):
        if type(timeout_ms) is not int or not 1 <= timeout_ms <= 30000:
            raise ValueError('El plazo de instrumentación admite entre 1 y 30.000 ms.')
        self._transport = transport
        self._allowed = frozenset(queries) | {ID_QUERY}
        if any(not isinstance(query, str) or QUERY.fullmatch(query) is None for query in self._allowed):
            raise ValueError('El perfil requiere consultas SCPI simples y explícitas.')
        self.timeout_ms = timeout_ms
        self.execution = execution or ExecutionContext()
        self._closed = False

    @property
    def endpoint(self):
        return self._transport.endpoint

    @property
    def simulated(self):
        return self._transport.simulated

    @property
    def driver_info(self):
        return getattr(self._transport,'driver_info',None)

    def __enter__(self):
        return self

    def __exit__(self, kind, error, trace):
        try:
            self.close()
        except Exception as cleanup:
            if error is None:
                raise
            error.add_note(f'Además, no se pudo cerrar el transporte: {cleanup}')

    def close(self):
        if not self._closed:
            self._closed = True
            self._transport.close()

    def _transaction(self, query, consume):
        if not isinstance(query, str) or query not in self._allowed:
            raise InstrumentError('query_denied', 'La consulta no pertenece al perfil de lectura.')
        if self._closed:
            raise InstrumentError('disconnected', 'La conexión de lectura está cerrada.')
        deadline = monotonic()+self.timeout_ms/1000
        if self.execution.deadline is not None:
            deadline = min(deadline, self.execution.deadline)

        def remaining():
            self.execution.checkpoint()
            period = deadline-monotonic()
            if period <= 0:
                raise TimeoutError('Venció el plazo de la consulta SCPI.')
            return min(self.timeout_ms, max(1, int(period*1000)))

        def read(size, *, text=False):
            result = self._transport.read(size, remaining(), text=text)
            if not isinstance(result, bytes) or not 0 < len(result) <= size:
                raise InstrumentError('incomplete', 'El instrumento entregó una respuesta incompleta o inválida.')
            return result

        try:
            self._transport.send(query, remaining())
            value = consume(read)
            remaining()
            return value
        except BaseException as error:
            try:
                self.close()
            except Exception as cleanup:
                error.add_note(f'Además, no se pudo cerrar el transporte: {cleanup}')
            if isinstance(error, TimeoutError):
                raise InstrumentError('timeout', str(error)) from error
            if isinstance(error, OSError):
                raise InstrumentError('transport', str(error)) from error
            raise

    def text(self, query):
        def consume(read):
            data = bytearray()
            while len(data) <= MAX_TEXT_BYTES:
                piece = read(MAX_TEXT_BYTES+1-len(data), text=True)
                data.extend(piece)
                if b'\n' in piece:
                    return _text_reply(bytes(data))
            raise ResourceLimitError('La respuesta de texto excede el límite SCPI.')

        return self._transaction(query, consume)

    def identify(self):
        return InstrumentIdentity.parse(self.text(ID_QUERY))

    def block(self, query, *, max_bytes=MAX_BLOCK_BYTES, expected_bytes=None):
        if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_BLOCK_BYTES:
            raise ValueError('El perfil requiere un límite binario entre 1 byte y 8 MiB.')
        if expected_bytes is not None and (type(expected_bytes) is not int or not 1 <= expected_bytes <= max_bytes):
            raise ValueError('La longitud binaria esperada excede el límite seleccionado.')
        return self._transaction(query, lambda read: _definite_block(read, max_bytes, expected_bytes, self.execution))


def _text_reply(data):
    if not data.endswith(b'\n') or b'\n' in data[:-1]:
        raise InstrumentError('response', 'Se esperaba una sola línea de respuesta SCPI.')
    data = data.removesuffix(b'\n').removesuffix(b'\r')
    if not data or any(byte < 32 or byte > 126 for byte in data):
        raise InstrumentError('response', 'El instrumento devolvió texto fuera del formato ASCII del perfil.')
    reply = data.decode('ascii').strip()
    if not reply:
        raise InstrumentError('response', 'El instrumento devolvió una línea vacía.')
    return reply


def _read_exact(read, size):
    data = bytearray(size)
    view = memoryview(data)
    position = 0
    while position < size:
        piece = read(min(READ_CHUNK, size-position))
        view[position:position+len(piece)] = piece
        position += len(piece)
    return data


def _definite_block(read, max_bytes, expected, execution):
    marker, digits = _read_exact(read, 2)
    if marker != ord('#') or not ord('1') <= digits <= ord('9'):
        raise InstrumentError('response', 'Se requiere un bloque IEEE 488.2 de longitud definida.')
    length = _read_exact(read, digits-ord('0'))
    if not length.isdigit() or not int(length):
        raise InstrumentError('response', 'La cabecera del bloque no especifica un tamaño positivo.')
    size = int(length)
    if size > max_bytes:
        raise ResourceLimitError('El bloque anunciado por el instrumento excede el presupuesto de captura.')
    if expected is not None and size != expected:
        raise InstrumentError('incomplete', 'La longitud del bloque no coincide con los puntos informados.')
    with execution.reserve(size*2):
        data = _read_exact(read, size)
        ending = _read_exact(read, 1)
        if ending == b'\r':
            ending = _read_exact(read, 1)
        if ending != b'\n':
            raise InstrumentError('response', 'La traza binaria no termina con el delimitador previsto.')
        return data
