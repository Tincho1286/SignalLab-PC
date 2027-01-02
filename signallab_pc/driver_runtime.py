"""Bounded, cancellable execution in a separate native-driver interpreter."""

from concurrent.futures import Future, TimeoutError as FutureTimeout
import os
from pathlib import Path
from queue import Queue
import subprocess
import sys
from threading import Lock, Thread
from time import monotonic

from .assets.driver_wire import DriverError, MAX_BINARY, VERSION, read_frame, write_frame
from .execution import ExecutionContext
from .process_handoff import launch_independent


def sdr_runtime_python(root):
    return Path(root) / ('python.exe' if sys.platform == 'win32' else 'bin/python3.13')


def managed_sdr_root():
    if getattr(sys, 'frozen', False):
        root = Path(sys.executable).resolve().parent / 'sdr-runtime'
        if sdr_runtime_python(root).is_file():
            return root
    return None


def sdr_runtime_environment(root):
    root = Path(root).resolve()
    prefix = root / 'Library' if sys.platform == 'win32' else root
    env = {'SOAPY_SDR_ROOT': str(prefix), 'SOAPY_SDR_PLUGIN_PATH': '',
           'SIGNALLAB_MANAGED_SDR_RUNTIME': str(root)}
    if sys.platform == 'win32':
        system = Path(os.environ.get('SystemRoot',r'C:\Windows'))
        env['PATH'] = os.pathsep.join(map(str,(prefix/'bin',system/'System32',system)))
    else:
        env['LD_LIBRARY_PATH'] = str(prefix / 'lib')
        # The pinned Linux SoapySDR build reads CONDA_PREFIX for its install
        # root. The private runtime is relocated by the per-user installer.
        env['CONDA_PREFIX'] = str(root)
    return env


def driver_python(explicit=None):
    selected=explicit or os.environ.get('SIGNALLAB_DRIVER_PYTHON')
    if selected is None and not getattr(sys,'frozen',False):
        selected=sys.executable
    if selected is None:
        raise DriverError('missing_driver_runtime','Elegí el Python externo que tiene los controladores instalados.')
    path=Path(selected).expanduser()
    if not path.is_absolute() or not path.is_file():
        raise DriverError('configuration','El intérprete de controladores debe ser un archivo Python de instalación con ruta absoluta.')
    if getattr(sys,'frozen',False) and path.resolve()==Path(sys.executable).resolve():
        raise DriverError('configuration','Elegí un intérprete Python externo.')
    # Preserve venv symlinks: resolving the path can silently select the system Python.
    return str(path)


class DriverClient:
    def __init__(self, python=None, *, execution=None, script=None, bundled_rf=False):
        self.execution=execution or ExecutionContext()
        self.execution.checkpoint()
        executable = sys.executable if bundled_rf else driver_python(python)
        managed = None if bundled_rf else managed_sdr_root()
        environment=None
        cwd=None
        if managed is not None and Path(executable).resolve()==sdr_runtime_python(managed).resolve():
            environment=sdr_runtime_environment(managed)
            cwd=managed
        worker=Path(script) if script is not None else Path(__file__).with_name('assets')/'driver_host.py'
        frozen_rf = bundled_rf and getattr(sys, 'frozen', False)
        command = [executable, '--rf-host'] if frozen_rf else [executable, '-I', '-B', str(worker.absolute())]
        self.lock=Lock()
        self.queue=Queue(maxsize=1)
        self.sequence=0
        self.closed=False
        try:
            # The frozen child shares the parent's one-file extraction until the client closes.
            options = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if frozen_rf:
                self.process = subprocess.Popen(command, **options)
            else:
                self.process = launch_independent(command, extra_environment=environment, cwd=cwd, **options)
        except OSError as error:
            raise DriverError('missing_driver_runtime','No se pudo iniciar el Python de controladores: '+str(error)) from error
        self.thread=Thread(target=self._exchange,name='SignalLab native driver channel',daemon=True)
        self.thread.start()
        try:
            hello,binary=self.call('hello',timeout_ms=6000)
            if (binary or not isinstance(hello,dict) or set(hello)!={'version','python'}
                    or type(hello.get('version')) is not int or hello['version']!=VERSION
                    or not isinstance(hello['python'],str) or not 1<=len(hello['python'])<=128):
                raise DriverError('protocol','El proceso de controladores usa otro protocolo.')
            self.runtime_version=hello.get('python')
        except BaseException as error:
            self._stop(allow_exit=isinstance(error,DriverError) and error.code=='protocol')
            raise

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()

    def _exchange(self):
        while True:
            task=self.queue.get()
            if task is None:
                return
            request,binary,response=task
            try:
                write_frame(self.process.stdin,request,binary)
                response.set_result(read_frame(self.process.stdout))
            except Exception as error:
                response.set_exception(error)
                return

    def call(self, operation, arguments=None, *, payload=b'', timeout_ms=3000, cleanup=False):
        if type(timeout_ms) is not int or not 1 <= timeout_ms <= 30000:
            raise ValueError('El plazo de una llamada al controlador admite entre 1 y 30.000 ms.')
        if (not isinstance(operation,str) or not 1<=len(operation)<=128
                or arguments is not None and not isinstance(arguments,dict)
                or not isinstance(payload,(bytes,bytearray,memoryview)) or memoryview(payload).nbytes>MAX_BINARY):
            raise ValueError('La operación, argumentos o carga del controlador son inválidos.')
        # Freeze mutable buffers before handing them to the channel thread.
        payload=bytes(payload)
        if not self.lock.acquire(blocking=False):
            raise DriverError('busy','Ya hay una llamada al controlador en curso.')
        try:
            if not cleanup:self.execution.checkpoint()
            if self.closed or self.process.poll() is not None:
                raise DriverError('disconnected','El proceso de controladores terminó.')
            self.sequence+=1
            request=dict(version=VERSION,sequence=self.sequence,operation=operation,arguments=arguments or {})
            future=Future()
            self.queue.put_nowait((request,payload,future))
            deadline=monotonic()+timeout_ms/1000
            try:
                while True:
                    if not cleanup:self.execution.checkpoint()
                    remaining=deadline-monotonic()
                    if remaining<=0:
                        raise DriverError('timeout','Venció el plazo del controlador aislado. Se cerró su proceso.')
                    try:
                        reply,binary=future.result(timeout=min(.05,remaining))
                        break
                    except FutureTimeout as error:
                        # A completed exchange can itself raise TimeoutError.
                        # Distinguish it from a wait that expired just as the reply arrived.
                        if future.done() and future.exception() is error:
                            raise
                        continue
                if not cleanup:self.execution.checkpoint()
                if (type(reply.get('version')) is not int or reply['version']!=VERSION
                        or type(reply.get('sequence')) is not int or reply['sequence']!=self.sequence
                        or type(reply.get('ok')) is not bool):
                    raise DriverError('protocol','Respuesta del controlador incompatible.')
                fields={'version','sequence','ok'}
                if reply['ok']:
                    if reply.keys()!=fields|{'result'}:
                        raise DriverError('protocol','Respuesta correcta sin un resultado explícito.')
                elif (binary or reply.keys()!=fields|{'code','message'}
                        or not isinstance(reply.get('code'),str) or not 1<=len(reply['code'])<=128
                        or not isinstance(reply.get('message'),str) or len(reply['message'])>2048):
                    raise DriverError('protocol','Respuesta de error del controlador inválida.')
            except BaseException as error:
                # A peer that sent a malformed reply may already be finalizing.
                # Never delay cancellation or an expired read deadline.
                self._stop(allow_exit=isinstance(error,DriverError) and error.code=='protocol')
                if isinstance(error,TimeoutError):
                    raise DriverError('timeout',str(error)) from error
                if isinstance(error,(EOFError,OSError,ValueError)):
                    raise DriverError('disconnected','Falló el canal del controlador aislado: '+str(error)) from error
                raise
            if not reply['ok']:
                raise DriverError(reply['code'],reply['message'])
            return reply.get('result'),binary
        finally:
            self.lock.release()

    def close(self):
        if self.closed:
            return
        acknowledged=False
        try:
            self.call('shutdown',timeout_ms=1000,cleanup=True)
            acknowledged=True
        except Exception:
            pass
        finally:
            self._stop(allow_exit=acknowledged)

    def _stop(self, *, allow_exit=False):
        if self.closed:
            return
        self.closed=True
        # The shutdown reply precedes the host's finally block and Python exit.
        if allow_exit:
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        if self.process.poll() is None:
            try:
                self.process.terminate()
            except OSError:
                if self.process.poll() is None:
                    raise
            try:
                self.process.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=1)
        if self.queue.empty():
            self.queue.put_nowait(None)
        self.thread.join(timeout=.5)
        if not self.thread.is_alive():
            self.process.stdin.close()
            self.process.stdout.close()
