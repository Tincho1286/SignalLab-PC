"""Receive I/Q and select the physical RX input in a libiio 0.x context."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
import ctypes as ct
import errno
from math import ceil
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

if __package__:
    from .driver_wire import DriverError
else:
    from driver_wire import DriverError


BLOCK_SAMPLES = 32_768
WIDEBAND_RATE = 10_000_000
RX_MODE = b'adi,2rx-2tx-mode-enable'
RX_INPUT = b'adi,1rx-1tx-mode-use-rx-num'
RX_ENABLE_REGISTER = 0x003
RX_ENABLE_MASK = 0xC0
_P, _S, _I, _N = ct.c_void_p, ct.c_char_p, ct.c_int, ct.c_size_t


def _bind(library, signatures):
    for name, result, arguments in signatures:
        function = getattr(library,name)
        function.restype = result
        function.argtypes = arguments


def _libraries():
    root = os.environ.get('SIGNALLAB_MANAGED_SDR_RUNTIME')
    windows = sys.platform == 'win32'
    directory = Path(root or sys.prefix) / ('Library/bin' if windows else 'lib')

    def load(name):
        name += '.dll' if windows else '.so.0'
        path = directory / name
        return ct.CDLL(str(path) if root or path.is_file() else name, use_errno=True)

    try:
        iio, ad9361 = load('libiio'),load('libad9361')
        _bind(iio,(
            ('iio_create_context_from_uri',_P,(_S,)), ('iio_context_destroy',None,(_P,)),
            ('iio_context_get_attr_value',_S,(_P,_S)), ('iio_context_set_timeout',_I,(_P,ct.c_uint)),
            ('iio_context_find_device',_P,(_P,_S)), ('iio_device_find_channel',_P,(_P,_S,ct.c_bool)),
            ('iio_device_get_channels_count',ct.c_uint,(_P,)), ('iio_device_get_channel',_P,(_P,ct.c_uint)),
            ('iio_channel_attr_read',ct.c_ssize_t,(_P,_S,_P,_N)), ('iio_channel_attr_write',ct.c_ssize_t,(_P,_S,_S)),
            ('iio_channel_enable',None,(_P,)), ('iio_channel_disable',None,(_P,)),
            ('iio_device_debug_attr_read_longlong',_I,(_P,_S,ct.POINTER(ct.c_longlong))),
            ('iio_device_debug_attr_write_longlong',_I,(_P,_S,ct.c_longlong)),
            ('iio_device_reg_read',_I,(_P,ct.c_uint32,ct.POINTER(ct.c_uint32))),
            ('iio_device_reg_write',_I,(_P,ct.c_uint32,ct.c_uint32)),
            ('iio_device_get_sample_size',ct.c_ssize_t,(_P,)), ('iio_device_create_buffer',_P,(_P,_N,ct.c_bool)),
            ('iio_device_set_kernel_buffers_count',_I,(_P,ct.c_uint)),
            ('iio_buffer_refill',ct.c_ssize_t,(_P,)), ('iio_buffer_step',ct.c_ssize_t,(_P,)),
            ('iio_buffer_cancel',None,(_P,)),
            ('iio_buffer_start',_P,(_P,)), ('iio_buffer_destroy',None,(_P,)),
        ))
        _bind(ad9361,(('ad9361_set_bb_rate',_I,(_P,ct.c_ulong)),))
    except (OSError,AttributeError) as error:
        raise DriverError('missing_driver','Tezuka CS8 requiere libiio 0.x y libad9361 del entorno SDR.') from error
    return iio,ad9361


class _Range:
    def __init__(self, low, high):
        self.low,self.high = low,high

    def minimum(self):return self.low
    def maximum(self):return self.high
    def step(self):return 0.


class PackedPlutoRx:
    """Soapy-facing adapter for Tezuka IQ8 and direct IIO access to RX2."""
    def __init__(self, uri, soapy, *, libraries=None, packed=True, second_input=False):
        if not re.fullmatch(r'(?:usb:[0-9.]+|ip:[A-Za-z0-9.-]+)',uri):
            raise ValueError('Tezuka CS8 necesita una dirección USB o de red para libiio.')
        self.soapy = soapy
        self.packed_format = packed
        self.stride = 2 if packed else 4
        self.route = None
        self.switch_input = False
        self.iio,self.ad9361 = _libraries() if libraries is None else libraries
        self.context = self.iio.iio_create_context_from_uri(uri.encode('ascii'))
        if not self.context:
            raise DriverError('connection',f'No se pudo abrir el Pluto mediante {uri}.')
        self.buffer = None
        self.buffer_samples = BLOCK_SAMPLES
        self.network = uri.startswith('ip:')
        self.pending = b''
        self.offset = 0
        self.timeout_ms = None
        self.reader = None
        self.refill = None
        try:
            version = self.iio.iio_context_get_attr_value(self.context,b'fw_version') or b''
            tezuka = version.lower().startswith(b'tezuka')
            if packed and not tezuka:
                raise DriverError('unsupported_firmware','El equipo no anuncia firmware Tezuka para el transporte CS8.')
            self._timeout(2000)
            self.phy = self.iio.iio_context_find_device(self.context,b'ad9361-phy')
            self.rx = self.iio.iio_context_find_device(self.context,b'cf-ad9361-lpc')
            if not self.phy or not self.rx:
                raise DriverError('configuration','El Pluto no anuncia el receptor AD9361 y su dispositivo de muestras IIO.')
            first = self._channel(self.phy,b'voltage0')
            self.lo = self._channel(self.phy,b'altvoltage0',output=True)
            self.clock_channel = self._channel(self.rx,b'voltage0')
            self.rf_channels = (first,)
            self.lanes = ((self.clock_channel,),) if packed else ((self.clock_channel,self._channel(self.rx,b'voltage1')),)
            self.selected_channel = 0
            if second_input:
                self._enable_second_input(first, tezuka)
        except BaseException:
            self.close()
            raise

    def _channel(self, device, name, *, output=False):
        found = self.iio.iio_device_find_channel(device,name,output)
        if not found:
            raise DriverError('configuration','Falta el canal IIO '+name.decode('ascii')+' del Pluto.')
        return found

    def _enable_second_input(self, first, tezuka):
        names = (b'voltage2', b'voltage3')
        lanes = tuple(self.iio.iio_device_find_channel(self.rx,name,False) for name in names)
        second = self.iio.iio_device_find_channel(self.phy,b'voltage1',False)
        model = (self.iio.iio_context_get_attr_value(self.context,b'hw_model') or b'').lower().replace(b' ',b'')
        switchable = tezuka and (b'plutosky' in model or b'fishball' in model)
        if switchable and self._read_debug(RX_MODE) == 0:
            self.switch_input = True
            self.lanes += self.lanes[:1]
            self.rf_channels += (first,)
        elif second and all(lanes):
            if self.packed_format:
                raise DriverError('configuration','Para RX2 en modo 2R2T elegí Automático, CS16 o CF32. Usá 1R1T para conmutar RX2 con IQ8.')
            self.lanes += (lanes,)
            self.rf_channels += (second,)
        else:
            raise DriverError('configuration','El firmware del Pluto no expone RX2. Revisá el modo de recepción del equipo.')

    def _read_debug(self, name):
        value = ct.c_longlong()
        self._check(self.iio.iio_device_debug_attr_read_longlong(self.phy,name,ct.byref(value)),
                    'Leer el modo RX del Pluto')
        return value.value

    def _read_rx_register(self):
        value = ct.c_uint32()
        self._check(self.iio.iio_device_reg_read(self.phy,RX_ENABLE_REGISTER,ct.byref(value)),
                    'Leer la entrada RF del Pluto')
        return value.value

    def _write_route(self, input_number, bits):
        self._check(self.iio.iio_device_debug_attr_write_longlong(self.phy,RX_INPUT,input_number),
                    'Seleccionar la entrada RF del Pluto')
        value = (self._read_rx_register() & ~RX_ENABLE_MASK) | bits
        self._check(self.iio.iio_device_reg_write(self.phy,RX_ENABLE_REGISTER,value),
                    'Aplicar la entrada RF del Pluto')
        if self._read_rx_register() & RX_ENABLE_MASK != bits:
            raise DriverError('configuration','El Pluto no confirmó la conmutación de entrada RF.')

    def _select_route(self, channel):
        if not self.switch_input:
            return
        # Same bounded RX port switch as Tezuka's switch_rfinput.sh in 1R1T.
        if self.route is None:
            self.route = self._read_debug(RX_INPUT), self._read_rx_register() & RX_ENABLE_MASK
        self._write_route(channel + 1, 0x40 << channel)

    def _timeout(self, milliseconds):
        if milliseconds!=self.timeout_ms:
            self._check(self.iio.iio_context_set_timeout(self.context,milliseconds),'Ajustar el plazo IIO')
            self.timeout_ms=milliseconds

    @staticmethod
    def _check(status, action):
        if status<0:
            raise DriverError('disconnected' if -status==errno.ENODEV else 'driver',
                              f'{action}: {os.strerror(-status)} (IIO {status}).')
        return status

    def _read(self, channel, attr):
        buffer = ct.create_string_buffer(1024)
        result = self.iio.iio_channel_attr_read(channel,attr,buffer,len(buffer))
        length = self._check(result,'Leer '+attr.decode('ascii'))
        return buffer.raw[:length].decode('ascii').rstrip('\0').strip()

    def _write(self, channel, attr, value):
        result = self.iio.iio_channel_attr_write(channel,attr,str(value).encode('ascii'))
        self._check(result,'Configurar '+attr.decode('ascii'))

    def getNumChannels(self,direction):return len(self.rf_channels) if direction==self.soapy.SOAPY_SDR_RX else 0
    def hasHardwareTime(self):return False
    def getStreamFormats(self,*_):return ['CF32']
    def getSampleRateRange(self,*_):
        # libad9361 supplies the x4 FIR below the unfiltered 25 MHz / 12 floor.
        return [_Range(ceil(25e6/48),61.44e6)]
    def getFrequencyRange(self,*_):return [_Range(47.5e6,6e9)]
    def getBandwidthRange(self,*_):return [_Range(200e3,56e6)]
    def getGainRange(self,*_):return _Range(0.,73.)
    def hasGainMode(self,*_):return True
    def listAntennas(self,direction,channel):return self._read(self.rf_channels[channel],b'rf_port_select_available').split()
    def getAntenna(self,direction,channel):return self._read(self.rf_channels[channel],b'rf_port_select')
    def getGainMode(self,direction,channel):return self._read(self.rf_channels[channel],b'gain_control_mode')!='manual'
    def getGain(self,direction,channel):return float(self._read(self.rf_channels[channel],b'hardwaregain').split()[0])
    def getFrequency(self,*_):return float(self._read(self.lo,b'frequency'))
    def getBandwidth(self,*_):return float(self._read(self.rf_channels[0],b'rf_bandwidth'))
    def getSampleRate(self,*_):return float(self._read(self.clock_channel,b'sampling_frequency'))

    def setAntenna(self,direction,channel,value):self._write(self.rf_channels[channel],b'rf_port_select',value)
    def setGainMode(self,direction,channel,enabled):self._write(self.rf_channels[channel],b'gain_control_mode','slow_attack' if enabled else 'manual')
    def setGain(self,direction,channel,value):self._write(self.rf_channels[channel],b'hardwaregain',value)
    def setFrequency(self,direction,channel,value):self._write(self.lo,b'frequency',round(value))
    def setBandwidth(self,direction,channel,value):self._write(self.rf_channels[0],b'rf_bandwidth',round(value))

    def setSampleRate(self,direction,channel,value):
        if not self.network and value * self.stride > 60e6:
            raise DriverError('configuration','Esta tasa supera la capacidad de USB 2.0. Conectá el puerto Ethernet gigabit, elegí Red y usá su IP.')
        self._check(self.ad9361.ad9361_set_bb_rate(self.phy,round(value)),'Ajustar la tasa del AD9361')
        rate = int(self._read(self.rf_channels[0],b'sampling_frequency'))
        if self.getSampleRate()!=rate:
            self._write(self.clock_channel,b'sampling_frequency',rate)
        self._select_route(channel)
        # About 25 ms per network refill at high rates. Keep the DMA ring
        # bounded and slice it into smaller host blocks for processing.
        self.buffer_samples = (4096*ceil(rate/(40*4096)) if self.network and rate>=WIDEBAND_RATE
                               else BLOCK_SAMPLES)

    def setupStream(self,direction,fmt,channels):
        if direction!=self.soapy.SOAPY_SDR_RX or fmt!='CF32' or len(channels)!=1 or not 0<=channels[0]<len(self.lanes):
            raise DriverError('configuration','Elegí una entrada RX disponible en el Pluto.')
        self.selected_channel = channels[0]
        return 'packed_rx'

    def getStreamMTU(self,stream):return self.buffer_samples

    def activateStream(self,stream):
        for index in range(self.iio.iio_device_get_channels_count(self.rx)):
            self.iio.iio_channel_disable(self.iio.iio_device_get_channel(self.rx,index))
        self._select_route(self.selected_channel)
        for lane in self.lanes[self.selected_channel]:
            self.iio.iio_channel_enable(lane)
        if self.iio.iio_device_get_sample_size(self.rx)!=self.stride:
            raise DriverError('configuration','El dispositivo no expone el tamaño de muestra requerido para el formato RX.')
        if self.buffer_samples > BLOCK_SAMPLES:
            self._check(self.iio.iio_device_set_kernel_buffers_count(self.rx,8),'Preparar los búferes DMA del Pluto')
        self.buffer = self.iio.iio_device_create_buffer(self.rx,self.buffer_samples,False)
        if not self.buffer:
            raise DriverError('stream','No se pudo activar el búfer RX de Tezuka CS8.')
        if self.buffer_samples > BLOCK_SAMPLES:
            self.reader = ThreadPoolExecutor(1,thread_name_prefix='Pluto IQ8')
        return 0

    def readStream(self, stream, buffers, count, *, timeoutUs):
        import numpy as np
        result, packed = self.read_packed(count, timeoutUs)
        if result.ret > 0:
            pairs = np.frombuffer(packed,dtype='i1' if self.packed_format else '<i2').reshape(-1,2)
            scale = np.float32(1 / (128 if self.packed_format else 2048))
            np.multiply(pairs[:,0], scale, out=buffers[0].real[:result.ret])
            np.multiply(pairs[:,1], scale, out=buffers[0].imag[:result.ret])
        return result

    def read_packed(self, count, timeout_us):
        if self.offset==len(self.pending):
            if self.reader is None:
                status, data = self._refill(timeout_us)
            else:
                if self.refill is None:
                    self.refill = self.reader.submit(self._refill,timeout_us)
                try:
                    status, data = self.refill.result(timeout=timeout_us/1e6)
                except FutureTimeout:
                    return SimpleNamespace(ret=self.soapy.SOAPY_SDR_TIMEOUT,flags=0,timeNs=None),b''
                # Start the next libiio read as soon as this block is in host memory.
                self.refill = self.reader.submit(self._refill,timeout_us)
            if status:
                return SimpleNamespace(ret=status,flags=0,timeNs=None),b''
            self.pending=data
            self.offset=0
        available = min(count,(len(self.pending)-self.offset)//self.stride)
        start = self.offset
        self.offset+=available*self.stride
        return SimpleNamespace(ret=available,flags=0,timeNs=None),self.pending[start:self.offset]

    def _refill(self, timeout_us):
        self._timeout(max(1,ceil(timeout_us/1000)))
        size = self.iio.iio_buffer_refill(self.buffer)
        if size in (0,-errno.ETIMEDOUT,-errno.EAGAIN,-errno.EINTR):
            return self.soapy.SOAPY_SDR_TIMEOUT,b''
        if size==-errno.EOVERFLOW:
            return self.soapy.SOAPY_SDR_OVERFLOW,b''
        self._check(size,'Leer el búfer RX del Pluto')
        address = self.iio.iio_buffer_start(self.buffer)
        if not address or size%self.stride or size>self.stride*self.buffer_samples or self.iio.iio_buffer_step(self.buffer)!=self.stride:
            raise DriverError('response','El Pluto devolvió un bloque I/Q con empaquetado inválido.')
        return 0,ct.string_at(address,size)

    def deactivateStream(self,stream):
        if self.buffer:
            if self.reader is not None:
                self.iio.iio_buffer_cancel(self.buffer)
                self.reader.shutdown(wait=True,cancel_futures=True)
                self.reader = self.refill = None
            self.iio.iio_buffer_destroy(self.buffer)
            self.buffer=None
        self.pending=b''
        self.offset=0
        return 0

    def closeStream(self,stream):
        self.deactivateStream(stream)
        for lane in self.lanes[self.selected_channel]:
            self.iio.iio_channel_disable(lane)

    def close(self):
        if self.context:
            try:
                self.deactivateStream(None)
                if self.route is not None:
                    self._write_route(*self.route)
            finally:
                self.iio.iio_context_destroy(self.context)
                self.context=None
