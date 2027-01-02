"""Deterministic SDR simulation, replay and explicit bounded digital loopback."""

from dataclasses import asdict, dataclass, replace
from time import monotonic, sleep
from threading import Lock

from .execution import ExecutionContext
from .experimental_generation import GeneratorPlan, generate_blocks
from .experimental_signal import ExperimentalClock, SampleBlock, _finite, _json_document
from .model import Signal
from .operation_provenance import settings_digest
from .sdr_device import (
    ChannelCapabilities, ConfiguredSdr, DeviceCapabilities, DeviceDescriptor,
    SdrConfiguration, SdrError, SdrTelemetry, SettingRange, admit_configuration, check_timeout,
)
from .sigmf_storage import SigmfRecording
from .stream_generation import ContinuousGenerator


@dataclass(frozen=True, slots=True)
class VirtualFault:
    read_number: int
    kind: str

    def __post_init__(self):
        if type(self.read_number) is not int or self.read_number < 1 or self.kind not in (
                'timeout', 'drop', 'overflow', 'error', 'disconnect'):
            raise ValueError('Evento virtual inválido.')


VIRTUAL_DESCRIPTOR = DeviceDescriptor('virtual', 'signallab-vsdr', 'SDR virtual SignalLab', 'signal-simulation', virtual=True)
_VIRTUAL_CHANNEL = ChannelCapabilities(0, (SettingRange(1., 100e6),), (SettingRange(0., 100e9),),
                                       (SettingRange(1., 100e6),), (SettingRange(-100., 100.),),
                                       ('simulated',), ('CF32',), False)


class PlaybackClock:
    """Freeze elapsed time during a pause without changing the recording's Fs."""
    def __init__(self):
        self.lock = Lock()
        self.paused_at = None
        self.delay = 0.

    def pause(self):
        with self.lock:
            if self.paused_at is None:
                self.paused_at = monotonic()

    def resume(self):
        with self.lock:
            if self.paused_at is not None:
                self.delay += monotonic() - self.paused_at
                self.paused_at = None

    def now(self):
        with self.lock:
            return (self.paused_at if self.paused_at is not None else monotonic()) - self.delay


class VirtualSdr:
    descriptor = VIRTUAL_DESCRIPTOR
    capabilities = DeviceCapabilities((_VIRTUAL_CHANNEL,), (_VIRTUAL_CHANNEL,))

    def __init__(self, source=None, *, faults=(), playback='accelerated', continuous_tone=False,
                 interval=None, clock=None):
        if source is not None and not isinstance(source, (Signal, GeneratorPlan, SigmfRecording, ContinuousGenerator)):
            raise TypeError('El SDR virtual requiere un generador o un registro temporal de SignalLab.')
        if continuous_tone and source is not None:
            raise ValueError('El tono continuo usa el generador interno del SDR virtual.')
        if playback not in ('accelerated', 'nominal'):
            raise ValueError('Elegí reproducción acelerada o con el reloj nominal.')
        self.playback = playback
        self.clock = clock
        self.interval = interval
        if interval is not None:
            if not isinstance(source, SigmfRecording):
                raise ValueError('La reproducción por intervalos requiere un archivo SigMF.')
            start, stop = interval
            if type(start) is not int or type(stop) is not int or not 0 <= start < stop <= source.index.count:
                raise ValueError('El tramo de reproducción está fuera de la grabación.')
        if not isinstance(faults, (list, tuple)) or len(faults)>4096 or any(not isinstance(fault, VirtualFault) for fault in faults):
            raise ValueError('Ingresá hasta 4096 eventos virtuales válidos.')
        self.source = source
        self._continuous_tone = continuous_tone
        self.faults = {fault.read_number: fault.kind for fault in faults}
        if len(self.faults) != len(faults):
            raise ValueError('Solo se admite un evento por lectura.')
        self.configuration = None
        self._telemetry = SdrTelemetry()
        self._iterator = None
        self._loopback = None
        self._started = False

    @property
    def telemetry(self):
        return self._telemetry

    def open(self):
        if self.telemetry.state not in ('closed', 'disconnected'):
            raise SdrError('busy', 'El dispositivo virtual ya está abierto.')
        self.configuration = None
        self._telemetry = replace(self.telemetry, state='idle', reconnects=self.telemetry.reconnects + (self.telemetry.state == 'disconnected'))

    def _require_idle(self):
        if self.telemetry.state != 'idle':
            raise SdrError('busy', 'Abrí y detené el SDR antes de cambiar la configuración.')

    def configure(self, request):
        self._require_idle()
        channels = self.capabilities.rx
        if isinstance(self.source, (Signal, SigmfRecording)):
            if isinstance(self.source, Signal):
                source_context = SampleBlock.from_signal(self.source, stop=1).context
            else:
                start = self.interval[0] if self.interval else 0
                source_context = next(c.context for c in reversed(self.source.index.captures) if c.offset <= start)
            if not isinstance(request, SdrConfiguration):
                raise TypeError('Se requiere una configuración SDR.')
            rate = source_context.clock.sample_rate_hz
            if request.sample_rate_hz != rate:
                raise SdrError('configuration', 'La reproducción conserva la tasa del registro. Remuestreá antes de cambiarla.')
            if source_context.center_hz != request.center_hz:
                raise SdrError('configuration', 'La reproducción conserva la frecuencia central registrada.')
            if request.gain_db not in (None,0.):
                raise SdrError('configuration','La reproducción conserva las amplitudes. Aplicá una ganancia digital en la herramienta de registros.')
            center = request.center_hz
            channels = (replace(channels[0], rate_hz=(SettingRange(rate, rate),),
                                frequency_hz=() if center is None else (SettingRange(center, center),)),)
        accepted = admit_configuration(request, channels,allow_unknown_center=True)
        effective = replace(accepted, antenna=accepted.antenna or 'simulated',
                            gain_db=accepted.gain_db if accepted.gain_db is not None else 0.)
        self.configuration = ConfiguredSdr(request, accepted, effective)
        self._loopback = None
        return self.configuration

    def _blocks(self, source, settings, ctx):
        if isinstance(source, GeneratorPlan):
            plan = replace(source, sample_rate_hz=settings.sample_rate_hz, center_hz=settings.center_hz)
            return generate_blocks(plan, settings.buffer_samples, execution=ctx)
        if isinstance(source, ContinuousGenerator):
            plan = replace(source, sample_rate_hz=settings.sample_rate_hz, center_hz=settings.center_hz)
            return plan.blocks(settings.buffer_samples, execution=ctx)
        if isinstance(source, Signal):
            return (SampleBlock.from_signal(source, start=start, stop=min(start+settings.buffer_samples, len(source.values)))
                    for start in range(0, len(source.values), settings.buffer_samples))
        if isinstance(source, SigmfRecording):
            start, stop = self.interval or (0, source.index.count)
            size = settings.buffer_samples
            if self.playback == 'nominal':
                # Keep a low-rate recording responsive even with a large RX buffer.
                size = min(size, max(1, round(settings.sample_rate_hz / 30)))
            return source.iter_blocks(start=start, stop=stop, block_size=size, execution=ctx)
        if self._continuous_tone:
            return self._continuous_blocks(settings, ctx)
        plan = GeneratorPlan('tone', settings.sample_rate_hz, 65536, frequency_hz=settings.sample_rate_hz/8,
                             center_hz=settings.center_hz, amplitude=.5)
        return generate_blocks(plan, settings.buffer_samples, execution=ctx)

    @staticmethod
    def _continuous_blocks(settings, context):
        # The tone repeats every eight samples. A chunk containing complete
        # cycles can be regenerated while the absolute sample clock advances.
        count = 8 * settings.buffer_samples
        plan = GeneratorPlan('tone', settings.sample_rate_hz, count, frequency_hz=settings.sample_rate_hz/8,
                             center_hz=settings.center_hz, amplitude=.5)
        offset = 0
        while True:
            for block in generate_blocks(plan, settings.buffer_samples, execution=context):
                yield replace(block, first_index=offset + block.first_index)
            offset += count

    def start_rx(self, *, execution=None):
        self._require_idle()
        if self.configuration is None:
            raise SdrError('configuration', 'Configurá la recepción antes de iniciarla.')
        ctx = execution or ExecutionContext()
        ctx.checkpoint()
        source = self._loopback if self._loopback is not None else self.source
        self._iterator = iter(self._blocks(source, self.configuration.effective, ctx))
        self._read_number = 0
        self._next_index = None
        self._base_context = None
        self._context = None
        self._observed = False
        self._pending = None
        self._start_wall = self.clock.now() if self.clock is not None else monotonic()
        self._played = 0
        self._restart = self._started
        self._started = True
        self._telemetry = replace(self.telemetry, state='receiving')

    def _record_fault(self, kind):
        if kind == 'timeout':
            self._telemetry = replace(self.telemetry, timeouts=self.telemetry.timeouts+1)
            raise TimeoutError('El SDR virtual agotó el tiempo de lectura.')
        if kind == 'disconnect':
            self.close()
            self._telemetry = replace(self.telemetry, state='disconnected')
            raise SdrError('disconnected', 'El SDR virtual se desconectó durante la lectura.')
        if kind == 'error':
            self.stop_rx()
            raise SdrError('stream', 'Fallo de transporte simulado.')
        if kind not in ('drop', 'overflow'):
            return 0
        dropped = next(self._iterator, None)
        if dropped is None:
            return 0
        counters = self.telemetry
        before = dropped.lost_before
        overflow = kind == 'overflow'
        lost = (before or 0) + (0 if overflow else len(dropped.values))
        self._telemetry = replace(counters, overflows=counters.overflows+int(overflow),
                                  known_lost_samples=counters.known_lost_samples+lost,
                                  unknown_loss_events=counters.unknown_loss_events+int(overflow)+int(before is None))
        if overflow or before is None:
            self._observed = True
            self._restart = True
            if self._next_index is None:
                self._next_index = dropped.first_index
            return None
        self._restart |= dropped.discontinuity == 'restart'
        return lost

    def _make_context(self, raw, index):
        config = self.configuration
        settings = config.effective
        original = raw.context
        clock = original.clock if not self._observed else ExperimentalClock(settings.sample_rate_hz, index, source='synthetic')
        provenance = {'virtual': True, 'requested': asdict(config.requested), 'effective': asdict(settings),
                      'source_context_sha256': settings_digest(original.document()), 'source_device': original.device,
                      'generator': original.configuration.get('generator')}
        self._base_context = original
        recorded = isinstance(self.source, (Signal, SigmfRecording)) or self._loopback is not None
        if recorded:
            provenance['source_gain_db']=original.gain_db
            if isinstance(self.source,SigmfRecording):
                provenance['sigmf_reference']=self.source.reference()
        self._context = replace(original, clock=clock, center_hz=original.center_hz if recorded else settings.center_hz,
                                device=self.descriptor.identity, gain_db=original.gain_db if recorded else settings.gain_db,
                                index_basis='observed' if self._observed else original.index_basis,
                                configuration_json=_json_document(provenance))

    def read(self, *, timeout_ms=100, execution=None):
        check_timeout(timeout_ms)
        if self.telemetry.state != 'receiving':
            raise SdrError('state', 'Iniciá RX antes de leer muestras.')
        ctx = execution or ExecutionContext()
        ctx.checkpoint()
        if self._pending is None:
            self._read_number += 1
            lost = self._record_fault(self.faults.get(self._read_number))
            raw = next(self._iterator, None)
            if raw is None:
                self.stop_rx()
                return None
            self._pending = (raw, lost)
        raw, lost = self._pending
        skipped = (lost or 0) + (raw.lost_before or 0)
        self._pace(skipped + (len(raw.values) if isinstance(self.source, SigmfRecording) else 0), timeout_ms, ctx)
        gap = None if lost is None or raw.lost_before is None else skipped
        if self._observed:
            # Unknown loss starts an observed index grid. A later known drop
            # retains its explicit count in that grid.
            index = self._next_index + (gap or 0)
        else:
            index = raw.first_index
        initial = self._context is None
        context_changed = not initial and self._base_context != raw.context
        restart = self._restart or context_changed or raw.discontinuity == 'restart'
        if initial or restart:
            self._make_context(raw, index)
        kind = 'restart' if restart else 'gap' if gap else raw.discontinuity
        settings = self.configuration.effective
        gain = 10**(settings.gain_db/20)
        values = raw.values if gain == 1. else raw.values*gain
        result = SampleBlock(values, index, self._context, kind, gap)
        ctx.checkpoint()
        self._pending = None
        self._restart = False
        self._played += len(result.values) + skipped
        self._next_index = result.next_index
        self._telemetry = replace(self.telemetry, samples=self.telemetry.samples+len(result.values),
                                  known_lost_samples=self.telemetry.known_lost_samples+(raw.lost_before or 0),
                                  unknown_loss_events=self.telemetry.unknown_loss_events+int(raw.lost_before is None))
        return result

    def _pace(self, skipped, timeout_ms, ctx):
        if self.playback == 'accelerated':
            return
        due = self._start_wall + (self._played+skipped)/self.configuration.effective.sample_rate_hz
        deadline = monotonic()+timeout_ms/1000
        while True:
            ctx.checkpoint()
            now = monotonic()
            actual = self.clock.now() if self.clock is not None else now
            if actual >= due:
                return
            if now >= deadline:
                self._telemetry = replace(self.telemetry, timeouts=self.telemetry.timeouts+1)
                raise TimeoutError('La próxima muestra aún no llega en el reloj nominal de reproducción.')
            sleep(min(.025, due-actual, deadline-now))

    def stop_rx(self):
        if self.telemetry.state != 'receiving':
            return
        if self._iterator is not None and hasattr(self._iterator, 'close'):
            self._iterator.close()
        self._iterator = None
        self._pending = None
        self._telemetry = replace(self.telemetry, state='idle')

    def close(self):
        self.stop_rx()
        self._loopback = None
        self.configuration = None
        self._telemetry = replace(self.telemetry, state='closed')

    def transmit_loopback(self, source, *, confirmed=False, max_seconds=.25, execution=None):
        """Arm, run and stop one digital burst in memory. Starting RX plays this record."""
        self._require_idle()
        if confirmed is not True or self.configuration is None:
            raise SdrError('confirmation', 'Confirmá la ráfaga digital tras configurar el dispositivo virtual.')
        maximum = _finite(max_seconds, 'Límite de duración del loopback', positive=True)
        count = len(source.values) if isinstance(source, Signal) else 0
        settings = self.configuration.effective
        if maximum > 1. or not 1 <= count <= 1_000_000 or count/settings.sample_rate_hz > maximum:
            raise SdrError('configuration', 'La ráfaga excede el límite de tiempo o de muestras del loopback.')
        first = SampleBlock.from_signal(source, stop=1)
        if first.context.clock.sample_rate_hz != settings.sample_rate_hz:
            raise SdrError('configuration', 'Las tasas de la ráfaga y del dispositivo deben coincidir.')
        if first.context.center_hz != settings.center_hz:
            raise SdrError('configuration', 'La frecuencia central de la ráfaga debe coincidir con el loopback.')
        ctx = execution or ExecutionContext()
        with ctx.reserve(count * 48):
            self._telemetry = replace(self.telemetry, state='transmitting')
            try:
                burst = source.copy_with(metadata=dict(source.metadata))
                ctx.checkpoint()
                self._loopback = burst
                self._telemetry = replace(self.telemetry, transmitted_samples=self.telemetry.transmitted_samples+count)
            finally:
                self._telemetry = replace(self.telemetry, state='idle')
        return count
