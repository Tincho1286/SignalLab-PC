"""Explicit native SoapySDR RX operations for the external driver host."""

from importlib import import_module
import math

if __package__:
    from .driver_wire import DriverError
else:
    from driver_wire import DriverError


CONSTANTS=('SOAPY_SDR_RX','SOAPY_SDR_TX','SOAPY_SDR_TIMEOUT','SOAPY_SDR_OVERFLOW','SOAPY_SDR_HAS_TIME')
RANGE_LISTS=('getSampleRateRange','getFrequencyRange','getBandwidthRange')
QUERIES=(*RANGE_LISTS,'getGainRange','listSampleRates','listBandwidths','listAntennas','getStreamFormats',
         'hasGainMode','getSampleRate','getFrequency','getBandwidth','getGainMode','getGain','getAntenna')
SETTERS=('setSampleRate','setFrequency','setBandwidth','setGainMode','setGain','setAntenna')
MAX_SAMPLES=262144


def validate_driver(driver):
    if driver is not None and (not isinstance(driver,str) or not driver.isascii()
            or not driver.replace('_','').isalnum() or len(driver)>32):
        raise ValueError('Ingresá una clave de driver válida.')


def load_api():
    try:
        api=import_module('SoapySDR')
    except ModuleNotFoundError as error:
        if error.name=='SoapySDR':
            raise DriverError('missing_driver','Instalá SoapySDR y el módulo del fabricante en el intérprete elegido.') from error
        raise DriverError('incompatible_driver',str(error)) from error
    except (ImportError,OSError) as error:
        raise DriverError('incompatible_driver',f'El enlace SoapySDR no carga: {error}') from error
    if not hasattr(api,'Device') or any(not hasattr(api,key) for key in CONSTANTS):
        raise DriverError('incompatible_driver','El enlace Python de SoapySDR no ofrece la interfaz requerida.')
    return api


def _range(value):
    return [float(value.minimum()),float(value.maximum()),float(value.step())]


def _address(value):
    if (not isinstance(value,dict) or not 1<=len(value)<=64 or any(
            not isinstance(key,str) or not key or len(key)>128 or not isinstance(item,str) or len(item)>2048
            for key,item in value.items())):
        raise ValueError('Dirección de dispositivo SDR inválida.')
    return value


class NativeSoapy:
    def __init__(self,api=None):
        self._api=api
        self.device=None
        self.stream=None
        self.active=False
        self.buffer=None

    @property
    def api(self):
        if self._api is None:self._api=load_api()
        return self._api

    def dispatch(self,operation,args,binary):
        if binary:
            raise DriverError('protocol','RX no admite muestras de entrada en el canal de control.')
        if operation=='soapy_info' and not args:
            return {'constants':{key:int(getattr(self.api,key)) for key in CONSTANTS},
                    'version':str(self.api.getLibVersion())[:128]},b''
        if operation=='soapy_discover' and args.keys()=={'driver'}:
            driver=args['driver'];validate_driver(driver)
            found=self.api.Device.enumerate({} if driver is None else {'driver':driver})
            devices=[]
            for item in found:
                if len(devices)>=4096:raise DriverError('resources','La búsqueda SDR excedió 4096 dispositivos.')
                devices.append(_address({str(k):str(v) for k,v in dict(item).items()}))
            return devices,b''
        if operation=='soapy_open' and args.keys()=={'address'}:
            if self.device is not None:raise DriverError('busy','Ya existe un equipo SDR abierto.')
            self.device=self.api.Device(_address(args['address']))
            return None,b''
        if operation=='soapy_close' and not args:
            self.close()
            return None,b''
        if self.device is None:raise DriverError('disconnected','El dispositivo SDR está cerrado.')
        if operation=='soapy_call' and args.keys()=={'method','arguments'} and isinstance(args['arguments'],list):
            return self.method(args['method'],args['arguments']),b''
        if operation=='soapy_read' and args.keys()=={'samples','timeout_us'}:
            return self.read(args['samples'],args['timeout_us'])
        raise DriverError('protocol','Operación SDR no admitida por el perfil RX.')

    def method(self,method,args):
        device,api=self.device,self.api
        if method=='hasHardwareTime' and not args:
            return bool(device.hasHardwareTime())
        if method=='getNumChannels' and len(args)==1 and args[0] in (api.SOAPY_SDR_RX,api.SOAPY_SDR_TX):
            return int(device.getNumChannels(args[0]))
        if method in QUERIES+SETTERS and len(args)==(3 if method in SETTERS else 2):
            direction,channel=args[:2]
            if direction not in (api.SOAPY_SDR_RX,api.SOAPY_SDR_TX) or type(channel) is not int or not 0<=channel<256:
                raise ValueError('Canal SDR inválido.')
            if method in SETTERS:
                if direction!=api.SOAPY_SDR_RX or self.stream is not None:
                    raise DriverError('query_denied','El perfil RX sólo permite ajustar la recepción detenida.')
                value=args[2]
                if method=='setGainMode':
                    if type(value) is not bool:raise ValueError('Modo AGC inválido.')
                elif method=='setAntenna':
                    if not isinstance(value,str) or not value or len(value)>2048:raise ValueError('Antena inválida.')
                elif type(value) not in (int,float) or not math.isfinite(value):
                    raise ValueError('Parámetro SDR no finito.')
            result=getattr(device,method)(*args)
            if method in RANGE_LISTS:return [_range(item) for item in result]
            if method=='getGainRange':return _range(result)
            if method in ('listSampleRates','listBandwidths'):return [float(item) for item in result]
            if method in ('listAntennas','getStreamFormats'):return [str(item) for item in result]
            if method in SETTERS:return None
            if method in ('hasGainMode','getGainMode'):return bool(result)
            if method=='getAntenna':return str(result)
            return float(result)
        if method=='setupStream' and len(args)==3:
            direction,fmt,channels=args
            if (direction!=api.SOAPY_SDR_RX or fmt!='CF32' or not isinstance(channels,list) or len(channels)!=1
                    or type(channels[0]) is not int or self.stream is not None):
                raise DriverError('query_denied','Sólo se admite un canal RX en formato CF32.')
            self.stream=device.setupStream(direction,fmt,channels)
            return 'rx'
        if method in ('getStreamMTU','activateStream','deactivateStream','closeStream') and args==['rx'] and self.stream is not None:
            if method=='getStreamMTU':return int(device.getStreamMTU(self.stream))
            if method=='activateStream':
                code=int(device.activateStream(self.stream));self.active=code==0
                return code
            if method=='deactivateStream':
                code=int(device.deactivateStream(self.stream));self.active=False
                return code
            device.closeStream(self.stream);self.stream=None;self.active=False;self.buffer=None
            return None
        raise DriverError('query_denied','Método fuera del perfil de recepción SDR.')

    def read(self,samples,timeout_us):
        if (type(samples) is not int or not 1<=samples<=MAX_SAMPLES or type(timeout_us) is not int
                or not 1<=timeout_us<=5_000_000 or self.stream is None or not self.active):
            raise ValueError('Lectura SDR inválida o flujo no activado.')
        import numpy as np
        if self.buffer is None or len(self.buffer)!=samples:
            self.buffer=np.empty(samples,dtype=np.complex64)
        result=self.device.readStream(self.stream,[self.buffer],samples,timeoutUs=timeout_us)
        count=int(result.ret)
        if count>samples:raise DriverError('response','El controlador informó más muestras que las solicitadas.')
        payload=self.buffer[:count].astype('<c8',copy=False).tobytes() if count>0 else b''
        return {'ret':count,'flags':int(result.flags),'timeNs':int(result.timeNs) if result.timeNs is not None else None},payload

    def close(self):
        device,stream=self.device,self.stream
        active=self.active
        self.device=self.stream=self.buffer=None
        self.active=False
        if stream is not None:
            try:
                if active:device.deactivateStream(stream)
            finally:
                device.closeStream(stream)
