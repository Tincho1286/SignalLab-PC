"""Use SoapySDR over a bounded external channel with scoped TX authorization."""

from contextlib import contextmanager
from dataclasses import asdict, replace
from math import ceil,isfinite
from functools import partial
from types import SimpleNamespace
from uuid import uuid4

import numpy as np

from .assets.native_soapy import CONSTANTS, QUERIES, SETTERS, RANGE_LISTS, MAX_SAMPLES, validate_driver, _address
from .assets.native_pluto import MAX_RX_DMA_SAMPLES, RX_RING_SLOTS
from .driver_runtime import DriverClient, DriverError, managed_sdr_root, sdr_runtime_python
from .execution import ExecutionContext
from .sdr_device import SdrError,SettingRange
from .sdr_soapy import SoapySdr, discover_soapy, _error


def _call(client,operation,arguments=None,*,timeout_ms=3000,payload=b'',cleanup=False):
    try:
        return client.call(operation,arguments,timeout_ms=timeout_ms,payload=payload,cleanup=cleanup)
    except DriverError as error:
        if client.closed and error.code not in ('timeout','protocol'):
            raise SdrError('disconnected',str(error)) from error
        if error.code=='driver':
            raise _error('Falló el controlador aislado',error) from error
        raise SdrError(error.code,str(error)) from error


class RemoteRange:
    def __init__(self,values):
        if not isinstance(values,list) or len(values)!=3:
            raise SdrError('response','El controlador devolvió un rango inválido.')
        try:
            bounds=SettingRange(*values)
        except (ValueError,TypeError,OverflowError) as error:
            raise SdrError('response','El controlador devolvió un rango inválido.') from error
        self.values=(bounds.minimum,bounds.maximum,bounds.step)

    def minimum(self):return self.values[0]
    def maximum(self):return self.values[1]
    def step(self):return self.values[2]


class _Factory:
    def __init__(self,binding):self.binding=binding

    def enumerate(self,settings):
        result,payload=_call(self.binding.client,'soapy_discover',{'driver':settings.get('driver')},timeout_ms=10000)
        if payload or not isinstance(result,list) or len(result)>4096 or any(not isinstance(item,dict) for item in result):
            raise SdrError('response','Inventario inválido del controlador SDR.')
        try:return [_address(item) for item in result]
        except ValueError as error:raise SdrError('response','Dirección inválida en el inventario SDR.') from error

    def __call__(self,address):
        result,payload=_call(self.binding.client,'soapy_open',{'address':address},timeout_ms=10000)
        if result is not None or payload:raise SdrError('response','El controlador devolvió una apertura inválida.')
        legacy_iio = address.get('driver') in ('plutosdr','tezuka') and address.get('tezuka_format') != 'CS8'
        return _Device(self.binding.client,legacy_iio=legacy_iio, rtl=address.get('driver','').casefold()=='rtlsdr')


class RemoteBinding:
    def __init__(self,client):
        self.client=client
        result,payload=_call(client,'soapy_info',timeout_ms=10000)
        if (payload or not isinstance(result,dict) or not isinstance(result.get('version'),str) or not 1<=len(result['version'])<=128
                or not isinstance(result.get('constants'),dict) or set(result['constants'])!=set(CONSTANTS)
                or any(type(value) is not int for value in result['constants'].values())):
            raise SdrError('response','La identificación de SoapySDR es inválida.')
        self.version=result['version']
        for key,value in result['constants'].items():setattr(self,key,value)
        end=result.get('end_burst')
        if (self.SOAPY_SDR_RX<0 or self.SOAPY_SDR_TX<0 or self.SOAPY_SDR_RX==self.SOAPY_SDR_TX
                or self.SOAPY_SDR_TIMEOUT>=0 or self.SOAPY_SDR_OVERFLOW>=0
                or self.SOAPY_SDR_TIMEOUT==self.SOAPY_SDR_OVERFLOW or self.SOAPY_SDR_HAS_TIME<=0):
            raise SdrError('response','Las constantes del controlador SDR son incoherentes.')
        if end is not None and (type(end) is not int or end<=0 or end==self.SOAPY_SDR_HAS_TIME):
            raise SdrError('response','El indicador de fin de ráfaga del controlador es inválido.')
        self.SOAPY_SDR_END_BURST=end
        self.Device=_Factory(self)
        self.driver_info=dict(python=client.runtime_version,soapy=self.version,isolated=True)

    def getLibVersion(self):return self.version


_METHODS=QUERIES+SETTERS+('setRxGainControlMode','getNumChannels','hasHardwareTime','setupStream','getStreamMTU',
                        'activateStream','deactivateStream','closeStream')


def _number(value):
    try:return type(value) in (int,float) and isfinite(value)
    except OverflowError:return False


def _valid_text(value):
    return isinstance(value,str) and len(value)<=2048 and '\x00' not in value


class _Device:
    complete_rx_payload = True

    def __init__(self,client,*,legacy_iio=False,rtl=False):
        self.wire_rx=None
        self.rx_shared=None
        self.rx_ring_slot_bytes = 0
        self.rx_refill = None
        self.client=client;self.tx_maximum=None;self.legacy_iio=legacy_iio;self.rtl=rtl

    def __getattr__(self,method):
        if method not in _METHODS:raise AttributeError(method)
        return partial(self._method,method)

    def _method(self,method,*args):
        if self.client.closed and method in ('deactivateStream','closeStream'):
            raise SdrError('disconnected','El proceso terminó antes de confirmar el cierre del flujo.')
        cleanup=method in ('deactivateStream','closeStream')
        timeout=1000 if cleanup else 3000
        if method=='activateStream' and args==('tx',) and self.tx_maximum is not None:
            timeout=max(1,ceil(1000*self.tx_maximum))
        result,payload=_call(self.client,'soapy_call',{'method':method,'arguments':list(args)},timeout_ms=timeout,cleanup=cleanup)
        if payload:raise SdrError('response','La consulta devolvió datos binarios inesperados.')
        if method in RANGE_LISTS:
            if not isinstance(result,list) or len(result)>4096:
                raise SdrError('response','Lista de rangos SDR inválida.')
            return [RemoteRange(item) for item in result]
        if method=='getGainRange':return RemoteRange(result)
        if method in ('listSampleRates','listBandwidths','listAntennas','getStreamFormats'):
            predicate=_number if method in ('listSampleRates','listBandwidths') else _valid_text
            valid=isinstance(result,list) and len(result)<=4096 and all(predicate(value) for value in result)
        elif method in SETTERS or method in ('setRxGainControlMode','closeStream'):valid=result is None
        elif method in ('getNumChannels','getStreamMTU','activateStream','deactivateStream'):
            valid=type(result) is int and (method!='getNumChannels' or 0<=result<=256)
        elif method in ('hasHardwareTime','hasGainMode','getGainMode'):valid=type(result) is bool
        elif method=='setupStream':valid=result==('tx' if self.tx_maximum is not None else 'rx')
        elif method=='getAntenna':valid=_valid_text(result)
        else:valid=_number(result)
        if not valid:raise SdrError('response','El controlador devolvió un resultado inválido para '+method+'.')
        return result

    def enable_shared_rx(self, count, dma_samples=0):
        """Prefer direct DMA refills, with the previous shared buffer as fallback."""
        stride = {'CS8':2,'CS16':4}[self.wire_rx]
        if count <= dma_samples <= MAX_RX_DMA_SAMPLES:
            slot_bytes = dma_samples * stride
            if self._open_shared_rx(RX_RING_SLOTS*slot_bytes, slot_bytes):
                return True
        return self._open_shared_rx(count*stride, 0)

    def _open_shared_rx(self, size, slot_bytes):
        from multiprocessing.shared_memory import SharedMemory

        try:
            mapping = SharedMemory(name='slrx_'+uuid4().hex[:24], create=True, size=size)
        except OSError:
            return False
        accepted = False
        try:
            operation = 'soapy_rx_ring_open' if slot_bytes else 'soapy_rx_shared_open'
            result,payload = _call(self.client,operation,{'name':mapping.name,'size':size})
            if result is not None or payload:
                raise SdrError('response','El controlador no confirmó la memoria de recepción.')
            self.rx_shared = mapping
            self.rx_ring_slot_bytes = slot_bytes
            self.rx_refill = None
            accepted = True
            return True
        except SdrError as error:
            if self.client.closed or error.code not in ('shared_unavailable','protocol'):
                raise
            return False
        finally:
            if not accepted:
                mapping.close()
                mapping.unlink()

    def close_shared_rx(self):
        if self.rx_shared is not None:
            mapping,self.rx_shared=self.rx_shared,None
            self.rx_ring_slot_bytes = 0
            try:
                mapping.close()
            finally:
                mapping.unlink()

    def readStream(self,stream,buffers,count,timeoutUs):
        if (stream!='rx' or type(count) is not int or not 1<=count<=MAX_SAMPLES or len(buffers)!=1
                or len(buffers[0])!=count or type(timeoutUs) is not int or not 1<=timeoutUs<=5_000_000):
            raise ValueError('El transporte aislado admite un buffer RX.')
        # The stock Pluto plugin can wait for libiio's refill despite timeoutUs.
        deadline = max(1,(timeoutUs+999)//1000)+250
        if self.legacy_iio and not self.wire_rx:
            deadline=max(deadline,5500)
        if self.rtl:
            deadline=max(deadline,1500)
        ring = self.rx_ring_slot_bytes
        operation = ('soapy_read_ring' if ring else 'soapy_read_shared' if self.rx_shared is not None
                     else 'soapy_read_packed' if self.wire_rx else 'soapy_read')
        bytes_per_sample = {'CS8':2,'CS16':4}.get(self.wire_rx,8)
        try:
            result,payload=_call(self.client,operation,{'samples':count,'timeout_us':timeoutUs},
                                 timeout_ms=deadline)
        except SdrError as error:
            if self.rtl and error.code=='timeout':
                raise SdrError('timeout','El RTL-SDR abrió su interfaz USB, pero el controlador dejó de responder al leer. '
                               'Cerrá otros programas SDR y probá otra vez con el receptor conectado directamente al USB.') from error
            raise
        fields = {'ret','flags','timeNs','offset','refill'} if ring else {'ret','flags','timeNs'}
        if (not isinstance(result,dict) or result.keys()!=fields
                or type(result['ret']) is not int or type(result['flags']) is not int
                or result['timeNs'] is not None and (type(result['timeNs']) is not int or not -(2**63)<=result['timeNs']<2**63)
                or result['ret']>count or len(payload)!=(0 if self.rx_shared is not None else max(0,result['ret'])*bytes_per_sample)):
            raise SdrError('response','El controlador devolvió un bloque RX inválido.')
        offset = 0
        if ring:
            offset = result['offset']
            if result['ret'] > 0:
                length = result['ret'] * bytes_per_sample
                if (type(offset) is not int or not 0 <= offset < RX_RING_SLOTS*ring
                        or offset % bytes_per_sample or offset % ring + length > ring):
                    raise SdrError('response','El controlador devolvió una posición inválida del anillo RX.')
            elif offset is not None:
                raise SdrError('response','El controlador asignó memoria a una lectura sin muestras.')
            stats = result['refill']
            if (not isinstance(stats, dict) or stats.keys() != {'bytes','reading_ns','waiting_ns'}
                    or not all(type(value) is int and 0 <= value < 2**63 for value in stats.values())):
                raise SdrError('response','El controlador devolvió una medición de transporte inválida.')
            self.rx_refill = stats
        if result['ret']>0:
            output = buffers[0][:result['ret']]
            if self.wire_rx:
                source = self.rx_shared.buf if self.rx_shared is not None else payload
                pairs = np.frombuffer(source,dtype='i1' if self.wire_rx=='CS8' else '<i2',
                                      count=2*result['ret'],offset=offset)
                try:
                    factor = 1/128 if self.wire_rx=='CS8' else 1/2048
                    np.multiply(pairs, factor, out=output.view(output.real.dtype))
                finally:
                    del pairs
            else:
                output[:]=np.frombuffer(payload,dtype='<c8')
        return SimpleNamespace(ret=result['ret'], flags=result['flags'], timeNs=result['timeNs'])

    def writeStream(self,stream,buffers,count,flags,timeoutUs):
        if (stream!='tx' or self.tx_maximum is None or type(count) is not int or not 1<=count<=MAX_SAMPLES
                or len(buffers)!=1 or len(buffers[0])!=count or type(flags) is not int
                or type(timeoutUs) is not int or not 1<=timeoutUs<=100_000):
            raise SdrError('configuration','Se requiere un bloque de la ráfaga TX autorizada.')
        result,payload=_call(self.client,'soapy_tx_write',{'samples':count,'flags':flags,'timeout_us':timeoutUs},
                             payload=np.asarray(buffers[0],dtype='<c8').tobytes(),
                             timeout_ms=max(1,(timeoutUs+999)//1000)+50)
        if payload or not isinstance(result,dict) or result.keys()!={'ret'} or type(result['ret']) is not int or result['ret']>count:
            raise SdrError('response','El indicador de escritura TX es inválido.')
        return SimpleNamespace(**result)


def _sdr_python(override):
    root = managed_sdr_root() if override is None else None
    return sdr_runtime_python(root) if root is not None else override


def discover_isolated_soapy(driver=None,*,python=None,execution=None):
    validate_driver(driver)
    try:
        with DriverClient(_sdr_python(python),execution=execution) as client:
            return discover_soapy(driver,binding=RemoteBinding(client))
    except DriverError as error:
        raise SdrError(error.code,str(error)) from error


class IsolatedSoapySdr(SoapySdr):
    def __init__(self,descriptor,*,python=None,execution=None):
        super().__init__(descriptor)
        self.python=python
        self.execution=execution or ExecutionContext()
        self.client=None
        self.input_encoding=None
        self.rx_route=None
        self._shared_owner=None

    def prepare_transmission(self):
        from .sdr_soapy import tx_descriptor
        if self._device is not None:raise SdrError('busy','Detené el receptor antes de preparar TX.')
        self.descriptor=tx_descriptor(self.descriptor)

    def bind_acquisition(self,execution,abort):
        self.execution=replace(execution,cancel=abort)

    def open(self):
        if self._device is not None:raise SdrError('busy','El dispositivo ya se encuentra abierto.')
        self._close_client()
        try:
            self.client=DriverClient(_sdr_python(self.python),execution=self.execution)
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
        try:
            if client is not None:client.close()
        finally:
            self._release_shared_rx()

    def _release_shared_rx(self):
        owner,self._shared_owner=self._shared_owner,None
        if owner is not None:owner.close_shared_rx()

    def stop_rx(self):
        try:
            super().stop_rx()
        finally:
            self._release_shared_rx()

    def rx_refill_statistics(self):
        if self._device is not None:
            return self._device.rx_refill

    def start_rx(self, *, execution=None):
        super().start_rx(execution=execution)
        try:
            result, payload = _call(self.client,'soapy_rx_encoding',{})
            if payload or not isinstance(result,str) or not result or len(result)>64:
                raise SdrError('response','El controlador devolvió una codificación I/Q inválida.')
            encoding = {'CS8 por libiio (Tezuka)':'CS8','CS16 por libiio':'CS16'}.get(result)
            route = None
            if encoding:
                route,payload = _call(self.client,'soapy_rx_route',{})
                if (payload or not isinstance(route,dict) or route.keys()!={'channel','mode'}
                        or type(route['channel']) is not int or route['channel']!=self.configuration.effective.channel
                        or route['mode'] not in (None,'1R1T','2R2T')):
                    raise SdrError('response','El Pluto no confirmó el canal de recepción seleccionado.')
            self._device.wire_rx = encoding
            if encoding:
                # Decode the integer codes directly into the scientific block's
                # dtype instead of converting to complex64 and promoting again.
                self._buffer = np.empty(len(self._buffer), dtype=np.complex128)
                dma_samples = self._device.getStreamMTU(self._stream)
                if self._device.enable_shared_rx(len(self._buffer), dma_samples):
                    self._shared_owner = self._device
            self._api.driver_info['rx_ipc'] = ('shared-ring' if self._device.rx_ring_slot_bytes
                                              else 'shared-memory' if self._shared_owner is not None else 'pipe')
        except SdrError as error:
            self._fail_read(error)
            raise
        self.input_encoding = result
        self.rx_route = route

    def close(self):
        if self.telemetry.state in ('preparing_tx','transmitting'):
            super().close()
        try:
            super().close()
        finally:
            self._close_client()

    @contextmanager
    def _tx_session(self,request,count,maximum,ctx):
        if request.agc or request.gain_db is None:
            raise SdrError('configuration','TX requiere una ganancia manual explícita.')
        if self._api.SOAPY_SDR_END_BURST is None:
            raise SdrError('configuration','El controlador no anuncia finalización de ráfagas TX.')
        client,device=self.client,self._device
        if client is None or client.closed:
            raise SdrError('disconnected','Volvé a detectar y abrir el equipo para autorizar TX.')
        previous=client.execution
        client.execution=ctx
        pending=None
        armed=False
        try:
            _call(client,'soapy_tx_arm',{'configuration':asdict(request),'samples':count,
                                       'maximum_seconds':maximum,'confirmed':True})
            armed=True
            device.tx_maximum=maximum
            yield
        except BaseException as error:
            pending=error
            raise
        finally:
            device.tx_maximum=None
            try:
                if armed and not client.closed:
                    _call(client,'soapy_tx_disarm',timeout_ms=1000,cleanup=True)
            except BaseException as error:
                self._close_client()
                self._device=None
                self.configuration=None
                self._telemetry=replace(self.telemetry,state='disconnected')
                if pending is None:raise
                pending.add_note('No se pudo confirmar el cierre TX: '+str(error))
            finally:
                client.execution=previous
                if client.closed:
                    self._device=None
                    self.configuration=None
                    self._telemetry=replace(self.telemetry,state='disconnected')
