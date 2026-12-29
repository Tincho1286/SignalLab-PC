"""Device capabilities, admitted settings and lifecycle shared by SDR adapters."""

from dataclasses import dataclass, fields
from typing import Protocol, runtime_checkable

from .experimental_signal import MAX_BLOCK_SAMPLES, SampleBlock, _finite, _text


RX_AGC_MODES = ('slow_attack','fast_attack','hybrid')


class SdrError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class DeviceDescriptor:
    provider: str
    identity: str
    label: str
    driver: str
    address: tuple[tuple[str, str], ...] = ()
    virtual: bool = False
    driver_version: str | None = None


@dataclass(frozen=True, slots=True)
class SettingRange:
    minimum: float
    maximum: float
    step: float = 0.

    def __post_init__(self):
        minimum = _finite(self.minimum, 'Mínimo')
        maximum = _finite(self.maximum, 'Máximo')
        step = _finite(self.step, 'Paso')
        if minimum > maximum or step < 0:
            raise ValueError('Rango de capacidad inválido.')
        object.__setattr__(self, 'minimum', minimum)
        object.__setattr__(self, 'maximum', maximum)
        object.__setattr__(self, 'step', step)

    def admits(self, value):
        # Drivers can quantize within a declared range. The effective
        # driver readback still controls the scientific sample clock.
        return self.minimum <= value <= self.maximum


@dataclass(frozen=True, slots=True)
class ChannelCapabilities:
    index: int
    rate_hz: tuple[SettingRange, ...]
    frequency_hz: tuple[SettingRange, ...]
    bandwidth_hz: tuple[SettingRange, ...] = ()
    gain_db: tuple[SettingRange, ...] = ()
    antennas: tuple[str, ...] = ()
    formats: tuple[str, ...] = ()
    agc: bool = False


@dataclass(frozen=True, slots=True)
class DeviceCapabilities:
    rx: tuple[ChannelCapabilities, ...]
    tx: tuple[ChannelCapabilities, ...] = ()
    hardware_time: bool = False


@dataclass(frozen=True, slots=True)
class SdrConfiguration:
    center_hz: float | None
    sample_rate_hz: float
    bandwidth_hz: float | None = None
    gain_db: float | None = None
    agc: bool = False
    antenna: str | None = None
    channel: int = 0
    format: str = 'CF32'
    buffer_samples: int = 8192
    agc_mode: str | None = None

    def __post_init__(self):
        if type(self.channel) is not int or self.channel < 0 or type(self.agc) is not bool:
            raise ValueError('Canal o modo de ganancia inválido.')
        if type(self.buffer_samples) is not int or not 1 <= self.buffer_samples <= MAX_BLOCK_SAMPLES:
            raise ValueError(f'El bloque SDR admite entre 1 y {MAX_BLOCK_SAMPLES} muestras.')
        if self.agc and self.gain_db is not None:
            raise ValueError('La ganancia manual requiere desactivar AGC.')
        if self.agc_mode is not None and (not self.agc or not isinstance(self.agc_mode,str) or self.agc_mode not in RX_AGC_MODES):
            raise ValueError('Seleccioná un modo AGC válido con ganancia automática activada.')
        if self.center_hz is not None:
            object.__setattr__(self, 'center_hz', _finite(self.center_hz, 'Frecuencia central'))
        object.__setattr__(self, 'sample_rate_hz', _finite(self.sample_rate_hz, 'Fs', positive=True))
        if self.bandwidth_hz is not None:
            object.__setattr__(self, 'bandwidth_hz', _finite(self.bandwidth_hz, 'Ancho de banda', positive=True))
        if self.gain_db is not None:
            object.__setattr__(self, 'gain_db', _finite(self.gain_db, 'Ganancia'))
        if self.antenna is not None:
            _text(self.antenna, 'Antena')
        _text(self.format, 'Formato SDR')


@dataclass(frozen=True, slots=True)
class ConfiguredSdr:
    requested: SdrConfiguration
    accepted: SdrConfiguration
    effective: SdrConfiguration


@dataclass(frozen=True, slots=True)
class SdrTelemetry:
    state: str = 'closed'
    samples: int = 0
    known_lost_samples: int = 0
    unknown_loss_events: int = 0
    timeouts: int = 0
    overflows: int = 0
    reconnects: int = 0
    transmitted_samples: int = 0

    def since(self, previous):
        """Report one acquisition using cumulative device counters."""
        counters = {field.name: getattr(self, field.name)-getattr(previous, field.name)
                    for field in fields(self) if field.name != 'state'}
        return SdrTelemetry(state=self.state, **counters)


def admit_configuration(request, capabilities, *, allow_unknown_center=False):
    if not isinstance(request, SdrConfiguration):
        raise TypeError('Se requiere una configuración SDR.')
    channel = next((cap for cap in capabilities if cap.index == request.channel), None)
    if channel is None:
        raise SdrError('configuration', 'El equipo no anuncia ese canal.')
    if request.center_hz is None and not allow_unknown_center:
        raise SdrError('configuration','Indicá la frecuencia central del dispositivo físico.')
    checks = ((request.sample_rate_hz, channel.rate_hz, 'Tasa de muestreo', 'muestras/s'),
              (request.center_hz, channel.frequency_hz, 'Frecuencia central', 'Hz'),
              (request.bandwidth_hz, channel.bandwidth_hz, 'Ancho de banda RF', 'Hz'),
              (request.gain_db, channel.gain_db, 'Ganancia', 'dB'))
    for value, ranges, name, unit in checks:
        if value is not None and not any(bounds.admits(value) for bounds in ranges):
            allowed = ', '.join(f'{r.minimum:g}' if r.minimum == r.maximum else f'{r.minimum:g} a {r.maximum:g}'
                                for r in ranges[:8])
            hint = f' Valores anunciados ({unit}): {allowed}{"…" if len(ranges)>8 else ""}.' if allowed else ' El canal no anuncia ajustes para este campo.'
            raise SdrError('configuration', f'{name}: {value:g} {unit} fuera del rango admitido.{hint}')
    if (request.antenna is not None and request.antenna not in channel.antennas
            or request.format not in channel.formats or request.agc and not channel.agc):
        raise SdrError('configuration', 'El canal no anuncia esa antena, formato o modo AGC.')
    return request


def check_timeout(timeout_ms):
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 5000:
        raise ValueError('Indicá un plazo de lectura de 1 a 5000 ms.')
    return timeout_ms


@runtime_checkable
class ReceivingDevice(Protocol):
    descriptor: DeviceDescriptor
    capabilities: DeviceCapabilities

    @property
    def telemetry(self) -> SdrTelemetry:
        raise NotImplementedError('El receptor debe informar su telemetría.')

    def open(self) -> None:
        raise NotImplementedError('El receptor debe abrir el dispositivo.')

    def configure(self, request: SdrConfiguration) -> ConfiguredSdr:
        raise NotImplementedError('El receptor debe configurar el dispositivo.')

    def start_rx(self, *, execution=None) -> None:
        raise NotImplementedError('El receptor debe iniciar la recepción.')

    def read(self, *, timeout_ms=100, execution=None) -> SampleBlock | None:
        raise NotImplementedError('El receptor debe implementar la lectura de muestras.')

    def stop_rx(self) -> None:
        raise NotImplementedError('El receptor debe detener la recepción.')

    def close(self) -> None:
        raise NotImplementedError('El receptor debe cerrar el dispositivo.')
