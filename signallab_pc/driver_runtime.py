"""Bounded, cancellable execution in a separate native-driver interpreter."""

from concurrent.futures import Future, TimeoutError as FutureTimeout
import os
from pathlib import Path
from queue import Queue
import subprocess
import sys
from threading import Lock, Thread
from time import monotonic

from .assets.driver_wire import DriverError, VERSION, read_frame, write_frame
from .execution import ExecutionContext
from .process_handoff import launch_independent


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
    def __init__(self, python=None, *, execution=None, script=None):
        self.execution=execution or ExecutionContext()
        self.execution.checkpoint()
        executable=driver_python(python)
        worker=Path(script) if script is not None else Path(__file__).with_name('assets')/'driver_host.py'
        self.lock=Lock()
        self.queue=Queue(maxsize=1)
        self.sequence=0
        self.closed=False
        try:
            self.process=launch_independent([executable,'-I','-B',str(worker.absolute())],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except OSError as error:
            raise DriverError('missing_driver_runtime','No se pudo iniciar el Python de controladores: '+str(error)) from error
        self.thread=Thread(target=self._exchange,name='SignalLab native driver channel',daemon=True)
        self.thread.start()
        try:
            hello,binary=self.call('hello',timeout_ms=6000)
            if binary or not isinstance(hello,dict) or hello.get('version')!=VERSION:
                raise DriverError('protocol','El proceso de controladores usa otro protocolo.')
            self.runtime_version=hello.get('python')
        except BaseException:
            self._stop()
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
                    except FutureTimeout:
                        continue
                if not cleanup:self.execution.checkpoint()
                if (reply.get('version')!=VERSION or reply.get('sequence')!=self.sequence
                        or type(reply.get('ok')) is not bool):
                    raise DriverError('protocol','Respuesta del controlador incompatible.')
            except BaseException as error:
                self._stop()
                if isinstance(error,TimeoutError):
                    raise DriverError('timeout',str(error)) from error
                if isinstance(error,(EOFError,OSError,ValueError)):
                    raise DriverError('disconnected','Falló el canal del controlador aislado: '+str(error)) from error
                raise
            if not reply['ok']:
                raise DriverError(str(reply.get('code','driver')),str(reply.get('message','Falló el controlador.')))
            return reply.get('result'),binary
        finally:
            self.lock.release()

    def close(self):
        if self.closed:
            return
        try:
            self.call('shutdown',timeout_ms=1000,cleanup=True)
        except Exception:
            pass
        finally:
            self._stop()

    def _stop(self):
        if self.closed:
            return
        self.closed=True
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
