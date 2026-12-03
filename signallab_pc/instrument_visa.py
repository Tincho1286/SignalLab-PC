"""Optional PyVISA transport for explicit USB, serial and TCP/IP resources."""

from contextlib import contextmanager
from importlib import import_module
import re
from time import monotonic

from .execution import ExecutionContext
from .instrument_scope import SCOPE_QUERIES
from .instrument_scpi import ID_QUERY, READ_CHUNK, InstrumentError
from .resources import ResourceLimitError


_QUERIES = frozenset((ID_QUERY, *SCOPE_QUERIES))
_USB = re.compile(r'USB[0-9]*::(?:0X[0-9A-F]+|[0-9]+)::(?:0X[0-9A-F]+|[0-9]+)::[A-Z0-9_.-]+(?:::[0-9]+)?::INSTR\Z', re.I | re.ASCII)
_SERIAL = re.compile(r'ASRL(?:[0-9]+|/dev/[A-Z0-9_.-]+)::INSTR\Z', re.I | re.ASCII)
_TCP = re.compile(r'TCPIP[0-9]*::([A-Z0-9][A-Z0-9_.-]*)(?:::(?:[A-Z0-9_.-]+))?::INSTR\Z', re.I | re.ASCII)
_SOCKET = re.compile(r'TCPIP[0-9]*::[A-Z0-9][A-Z0-9_.-]*::([0-9]{1,5})::SOCKET\Z', re.I | re.ASCII)


def visa_address(resource):
    if isinstance(resource, str) and 1 <= len(resource) <= 255:
        if _USB.fullmatch(resource) or _SERIAL.fullmatch(resource) or _TCP.fullmatch(resource):
            return resource
        if (socket := _SOCKET.fullmatch(resource)) and 1 <= int(socket[1]) <= 65535:
            return resource
    raise ValueError('Indicá un recurso VISA explícito USB, ASRL o TCPIP. No se admiten alias ni rutas de controladores.')


def _load_api():
    try:
        return import_module('pyvisa')
    except ImportError as error:
        raise InstrumentError('missing_driver', 'Instalá PyVISA y un backend compatible para abrir instrumentación física.') from error


def _visa_error(api, error):
    if isinstance(error, api.errors.InvalidSession):
        return InstrumentError('disconnected', 'El canal VISA está desconectado.')
    status = getattr(error, 'error_code', None)
    codes = api.constants.StatusCode
    if status == codes.error_timeout:
        return InstrumentError('timeout', 'La operación VISA agotó su plazo.')
    if status == codes.error_connection_lost:
        return InstrumentError('disconnected', 'El instrumento dejó de responder por VISA.')
    return InstrumentError('transport', f'Falló la comunicación VISA: {error}.')


@contextmanager
def _manager(backend, api):
    if backend not in ('ivi', 'py'):
        raise ValueError('Elegí un backend VISA IVI o PyVISA-py.')
    try:
        manager = api.ResourceManager('@'+backend)
    except (ImportError, OSError, ValueError) as error:
        raise InstrumentError('missing_driver', f'El backend VISA {backend!r} no está disponible.') from error
    try:
        yield manager
    finally:
        manager.close()


def discover_visa(*, backend='ivi', execution=None, api=None):
    """Explicit discovery. The list never opens a resource or sends queries."""
    ctx = execution or ExecutionContext()
    ctx.checkpoint()
    api = api if api is not None else _load_api()
    with _manager(backend, api) as manager:
        try:
            resources = manager.list_resources('?*')
        except api.errors.VisaIOError as error:
            if error.error_code != api.constants.StatusCode.error_resource_not_found:
                raise _visa_error(api, error) from error
            resources = ()
        qualified = []
        for index, value in enumerate(resources):
            ctx.checkpoint()
            if index >= 4096:
                raise ResourceLimitError('La búsqueda VISA excedió 4.096 recursos. Indicá el recurso completo.')
            try:
                qualified.append(visa_address(value))
            except ValueError:
                continue
        return tuple(dict.fromkeys(qualified))


class VisaTransport:
    simulated = False

    def __init__(self, api, instrument, address):
        self._api = api
        self._instrument = instrument
        self.endpoint = address
        self._reading_text = None

    def send(self, query, timeout_ms):
        if query not in _QUERIES:
            raise InstrumentError('query_denied', 'La consulta VISA no pertenece al perfil de lectura.')
        resource = self._connected()
        with self._io():
            resource.timeout = timeout_ms
            written = resource.write_raw(query.encode('ascii')+b'\n')
            if written != len(query)+1:
                raise InstrumentError('incomplete', 'VISA no pudo enviar toda la consulta.')

    def read(self, size, timeout_ms, *, text=False):
        if type(size) is not int or not 1 <= size <= READ_CHUNK:
            raise ValueError('La lectura VISA requiere un tamaño de bloque acotado.')
        resource = self._connected()
        with self._io():
            resource.timeout = timeout_ms
            if text != self._reading_text:
                resource.read_termination = '\n' if text else None
                self._reading_text = text
            # Exactly one native read per deadline check. A partial read is
            # handled by the message parser without resetting the timeout.
            data, _ = resource.visalib.read(resource.session, size)
            return bytes(data)

    def _connected(self):
        if self._instrument is None:
            raise InstrumentError('disconnected', 'El canal VISA está cerrado.')
        return self._instrument

    @contextmanager
    def _io(self):
        api = self._api
        try:
            yield
        except (api.errors.VisaIOError, api.errors.InvalidSession) as error:
            raise _visa_error(api, error) from error

    def close(self):
        resource, self._instrument = self._instrument, None
        if resource is not None:
            with self._io():
                resource.close()


@contextmanager
def open_visa(resource, *, backend='ivi', timeout_ms=3000, execution=None, api=None):
    address = visa_address(resource)
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 30000:
        raise ValueError('El plazo de conexión VISA admite entre 1 y 30.000 ms.')
    ctx = execution or ExecutionContext()
    ctx.checkpoint()
    api = api if api is not None else _load_api()
    with _manager(backend, api) as manager:
        ctx.checkpoint()
        if ctx.deadline is not None:
            timeout_ms = min(timeout_ms, max(1, int((ctx.deadline-monotonic())*1000)))
        try:
            instrument = manager.open_resource(address, open_timeout=timeout_ms)
        except (api.errors.VisaIOError, api.errors.InvalidSession) as error:
            raise _visa_error(api, error) from error
        transport = VisaTransport(api, instrument, address)
        try:
            with transport._io():
                if _SERIAL.fullmatch(address):
                    instrument.end_input = api.constants.SerialTermination.none
            ctx.checkpoint()
            yield transport
        finally:
            transport.close()
