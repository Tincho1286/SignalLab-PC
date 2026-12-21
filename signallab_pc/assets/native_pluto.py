"""Receive I/Q and select the physical RX input in a libiio 0.x context."""
import ctypes as ct
import errno
from math import ceil
import os
from pathlib import Path
import re
import sys
from queue import Empty, Full, Queue
from threading import Event, Thread
from types import SimpleNamespace
from time import monotonic, monotonic_ns

if __package__:
    from .driver_wire import DriverError
else:
    from driver_wire import DriverError


BLOCK_SAMPLES = 32_768
DMA_BUFFERS = 8
HOST_BUFFERS = 8
RX_RING_SLOTS = 8
MAX_RX_DMA_SAMPLES = 1_536_000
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
        self.applied_route = None
        self.rx_mode = None
        self.switch_input = False
        self.iio,self.ad9361 = _libraries() if libraries is None else libraries
        self.context = self.iio.iio_create_context_from_uri(uri.encode('ascii'))
        if not self.context:
            raise DriverError('connection',f'No se pudo abrir el Pluto mediante {uri}.')
        self.buffer = None
        self.buffer_samples = BLOCK_SAMPLES
        self.network = uri.startswith('ip:')
        self.pending = b''
        self.pending_bytes = 0
        self.pending_slot = None
        self.offset = 0
        self.timeout_ms = None
        self.stream_rate = None
        self.reader = None
        self.refill_queue = None
        self.refill_stop = None
        self.shared_refills = None
        self.free_slots = None
        self.refill_bytes = self.refill_ns = self.refill_wait_ns = 0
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
            model = (self.iio.iio_context_get_attr_value(self.context,b'hw_model') or b'').lower().replace(b' ',b'')
            sky = tezuka and (b'plutosky' in model or b'fishball' in model)
            if second_input or sky:
                self._enable_second_input(first, sky, required=second_input)
        except BaseException:
            self.close()
            raise

    def _channel(self, device, name, *, output=False):
        found = self.iio.iio_device_find_channel(device,name,output)
        if not found:
            raise DriverError('configuration','Falta el canal IIO '+name.decode('ascii')+' del Pluto.')
        return found

    def _enable_second_input(self, first, sky, *, required):
        names = (b'voltage2', b'voltage3')
        lanes = tuple(self.iio.iio_device_find_channel(self.rx,name,False) for name in names)
        second = self.iio.iio_device_find_channel(self.phy,b'voltage1',False)
        mode = None
        if sky:
            try:
                mode = self._read_debug(RX_MODE)
                self.rx_mode = mode
            except DriverError:
                if required and not (second and all(lanes)):
                    raise
        if mode == 0:
            self.switch_input = True
            self.lanes += self.lanes[:1]
            self.rf_channels += (first,)
        elif second and all(lanes):
            self.lanes += (lanes[:1] if self.packed_format else lanes,)
            self.rf_channels += (second,)
        elif required:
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
        if self._read_rx_register() & RX_ENABLE_MASK != bits or self._read_debug(RX_INPUT) != input_number:
            raise DriverError('configuration','El Pluto no confirmó la conmutación de entrada RF.')

    def _select_route(self, channel):
        if self.rx_mode is not None and self._read_debug(RX_MODE) != self.rx_mode:
            raise DriverError('configuration','El Pluto cambió de modo RX. Volvé a detectar los canales.')
        if not self.switch_input:
            return
        # Same bounded RX port switch as Tezuka's switch_rfinput.sh in 1R1T.
        current = self._read_debug(RX_INPUT), self._read_rx_register() & RX_ENABLE_MASK
        if self.applied_route is not None and current != self.applied_route:
            raise DriverError('configuration','La entrada RX cambió fuera de SignalLab. Volvé a abrir el equipo.')
        if self.route is None:
            self.route = current
        target = channel + 1, 0x40 << channel
        if target != current:
            self.applied_route = None
            self._write_route(*target)
        self.applied_route = target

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
    def setRxGainControlMode(self, direction, channel, mode):
        rf = self.rf_channels[channel]
        available = self._read(rf,b'gain_control_mode_available').split()
        if mode not in available:
            raise DriverError('configuration',f'El Pluto no admite AGC {mode}. Modos disponibles: {", ".join(available)}.')
        self._write(rf,b'gain_control_mode',mode)
        if self._read(rf,b'gain_control_mode')!=mode:
            raise DriverError('configuration','El Pluto no confirmó el modo AGC solicitado.')
    def setGain(self,direction,channel,value):self._write(self.rf_channels[channel],b'hardwaregain',value)
    def setFrequency(self,direction,channel,value):self._write(self.lo,b'frequency',round(value))
    def setBandwidth(self,direction,channel,value):self._write(self.rf_channels[0],b'rf_bandwidth',round(value))

    def setSampleRate(self,direction,channel,value):
        if not self.network and value * self.stride > 60e6:
            raise DriverError('configuration','Esta tasa supera la capacidad de USB 2.0. Conectá el puerto Ethernet gigabit, elegí Red y usá su IP.')
        # A no-op must not reset the FIR or undo a rate/decimation configured in Tezuka.
        current = self.getSampleRate()
        if round(value) != round(current):
            self._check(self.ad9361.ad9361_set_bb_rate(self.phy,round(value)),'Ajustar la tasa del AD9361')
            rate = int(self._read(self.rf_channels[0],b'sampling_frequency'))
            if self.getSampleRate()!=rate:
                self._write(self.clock_channel,b'sampling_frequency',rate)
        else:
            rate = current
        self.stream_rate = self.getSampleRate()
        self._select_route(channel)
        self._size_buffer(self.stream_rate)

    def _size_buffer(self, rate):
        # Each refill covers about 25 ms, also when the dashboard already has
        # the requested sample rate and configuring RX never calls setSampleRate.
        if not 0 < rate <= 61.44e6:
            raise DriverError('configuration','La tasa RX informada por el Pluto está fuera del intervalo admitido.')
        self.buffer_samples = max(BLOCK_SAMPLES,4096*ceil(rate/(40*4096)))

    def setupStream(self,direction,fmt,channels):
        if self.buffer:
            raise DriverError('stream','Detené la recepción antes de cambiar el canal RX.')
        if direction!=self.soapy.SOAPY_SDR_RX or fmt!='CF32' or len(channels)!=1 or not 0<=channels[0]<len(self.lanes):
            raise DriverError('configuration','Elegí una entrada RX disponible en el Pluto.')
        self.selected_channel = channels[0]
        self._size_buffer(self.getSampleRate())
        return 'packed_rx'

    def getStreamMTU(self,stream):return self.buffer_samples

    def active_route(self):
        mode = '1R1T' if self.switch_input else '2R2T' if len(self.lanes)>1 else None
        return dict(channel=self.selected_channel,mode=mode)

    def activateStream(self,stream):
        if self.buffer:
            raise DriverError('stream','Ya hay un búfer RX activo.')
        for index in range(self.iio.iio_device_get_channels_count(self.rx)):
            self.iio.iio_channel_disable(self.iio.iio_device_get_channel(self.rx,index))
        self._select_route(self.selected_channel)
        for lane in self.lanes[self.selected_channel]:
            self.iio.iio_channel_enable(lane)
        if self.iio.iio_device_get_sample_size(self.rx)!=self.stride:
            raise DriverError('configuration','El dispositivo no expone el tamaño de muestra requerido para el formato RX.')
        result = self.iio.iio_device_set_kernel_buffers_count(self.rx,DMA_BUFFERS)
        if result not in (-errno.ENOSYS,-errno.EOPNOTSUPP):
            self._check(result,'Preparar los búferes DMA del Pluto')
        self.stream_rate=self.getSampleRate()
        self.refill_bytes = self.refill_ns = self.refill_wait_ns = 0
        self._size_buffer(self.stream_rate)
        buffer = self.iio.iio_device_create_buffer(self.rx,self.buffer_samples,False)
        if not buffer:
            raise DriverError('stream','No se pudo activar el búfer RX del Pluto.')
        self.buffer = buffer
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
        if self.shared_refills is not None:
            raise DriverError('protocol','Usá el anillo RX negociado para leer el Pluto.')
        result, start, end = self._read_span(count, timeout_us)
        return result, memoryview(self.pending)[start:end]

    def attach_refill_ring(self, mapping):
        if self.buffer is None or self.reader is not None or self.shared_refills is not None:
            raise DriverError('protocol','La memoria RX debe prepararse antes de la primera lectura.')
        view = mapping.buf
        if (view.nbytes < RX_RING_SLOTS*self.buffer_samples*self.stride
                or view.readonly or not view.c_contiguous):
            raise DriverError('protocol','La memoria del anillo RX es insuficiente o de solo lectura.')
        self.shared_refills = mapping
        self.free_slots = Queue(maxsize=RX_RING_SLOTS)
        for slot in range(RX_RING_SLOTS):
            self.free_slots.put_nowait(slot)

    def read_ring(self, count, timeout_us):
        if self.shared_refills is None:
            raise DriverError('protocol','No se preparó el anillo RX.')
        result, start, _ = self._read_span(count, timeout_us)
        # Release a slot only on a subsequent request, after the client has
        # decoded the last reply for that slot.
        offset = self.pending_slot*self.buffer_samples*self.stride+start if result.ret>0 else None
        return result, offset

    def _read_span(self, count, timeout_us):
        if not self.buffer:
            raise DriverError('stream','Iniciá la recepción antes de leer muestras del Pluto.')
        if type(count) is not int or count <= 0 or type(timeout_us) is not int or timeout_us < 0:
            raise DriverError('protocol','Cantidad de muestras o plazo de lectura inválido.')
        if self.offset == self.pending_bytes:
            if self.pending_slot is not None:
                self.free_slots.put_nowait(self.pending_slot)
                self.pending_slot = None
            if self.reader is None:
                self.refill_queue = Queue(maxsize=HOST_BUFFERS)
                self.refill_stop = Event()
                self.reader = Thread(target=self._pump,args=(max(100_000,timeout_us),),name='Pluto IIO RX',daemon=True)
                self.reader.start()
            try:
                item = self.refill_queue.get(timeout=timeout_us/1e6)
            except Empty:
                return SimpleNamespace(ret=self.soapy.SOAPY_SDR_TIMEOUT,flags=0,timeNs=None),0,0
            if isinstance(item, Exception):
                raise item
            status, data, slot = item
            if status:
                return SimpleNamespace(ret=status,flags=0,timeNs=None),0,0
            self.pending_slot = slot
            self.pending_bytes = len(data) if slot is None else data
            if slot is None:
                self.pending = data
            self.offset = 0
        available = min(count,(self.pending_bytes-self.offset)//self.stride)
        start = self.offset
        self.offset+=available*self.stride
        return SimpleNamespace(ret=available,flags=0,timeNs=None),start,self.offset

    def _pump(self, timeout_us):
        next_rate_check = monotonic()+.5
        while not self.refill_stop.is_set():
            slot = None
            if self.free_slots is not None:
                try:
                    slot = self.free_slots.get_nowait()
                except Empty:
                    before = monotonic_ns()
                    try:
                        slot = self.free_slots.get(timeout=.05)
                    except Empty:
                        continue
                    finally:
                        self.refill_wait_ns += monotonic_ns()-before
            try:
                if monotonic() >= next_rate_check:
                    next_rate_check = monotonic()+.5
                    if self.getSampleRate()!=self.stream_rate:
                        raise DriverError('clock_changed','El Pluto cambió su reloj RX. El flujo debe abrir un segmento nuevo.')
                status, data = self._refill(timeout_us, slot)
                item = (status, data, slot)
            except Exception as error:
                item = error
            if slot is not None and (isinstance(item, Exception) or item[0]):
                self.free_slots.put_nowait(slot)
            while not self.refill_stop.is_set():
                try:
                    self.refill_queue.put(item, timeout=.05)
                    break
                except Full:
                    continue
            if isinstance(item, Exception):
                return

    def _refill(self, timeout_us, slot):
        self._timeout(max(1,ceil(timeout_us/1000)))
        before = monotonic_ns()
        size = self.iio.iio_buffer_refill(self.buffer)
        self.refill_ns += monotonic_ns()-before
        if size in (0,-errno.ETIMEDOUT,-errno.EAGAIN,-errno.EINTR):
            return self.soapy.SOAPY_SDR_TIMEOUT,b''
        if size==-errno.EOVERFLOW:
            return self.soapy.SOAPY_SDR_OVERFLOW,b''
        self._check(size,'Leer el búfer RX del Pluto')
        address = self.iio.iio_buffer_start(self.buffer)
        if not address or size%self.stride or size>self.stride*self.buffer_samples or self.iio.iio_buffer_step(self.buffer)!=self.stride:
            raise DriverError('response','El Pluto devolvió un bloque I/Q con empaquetado inválido.')
        self.refill_bytes += size
        if slot is not None:
            offset = slot*self.buffer_samples*self.stride
            destination = ct.addressof(ct.c_char.from_buffer(self.shared_refills.buf, offset))
            ct.memmove(destination, address, size)
            return 0, size
        return 0,ct.string_at(address,size)

    def refill_statistics(self):
        return {'bytes':self.refill_bytes, 'reading_ns':self.refill_ns, 'waiting_ns':self.refill_wait_ns}

    def deactivateStream(self,stream):
        if self.buffer:
            if self.reader is not None:
                self.refill_stop.set()
                self.iio.iio_buffer_cancel(self.buffer)
                self.reader.join()
                self.reader = self.refill_queue = self.refill_stop = None
            self.iio.iio_buffer_destroy(self.buffer)
            self.buffer=None
        self.pending=b''
        self.pending_bytes=0
        self.pending_slot=None
        self.shared_refills=None
        self.free_slots=None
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
                if self.route is not None and self.rx_mode == self._read_debug(RX_MODE):
                    current = self._read_debug(RX_INPUT), self._read_rx_register() & RX_ENABLE_MASK
                    # Roll back an incomplete switch. Respect a later external selection.
                    if current != self.route and self.applied_route in (None,current):
                        self._write_route(*self.route)
            finally:
                self.iio.iio_context_destroy(self.context)
                self.context=None


class PlutoTxSwitch:
    """Switch the physical TX port only on verified Tezuka 1R1T hardware."""
    INPUT = b'adi,1rx-1tx-mode-use-tx-num'
    REGISTER = 0x002
    MASK = 0xC0

    def __init__(self,iio,phy):
        self.iio,self.phy=iio,phy
        self.original=None
        self.selected=None

    def current(self):
        value=ct.c_longlong();register=ct.c_uint32()
        PackedPlutoRx._check(self.iio.iio_device_debug_attr_read_longlong(self.phy,self.INPUT,ct.byref(value)),'Consultar la salida TX')
        PackedPlutoRx._check(self.iio.iio_device_reg_read(self.phy,self.REGISTER,ct.byref(register)),'Consultar el registro TX')
        return value.value,register.value

    def write(self,number,bits):
        _,register=self.current()
        PackedPlutoRx._check(self.iio.iio_device_debug_attr_write_longlong(self.phy,self.INPUT,number),'Seleccionar salida TX')
        PackedPlutoRx._check(self.iio.iio_device_reg_write(self.phy,self.REGISTER,(register & ~self.MASK)|bits),'Aplicar salida TX')
        if not self.matches(number,bits):raise DriverError('configuration','El Pluto no confirmó la salida física TX.')

    def matches(self,number,bits):
        actual,register=self.current()
        return actual==number and register & self.MASK==bits

    def check_mode(self):
        mode=ct.c_longlong()
        PackedPlutoRx._check(self.iio.iio_device_debug_attr_read_longlong(self.phy,RX_MODE,ct.byref(mode)),'Consultar el modo físico TX')
        if mode.value!=0:raise DriverError('configuration','El Pluto ya no está configurado en 1R1T.')

    def select(self,channel):
        self.check_mode()
        if channel not in (0,1) or self.original is not None:
            raise DriverError('configuration','Elegí una única salida física TX.')
        number,register=self.current();self.original=number,register & self.MASK
        self.selected=channel
        try:self.write(channel+1,0x40<<channel)
        except BaseException:
            self.restore();raise

    def verify(self,channel):
        self.check_mode()
        if self.selected!=channel or not self.matches(channel+1,0x40<<channel):
            raise DriverError('configuration','La salida física TX cambió después de la autorización.')

    def restore(self):
        if self.original is not None:
            self.check_mode()
            self.write(*self.original)
            self.original=self.selected=None


class PlutoIioTx:
    """One noncyclic TX stream through the AD9361 and its IIO DAC."""

    @classmethod
    def probe(cls, uri, soapy):
        if not re.fullmatch(r'(?:usb:[0-9.]+|ip:[A-Za-z0-9.-]+)',uri):
            return None
        try:
            iio, ad9361 = _libraries()
            if isinstance(iio, ct.CDLL):
                _bind(iio, (('iio_buffer_first',_P,(_P,_P)),
                            ('iio_buffer_push_partial',ct.c_ssize_t,(_P,_N))))
        except (DriverError, AttributeError):
            return None
        context = iio.iio_create_context_from_uri(uri.encode('ascii'))
        if not context:
            return None
        try:
            version = (iio.iio_context_get_attr_value(context,b'fw_version') or b'').lower()
            model = (iio.iio_context_get_attr_value(context,b'hw_model') or b'').lower().replace(b' ',b'')
            if not version.startswith(b'tezuka') or not any(name in model for name in (b'plutosky',b'fishball')):
                return None
            tx = cls(iio, ad9361, context, soapy)
            context = None
            return tx
        finally:
            if context:
                iio.iio_context_destroy(context)

    def __init__(self, iio, ad9361, context, soapy):
        self.iio, self.ad9361, self.context, self.soapy = iio, ad9361, context, soapy
        self.timeout_ms = None
        self.buffer = None
        self.selected = None
        self.armed = False
        self.switch = None
        self._timeout(1000)
        self.phy = iio.iio_context_find_device(context,b'ad9361-phy')
        self.dac = iio.iio_context_find_device(context,b'cf-ad9361-dds-core-lpc')
        if not self.phy or not self.dac:
            raise DriverError('configuration','Falta el DAC de transmisión IIO del Pluto.')
        self.lo = self._channel(self.phy,b'altvoltage1',output=True)
        self.first_dac = self._channel(self.dac,b'voltage0',output=True)
        first = self._channel(self.phy,b'voltage0',output=True)
        self.mode = self._read_debug(RX_MODE)
        self.rf = [first]
        self.lanes = [(self.first_dac,self._channel(self.dac,b'voltage1',output=True))]
        if self.mode == 0:
            self.switch = PlutoTxSwitch(iio,self.phy)
            self.switch.current()
            self.rf.append(first)
            self.lanes.append(self.lanes[0])
        else:
            second = iio.iio_device_find_channel(self.phy,b'voltage1',True)
            lanes = tuple(iio.iio_device_find_channel(self.dac,name,True) for name in (b'voltage2',b'voltage3'))
            if second and all(lanes):
                self.rf.append(second)
                self.lanes.append(lanes)
        self._read(self.lo,b'powerdown')

    _channel = PackedPlutoRx._channel
    _check = staticmethod(PackedPlutoRx._check)
    _read = PackedPlutoRx._read
    _write = PackedPlutoRx._write
    _read_debug = PackedPlutoRx._read_debug
    _timeout = PackedPlutoRx._timeout

    def getNumChannels(self,direction):
        return len(self.lanes) if direction == self.soapy.SOAPY_SDR_TX else 0

    def hasHardwareTime(self):return False
    def hasGainMode(self,*_):return False
    def getStreamFormats(self,*_):return ['CF32']
    def getSampleRateRange(self,*_):return [_Range(min(self.getSampleRate(),ceil(25e6/48)),61.44e6)]
    def getFrequencyRange(self,*_):return [_Range(47.5e6,6e9)]
    def getBandwidthRange(self,*_):return [_Range(200e3,56e6)]
    def getGainRange(self,*_):return _Range(0,89.)
    def listAntennas(self,direction,channel):return self._read(self.rf[channel],b'rf_port_select_available').split()
    def getAntenna(self,direction,channel):return self._read(self.rf[channel],b'rf_port_select')
    def getGain(self,direction,channel):return 89.+float(self._read(self.rf[channel],b'hardwaregain').split()[0])
    def getFrequency(self,*_):return float(self._read(self.lo,b'frequency'))
    def getBandwidth(self,direction,channel):return float(self._read(self.rf[channel],b'rf_bandwidth'))
    def getSampleRate(self,*_):return float(self._read(self.first_dac,b'sampling_frequency'))
    def setAntenna(self,direction,channel,value):self._write(self.rf[channel],b'rf_port_select',value)
    def setGain(self,direction,channel,value):self._write(self.rf[channel],b'hardwaregain',value-89.)
    def setFrequency(self,direction,channel,value):self._write(self.lo,b'frequency',round(value))
    def setBandwidth(self,direction,channel,value):self._write(self.rf[channel],b'rf_bandwidth',round(value))

    def setSampleRate(self,direction,channel,value):
        if self.getSampleRate() != value:
            self._check(self.ad9361.ad9361_set_bb_rate(self.phy,round(value)),'Ajustar Fs de TX')
            if self.getSampleRate() != value:
                self._write(self.first_dac,b'sampling_frequency',round(value))

    def _power(self, enabled):
        expected = '0' if enabled else '1'
        self._write(self.lo,b'powerdown',expected)
        if self._read(self.lo,b'powerdown') != expected:
            raise DriverError('configuration','El Pluto no confirmó el estado de su oscilador TX.')

    def prepare_burst(self, channel, buffer_samples):
        if self.selected is not None or not 0<=channel<len(self.lanes) or self._read_debug(RX_MODE)!=self.mode:
            raise DriverError('configuration','Volvé a verificar y autorizar una salida TX del Pluto.')
        self._power(False)
        self.buffer_samples = min(8192,buffer_samples)
        self.armed = True
        self.selected = channel
        try:
            if self.switch is not None:
                self.switch.select(channel)
        except BaseException as error:
            try:
                self.deactivateStream(None)
            except Exception as cleanup:
                error.add_note(str(cleanup))
            raise

    def setupStream(self,direction,fmt,channels):
        if not self.armed or direction!=self.soapy.SOAPY_SDR_TX or fmt!='CF32' or list(channels)!=[self.selected]:
            raise DriverError('configuration','El Pluto requiere la salida I/Q autorizada para TX.')
        if self._read_debug(RX_MODE)!=self.mode:
            raise DriverError('configuration','El Pluto cambió de modo. Volvé a elegir y autorizar el canal TX.')
        return 'pluto_tx'

    def getStreamMTU(self,stream):return self.buffer_samples

    def activateStream(self,stream):
        if not self.armed or self.selected is None or self.buffer:
            raise DriverError('configuration','Se requiere una salida TX autorizada y sin otro búfer activo.')
        if self._read_debug(RX_MODE)!=self.mode:
            raise DriverError('configuration','Cambió el modo del Pluto antes de activar TX.')
        if self.switch is not None:
            self.switch.verify(self.selected)
        for index in range(self.iio.iio_device_get_channels_count(self.dac)):
            self.iio.iio_channel_disable(self.iio.iio_device_get_channel(self.dac,index))
        for lane in self.lanes[self.selected]:
            self.iio.iio_channel_enable(lane)
        if self.iio.iio_device_get_sample_size(self.dac)!=4:
            raise DriverError('configuration','El DAC del Pluto no confirmó un canal intercalado de 16 bits I/Q.')
        buffer = self.iio.iio_device_create_buffer(self.dac,self.buffer_samples,False)
        if not buffer:
            raise DriverError('stream','No se pudo abrir el búfer TX no cíclico.')
        self.buffer = buffer
        start = self.iio.iio_buffer_start(self.buffer)
        first = tuple(self.iio.iio_buffer_first(self.buffer,lane) for lane in self.lanes[self.selected])
        if not start or first != (start,start+2) or self.iio.iio_buffer_step(self.buffer)!=4:
            raise DriverError('response','El búfer TX no coincide con el orden I/Q del canal seleccionado.')
        self._power(True)
        return 0

    def writeStream(self,stream,buffers,count,*,flags,timeoutUs):
        import numpy as np

        if not self.armed or not self.buffer or not 1<=count<=self.buffer_samples:
            raise DriverError('stream','No hay un búfer TX válido para las muestras autorizadas.')
        samples = buffers[0][:count]
        packed = np.empty((count,2),dtype='<i2')
        packed[:,0] = np.trunc(samples.real * np.float32(32767.998))
        packed[:,1] = np.trunc(samples.imag * np.float32(32767.998))
        address = self.iio.iio_buffer_start(self.buffer)
        if not address:
            raise DriverError('response','El búfer TX dejó de estar disponible.')
        ct.memmove(address,packed.ctypes.data,packed.nbytes)
        self._timeout(max(1,ceil(timeoutUs/1000)))
        written = self._check(self.iio.iio_buffer_push_partial(self.buffer,count),'Enviar el bloque TX de I/Q')
        if written != packed.nbytes:
            raise DriverError('response','El Pluto no confirmó el bloque TX completo.')
        return SimpleNamespace(ret=count)

    def deactivateStream(self,stream):
        if self.selected is None:
            return 0
        # Revoke authorization even if shutdown fails. Keep the lane until
        # power-down and restoration succeed so close() can retry cleanup.
        self.armed = False
        try:
            self._timeout(900)
            self._power(False)
        finally:
            if self.buffer:
                self.iio.iio_buffer_destroy(self.buffer)
                self.buffer = None
            for lane in self.lanes[self.selected]:
                self.iio.iio_channel_disable(lane)
        if self.switch is not None:
            self.switch.restore()
        self.selected = None
        return 0

    def closeStream(self,stream):
        self.deactivateStream(stream)

    def close(self):
        if self.context:
            try:
                self.deactivateStream(None)
            finally:
                self.iio.iio_context_destroy(self.context)
                self.context = None
