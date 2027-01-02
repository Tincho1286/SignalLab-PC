"""Optional SoapySDR receive adapter for RTL-SDR, PlutoSDR, UHD and other drivers."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from importlib import import_module
from operator import index
import re
from threading import Event
from time import monotonic

import numpy as np

from .assets.native_soapy import device_arguments
from .execution import ExecutionContext
from .experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock, _finite, _json_document
from .model import Signal
from .jobs import OperationCancelled
from .operation_provenance import settings_digest
from .sdr_device import (
    ChannelCapabilities, ConfiguredSdr, DeviceCapabilities, DeviceDescriptor, SdrConfiguration,
    SdrError, SdrTelemetry, SettingRange, admit_configuration, check_timeout,
)


def _binding():
    try:
        api = import_module('SoapySDR')
    except ModuleNotFoundError as error:
        if error.name == 'SoapySDR':
            raise SdrError('missing_driver', 'Instalá SoapySDR y el módulo del fabricante para detectar equipos.') from error
        raise SdrError('incompatible_driver', f'El enlace de SoapySDR no carga: {error}.') from error
    except (ImportError, OSError) as error:
        raise SdrError('incompatible_driver', f'El enlace de SoapySDR no carga: {error}.') from error
    if not hasattr(api, 'Device') or not hasattr(api, 'SOAPY_SDR_RX'):
        raise SdrError('incompatible_driver', 'Se necesita el enlace oficial de Python para SoapySDR.')
    return api


def _error(action, error):
    if isinstance(error,SdrError):
        return SdrError(error.code,f'{action}: {error}')
    message = str(error)
    lowered = message.casefold()
    if any(token in lowered for token in ('permission', 'access denied', 'eacces')):
        code = 'permission'
    elif any(token in lowered for token in ('busy', 'claimed', 'ebusy')):
        code = 'busy'
    elif any(token in lowered for token in ('disconnect', 'no such device', 'enodev', 'not connected')):
        code = 'disconnected'
    else:
        code = 'driver'
    return SdrError(code, f'{action}: {message}')


def discover_soapy(driver=None, *, binding=None):
    """Enumerate on explicit request. Driver installation stays outside discovery."""
    if driver is not None and (not isinstance(driver, str) or not driver.isascii() or not driver.replace('_', '').isalnum() or len(driver)>32):
        raise ValueError('Ingresá una clave de driver válida.')
    api = binding if binding is not None else _binding()
    try:
        found = api.Device.enumerate(device_arguments(api, {} if driver is None else {'driver': driver}))
        version = str(api.getLibVersion())
    except OperationCancelled:
        raise
    except Exception as error:
        raise _error('No se pudo enumerar SDR', error) from error
    devices = []
    for item in found:
        data = {str(key): str(value) for key, value in dict(item).items()}
        drive = data.get('driver', driver or 'unknown')
        if driver is not None and drive != driver:
            continue
        if drive != 'unknown':
            data['driver'] = drive
        label = data.get('label', f'{drive} · {data.get("serial", "SDR")}')
        identity = settings_digest(data)
        devices.append(DeviceDescriptor('soapy', identity, label, drive, tuple(sorted(data.items())), driver_version=version))
    return tuple(devices)


def _network_host(host):
    from ipaddress import IPv4Address
    host = host.strip()
    try:
        host = str(IPv4Address(host))
    except ValueError:
        labels = host.removesuffix('.').split('.')
        if (not 1 <= len(host) <= 253 or all(label.isdecimal() for label in labels)
                or not all(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?',label) for label in labels)):
            raise ValueError('Ingresá la dirección IPv4 o el nombre de red del dispositivo.') from None
    return host


def pluto_network_descriptor(host):
    """Select an explicit libiio URI without using the device list."""
    host = _network_host(host.strip().removeprefix('ip:'))
    address = {'driver':'plutosdr','uri':'ip:'+host}
    return DeviceDescriptor('soapy',settings_digest(address),'PlutoSDR · '+host,'plutosdr',tuple(sorted(address.items())))


def remote_network_descriptor(host, port, driver=None):
    from .assets.native_soapy import validate_driver
    host = _network_host(host)
    validate_driver(driver)
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('El puerto del servidor debe estar entre 1 y 65535.')
    address = {'driver':'remote','remote':f'{host}:{port}','remote:timeout':'1000000'}
    if driver:
        address['remote:driver'] = driver
    label = 'SoapyRemote · '+host+(' · '+driver if driver else '')
    return DeviceDescriptor('soapy',settings_digest(address),label,'remote',tuple(sorted(address.items())))


def pluto_packed_rx(descriptor):
    address = dict(descriptor.address)
    if descriptor.driver not in ('plutosdr','tezuka') or not address.get('uri','').startswith(('usb:','ip:')):
        raise ValueError('Tezuka CS8 requiere un Pluto con una dirección USB o IP explícita.')
    return replace(descriptor,address=tuple(sorted({**address,'tezuka_format':'CS8'}.items())))


def tx_descriptor(descriptor):
    """Request the verified Tezuka TX route only for a separate TX session."""
    address=dict(descriptor.address)
    if descriptor.driver in ('plutosdr','tezuka') and address.get('uri','').startswith(('usb:','ip:')):
        for key in ('signallab_rx_format','signallab_pluto_iio','signallab_second_rx','tezuka_format'):
            address.pop(key,None)
        address['signallab_pluto_tx']='1'
        return replace(descriptor,address=tuple(sorted(address.items())))
    return descriptor


def _ranges(values):
    return tuple(SettingRange(r.minimum(), r.maximum(), r.step()) for r in values)


def _channel(device, direction, index):
    rate_ranges = _ranges(device.getSampleRateRange(direction, index))
    if not rate_ranges:
        rate_ranges = tuple(SettingRange(rate, rate) for rate in device.listSampleRates(direction, index))
    bandwidth = _ranges(device.getBandwidthRange(direction, index))
    if not bandwidth:
        bandwidth = tuple(SettingRange(width, width) for width in device.listBandwidths(direction, index) if width > 0)
    return ChannelCapabilities(index, rate_ranges, _ranges(device.getFrequencyRange(direction, index)), bandwidth,
                               (_ranges([device.getGainRange(direction, index)])[0],),
                               tuple(device.listAntennas(direction, index)), tuple(device.getStreamFormats(direction, index)),
                               bool(device.hasGainMode(direction, index)))


def _capabilities(device, api):
    rx, tx = api.SOAPY_SDR_RX, api.SOAPY_SDR_TX
    counts = device.getNumChannels(rx), device.getNumChannels(tx)
    if any(not 0 <= count <= 256 for count in counts):
        raise SdrError('incompatible_driver', 'El driver anunció una cantidad de canales inválida.')
    return DeviceCapabilities(tuple(_channel(device, rx, ch) for ch in range(counts[0])),
                              tuple(_channel(device, tx, ch) for ch in range(counts[1])), bool(device.hasHardwareTime()))


def _admit_pluto_rx(request, capabilities):
    channel = next((item for item in capabilities if item.index == request.channel), None)
    bandwidth = channel.bandwidth_hz if channel is not None else ()
    # Legacy SoapyPluto maps its example bandwidths to singleton ranges.
    # Let the firmware decide when those entries contain no continuous range.
    if (request.bandwidth_hz is not None and 200e3 <= request.bandwidth_hz <= 56e6
            and len(bandwidth) > 1 and all(item.minimum == item.maximum for item in bandwidth)):
        admit_configuration(replace(request, bandwidth_hz=None), capabilities)
        return request
    return admit_configuration(request, capabilities)


class SoapySdr:
    def __init__(self, descriptor, *, binding=None):
        if not isinstance(descriptor, DeviceDescriptor) or descriptor.provider != 'soapy':
            raise ValueError('Elegí un dispositivo detectado por SoapySDR.')
        self.descriptor = descriptor
        self.capabilities = DeviceCapabilities(())
        self.configuration = None
        self._api = binding
        self._device = None
        self._stream = None
        self._telemetry = SdrTelemetry()
        self._started = False
        self._tx_stop = Event()

    @property
    def telemetry(self):
        return self._telemetry

    def open(self):
        if self._device is not None:
            raise SdrError('busy', 'El dispositivo ya se encuentra abierto.')
        api = self._api if self._api is not None else _binding()
        try:
            address = dict(self.descriptor.address)
            if self.descriptor.driver != 'unknown':
                address.setdefault('driver', self.descriptor.driver)
            device = api.Device(device_arguments(api, address))
            capabilities = _capabilities(device, api)
        except OperationCancelled:
            raise
        except SdrError:
            raise
        except Exception as error:
            raise _error('No se pudo abrir el SDR', error) from error
        self._api, self._device, self.capabilities = api, device, capabilities
        self._telemetry = replace(self.telemetry, state='idle', reconnects=self.telemetry.reconnects+(self.telemetry.state == 'disconnected'))

    def _apply_settings(self, request, direction, capabilities):
        pluto_rx = direction == self._api.SOAPY_SDR_RX and self.descriptor.driver.casefold() in ('plutosdr', 'tezuka')
        accepted = _admit_pluto_rx(request, capabilities) if pluto_rx else admit_configuration(request, capabilities)
        if accepted.format != 'CF32':
            raise SdrError('configuration', 'Este adaptador requiere CF32 para intercambiar muestras I/Q.')
        device, channel = self._device, accepted.channel
        direct_pluto = pluto_rx and dict(self.descriptor.address).get('uri','').startswith(('usb:','ip:'))
        if not direct_pluto or float(device.getSampleRate(direction,channel))!=accepted.sample_rate_hz:
            device.setSampleRate(direction, channel, accepted.sample_rate_hz)
        device.setFrequency(direction, channel, accepted.center_hz)
        if accepted.bandwidth_hz is not None:
            device.setBandwidth(direction, channel, accepted.bandwidth_hz)
        if accepted.agc_mode is not None:
            select_mode = getattr(device,'setRxGainControlMode',None)
            if direction!=self._api.SOAPY_SDR_RX or select_mode is None:
                raise SdrError('configuration','El controlador no permite seleccionar el modo AGC de recepción.')
            select_mode(direction,channel,accepted.agc_mode)
        elif device.hasGainMode(direction, channel):
            device.setGainMode(direction, channel, accepted.agc)
        if accepted.gain_db is not None:
            device.setGain(direction, channel, accepted.gain_db)
        if accepted.antenna is not None:
            device.setAntenna(direction, channel, accepted.antenna)
        bandwidth = float(device.getBandwidth(direction, channel))
        if pluto_rx and accepted.bandwidth_hz is not None and not np.isclose(
                bandwidth, accepted.bandwidth_hz, rtol=.01, atol=1.):
            effective_bw = f'{bandwidth/1e6:g} MHz' if bandwidth > 0 else 'sin lectura disponible'
            raise SdrError('configuration', f'El Pluto no confirmó el ancho de banda RF de {accepted.bandwidth_hz/1e6:g} MHz. '
                           f'Lectura del equipo: {effective_bw}. Probá un ancho menor o dejá el ajuste en automático.')
        agc = bool(device.getGainMode(direction, channel)) if device.hasGainMode(direction, channel) else False
        effective = replace(accepted, sample_rate_hz=device.getSampleRate(direction, channel),
                            center_hz=device.getFrequency(direction, channel), agc=agc,
                            bandwidth_hz=bandwidth if bandwidth > 0 else None,
                            gain_db=None if agc else device.getGain(direction, channel),
                            antenna=device.getAntenna(direction, channel) or None)
        return ConfiguredSdr(request, accepted, effective)

    def current_rx_rate(self, channel):
        if self._device is None or not any(cap.index==channel for cap in self.capabilities.rx):
            raise SdrError('configuration','El equipo no anuncia ese canal RX.')
        try:
            rate=float(self._device.getSampleRate(self._api.SOAPY_SDR_RX,channel))
        except Exception as error:
            raise _error('No se pudo leer Fs del equipo',error) from error
        if not np.isfinite(rate) or rate <= 0:
            raise SdrError('configuration','El SDR no devolvió una tasa de recepción válida.')
        return rate

    def configure(self, request):
        if self.telemetry.state != 'idle':
            raise SdrError('busy', 'Detené la adquisición antes de cambiar los ajustes.')
        self.configuration = None
        try:
            self.configuration = self._apply_settings(request, self._api.SOAPY_SDR_RX, self.capabilities.rx)
        except OperationCancelled:
            raise
        except SdrError as error:
            if error.code in ('disconnected','timeout'):self._mark_disconnected()
            raise
        except Exception as error:
            failure=_error('No se pudo configurar RX', error)
            if failure.code=='disconnected':self._mark_disconnected()
            raise failure from error
        return self.configuration

    def start_rx(self, *, execution=None):
        if self.telemetry.state != 'idle' or self.configuration is None:
            raise SdrError('state', 'Abrí y configurá el dispositivo antes de iniciar RX.')
        ctx = execution or ExecutionContext()
        ctx.checkpoint()
        device, config = self._device, self.configuration.effective
        stream = None
        try:
            stream = device.setupStream(self._api.SOAPY_SDR_RX, config.format, [config.channel])
            mtu = int(device.getStreamMTU(stream))
            count = min(mtu, config.buffer_samples) if mtu > 0 else config.buffer_samples
            buffer = np.empty(count, dtype=np.complex64)
            code = device.activateStream(stream)
            if code != 0:
                raise SdrError('stream', f'El driver rechazó la activación RX ({code}).')
        except Exception as error:
            if stream is not None:
                try:
                    self._release_stream(stream)
                except Exception as cleanup:
                    error.add_note(f'Falló la limpieza de RX: {cleanup}')
                    self._mark_disconnected()
            if isinstance(error,OperationCancelled):raise
            failure=error if isinstance(error,SdrError) else _error('No se pudo iniciar RX',error)
            if failure.code in ('disconnected','timeout'):self._mark_disconnected()
            if failure is error:raise
            raise failure from error
        self._stream, self._buffer = stream, buffer
        self._pending_loss = False
        self._context = None
        self._anchor_ns = None
        self._anchor_index = None
        self._next_index = 0
        self._restart_next_read = self._started
        self._started = True
        self._telemetry = replace(self.telemetry, state='receiving')

    def _release_stream(self, stream, *, deactivate=True):
        device = self._device
        try:
            if deactivate:
                code = device.deactivateStream(stream)
                if code != 0:
                    raise SdrError('stream', f'El driver rechazó la detención ({code}).')
        finally:
            device.closeStream(stream)

    def _context_at_read(self, time_ns):
        config = self.configuration.effective
        timed = time_ns is not None
        self._anchor_ns, self._anchor_index = time_ns, self._next_index
        clock = ExperimentalClock(config.sample_rate_hz, self._next_index, anchor_time_s=0. if timed else None,
                                  source='hardware' if timed else 'unknown')
        document = {'driver': self.descriptor.driver, 'driver_version': self.descriptor.driver_version,
                    'requested': asdict(self.configuration.requested), 'effective': asdict(config),
                    'device_time_anchor_ns': time_ns}
        address = dict(self.descriptor.address)
        encoding = getattr(self,'input_encoding',None)
        if encoding is not None:
            document['driver_iq_format'] = encoding
        if encoding == 'CS8 por libiio (Tezuka)' or address.get('tezuka_format')=='CS8':
            document['transport_iq_format']='CS8'
        elif encoding == 'CS16 por libiio':
            document['transport_iq_format']='CS16'
        if (route:=getattr(self,'rx_route',None)) is not None:
            document['rx_route']=route
        if (driver_info:=getattr(self._api,'driver_info',None)) is not None:
            document['driver_runtime']=driver_info
        # These transport paths explicitly divide integer codes by their
        # full-scale value before delivering the scientific I/Q block.
        full_scale = 1. if encoding in ('CS8 por libiio (Tezuka)', 'CS16 por libiio', 'CS8', 'CS12', 'CS16', 'CS32') else None
        return ExperimentalContext(clock, center_hz=config.center_hz, bandwidth_hz=config.bandwidth_hz,
                                   gain_db=config.gain_db, sample_format='cf32_le' if np.little_endian else 'cf32_be',
                                   device=self.descriptor.identity, index_basis='observed', configuration_json=_json_document(document),
                                   full_scale=full_scale)

    def read(self, *, timeout_ms=100, execution=None):
        check_timeout(timeout_ms)
        if self._stream is None:
            raise SdrError('state', 'Iniciá RX antes de leer muestras.')
        ctx = execution or ExecutionContext()
        ctx.checkpoint()
        complete_payload = getattr(self._device,'complete_rx_payload',False) is True
        try:
            if not complete_payload:
                self._buffer.fill(complex(float('nan'),float('nan')))
            result = self._device.readStream(self._stream, [self._buffer], len(self._buffer), timeoutUs=timeout_ms*1000)
        except OperationCancelled:
            raise
        except Exception as error:
            failure = _error('Falló la lectura del SDR', error)
            self._fail_read(failure)
            raise failure from error
        try:
            if isinstance(result.ret,(bool,np.bool_)):raise TypeError('contador booleano')
            count=index(result.ret)
        except (AttributeError,TypeError,ValueError,OverflowError) as error:
            failure=SdrError('response','El controlador devolvió una cantidad RX no entera.')
            self._fail_read(failure)
            raise failure from error
        if count in (0, self._api.SOAPY_SDR_TIMEOUT):
            self._telemetry = replace(self.telemetry, timeouts=self.telemetry.timeouts+1)
            raise TimeoutError('El SDR no entregó muestras dentro del plazo.')
        if count == self._api.SOAPY_SDR_OVERFLOW:
            self._telemetry = replace(self.telemetry, overflows=self.telemetry.overflows+1,
                                      unknown_loss_events=self.telemetry.unknown_loss_events+1)
            self._pending_loss = True
            raise SdrError('overrun', 'El driver señaló saturación RX. La cantidad de muestras perdidas es desconocida.')
        if not 1 <= count <= len(self._buffer):
            failure = SdrError('stream', f'El driver devolvió un estado de lectura inválido ({count}).')
            self._fail_read(failure)
            raise failure
        try:
            flags=index(result.flags)
            time_ns=index(result.timeNs) if flags & self._api.SOAPY_SDR_HAS_TIME else None
            if not complete_payload and not np.isfinite(self._buffer[:count]).all():
                raise ValueError('muestras no finitas o buffer incompleto')
            if time_ns is not None and not -(2**63)<=time_ns<2**63:
                raise ValueError('marca de tiempo fuera del entero de 64 bits')
            if time_ns is not None and self._anchor_ns is not None and not self._pending_loss:
                rate = self.configuration.effective.sample_rate_hz
                ticks = (time_ns-self._anchor_ns)*rate/1e9
                if abs(ticks-(self._next_index-self._anchor_index))>.5:
                    self._pending_loss = True
                    self._telemetry = replace(self.telemetry, unknown_loss_events=self.telemetry.unknown_loss_events+1)
            restart = self._restart_next_read or self._pending_loss or self._context is not None and self._anchor_ns is None and time_ns is not None
            if self._context is None or restart:
                self._context = self._context_at_read(time_ns)
            block = SampleBlock(self._buffer[:count], self._next_index, self._context, 'restart' if restart else 'continuous',
                                None if self._pending_loss else 0)
        except (AttributeError,TypeError,ValueError,OverflowError) as error:
            failure=SdrError('response',f'El bloque RX del controlador es inválido: {error}.')
            self._fail_read(failure)
            raise failure from error
        self._pending_loss = False
        self._restart_next_read = False
        self._next_index = block.next_index
        self._telemetry = replace(self.telemetry, samples=self.telemetry.samples+count)
        ctx.checkpoint()
        return block

    def _fail_read(self, failure):
        try:
            self.stop_rx()
        except Exception as error:
            failure.add_note(f'Falló la limpieza del flujo: {error}')
        if failure.code == 'disconnected':
            self._mark_disconnected()

    def _mark_disconnected(self):
        self._device=None
        self.configuration=None
        self._telemetry=replace(self.telemetry,state='disconnected')

    def stop_rx(self):
        stream, self._stream = self._stream, None
        if stream is None:
            return
        self._buffer = None
        try:
            self._release_stream(stream)
        except BaseException:
            self._mark_disconnected()
            raise
        else:
            self._telemetry = replace(self.telemetry, state='idle')

    def close(self):
        if self.telemetry.state in ('preparing_tx','transmitting'):
            self.stop_tx()
            raise SdrError('busy', 'Se solicitó detener TX. Esperá el cierre de la ráfaga antes de desconectar.')
        try:
            self.stop_rx()
        finally:
            self._device = None
            self.configuration = None
            self._telemetry = replace(self.telemetry, state='closed')

    def stop_tx(self):
        """Request that the owner of a running burst stop after its current driver call."""
        self._tx_stop.set()

    @contextmanager
    def _tx_session(self, request, count, maximum, ctx):
        yield

    def transmit_burst(self, request, source, *, confirmed=False, maximum_seconds=.25, execution=None, stop=None):
        """Run a single user-confirmed TX burst. The RX lifecycle cannot call this method."""
        if confirmed is not True:
            raise SdrError('confirmation', 'Confirmá la transmisión de una sola ráfaga en un entorno autorizado.')
        if not isinstance(request, SdrConfiguration) or self.telemetry.state != 'idle' or not self.capabilities.tx:
            raise SdrError('configuration', 'El equipo debe estar detenido y anunciar un canal TX.')
        if request.agc or request.gain_db is None or getattr(self._api,'SOAPY_SDR_END_BURST',None) is None:
            raise SdrError('configuration','TX requiere ganancia manual explícita y finalización de ráfaga.')
        maximum = _finite(maximum_seconds, 'Duración máxima de la ráfaga', positive=True)
        count = len(source.values) if isinstance(source, Signal) else 0
        if maximum > 1 or not 1 <= count <= 1_000_000:
            raise SdrError('configuration', 'La ráfaga admite hasta 1 segundo y 1.000.000 de muestras.')
        first = SampleBlock.from_signal(source, stop=1)
        if first.context.amplitude_units not in ('arbitrary','1','normalized','FS'):
            raise SdrError('configuration','Para TX físico, usá muestras I/Q adimensionales normalizadas.')
        if first.context.clock.sample_rate_hz != request.sample_rate_hz:
            raise SdrError('configuration', 'La tasa del registro debe coincidir con la tasa TX solicitada.')
        if count/request.sample_rate_hz > maximum:
            raise SdrError('configuration', 'La duración del registro supera la duración autorizada.')
        if first.context.center_hz is not None and first.context.center_hz != request.center_hz:
            raise SdrError('configuration', 'El centro RF registrado difiere de la frecuencia TX solicitada.')
        self._tx_stop = Event() if stop is None else stop
        ctx = execution or ExecutionContext()
        with ctx.reserve(count*48):
            if not np.isfinite(source.values).all() or max(np.abs(source.values.real).max(), np.abs(source.values.imag).max()) > 1.0:
                raise SdrError('configuration', 'Las componentes I y Q deben estar en [−1, 1] antes de TX.')
            values = np.array(source.values, dtype=np.complex64)
            if self._tx_stop.is_set():
                raise OperationCancelled('Ráfaga detenida antes de configurar TX.')
            admit_configuration(request,self.capabilities.tx)
            self._telemetry=replace(self.telemetry,state='preparing_tx')
            try:
                with self._tx_session(request,count,maximum,ctx):
                    try:
                        config = self._apply_settings(request, self._api.SOAPY_SDR_TX, self.capabilities.tx)
                    except (SdrError,OperationCancelled):
                        raise
                    except Exception as error:
                        raise _error('No se pudo configurar TX', error) from error
                    effective=config.effective
                    if effective.sample_rate_hz != request.sample_rate_hz or effective.center_hz != request.center_hz:
                        raise SdrError('configuration', 'La tasa o la frecuencia TX leídas del equipo difieren de las autorizadas.')
                    if (effective.agc or effective.gain_db is None or effective.gain_db>request.gain_db
                            or request.bandwidth_hz is not None and (effective.bandwidth_hz is None or effective.bandwidth_hz>request.bandwidth_hz)
                            or request.antenna is not None and effective.antenna!=request.antenna):
                        raise SdrError('configuration','La ganancia, ancho de banda o antena efectiva TX excede la autorización.')
                    ctx.checkpoint()
                    delivered = self._write_burst(config, values, maximum, ctx)
            finally:
                if self.telemetry.state=='preparing_tx':
                    self._telemetry=replace(self.telemetry,state='idle')
        return TransmittedBurst(config, delivered)

    def _write_burst(self, config, values, maximum, ctx):
        device, api = self._device, self._api
        settings = config.effective
        stream = None
        activated = False
        sent = 0
        failure = None
        cleanup_failed=False
        try:
            if self._tx_stop.is_set():
                return 0
            stream = device.setupStream(api.SOAPY_SDR_TX, settings.format, [settings.channel])
            mtu = int(device.getStreamMTU(stream))
            block_size = min(mtu, settings.buffer_samples) if mtu > 0 else settings.buffer_samples
            ctx.checkpoint()
            if self._tx_stop.is_set():
                return 0
            started = monotonic()
            activated = True
            code = device.activateStream(stream)
            if code != 0:
                raise SdrError('stream', f'El driver rechazó la activación TX ({code}).')
            self._telemetry=replace(self.telemetry,state='transmitting')
            while sent < len(values) and not self._tx_stop.is_set():
                ctx.checkpoint()
                remaining = maximum - (monotonic()-started)
                if remaining <= 0:
                    raise TimeoutError('Se agotó el plazo de la ráfaga TX.')
                is_last = sent == len(values)-1
                size = 1 if is_last else min(block_size, len(values)-1-sent)
                flags = api.SOAPY_SDR_END_BURST if is_last else 0
                result = device.writeStream(stream, [values[sent:sent+size]], size, flags=flags,
                                            timeoutUs=max(1, min(100_000, int(remaining*1e6))))
                if isinstance(result.ret,(bool,np.bool_)):
                    raise SdrError('response','El controlador devolvió un conteo TX no entero.')
                accepted=index(result.ret)
                if accepted == api.SOAPY_SDR_TIMEOUT:
                    self._telemetry = replace(self.telemetry, timeouts=self.telemetry.timeouts+1)
                    continue
                if not 0 < accepted <= size:
                    raise SdrError('stream', f'El driver devolvió un error de escritura TX ({accepted}).')
                sent += accepted
                self._telemetry = replace(self.telemetry, transmitted_samples=self.telemetry.transmitted_samples+accepted)
            return sent
        except (SdrError, TimeoutError) as error:
            failure = error
            raise
        except Exception as error:
            from .jobs import OperationCancelled
            failure = error if isinstance(error, OperationCancelled) else _error('Falló la ráfaga TX', error)
            if failure is error:
                raise
            raise failure from error
        finally:
            try:
                if stream is not None:
                    self._release_stream(stream, deactivate=activated)
            except Exception as error:
                cleanup_failed=True
                if failure is None:
                    raise _error('No se pudo cerrar TX', error) from error
                failure.add_note(f'Falló la limpieza del flujo TX: {error}')
            finally:
                disconnected = cleanup_failed or isinstance(failure, SdrError) and failure.code == 'disconnected'
                if disconnected:
                    self._device = None
                    self.configuration = None
                self._telemetry = replace(self.telemetry, state='disconnected' if disconnected else 'idle')


@dataclass(frozen=True, slots=True)
class TransmittedBurst:
    configuration: ConfiguredSdr
    accepted_samples: int
