"""VISA wire operations shared by the application adapter and external host."""

from contextlib import contextmanager
from importlib import import_module
import re


ID_QUERY = '*IDN?'
SETUP_QUERIES = ('HEADER?', 'ACQUIRE:STATE?', 'DATA:SOURCE?')
PREAMBLE_QUERIES = {
    'encoding': 'WFMOUTPRE:ENCDG?', 'representation': 'WFMOUTPRE:BN_FMT?',
    'byte_order': 'WFMOUTPRE:BYT_OR?', 'width': 'WFMOUTPRE:BYT_NR?',
    'point_format': 'WFMOUTPRE:PT_FMT?', 'count': 'WFMOUTPRE:NR_PT?',
    'origin': 'WFMOUTPRE:XZERO?', 'step': 'WFMOUTPRE:XINCR?',
    'x_units': 'WFMOUTPRE:XUNIT?', 'offset': 'WFMOUTPRE:YZERO?',
    'multiplier': 'WFMOUTPRE:YMULT?', 'y_units': 'WFMOUTPRE:YUNIT?',
}
WAVEFORM_QUERY = 'CURVE?'
SCOPE_QUERIES = (*SETUP_QUERIES, *PREAMBLE_QUERIES.values(), WAVEFORM_QUERY)
QUERIES = frozenset((ID_QUERY, *SCOPE_QUERIES))
READ_CHUNK = 64*1024

_USB = re.compile(r'USB[0-9]*::(?:0X[0-9A-F]+|[0-9]+)::(?:0X[0-9A-F]+|[0-9]+)::[A-Z0-9_.-]+(?:::[0-9]+)?::INSTR\Z', re.I | re.ASCII)
_SERIAL = re.compile(r'ASRL(?:[0-9]+|/dev/[A-Z0-9_.-]+)::INSTR\Z', re.I | re.ASCII)
_TCP = re.compile(r'TCPIP[0-9]*::([A-Z0-9][A-Z0-9_.-]*)(?:::(?:[A-Z0-9_.-]+))?::INSTR\Z', re.I | re.ASCII)
_SOCKET = re.compile(r'TCPIP[0-9]*::[A-Z0-9][A-Z0-9_.-]*::([0-9]{1,5})::SOCKET\Z', re.I | re.ASCII)


class InstrumentError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def visa_address(resource):
    if isinstance(resource, str) and 1 <= len(resource) <= 255:
        if _USB.fullmatch(resource) or _SERIAL.fullmatch(resource) or _TCP.fullmatch(resource):
            return resource
        if (socket := _SOCKET.fullmatch(resource)) and 1 <= int(socket[1]) <= 65535:
            return resource
    raise ValueError('Indicá un recurso VISA explícito USB, ASRL o TCPIP. No se admiten alias ni rutas de controladores.')


def load_api(loader=import_module):
    try:
        return loader('pyvisa')
    except ImportError as error:
        raise InstrumentError('missing_driver', 'Instalá PyVISA y un backend compatible para abrir instrumentación física.') from error


def visa_error(api, error):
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
def manager_session(backend, api):
    if backend not in ('ivi','py'):
        raise ValueError('Elegí un backend VISA IVI o PyVISA-py.')
    try:
        manager = api.ResourceManager('@'+backend)
    except (ImportError,OSError,ValueError) as error:
        raise InstrumentError('missing_driver',f'El backend VISA {backend!r} no está disponible.') from error
    try:
        yield manager
    finally:
        manager.close()


def discover(api, backend, checkpoint=lambda: None):
    with manager_session(backend,api) as manager:
        try:
            resources = manager.list_resources('?*')
        except api.errors.VisaIOError as error:
            if error.error_code != api.constants.StatusCode.error_resource_not_found:
                raise visa_error(api,error) from error
            resources = ()
        qualified = []
        for index,value in enumerate(resources):
            checkpoint()
            if index >= 4096:
                raise InstrumentError('resources','La búsqueda VISA excedió 4.096 recursos. Indicá el recurso completo.')
            try:
                qualified.append(visa_address(value))
            except ValueError:
                continue
        return tuple(dict.fromkeys(qualified))


def valid_timeout(timeout_ms):
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 30000:
        raise ValueError('El plazo VISA admite entre 1 y 30.000 ms.')
    return timeout_ms


class VisaTransport:
    simulated = False

    def __init__(self,api,instrument,address):
        self._api,self._instrument,self.endpoint=api,instrument,address
        self._reading_text=None

    def send(self,query,timeout_ms):
        if query not in QUERIES:
            raise InstrumentError('query_denied','La consulta VISA no pertenece al perfil de lectura.')
        resource=self._connected()
        with self._io():
            resource.timeout=valid_timeout(timeout_ms)
            written=resource.write_raw(query.encode('ascii')+b'\n')
            if written != len(query)+1:
                raise InstrumentError('incomplete','VISA no pudo enviar toda la consulta.')

    def read(self,size,timeout_ms,*,text=False):
        if type(size) is not int or not 1 <= size <= READ_CHUNK or type(text) is not bool:
            raise ValueError('La lectura VISA requiere un tamaño de bloque acotado.')
        resource=self._connected()
        with self._io():
            resource.timeout=valid_timeout(timeout_ms)
            if text != self._reading_text:
                resource.read_termination='\n' if text else None
                self._reading_text=text
            data,_=resource.visalib.read(resource.session,size)
            if len(data)>size:
                raise InstrumentError('response','El controlador excedió el tamaño de lectura solicitado.')
            return bytes(data)

    def _connected(self):
        if self._instrument is None:
            raise InstrumentError('disconnected','El canal VISA está cerrado.')
        return self._instrument

    @contextmanager
    def _io(self):
        api=self._api
        try:
            yield
        except (api.errors.VisaIOError,api.errors.InvalidSession) as error:
            raise visa_error(api,error) from error

    def close(self):
        resource,self._instrument=self._instrument,None
        if resource is not None:
            with self._io():
                resource.close()


@contextmanager
def open_native(api,address,backend,timeout_ms,checkpoint=lambda: None):
    address=visa_address(address)
    timeout_ms=valid_timeout(timeout_ms)
    with manager_session(backend,api) as manager:
        checkpoint()
        try:
            instrument=manager.open_resource(address,open_timeout=timeout_ms)
        except (api.errors.VisaIOError,api.errors.InvalidSession) as error:
            raise visa_error(api,error) from error
        transport=VisaTransport(api,instrument,address)
        try:
            with transport._io():
                if _SERIAL.fullmatch(address):
                    instrument.end_input=api.constants.SerialTermination.none
            checkpoint()
            yield transport
        finally:
            transport.close()
