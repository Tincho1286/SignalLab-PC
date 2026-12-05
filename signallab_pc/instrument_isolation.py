"""Read-only instrument traffic through the isolated driver runtime."""

from contextlib import contextmanager

from .assets.native_visa import InstrumentError, QUERIES, READ_CHUNK, visa_address, valid_timeout
from .driver_runtime import DriverClient, DriverError
from .resources import ResourceLimitError


def _call(client, command, arguments=None, *, timeout_ms=3000):
    try:
        return client.call(command,arguments,timeout_ms=timeout_ms)
    except DriverError as error:
        if error.code=='resources':
            raise ResourceLimitError(str(error)) from error
        raise InstrumentError(error.code,str(error)) from error


@contextmanager
def _client(python, execution):
    try:
        with DriverClient(python,execution=execution) as client:
            yield client
    except DriverError as error:
        raise InstrumentError(error.code,str(error)) from error


def discover_isolated_visa(*, backend='ivi', python=None, execution=None):
    if backend not in ('ivi','py'):
        raise ValueError('Elegí un backend VISA conocido.')
    with _client(python,execution) as client:
        result,payload=_call(client,'visa_discover',{'backend':backend},timeout_ms=10000)
        if payload or not isinstance(result,list) or len(result)>4096:
            raise InstrumentError('response','El controlador devolvió un inventario VISA inválido.')
        try:return tuple(dict.fromkeys(visa_address(address) for address in result))
        except ValueError as error:raise InstrumentError('response','Dirección inválida en el inventario VISA.') from error


class IsolatedVisa:
    simulated=False

    def __init__(self, client, endpoint, driver_info):
        self.client,self.endpoint=client,endpoint
        self.driver_info=driver_info
        self.closed=False

    def send(self,query,timeout_ms):
        if query not in QUERIES:
            raise InstrumentError('query_denied','La consulta VISA no pertenece al perfil de lectura.')
        self._require_open()
        result,payload=_call(self.client,'visa_send',{'query':query,'timeout_ms':timeout_ms},timeout_ms=valid_timeout(timeout_ms))
        if result is not None or payload:
            raise InstrumentError('response','El controlador VISA devolvió una confirmación inválida.')

    def read(self,size,timeout_ms,*,text=False):
        self._require_open()
        if type(size) is not int or not 1<=size<=READ_CHUNK or type(text) is not bool:
            raise ValueError('La lectura VISA requiere un tamaño de bloque acotado.')
        result,payload=_call(self.client,'visa_read',{'size':size,'timeout_ms':timeout_ms,'text':text},timeout_ms=valid_timeout(timeout_ms))
        if result is not None or not isinstance(payload,bytes) or len(payload)>size:
            raise InstrumentError('response','El controlador VISA devolvió una lectura inválida.')
        return payload

    def _require_open(self):
        if self.closed or self.client.closed:
            raise InstrumentError('disconnected','El canal VISA está cerrado.')

    def close(self):
        if not self.closed:
            self.closed=True
            if not self.client.closed:
                _call(self.client,'visa_close',timeout_ms=1000)


@contextmanager
def open_isolated_visa(resource, *, backend='ivi', timeout_ms=3000, python=None, execution=None):
    address=visa_address(resource)
    if backend not in ('ivi','py'):
        raise ValueError('Elegí un backend VISA conocido.')
    with _client(python,execution) as client:
        result,payload=_call(client,'visa_open',{'resource':address,'backend':backend,'timeout_ms':timeout_ms},
                             timeout_ms=valid_timeout(timeout_ms))
        if (payload or not isinstance(result,dict) or result.keys()!={'backend','python','pyvisa'}
                or result['backend']!=backend or any(not isinstance(value,str) or not 1<=len(value)<=128 for value in result.values())):
            raise InstrumentError('response','La identificación del controlador VISA es inválida.')
        transport=IsolatedVisa(client,address,dict(result,isolated=True))
        failure=None
        try:
            yield transport
        except BaseException as error:
            failure=error
            raise
        finally:
            try:transport.close()
            except Exception as error:
                if failure is None:raise
                failure.add_note('No se pudo confirmar el cierre VISA: '+str(error))
