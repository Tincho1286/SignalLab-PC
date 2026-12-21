"""Explicit SoapySDR RX and one-shot TX operations in the driver host."""

from importlib import import_module
import math
from operator import index
import os
from pathlib import Path
import re
import sys
from time import monotonic

if __package__:
    from .driver_wire import DriverError
    from .native_pluto import MAX_RX_DMA_SAMPLES, RX_RING_SLOTS
else:
    from driver_wire import DriverError
    from native_pluto import MAX_RX_DMA_SAMPLES, RX_RING_SLOTS


CONSTANTS=('SOAPY_SDR_RX','SOAPY_SDR_TX','SOAPY_SDR_TIMEOUT','SOAPY_SDR_OVERFLOW','SOAPY_SDR_HAS_TIME')
RANGE_LISTS=('getSampleRateRange','getFrequencyRange','getBandwidthRange')
QUERIES=(*RANGE_LISTS,'getGainRange','listSampleRates','listBandwidths','listAntennas','getStreamFormats',
         'hasGainMode','getSampleRate','getFrequency','getBandwidth','getGainMode','getGain','getAntenna')
SETTERS=('setSampleRate','setFrequency','setBandwidth','setGainMode','setGain','setAntenna')
MAX_SAMPLES=262144
IQ_INTEGER_BITS = {'CS8': 8, 'CS12': 12, 'CS16': 16, 'CS32': 32}
RX_FORMATS = ('CF32', *IQ_INTEGER_BITS)

_TX_FIELDS={'center_hz','sample_rate_hz','bandwidth_hz','gain_db','agc','antenna','channel','format','buffer_samples'}
_TX_SETTINGS={'setSampleRate':'sample_rate_hz','setFrequency':'center_hz','setBandwidth':'bandwidth_hz',
              'setGainMode':'agc','setGain':'gain_db','setAntenna':'antenna'}


def validate_driver(driver):
    if driver is not None and (not isinstance(driver,str) or not driver.isascii()
            or not driver.replace('_','').isalnum() or len(driver)>32):
        raise ValueError('Ingresá una clave de driver válida.')


_managed_windows_dlls = None


def load_api():
    try:
        global _managed_windows_dlls
        if sys.platform == 'win32' and _managed_windows_dlls is None and os.environ.get('SIGNALLAB_MANAGED_SDR_RUNTIME'):
            root = Path(os.environ['SIGNALLAB_MANAGED_SDR_RUNTIME']).resolve()
            if Path(sys.executable).resolve().parent == root:
                import ctypes
                directory = root/'Library/bin'
                search = os.add_dll_directory(str(directory))
                # Load Pluto's libiio and its dependencies from the installer
                # even when a different libiio is installed on the machine.
                try:
                    iio = ctypes.WinDLL(str(directory/'libiio.dll'),winmode=0x1100)
                except BaseException:
                    search.close()
                    raise
                _managed_windows_dlls = search, iio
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


def runtime_probe(api):
    """Load the drivers without scanning, opening or transmitting on hardware."""
    expected = {'plutosdr', 'rtlsdr', 'hackrf', 'remote'}
    loaded = set()
    for path in api.listModules():
        error = api.loadModule(path)
        if error:
            raise DriverError('incompatible_driver',f'{path}: {error}')
        loaded.update(name for name,error in dict(api.getLoaderResult(path)).items() if not error)
    if not expected <= loaded:
        raise DriverError('missing_driver','Controladores SDR faltantes: '+', '.join(sorted(expected-loaded)))
    if hasattr(api, 'KwargsFromString'):
        # Exercise the same overload as opening a physical device, without
        # reserving hardware or relying on discovery.
        device = api.Device(device_arguments(api, {'driver':'null'}))
        if device.getDriverKey() != 'null':
            raise DriverError('incompatible_driver','SoapySDR no respetó la clave del controlador al abrir el dispositivo.')
        fmt, scale = native_stream_format(device, api.SOAPY_SDR_RX, 0)
        if not isinstance(fmt,str) or not fmt or not math.isfinite(scale) or scale <= 0:
            raise DriverError('incompatible_driver','SoapySDR no devolvió el formato y la escala I/Q nativos.')
    import numpy
    if __package__:
        from .native_pluto import _libraries
    else:
        from native_pluto import _libraries
    _libraries()
    buffer = numpy.empty(4096,dtype=numpy.complex64)
    return {'drivers':sorted(loaded),'soapy':api.getLibVersion(),'numpy':numpy.__version__,
            'python':sys.version.split()[0],'buffer_bytes':buffer.nbytes,'pluto_iio_rx':True}


def _range(value):
    return [float(value.minimum()),float(value.maximum()),float(value.step())]


def _address(value):
    if (not isinstance(value,dict) or not 1<=len(value)<=64 or any(
            not isinstance(key,str) or not key or len(key)>128 or '\x00' in key or not isinstance(item,str) or len(item)>2048 or '\x00' in item
            for key,item in value.items())):
        raise ValueError('Dirección de dispositivo SDR inválida.')
    return value


def device_arguments(api, address):
    """Select the native Kwargs overload on SWIG builds of SoapySDR."""
    if not hasattr(api, 'KwargsFromString'):
        return address
    native = api.KwargsFromString('')
    for key, value in address.items():
        native[key] = value
    return native


def native_stream_format(device, direction, channel):
    try:
        response=device.getNativeStreamFormat(direction, channel)
    except TypeError as error:
        if 'fullScale' not in str(error) or not hasattr(device, 'this'):
            raise
    else:
        if (not isinstance(response,(tuple,list)) or len(response)!=2
                or not isinstance(response[0],str) or not response[0]
                or isinstance(response[1],bool)):
            raise DriverError('configuration','El controlador no devolvió un formato y una escala I/Q válidos.')
        try:
            return response[0],float(response[1])
        except (ValueError,TypeError,OverflowError) as error:
            raise DriverError('configuration','El controlador devolvió una escala I/Q inválida.') from error
    # Some SWIG builds expose the C++ double& without an output typemap.
    # Resolve the already loaded Soapy library and use its C API with the same handle.
    import ctypes as ct
    try:
        if sys.platform == 'win32':
            kernel = ct.WinDLL('kernel32', use_last_error=True)
            kernel.GetModuleHandleW.argtypes = [ct.c_wchar_p]
            kernel.GetModuleHandleW.restype = ct.c_void_p
            handle = kernel.GetModuleHandleW('SoapySDR.dll')
            if not handle:
                raise OSError('SoapySDR.dll no está cargada')
            library = ct.CDLL(None, handle=handle)
        else:
            name = 'libSoapySDR.0.8.dylib' if sys.platform == 'darwin' else 'libSoapySDR.so.0.8'
            library = ct.CDLL(name, mode=os.RTLD_NOLOAD)
        query = library.SoapySDRDevice_getNativeStreamFormat
        query.argtypes = [ct.c_void_p, ct.c_int, ct.c_size_t, ct.POINTER(ct.c_double)]
        query.restype = ct.c_void_p
        release = library.SoapySDR_free
        release.argtypes = [ct.c_void_p]
        release.restype = None
    except (OSError, AttributeError) as error:
        raise DriverError('incompatible_driver','No se pudo consultar la escala I/Q del enlace SoapySDR instalado.') from error
    scale = ct.c_double()
    fmt = query(int(device.this), direction, channel, ct.byref(scale))
    if not fmt:
        raise DriverError('configuration', 'El controlador no proporcionó el formato I/Q nativo.')
    try:
        return ct.string_at(fmt).decode('ascii'), scale.value
    finally:
        release(fmt)


class NativeSoapy:
    def __init__(self,api=None):
        self._api=api
        self.device=None
        self.stream=None
        self.active=False
        self.activation_attempted=False
        self.poisoned=False
        self.buffer=None
        self.direction=None
        self.tx=None
        self._pluto_iio=None
        self._pluto_tx=None
        self.requested_rx_format = None
        self.rx_encoding = None
        self.rx_scale = None
        self.rx_codes = None
        self.rx_shared = None
        self.rx_shared_limit = 0
        self.rx_ring = False

    @property
    def api(self):
        if self._api is None:self._api=load_api()
        return self._api

    def dispatch(self,operation,args,binary):
        if binary and operation!='soapy_tx_write':
            raise DriverError('protocol','RX no admite muestras de entrada en el canal de control.')
        if operation=='soapy_info' and not args:
            end_burst=getattr(self.api,'SOAPY_SDR_END_BURST',None)
            return {'constants':{key:int(getattr(self.api,key)) for key in CONSTANTS},
                    'version':str(self.api.getLibVersion())[:128],
                    'end_burst':int(end_burst) if end_burst is not None else None},b''
        if operation=='soapy_runtime_probe' and not args:
            return runtime_probe(self.api),b''
        if operation=='soapy_discover' and args.keys()=={'driver'}:
            driver=args['driver'];validate_driver(driver)
            found=self.api.Device.enumerate(device_arguments(self.api, {} if driver is None else {'driver':driver}))
            devices=[]
            for item in found:
                if len(devices)>=4096:raise DriverError('resources','La búsqueda SDR excedió 4096 dispositivos.')
                devices.append(_address({str(k):str(v) for k,v in dict(item).items()}))
            return devices,b''
        if operation=='soapy_open' and args.keys()=={'address'}:
            if self.poisoned:raise DriverError('disconnected','El cierre anterior del flujo falló; reiniciá el proceso de controladores.')
            if self.device is not None:raise DriverError('busy','Ya existe un equipo SDR abierto.')
            address=dict(_address(args['address']))
            self.requested_rx_format = address.pop('signallab_rx_format',None)
            if self.requested_rx_format is not None and self.requested_rx_format not in RX_FORMATS:
                raise ValueError('Formato I/Q de recepción inválido.')
            packed = address.get('tezuka_format')=='CS8'
            second = address.pop('signallab_second_rx',None)
            prefer_iio = address.pop('signallab_pluto_iio',None)=='1'
            tx_route=address.pop('signallab_pluto_tx',None)
            pluto = address.get('driver') in ('plutosdr','tezuka') and address.get('uri','').startswith(('usb:','ip:'))
            if second is not None and (second!='1' or not pluto):
                raise ValueError('RX2 por libiio requiere un Pluto identificado mediante USB o IP.')
            if tx_route is not None and (tx_route!='1' or not pluto or second or packed or prefer_iio or self.requested_rx_format is not None):
                raise ValueError('La selección de salida TX requiere Pluto USB/IP y un perfil TX independiente.')
            regular = self.requested_rx_format in (None,'CF32','CS16')
            if pluto and (second or packed or self.requested_rx_format=='CS8' or prefer_iio and regular):
                if __package__:
                    from .native_pluto import PackedPlutoRx
                else:
                    from native_pluto import PackedPlutoRx
                format_8 = packed or self.requested_rx_format=='CS8'
                if second and not format_8 and not regular:
                    raise DriverError('configuration','Para RX2 elegí Automático, CS16, CF32 o CS8 con Tezuka.')
                try:
                    adapter=PackedPlutoRx(address['uri'],self.api,packed=format_8,second_input=bool(second))
                    self.device=self._pluto_iio=adapter
                except DriverError as error:
                    if second or packed or error.code not in ('unsupported_firmware','missing_driver','connection'):
                        raise
            if tx_route:
                if __package__:
                    from .native_pluto import PlutoIioTx
                else:
                    from native_pluto import PlutoIioTx
                self.device=self._pluto_tx=PlutoIioTx.probe(address['uri'],self.api)
            if self.device is None:
                rtl = address.get('driver','').casefold() == 'rtlsdr'
                if rtl:
                    # Discovery properties such as tuner availability may change between processes.
                    address = {key:value for key,value in address.items()
                               if key not in ('label','manufacturer','product','tuner')}
                    address['driver'] = 'rtlsdr'
                try:
                    self.device=self.api.Device(device_arguments(self.api,address))
                except RuntimeError as error:
                    message = str(error).casefold()
                    if rtl and ('unable to open rtl-sdr' in message or 'usb_claim_interface' in message):
                        raise DriverError('usb_access',f'El RTL-SDR {address.get("serial", "seleccionado")} fue detectado pero no se pudo abrir su interfaz USB. '
                                          'Cerrá otros receptores. Revisá WinUSB en Windows o los permisos USB y el controlador DVB en Linux.') from error
                    if rtl and ('rtlsdr_get_index_by_serial' in message or 'no rtl-sdr devices found' in message):
                        raise DriverError('connection',f'El controlador RTL-SDR no pudo localizar la serie {address.get("serial", "seleccionada")}. '
                                          'Volvé a detectar el equipo después de conectarlo.') from error
                    if 'no match' in message:
                        driver = address.get('driver','seleccionado')
                        raise DriverError('missing_driver',f'El entorno SDR no tiene el módulo «{driver}» para este dispositivo.') from error
                    if address.get('driver')=='plutosdr' and 'no device context' in str(error):
                        raise DriverError('connection',f'libiio no pudo abrir el Pluto en {address.get("uri","la dirección seleccionada")}. Revisá la conexión y cerrá otros programas que lo usen.') from error
                    raise
            return None,b''
        if operation=='soapy_close' and not args:
            self.close()
            return None,b''
        if self.device is None:raise DriverError('disconnected','El dispositivo SDR está cerrado.')
        if operation=='soapy_rx_encoding' and not args and self.active and self.direction=='rx':
            return self.rx_encoding,b''
        if operation=='soapy_rx_route' and not args and self.active and self.direction=='rx' and self._pluto_iio is not None:
            return self._pluto_iio.active_route(),b''
        if operation=='soapy_tx_arm' and args.keys()=={'configuration','samples','maximum_seconds','confirmed'}:
            self.arm_tx(args)
            return None,b''
        if operation=='soapy_tx_write' and args.keys()=={'samples','flags','timeout_us'}:
            return self.write_tx(args,binary),b''
        if operation=='soapy_tx_disarm' and not args:
            try:
                if self.direction=='tx':self._close_stream()
                if self._pluto_tx is not None:self._pluto_tx.deactivateStream(None)
            finally:
                self.tx=None
            return None,b''
        if operation=='soapy_call' and args.keys()=={'method','arguments'} and isinstance(args['arguments'],list):
            return self.method(args['method'],args['arguments']),b''
        if operation=='soapy_read' and args.keys()=={'samples','timeout_us'}:
            return self.read(args['samples'],args['timeout_us'])
        if operation=='soapy_read_packed' and args.keys()=={'samples','timeout_us'} and self._pluto_iio is not None:
            return self.read(args['samples'],args['timeout_us'],packed=True)
        if operation=='soapy_rx_shared_open' and args.keys()=={'name','size'}:
            return self.open_rx_shared(args),b''
        if operation=='soapy_rx_ring_open' and args.keys()=={'name','size'}:
            return self.open_rx_shared(args, ring=True),b''
        if operation=='soapy_read_shared' and args.keys()=={'samples','timeout_us'} and self.rx_shared is not None and not self.rx_ring:
            return self.read_rx_shared(args),b''
        if operation=='soapy_read_ring' and args.keys()=={'samples','timeout_us'} and self.rx_ring:
            return self.read_rx_ring(args),b''
        raise DriverError('protocol','Operación SDR no admitida por el perfil RX.')

    def open_rx_shared(self, args, *, ring=False):
        # The isolated host can attach only a private, bounded RX mapping
        # created by its parent. The mapping is never used for TX or for a
        # foreign file; the control protocol remains request/reply.
        name, size = args['name'], args['size']
        if (self._pluto_iio is None or not self.active or self.direction != 'rx'
                or self.rx_shared is not None):
            raise DriverError('protocol','La memoria compartida requiere RX directo del Pluto activo.')
        stride = self._pluto_iio.stride
        maximum = RX_RING_SLOTS*MAX_RX_DMA_SAMPLES*stride if ring else MAX_SAMPLES*stride
        if (not isinstance(name,str) or re.fullmatch(r'slrx_[0-9a-f]{24}',name) is None
                or type(size) is not int or not stride<=size<=maximum or size%stride
                or ring and size != RX_RING_SLOTS * self._pluto_iio.buffer_samples * stride):
            raise ValueError('La memoria de recepción solicitada es inválida.')
        try:
            from multiprocessing.shared_memory import SharedMemory
            mapping = SharedMemory(name=name, create=False, track=False)
        except (ImportError, OSError, TypeError) as error:
            raise DriverError('shared_unavailable','El entorno no permite una memoria RX compartida.') from error
        # Windows can round an attached mapping up to a page. Only the
        # explicitly negotiated byte range is accessible to RX operations.
        if not size <= mapping.size <= maximum+65536:
            mapping.close()
            raise ValueError('El tamaño real de la memoria de recepción no coincide.')
        if ring:
            try:
                self._pluto_iio.attach_refill_ring(mapping)
            except BaseException:
                mapping.close()
                raise
        self.rx_shared = mapping
        self.rx_shared_limit = size
        self.rx_ring = ring

    def _rx_header(self, result, samples):
        """Check the actual count before exposing any part of a reusable buffer."""
        try:
            def integer(value):
                if isinstance(value,bool) or getattr(getattr(value,'dtype',None),'kind',None)=='b':
                    raise TypeError
                return index(value)
            count=integer(result.ret)
            flags=integer(result.flags)
            timestamp=integer(result.timeNs) if result.timeNs is not None else None
        except (TypeError,ValueError,OverflowError,AttributeError) as error:
            raise DriverError('response','Se esperaba un entero en la cabecera RX.') from error
        if count>samples:
            raise DriverError('response','El controlador informó más muestras que las solicitadas.')
        if timestamp is not None and not -(2**63)<=timestamp<2**63:
            raise DriverError('response','Marca de tiempo RX fuera de rango.')
        if count>0 and flags & self.api.SOAPY_SDR_HAS_TIME and timestamp is None:
            raise DriverError('response','Falta la marca de tiempo anunciada por el controlador RX.')
        return {'ret':count,'flags':flags,'timeNs':timestamp}

    def read_rx_ring(self, args):
        samples, timeout = args['samples'], args['timeout_us']
        if (type(samples) is not int or not 1 <= samples <= MAX_SAMPLES
                or type(timeout) is not int or not 1 <= timeout <= 5_000_000 or not self.active):
            raise ValueError('Lectura del anillo RX inválida.')
        result, offset = self._pluto_iio.read_ring(samples, timeout)
        header = self._rx_header(result,samples)
        stride = self._pluto_iio.stride
        slot = self._pluto_iio.buffer_samples * stride
        if header['ret']>0:
            if (type(offset) is not int or not 0<=offset<self.rx_shared_limit or offset%stride
                    or offset%slot+header['ret']*stride>slot):
                raise DriverError('response','El bloque RX excede su posición en el anillo.')
        elif offset is not None:
            raise DriverError('response','El controlador asignó memoria a una lectura sin muestras.')
        return {**header, 'offset':offset, 'refill':self._pluto_iio.refill_statistics()}

    def read_rx_shared(self, args):
        samples = args['samples']
        stride = self._pluto_iio.stride
        if type(samples) is not int or not 1<=samples<=self.rx_shared_limit//stride:
            raise ValueError('La lectura excede la memoria de recepción.')
        result, payload = self.read(samples, args['timeout_us'], packed=True)
        length = max(0,result['ret'])*stride
        if len(payload) != length or length > self.rx_shared_limit:
            raise DriverError('response','El bloque empaquetado no coincide con la memoria RX.')
        if length:
            self.rx_shared.buf[:length] = payload
        return result

    def arm_tx(self,args):
        configuration=args['configuration'];count=args['samples'];maximum=args['maximum_seconds']
        if isinstance(configuration,dict) and configuration.get('agc_mode') is None:
            configuration={k:v for k,v in configuration.items() if k!='agc_mode'}
        if args['confirmed'] is not True or self.stream is not None or self.tx is not None:
            raise DriverError('confirmation','TX requiere una autorización nueva y un dispositivo detenido.')
        if not isinstance(configuration,dict) or set(configuration)!=_TX_FIELDS:
            raise ValueError('La configuración TX debe ser explícita.')
        def finite(value):
            try:return type(value) in (int,float) and math.isfinite(value)
            except OverflowError:return False
        channel=configuration['channel'];rate=configuration['sample_rate_hz'];gain=configuration['gain_db']
        bandwidth=configuration['bandwidth_hz'];antenna=configuration['antenna'];buffer=configuration['buffer_samples']
        if (type(channel) is not int or not 0<=channel<256 or configuration['format']!='CF32'
                or type(buffer) is not int or not 1<=buffer<=MAX_SAMPLES
                or configuration['agc'] is not False or not finite(gain)
                or not finite(rate) or rate<=0 or not finite(configuration['center_hz'])
                or bandwidth is not None and (not finite(bandwidth) or bandwidth<=0)
                or antenna is not None and (not isinstance(antenna,str) or not antenna or len(antenna)>2048)
                or type(count) is not int or not 1<=count<=1_000_000
                or not finite(maximum) or not 0<maximum<=1 or count/rate>maximum):
            raise DriverError('configuration','TX requiere ganancia manual, valores finitos y una sola ráfaga de hasta 1 s y 1.000.000 de muestras.')
        if (getattr(self.api,'SOAPY_SDR_END_BURST',None) is None
                or channel>=self.device.getNumChannels(self.api.SOAPY_SDR_TX)):
            raise DriverError('configuration','El controlador no anuncia el canal TX solicitado.')
        if self._pluto_tx is not None:self._pluto_tx.prepare_burst(channel,buffer)
        self.tx={'configuration':dict(configuration),'samples':count,'sent':0,'maximum':maximum,
                 'setup_used':False,'started':None,'ended':False}

    def _verify_effective_tx(self):
        settings=self.tx['configuration'];device=self.device;direction=self.api.SOAPY_SDR_TX;channel=settings['channel']
        if device.getSampleRate(direction,channel)!=settings['sample_rate_hz'] or device.getFrequency(direction,channel)!=settings['center_hz']:
            raise DriverError('configuration','La frecuencia o tasa efectiva TX difiere de la autorizada.')
        agc=device.hasGainMode(direction,channel) and device.getGainMode(direction,channel)
        gain=float(device.getGain(direction,channel))
        if agc or not math.isfinite(gain) or gain>settings['gain_db']:
            raise DriverError('configuration','La ganancia efectiva excede la autorizada o el equipo mantiene AGC.')
        if settings['bandwidth_hz'] is not None:
            bandwidth=float(device.getBandwidth(direction,channel))
            if not math.isfinite(bandwidth) or not 0<bandwidth<=settings['bandwidth_hz']:
                raise DriverError('configuration','El ancho de banda efectivo excede el autorizado.')
        if settings['antenna'] is not None and device.getAntenna(direction,channel)!=settings['antenna']:
            raise DriverError('configuration','La selección efectiva de antena difiere de la autorizada.')

    def method(self,method,args):
        device,api=self.device,self.api
        if method=='setRxGainControlMode' and len(args)==3:
            direction,channel,mode=args
            if (type(direction) is not int or direction!=api.SOAPY_SDR_RX or type(channel) is not int
                    or not 0<=channel<device.getNumChannels(direction) or self.stream is not None or self.tx is not None):
                raise DriverError('query_denied','El modo AGC se cambia con RX detenido.')
            if self._pluto_iio is None or mode not in ('slow_attack','fast_attack','hybrid'):
                raise DriverError('configuration','El controlador RX no admite ese ajuste de AGC.')
            self._pluto_iio.setRxGainControlMode(direction,channel,mode)
            return None
        if method=='hasHardwareTime' and not args:
            return bool(device.hasHardwareTime())
        if method=='getNumChannels' and len(args)==1 and type(args[0]) is int and args[0] in (api.SOAPY_SDR_RX,api.SOAPY_SDR_TX):
            return int(device.getNumChannels(args[0]))
        if method in QUERIES+SETTERS and len(args)==(3 if method in SETTERS else 2):
            direction,channel=args[:2]
            if (type(direction) is not int or direction not in (api.SOAPY_SDR_RX,api.SOAPY_SDR_TX)
                    or type(channel) is not int or not 0<=channel<min(256,device.getNumChannels(direction))):
                raise ValueError('Canal SDR inválido.')
            if method in SETTERS:
                if self.stream is not None:
                    raise DriverError('query_denied','Detené el flujo antes de configurar el dispositivo.')
                if direction==api.SOAPY_SDR_TX:
                    settings=self.tx['configuration'] if self.tx is not None and not self.tx['setup_used'] else None
                    if settings is None or channel!=settings['channel'] or args[2]!=settings[_TX_SETTINGS[method]] or args[2] is None:
                        raise DriverError('query_denied','El ajuste TX no pertenece a la autorización vigente.')
                elif self.tx is not None:
                    raise DriverError('query_denied','Finalizá la autorización TX antes de ajustar RX.')
                value=args[2]
                if method=='setGainMode':
                    if type(value) is not bool:raise ValueError('Modo AGC inválido.')
                elif method=='setAntenna':
                    if not isinstance(value,str) or not value or len(value)>2048:raise ValueError('Antena inválida.')
                else:
                    try:valid=type(value) in (int,float) and math.isfinite(value)
                    except OverflowError:valid=False
                    if not valid:raise ValueError('Parámetro SDR no finito.')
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
            if (type(direction) is not int or direction not in (api.SOAPY_SDR_RX,api.SOAPY_SDR_TX)
                    or fmt!='CF32' or not isinstance(channels,list) or len(channels)!=1 or type(channels[0]) is not int
                    or not 0<=channels[0]<min(256,device.getNumChannels(direction)) or self.stream is not None):
                raise DriverError('query_denied','Sólo se admite un canal CF32 y un flujo detenido.')
            if direction==api.SOAPY_SDR_TX:
                if self.tx is None or self.tx['setup_used'] or channels!=[self.tx['configuration']['channel']]:
                    raise DriverError('query_denied','El flujo TX requiere una autorización de una sola ráfaga.')
                self.tx['setup_used']=True
                token='tx'
            elif direction==api.SOAPY_SDR_RX and self.tx is None:
                token='rx'
            else:
                raise DriverError('query_denied','Finalizá el modo activo antes de abrir otro flujo.')
            if token=='rx':
                if self._pluto_iio is not None:
                    self.rx_encoding = 'CS8 por libiio (Tezuka)' if self._pluto_iio.packed_format else 'CS16 por libiio'
                elif self.requested_rx_format is not None:
                    fmt = self.requested_rx_format
                    supported = tuple(device.getStreamFormats(direction,channels[0]))
                    if fmt not in supported:
                        options = ', '.join(supported) or 'ninguno'
                        raise DriverError('configuration',f'El controlador no admite {fmt} en este canal. Formatos disponibles: {options}. Elegí Automático u otro formato admitido.')
                    if fmt != 'CF32':
                        native, full_scale = native_stream_format(device,direction,channels[0])
                        scale = float(full_scale) if native==fmt else float(1 << (IQ_INTEGER_BITS[fmt]-1))
                        if not math.isfinite(scale) or scale<=0:
                            raise DriverError('configuration','El controlador devolvió una escala I/Q inválida.')
                        self.rx_scale = scale
                    self.rx_encoding = fmt
                else:
                    self.rx_encoding = 'CF32 (automático)'
                if self._pluto_iio is None or not self._pluto_iio.packed_format:
                    # Import native NumPy dependencies during setup, before the short RX deadline.
                    import_module('numpy')
            self.stream=device.setupStream(direction,fmt,channels)
            self.direction=token
            return token
        if method in ('getStreamMTU','activateStream','deactivateStream','closeStream') and args==[self.direction] and self.stream is not None:
            if method=='getStreamMTU':return int(device.getStreamMTU(self.stream))
            if method=='activateStream':
                if self.activation_attempted:
                    raise DriverError('query_denied','El flujo ya fue activado o requiere cierre antes de otro intento.')
                if self.direction=='tx':
                    if self.tx is None or self.tx['started'] is not None:
                        raise DriverError('query_denied','La autorización TX ya fue usada.')
                    self._verify_effective_tx()
                    self.tx['started']=monotonic()
                self.activation_attempted=True
                code=int(device.activateStream(self.stream))
                self.active=code==0
                return code
            if method=='deactivateStream':
                # Stop accepting samples immediately. If the device cannot
                # confirm shutdown, closeStream still has to retry it.
                self.active=False
                code=int(device.deactivateStream(self.stream))
                if code==0:
                    self.activation_attempted=False
                return code
            self._close_stream()
            return None
        raise DriverError('query_denied','Método fuera del perfil de recepción SDR.')

    def read(self,samples,timeout_us,*,packed=False):
        if (type(samples) is not int or not 1<=samples<=MAX_SAMPLES or type(timeout_us) is not int
                or not 1<=timeout_us<=5_000_000 or self.stream is None or not self.active or self.direction!='rx'):
            raise ValueError('Lectura SDR inválida o flujo no activado.')
        if packed:
            result,payload = self._pluto_iio.read_packed(samples,timeout_us)
            header=self._rx_header(result,samples)
            if len(payload)!=max(0,header['ret'])*self._pluto_iio.stride:
                raise DriverError('response','El tamaño del bloque RX no coincide con las muestras recibidas.')
            return header,payload
        import numpy as np
        if self.buffer is None or len(self.buffer)!=samples:
            self.buffer=np.empty(samples,dtype=np.complex64)
            if self.rx_scale is not None:
                bits = IQ_INTEGER_BITS[self.requested_rx_format]
                layout = (samples,3) if bits == 12 else (samples,2)
                self.rx_codes = np.empty(layout,dtype='uint8' if bits == 12 else f'int{bits}')
        if self.rx_codes is None:
            self.buffer.fill(complex(float('nan'),float('nan')))
        else:
            self.rx_codes.fill(0)
        target = self.buffer if self.rx_codes is None else self.rx_codes.reshape(-1)
        result=self.device.readStream(self.stream,[target],samples,timeoutUs=timeout_us)
        header=self._rx_header(result,samples)
        count=header['ret']
        if count>0 and self.rx_codes is not None:
            scale = 1/self.rx_scale
            if self.requested_rx_format == 'CS12':
                low, shared, high = self.rx_codes[:count].astype(np.int16).T
                # I[7:0], Q[3:0] | I[11:8], Q[11:4]. Sign-extend the two 12-bit fields.
                i = (low | ((shared & 15) << 8)) ^ 2048
                q = ((shared >> 4) | (high << 4)) ^ 2048
                np.multiply(i-2048,scale,out=self.buffer.real[:count])
                np.multiply(q-2048,scale,out=self.buffer.imag[:count])
            else:
                np.multiply(self.rx_codes[:count,0],scale,out=self.buffer.real[:count])
                np.multiply(self.rx_codes[:count,1],scale,out=self.buffer.imag[:count])
        if count>0 and not np.isfinite(self.buffer[:count]).all():
            raise DriverError('response','El controlador no entregó todas las muestras finitas declaradas.')
        payload=self.buffer[:count].astype('<c8',copy=False).tobytes() if count>0 else b''
        return header,payload

    def write_tx(self,args,binary):
        if self.direction!='tx' or not self.active or self.tx is None or self.tx['started'] is None or self.tx['ended']:
            raise DriverError('query_denied','No hay una ráfaga TX autorizada y activa.')
        tx=self.tx;count=args['samples'];flags=args['flags'];timeout=args['timeout_us']
        left=tx['samples']-tx['sent'];last=left==1
        if (type(count) is not int or not 1<=count<=min(MAX_SAMPLES,tx['configuration']['buffer_samples'],left)
                or len(binary)!=count*8 or type(flags) is not int
                or flags!=(self.api.SOAPY_SDR_END_BURST if last else 0) or not last and count==left
                or type(timeout) is not int or not 1<=timeout<=100_000):
            raise DriverError('query_denied','La escritura excede el alcance de la ráfaga autorizada.')
        remaining=tx['maximum']-(monotonic()-tx['started'])
        if remaining<=0:
            raise DriverError('timeout','Venció el plazo de la ráfaga TX.')
        import numpy as np
        values=np.frombuffer(binary,dtype='<c8').astype(np.complex64,copy=True)
        if not np.isfinite(values).all() or max(np.abs(values.real).max(),np.abs(values.imag).max())>1.:
            raise DriverError('configuration','TX requiere componentes I y Q finitas dentro de [−1,1].')
        result=self.device.writeStream(self.stream,[values],count,flags=flags,timeoutUs=max(1,min(timeout,int(remaining*1e6))))
        if isinstance(result.ret,(bool,np.bool_)):raise DriverError('response','Conteo TX no entero.')
        accepted=index(result.ret)
        if accepted>count:raise DriverError('response','El controlador informó más muestras TX que las solicitadas.')
        if accepted>0:
            tx['sent']+=accepted
            tx['ended']=tx['sent']==tx['samples']
        return {'ret':accepted}

    def _close_stream(self):
        mapping,self.rx_shared=self.rx_shared,None
        self.rx_shared_limit = 0
        self.rx_ring = False
        device,stream=self.device,self.stream
        active=self.activation_attempted
        self.stream=self.buffer=self.direction=None
        self.rx_encoding=self.rx_scale=self.rx_codes=None
        self.active=False
        self.activation_attempted=False
        try:
            if stream is not None:
                try:
                    if active:
                        code=int(device.deactivateStream(stream))
                        if code!=0:raise DriverError('stream',f'El controlador rechazó detener el flujo ({code}).')
                finally:
                    device.closeStream(stream)
        except BaseException:
            self.poisoned=True
            self.device=self.tx=None
            raise
        finally:
            if mapping is not None:
                mapping.close()

    def close(self):
        try:
            self._close_stream()
        finally:
            self.device=self.tx=None
            if self._pluto_iio is not None:
                adapter,self._pluto_iio=self._pluto_iio,None
                adapter.close()
            if self._pluto_tx is not None:
                route,self._pluto_tx=self._pluto_tx,None
                route.close()
