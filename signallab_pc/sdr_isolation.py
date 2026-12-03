"""Use the established SoapySDR semantics over a bounded external RX channel."""

from dataclasses import replace
from functools import partial
from types import SimpleNamespace

import numpy as np

from .assets.native_soapy import CONSTANTS, QUERIES, SETTERS, RANGE_LISTS, validate_driver
from .driver_runtime import DriverClient, DriverError
from .execution import ExecutionContext
from .sdr_device import SdrError
from .sdr_soapy import SoapySdr, discover_soapy, _error


def _call(client,operation,arguments=None,*,timeout_ms=3000):
    try:
        return client.call(operation,arguments,timeout_ms=timeout_ms)
    except DriverError as error:
        if client.closed:
            raise SdrError('disconnected',str(error)) from error
        if error.code=='driver':
            raise _error('Falló el controlador aislado',error) from error
        raise SdrError(error.code,str(error)) from error


class RemoteRange:
    def __init__(self,values):
        if not isinstance(values,list) or len(values)!=3:
            raise SdrError('response','El controlador devolvió un rango inválido.')
        self.values=values

    def minimum(self):return self.values[0]
    def maximum(self):return self.values[1]
    def step(self):return self.values[2]


class _Factory:
    def __init__(self,binding):self.binding=binding

    def enumerate(self,settings):
        result,payload=_call(self.binding.client,'soapy_discover',{'driver':settings.get('driver')},timeout_ms=10000)
        if payload or not isinstance(result,list) or len(result)>4096 or any(not isinstance(item,dict) for item in result):
            raise SdrError('response','Inventario inválido del controlador SDR.')
        return result

    def __call__(self,address):
        result,payload=_call(self.binding.client,'soapy_open',{'address':address},timeout_ms=10000)
        if result is not None or payload:raise SdrError('response','El controlador devolvió una apertura inválida.')
        return _Device(self.binding.client)


class RemoteBinding:
    def __init__(self,client):
        self.client=client
        result,payload=_call(client,'soapy_info',timeout_ms=10000)
        if (payload or not isinstance(result,dict) or not isinstance(result.get('version'),str)
                or not isinstance(result.get('constants'),dict) or set(result['constants'])!=set(CONSTANTS)
                or any(type(value) is not int for value in result['constants'].values())):
            raise SdrError('response','La identificación de SoapySDR es inválida.')
        self.version=result['version']
        for key,value in result['constants'].items():setattr(self,key,value)
        self.Device=_Factory(self)
        self.driver_info=dict(python=client.runtime_version,soapy=self.version,isolated=True)

    def getLibVersion(self):return self.version


_METHODS=QUERIES+SETTERS+('getNumChannels','hasHardwareTime','setupStream','getStreamMTU',
                        'activateStream','deactivateStream','closeStream')


class _Device:
    def __init__(self,client):self.client=client

    def __getattr__(self,method):
        if method not in _METHODS:raise AttributeError(method)
        return partial(self._method,method)

    def _method(self,method,*args):
        if self.client.closed:
            if method=='deactivateStream':return 0
            if method=='closeStream':return None
        result,payload=_call(self.client,'soapy_call',{'method':method,'arguments':list(args)})
        if payload:raise SdrError('response','La consulta devolvió datos binarios inesperados.')
        if method in RANGE_LISTS:return [RemoteRange(item) for item in result]
        if method=='getGainRange':return RemoteRange(result)
        return result

    def readStream(self,stream,buffers,count,timeoutUs):
        if stream!='rx' or len(buffers)!=1 or len(buffers[0])!=count:
            raise ValueError('El transporte aislado admite un buffer RX.')
        # The native timeout is unchanged. Allow bounded IPC overhead separately.
        result,payload=_call(self.client,'soapy_read',{'samples':count,'timeout_us':timeoutUs},
                             timeout_ms=max(1,(timeoutUs+999)//1000)+250)
        if (not isinstance(result,dict) or result.keys()!={'ret','flags','timeNs'}
                or type(result['ret']) is not int or type(result['flags']) is not int
                or result['timeNs'] is not None and type(result['timeNs']) is not int
                or result['ret']>count or len(payload)!=max(0,result['ret'])*8):
            raise SdrError('response','El controlador devolvió un bloque RX inválido.')
        if result['ret']>0:
            buffers[0][:result['ret']]=np.frombuffer(payload,dtype='<c8')
        return SimpleNamespace(**result)


def discover_isolated_soapy(driver=None,*,python=None,execution=None):
    validate_driver(driver)
    try:
        with DriverClient(python,execution=execution) as client:
            return discover_soapy(driver,binding=RemoteBinding(client))
    except DriverError as error:
        raise SdrError(error.code,str(error)) from error


class IsolatedSoapySdr(SoapySdr):
    def __init__(self,descriptor,*,python=None,execution=None):
        super().__init__(descriptor)
        self.python=python
        self.execution=execution or ExecutionContext()
        self.client=None

    def bind_acquisition(self,execution,abort):
        self.execution=replace(execution,cancel=abort)

    def open(self):
        if self._device is not None:raise SdrError('busy','El dispositivo ya se encuentra abierto.')
        self._close_client()
        try:
            self.client=DriverClient(self.python,execution=self.execution)
            self._api=RemoteBinding(self.client)
            super().open()
        except DriverError as error:
            self._close_client()
            raise SdrError(error.code,str(error)) from error
        except BaseException:
            self._close_client()
            raise

    def _close_client(self):
        client,self.client=self.client,None
        if client is not None:client.close()

    def close(self):
        try:
            super().close()
        finally:
            self._close_client()

    def transmit_burst(self,*args,**kwargs):
        raise SdrError('unsupported','Este perfil aislado está dedicado a recepción.')
