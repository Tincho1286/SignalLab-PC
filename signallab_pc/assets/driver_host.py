"""External interpreter entry point. Native modules load only on explicit calls."""

from contextlib import ExitStack
import os
from pathlib import Path
import sys


if __package__:
    from .driver_wire import VERSION, DriverError, read_frame, write_frame
    from . import native_visa, native_rf
    from .native_soapy import NativeSoapy
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from driver_wire import VERSION, DriverError, read_frame, write_frame
    import native_visa
    import native_rf
    from native_soapy import NativeSoapy


class NativeHost:
    def __init__(self, visa_api=None, soapy_api=None):
        self.visa_api = visa_api
        self.visa = None
        self.resources = ExitStack()
        self.soapy = NativeSoapy(soapy_api)

    def _require_visa(self):
        if self.visa is None:
            raise DriverError('disconnected','El canal VISA está cerrado.')
        return self.visa

    def _api(self):
        if self.visa_api is None:
            self.visa_api = native_visa.load_api()
        return self.visa_api

    def dispatch(self, operation, args, binary):
        if operation.startswith('soapy_'):
            return self.soapy.dispatch(operation,args,binary)
        if binary:
            raise DriverError('protocol','Esta operación no admite datos binarios de entrada.')
        if operation == 'rf_ports' and not args:
            return native_rf.ports(), b''
        if operation == 'rf_scan' and args.keys() in ({'port', 'model', 'start', 'stop', 'points'},
                                                      {'port', 'model', 'start', 'stop', 'points', 'baud'}):
            return native_rf.scan(**args)
        if operation=='hello' and not args:
            return {'version':VERSION,'python':sys.version.split()[0]}, b''
        if operation=='visa_discover' and args.keys()=={'backend'}:
            return list(native_visa.discover(self._api(),args['backend'])), b''
        if operation=='visa_open' and args.keys()=={'resource','backend','timeout_ms'}:
            if self.visa is not None:
                raise DriverError('busy','Ya existe un recurso VISA abierto.')
            api=self._api()
            self.visa=self.resources.enter_context(native_visa.open_native(api,args['resource'],
                                                                         args['backend'],args['timeout_ms']))
            return {'backend':args['backend'],'pyvisa':str(getattr(api,'__version__','unknown'))[:128],
                    'python':sys.version.split()[0]},b''
        if operation=='visa_send' and args.keys()=={'query','timeout_ms'}:
            self._require_visa().send(args['query'],args['timeout_ms'])
            return None,b''
        if operation=='visa_read' and args.keys()=={'size','timeout_ms','text'}:
            return None,self._require_visa().read(args['size'],args['timeout_ms'],text=args['text'])
        if operation=='visa_close' and not args:
            self.visa=None
            self.resources.close()
            return None,b''
        if operation=='shutdown' and not args:
            self.close()
            return None,b''
        raise DriverError('protocol','La operación de controladores no está admitida.')

    def close(self):
        self.visa=None
        try:
            self.resources.close()
        finally:
            self.soapy.close()


def serve(source, destination, host=None):
    host=host or NativeHost()
    previous=0
    try:
        while True:
            try:
                frame,binary=read_frame(source)
            except EOFError:
                return
            if (frame.keys()!={'version','sequence','operation','arguments'} or type(frame['version']) is not int or frame['version']!=VERSION
                    or type(frame['sequence']) is not int or frame['sequence']!=previous+1 or not isinstance(frame['operation'],str)
                    or not isinstance(frame['arguments'],dict)):
                raise ValueError('Mensaje de controladores inválido.')
            sequence,operation=frame['sequence'],frame['operation']
            previous=sequence
            receipt={'version':VERSION,'sequence':sequence}
            try:
                result,data=host.dispatch(operation,frame['arguments'],binary)
                write_frame(destination,dict(receipt,ok=True,result=result),data)
            except (DriverError,native_visa.InstrumentError) as error:
                write_frame(destination,dict(receipt,ok=False,code=error.code,message=str(error)[:2048]))
            except (ValueError,TypeError,KeyError) as error:
                write_frame(destination,dict(receipt,ok=False,code='configuration',message=str(error)[:2048]))
            except Exception as error:
                write_frame(destination,dict(receipt,ok=False,code='driver',message=str(error)[:2048]))
            if operation=='shutdown':
                return
    finally:
        host.close()


class RfHost(NativeHost):
    """Limit the bundled process to serial discovery and explicit RF measurements."""

    def dispatch(self, operation, args, binary):
        if operation not in ('hello', 'rf_ports', 'rf_scan', 'shutdown'):
            raise DriverError('protocol', 'El proceso de instrumentos RF solo admite operaciones serie.')
        return super().dispatch(operation, args, binary)


def run_rf_host():
    """Use the redirected pipes even in a Windows GUI build with no console streams."""
    if sys.platform == 'win32' and sys.stdin is None:
        import ctypes
        import msvcrt

        get_handle = ctypes.windll.kernel32.GetStdHandle
        get_handle.restype = ctypes.c_void_p
        with ExitStack() as streams:
            source = streams.enter_context(os.fdopen(msvcrt.open_osfhandle(get_handle(-10), os.O_RDONLY), 'rb'))
            destination = streams.enter_context(os.fdopen(msvcrt.open_osfhandle(get_handle(-11), os.O_WRONLY), 'wb'))
            serve(source, destination, RfHost())
    else:
        serve(sys.stdin.buffer, sys.stdout.buffer, RfHost())
    return 0


if __name__=='__main__':
    # Preserve the private channel even when a native driver writes to stdout.
    protocol=os.fdopen(os.dup(sys.stdout.fileno()),'wb')
    os.dup2(sys.stderr.fileno(),sys.stdout.fileno())
    try:
        with protocol:
            serve(sys.stdin.buffer,protocol)
    except (OSError,ValueError):
        sys.exit(1)
