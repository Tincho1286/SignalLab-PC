"""Bounded SDR reception, background capture and frequency-domain display snapshots."""

from collections import deque
from contextlib import ExitStack, nullcontext
from dataclasses import dataclass, replace
from fractions import Fraction
import math
import os
from threading import Event, Lock, Thread
from time import monotonic

import numpy as np

from .execution import ExecutionContext
from .experimental_dsp import ConversionPlan, StreamingFilter, convert_frequency
from .live_workflow import LiveDftFrame, LiveWorkflow
from .experimental_signal import ExperimentalContext, SampleBlock, _finite
from .experimental_stream import BoundedBlockQueue, StreamContinuity
from .experimental_stream_analysis import StreamingSpectrumPlan, process_spectrum, process_statistics
from .iq_encoding import IQEncoding
from .model import Signal
from .resources import ResourceLimitError
from .sdr_device import SdrError, SdrTelemetry, check_timeout
from .sigmf_metadata import MAX_SEGMENTS
from .sigmf_storage import DEFAULT_MAX_BYTES, SigmfWriter


MAX_MEMORY_SAMPLES = 4_194_304
MAX_WATERFALL_CELLS = 2_097_152
WIDEBAND_MONITOR_RATE = 10_000_000
AUTO_FFT_MAX_POINTS = 32_768
RECENT_SPECTRUM_WINDOWS = 16


def _capture_count(seconds, rate, limit_message):
    """Ceil the decimal input product once, retaining even sub-ULP remainders."""
    if not math.isfinite(rate):
        raise ResourceLimitError(limit_message)
    if rate <= 0:
        raise ValueError('La frecuencia de muestreo debe ser positiva.')
    count = math.ceil(Fraction(str(seconds)) * Fraction(str(rate)))
    if count > 2**40:
        raise ResourceLimitError(limit_message)
    return count


@dataclass(frozen=True, slots=True)
class AcquisitionOptions:
    samples: int | None = None
    duration_s: float | None = None
    maximum_wall_s: float | None = 10.
    timeout_ms: int = 100
    queue_blocks: int = 8
    queue_bytes: int = 32*1024**2
    data_bytes: int = DEFAULT_MAX_BYTES
    first_sample_timeout_s: float | None = None
    follow_device_rate: bool = False
    recover_monitor: bool = True

    def __post_init__(self):
        if self.samples is not None and (type(self.samples) is not int or not 1 <= self.samples <= 2**40):
            raise ValueError('La captura requiere una cantidad de muestras válida.')
        if self.duration_s is not None:
            object.__setattr__(self, 'duration_s', _finite(self.duration_s, 'Duración de adquisición', positive=True))
        if self.maximum_wall_s is not None:
            maximum = _finite(self.maximum_wall_s, 'Plazo máximo de adquisición', positive=True)
            if maximum > 86_400:
                raise ValueError('El tiempo máximo de adquisición es 24 horas.')
            object.__setattr__(self, 'maximum_wall_s', maximum)
        check_timeout(self.timeout_ms)
        if type(self.follow_device_rate) is not bool or type(self.recover_monitor) is not bool:
            raise ValueError('Las opciones de seguimiento y recuperación deben ser booleanas.')
        if self.first_sample_timeout_s is not None:
            object.__setattr__(self,'first_sample_timeout_s',
                               _finite(self.first_sample_timeout_s,'Espera de la primera muestra',positive=True))
        if type(self.data_bytes) is not int or not 1 <= self.data_bytes <= DEFAULT_MAX_BYTES:
            raise ValueError('El límite de grabación debe estar entre 1 byte y 64 GiB.')

    def sample_target(self, rate):
        if self.duration_s is None:
            return self.samples
        count = _capture_count(self.duration_s, rate, 'La duración solicitada supera la cantidad máxima de muestras.')
        return min(self.samples, count) if self.samples is not None else count


def virtual_noise_source(request, *, playback='nominal'):
    """A virtual receiver whose center labels the RF axis of white I/Q noise."""
    from .sdr_virtual import VirtualSdr
    from .stream_generation import ContinuousGenerator

    return VirtualSdr(ContinuousGenerator('noise', request.sample_rate_hz, request.center_hz,
        representation='iq', amplitude=.25), playback=playback)


def virtual_tone_source(request, options, *, playback='accelerated'):
    """Give both frontends the same virtual source and respect the capture length."""
    from .experimental_generation import GeneratorPlan
    from .sdr_virtual import VirtualSdr

    rate = request.sample_rate_hz
    count = options.sample_target(rate)
    if count is None:
        if options.maximum_wall_s is None:
            return VirtualSdr(playback=playback, continuous_tone=True)
        count = _capture_count(options.maximum_wall_s, rate, 'El período solicitado excede los límites de generación virtual.')
    return VirtualSdr(GeneratorPlan('tone', rate, count, amplitude=.5, frequency_hz=rate/8,
                                    center_hz=request.center_hz), playback=playback)


@dataclass(frozen=True, slots=True)
class DisplayOptions:
    spectrum: StreamingSpectrumPlan
    frames_per_second: float = 15.
    waterfall_rows: int = 64
    temporal_samples: int = 2048
    processor: StreamingFilter | ConversionPlan | LiveWorkflow | None = None
    average_windows: int | None = None
    full_live_spectrum: bool = False
    automatic_fft: bool = False

    def __post_init__(self):
        if isinstance(self.processor,LiveWorkflow) and self.processor.analysis is not None and self.processor.analysis.spectrum is not None:
            object.__setattr__(self,'spectrum',self.processor.analysis.spectrum)
            if self.processor.analysis.average_windows is not None:
                object.__setattr__(self,'average_windows',self.processor.analysis.average_windows)
        if not isinstance(self.spectrum, StreamingSpectrumPlan):
            raise TypeError('Se requiere el plan FFT del visor.')
        if type(self.full_live_spectrum) is not bool or type(self.automatic_fft) is not bool:
            raise TypeError('Elegí el modo de análisis del visor.')
        fps = _finite(self.frames_per_second, 'Frecuencia de dibujo', positive=True)
        if self.average_windows is not None and (type(self.average_windows) is not int or not 1 <= self.average_windows <= 1024):
            raise ValueError('Indicá hasta 1024 ventanas para el promedio reciente.')
        if fps > 60 or type(self.waterfall_rows) is not int or not 1 <= self.waterfall_rows <= 1024 or (
                self.spectrum.nfft*self.retained_rows > MAX_WATERFALL_CELLS):
            raise ValueError('Reducí la frecuencia de dibujo, las filas del waterfall o las ventanas del promedio.')
        if type(self.temporal_samples) is not int or not 1 <= self.temporal_samples <= 8192:
            raise ValueError('El visor temporal admite hasta 8192 muestras.')
        if self.processor is not None and not isinstance(self.processor, (StreamingFilter, ConversionPlan, LiveWorkflow)):
            raise TypeError('El visor admite filtrado causal, conversión de frecuencia o un flujo incremental.')

    @property
    def retained_rows(self):
        return max(self.waterfall_rows, self.average_windows or 0)

    @property
    def fft_point_limit(self):
        if not self.automatic_fft:
            return self.spectrum.nfft
        budget = min(AUTO_FFT_MAX_POINTS, MAX_WATERFALL_CELLS//self.retained_rows)
        return 1 << (budget.bit_length()-1)

    def spectrum_for_rate(self, rate):
        if not self.automatic_fft:
            return self.spectrum
        # Seek about 1 kHz or finer while respecting the live history budget.
        bins = int(math.ceil(min(self.fft_point_limit, max(4096., rate/1000.))))
        size = 1 << (bins-1).bit_length()
        if self.spectrum.length == self.spectrum.nfft == size:
            return self.spectrum
        overlap = size*self.spectrum.overlap//self.spectrum.length
        return replace(self.spectrum, length=size, nfft=size, overlap=overlap)


@dataclass(frozen=True, slots=True)
class DisplayFrame:
    block_index: int
    values: np.ndarray
    context: ExperimentalContext
    frequencies_hz: np.ndarray
    fft: np.ndarray
    mean_psd: np.ndarray
    waterfall: np.ndarray
    waterfall_indices: tuple[int, ...]
    measurements: dict
    receiver_context: ExperimentalContext | None = None
    dft_frame: LiveDftFrame | None = None
    _waterfall_rows: tuple[np.ndarray, ...] = ()
    trace_average: np.ndarray | None = None
    trace_peak: np.ndarray | None = None


class DisplayMailbox:
    """One latest frame. Render-rate skips are tracked separately from RX losses."""
    def __init__(self):
        self._lock = Lock()
        self._pending = None
        self._replaced = 0
        self._status = None

    def begin_acquisition(self):
        with self._lock:
            self._pending = None
            self._replaced = 0
            self._status = None

    def discard_pending(self):
        """Drop an obsolete display frame without resetting receiver telemetry."""
        with self._lock:
            if self._pending is not None:
                self._pending = None
                self._replaced += 1

    def publish(self, frame):
        with self._lock:
            self._put(frame)

    def _put(self, frame):
        self._replaced += int(self._pending is not None)
        self._pending = frame

    @staticmethod
    def publish_group(frames):
        """Commit all ready frames together, after the last expensive calculation."""
        with ExitStack() as locks:
            for box in sorted(frames, key=id):
                locks.enter_context(box._lock)
            for box, frame in frames.items():
                box._put(frame)

    @staticmethod
    def take_group(boxes):
        """Read a consistent set without holding locks during raster assembly."""
        with ExitStack() as locks:
            for box in sorted(boxes, key=id):
                locks.enter_context(box._lock)
            frames = [box._pending for box in boxes]
            for box in boxes:
                box._pending = None
        return [DisplayMailbox._raster(frame) for frame in frames]

    def take(self):
        with self._lock:
            frame, self._pending = self._pending, None
        return self._raster(frame)

    @staticmethod
    def _raster(frame):
        # Retained rows are owned by the analyzer. Assemble the raster only
        # for the frame the display actually takes out of the mailbox.
        if frame is not None and frame._waterfall_rows:
            return replace(frame, waterfall=np.stack(frame._waterfall_rows), _waterfall_rows=())
        return frame

    def update_status(self, telemetry, continuity, queue):
        with self._lock:
            self._status = telemetry, continuity, queue

    @property
    def status(self):
        with self._lock:
            return self._status

    @property
    def replaced(self):
        with self._lock:
            return self._replaced


class _LiveAnalyzer:
    def __init__(self, options, mailbox, ctx, *, snapshot_monitor=False, temporal_only=False, analysis=None,
                 paced_history=False):
        self.options = options
        self.mailbox = mailbox
        self.ctx = ctx
        self.state = None
        self.dsp_state = None
        self.statistics = None
        self.dft_frame = None
        self.measurement_tail = np.empty(0,dtype=complex)
        self.rows = deque(maxlen=options.retained_rows)
        self.last_published = -math.inf
        self.frequency = np.empty(0)
        self.fft = np.empty(0, dtype=complex)
        self.block = None
        self.receiver_context = None
        self.sampled_spectrum = snapshot_monitor
        self.temporal_only = temporal_only
        self.analysis = options.processor.analysis if isinstance(options.processor, LiveWorkflow) else analysis
        self.snapshot_tail = np.empty(0,dtype=complex)
        self.snapshot_index = None
        self.requested_display = options
        self.spectrum_rate = None
        self.paced_history = paced_history
        self.history = deque(maxlen=max(options.waterfall_rows,RECENT_SPECTRUM_WINDOWS))
        self.history_geometry = None
        self.pending_history = None
        self.pending_gap = False

    def _flush_history(self):
        if self.pending_history is not None:
            self.history.append(self.pending_history)
            self.pending_history = None

    def _history_context(self, block, discontinuity):
        context = block.context
        geometry = (context.clock.sample_rate_hz,context.center_hz,context.full_scale,
                    context.representation,context.amplitude_units,self.options.spectrum.nfft)
        if geometry != self.history_geometry:
            self.history.clear()
            self.pending_history = None
            self.history_geometry = geometry
        elif discontinuity:
            self._flush_history()
            if self.history and block.first_index <= self.history[-1][0]:
                self.history.clear()
            elif self.history:
                # No FFT may bridge a gap. The blank row distinguishes missing
                # input from a genuinely quiet period of reception.
                blank = np.full(self.options.spectrum.nfft,np.nan)
                if self.history[-1][3]:
                    self.history.append((block.first_index,blank,blank,0))

    def start_segment(self, mark):
        # A downstream frame processor may need several reads to emit again.
        # Invalidate the old output immediately, even if this read is the last.
        self.block = self.receiver_context = None
        self.state = self.dsp_state = self.statistics = self.dft_frame = None
        self.measurement_tail = np.empty(0,dtype=complex)
        self.rows.clear()
        self.frequency = np.empty(0)
        self.fft = np.empty(0, dtype=complex)
        self.snapshot_tail = np.empty(0,dtype=complex)
        self.snapshot_index = None
        self.pending_gap = True
        if mark == 'restart':
            # A brief gap keeps the last valid frame available to slow displays.
            self.mailbox.discard_pending()
            self.history.clear()
            self.pending_history = None
            self.last_published = -math.inf

    def analyze(self, block, *, receiver_context=None, defer_publish=False):
        receiver_context = receiver_context or block.context
        if block.discontinuity != 'continuous':
            self.start_segment(block.discontinuity)
        processor = self.options.processor
        if isinstance(processor, (StreamingFilter, LiveWorkflow)):
            block, self.dsp_state = processor.process(block, self.dsp_state, execution=self.ctx)
        elif isinstance(processor, ConversionPlan):
            block, self.dsp_state = convert_frequency(processor, block, self.dsp_state, execution=self.ctx)
        if block is None:
            return
        rate = block.context.clock.sample_rate_hz
        if self.options.automatic_fft and self.spectrum_rate != rate:
            self.spectrum_rate = rate
            self.options = replace(self.options, spectrum=self.requested_display.spectrum_for_rate(rate))
        if self.paced_history:
            self._history_context(block,self.pending_gap)
            self.pending_gap = False
        analysis = self.analysis
        if analysis is not None:
            analysis.validate_clock(block.context)
            if analysis.operation in ('measure','exp_measure'):
                _,self.statistics = process_statistics(block,self.statistics,execution=self.ctx)
            if analysis.operation in ('exp_measure','stat_fit'):
                width=self.options.temporal_samples
                self.measurement_tail=(block.values[-width:].copy() if len(block.values)>=width else
                                       np.concatenate((self.measurement_tail[-(width-len(block.values)):],block.values)))
        self.block, self.receiver_context = block, receiver_context
        if not self.temporal_only:
            if self.sampled_spectrum:
                self.analyze_snapshot(block)
            else:
                self.analyze_contiguous(block)
        if not defer_publish:
            self.publish()

    def analyze_snapshot(self, block):
        plan = self.options.spectrum
        width = plan.length + 3*plan.hop
        tail = self.snapshot_tail
        interval = math.ceil(block.context.clock.sample_rate_hz/self.options.frames_per_second)
        first = self.snapshot_index if self.snapshot_index is not None else max(
            block.first_index+plan.length-len(tail),block.next_index-width//2)
        # Keep the newest eight intervals if a slow display consumes a long burst.
        previous = max(0,(block.next_index-first)//interval-7)
        first += previous*interval
        for end in range(first,block.next_index+1,interval):
            offset = end-block.first_index
            start = max(0,offset-width)
            values = block.values[start:offset]
            if len(values) < width:
                values = np.concatenate((tail[-(width-len(values)):],values))
            if len(values) >= plan.length:
                self.snapshot_spectrum(SampleBlock(values,end-len(values),block.context))
            self.snapshot_index = end+interval
        current = block.values[-width:]
        if current.size==width:
            self.snapshot_tail = current.copy()
        else:
            self.snapshot_tail = np.concatenate((tail[-(width-current.size):],current))

    def snapshot_spectrum(self, piece):
        plan = self.options.spectrum
        batch, state = process_spectrum(plan,piece,execution=self.ctx)
        if self.state is not None:
            total = self.state.frame_count + state.frame_count
            mean = self.state.mean_density + (state.mean_density-self.state.mean_density)*(state.frame_count/total)
            state = replace(state,frame_count=total,mean_density=mean)
        self.state = state
        self.add_frames(batch)

    def analyze_contiguous(self, block):
        spectrum = self.options.spectrum
        # A block produced by a higher-rate DUC can be much larger than the
        # optimum for a high-overlap FFT. Keep each call below its cell budget.
        from .experimental_stream_analysis import MAX_FRAME_CELLS
        budget_frames = MAX_FRAME_CELLS//spectrum.nfft
        size = max(1, budget_frames*spectrum.hop)
        from scipy.fft import get_workers,set_workers
        # Parallelize native batches for high-throughput monitoring, while
        # keeping the general scientific/finite-capture execution unchanged.
        workers = min(4,os.cpu_count() or 1) if self.paced_history and len(block.values)>=65_536 else get_workers()
        with set_workers(workers):
            for start in range(0, len(block.values), size):
                piece = block if not start and len(block.values) <= size else SampleBlock(
                    block.values[start:start+size], block.first_index+start, block.context,
                    block.discontinuity if not start else 'continuous', block.lost_before if not start else 0)
                batch, self.state = process_spectrum(spectrum, piece, self.state, execution=self.ctx)
                self.add_frames(batch)

    def add_frames(self, batch):
        retain = (self.options.average_windows or 0) if self.paced_history else self.options.retained_rows
        if retain:
            for index, density in zip(batch.frame_starts[-retain:], batch.densities[-retain:]):
                self.rows.append((index,density.copy()))
        if batch.frame_starts:
            if self.paced_history:
                # One waterfall row per published update, combining every
                # computed window in linear power. Do not discard early
                # windows of a burst just because the FFT runs much faster
                # than the monitor's screen refresh.
                count = len(batch.frame_starts)
                peak = batch.densities.max(axis=0)
                mean = (batch.densities.mean(axis=0) if peak.max() <= np.finfo(float).max/count
                        else np.add.reduce(batch.densities/count,axis=0))
                if self.pending_history is not None:
                    _,previous,previous_peak,previous_count = self.pending_history
                    total = count+previous_count
                    mean = previous+(mean-previous)*(count/total)
                    peak = np.maximum(peak,previous_peak)
                    count = total
                self.pending_history = (batch.frame_starts[-1],mean,peak,count)
            self.frequency = batch.frequencies_hz
            self.fft = batch.coefficients[-1].copy()
            analysis = self.analysis
            if analysis is not None and analysis.operation=='dft':
                start=batch.frame_starts[-1]
                values=analysis.dft_coefficients(self.fft,start)
                values.setflags(write=False)
                self.dft_frame=LiveDftFrame(start,analysis.centered,analysis.phase_reference,values)

    def publish(self, *, final=False):
        frame = self.prepare_frame(monotonic(), final=final)
        if frame is not None:
            self.mailbox.publish(frame)

    def prepare_frame(self, now, *, final=False):
        if self.block is None:
            return
        if not final and now-self.last_published < 1/self.options.frames_per_second:
            return
        block = self.block
        length = min(len(block.values), self.options.temporal_samples)
        measurement = {}
        rows = tuple(self.rows)
        waterfall_rows = rows[-self.options.waterfall_rows:]
        trace_average = trace_peak = None
        if self.paced_history:
            self._flush_history()
            waterfall_rows = (tuple((index,mean) for index,mean,_,_ in self.history)[-self.options.waterfall_rows:]
                              if self.fft.size else ())
            recent = [entry for entry in tuple(self.history)[-RECENT_SPECTRUM_WINDOWS:] if entry[3]]
            if recent and self.fft.size:
                count = sum(entry[3] for entry in recent)
                trace_average = np.add.reduce([entry[1]*(entry[3]/count) for entry in recent],axis=0)
                trace_peak = np.maximum.reduce([entry[2] for entry in recent],axis=0)
                measurement['trace_windows'] = count
        mean = np.empty(0)
        if self.fft.size:
            average_count = min(self.state.frame_count, self.options.average_windows or self.state.frame_count)
            if self.options.average_windows is None:
                mean = self.state.mean_density.copy()
            else:
                mean = np.zeros_like(self.state.mean_density)
                for index, (_, frame_density) in enumerate(rows[-average_count:], 1):
                    mean += (frame_density-mean)/index
            peak = int(np.argmax(np.abs(self.fft)))
            offset = float(self.frequency[peak])
            plan = self.options.spectrum
            bandwidth = block.context.clock.sample_rate_hz/plan.nfft
            peak_density = float(np.max(mean))
            power = 0.
            log_power = None
            measurement.update({'peak_offset_hz': offset, 'fft_bin_spacing_hz': bandwidth,
                           'fft_length': plan.nfft, 'fft_window': plan.window,
                           'fft_enbw_hz': block.context.clock.sample_rate_hz * (plan.energy / plan.gain**2),
                           'average_windows': average_count})
            if self.sampled_spectrum:
                measurement['sampled_spectrum'] = True
            if self.paced_history:
                measurement['waterfall_paced'] = True
                measurement['waterfall_capacity'] = self.options.waterfall_rows
            if peak_density:
                cumulative = np.cumsum(mean/peak_density)
                log_power = math.log(float(cumulative[-1])) + math.log(peak_density) + math.log(bandwidth)
                power = math.exp(log_power) if log_power <= math.log(np.finfo(float).max) else None
                first, last = np.searchsorted(cumulative, cumulative[-1]*np.array([.005, .995]))
                measurement['occupied_bandwidth_99_hz'] = (int(last)-int(first)+1)*bandwidth
            measurement['digital_power'] = power
            if block.context.center_hz is not None:
                rf_peak = block.context.center_hz+offset
                if math.isfinite(rf_peak):
                    measurement['peak_rf_hz'] = rf_peak
            if log_power is not None and block.context.full_scale is not None:
                measurement['digital_power_dbfs'] = 10*log_power/math.log(10)-20*math.log10(block.context.full_scale)
                median = float(np.median(mean))
                if median > 0:
                    floor = 10*math.log10(median)-20*math.log10(block.context.full_scale)
                    measurement['median_density_dbfs_hz'] = floor
                    measurement['median_bin_dbfs'] = floor + 10*math.log10(measurement['fft_enbw_hz'])
            if log_power is not None and block.context.calibrated_watts_per_unit2 is not None:
                measurement['power_dbm'] = 30+10*(log_power/math.log(10)+math.log10(block.context.calibrated_watts_per_unit2))
        analysis = self.analysis
        if analysis is not None and analysis.operation in ('exp_measure','stat_fit'):
            samples=self.measurement_tail
            piece=SampleBlock(samples,block.next_index-len(samples),block.context).to_signal()
            if analysis.operation == 'exp_measure':
                from .experimental_measurements import measure_record
                measurement['window_measurements']=measure_record(piece,maximum_peaks=analysis.maximum_peaks,
                                                                   zero_component=analysis.zero_component,execution=self.ctx)
            elif len(samples) >= 2:
                from .statistical_inference import fit_distribution
                options = dict(analysis.fit_options)
                options['level'] = options.pop('confidence')
                try:
                    measurement['window_fit'] = fit_distribution(piece, **options, execution=self.ctx)
                except ValueError as error:
                    measurement['window_fit_issue'] = str(error)
        if self.statistics is not None:
            stats = self.statistics.measurements()
            measurement['samples']=stats['samples']
            measurement.update({key:stats[key]['text'] for key in ('energy','power','rms')})
        waterfall = np.empty((0, len(self.frequency)))
        frame = DisplayFrame(
            block.next_index - length, block.values[-length:].copy(), block.context,
            self.frequency.copy(), self.fft.copy(), mean,
            waterfall, tuple(row[0] for row in waterfall_rows), measurement,
            self.receiver_context, self.dft_frame,
            _waterfall_rows=tuple(row[1] for row in waterfall_rows) if self.fft.size else (),
            trace_average=trace_average, trace_peak=trace_peak,
        )
        self.last_published = now
        return frame


class _MonitorGroup:
    """Process the shared streaming graph once and fan out bounded snapshots."""

    def __init__(self, options, mailboxes, context):
        self.flow = options.processor
        self.context = context
        self.state = None
        self.displays = []
        self.retained_bytes = 0
        if set(mailboxes) != {monitor.name for monitor in self.flow.monitors}:
            raise ValueError('Cada visor del flujo requiere su propio buzón de cuadros.')
        if (any(not isinstance(box, DisplayMailbox) for box in mailboxes.values())
                or len({id(box) for box in mailboxes.values()}) != len(mailboxes)):
            raise ValueError('Los visores del flujo requieren buzones de cuadros independientes.')
        self.mailboxes = {monitor.name:mailboxes[monitor.name] for monitor in self.flow.monitors}
        for monitor in self.flow.monitors:
            spectrum = monitor.spectrum or options.spectrum
            rows = min(options.waterfall_rows, MAX_WATERFALL_CELLS//spectrum.nfft) if monitor.view == 'waterfall' else 1
            average = monitor.analysis.average_windows if monitor.analysis is not None else None
            config = replace(options, processor=None, spectrum=spectrum, waterfall_rows=rows, average_windows=average)
            analyzer = _LiveAnalyzer(config, mailboxes[monitor.name], context,
                                     snapshot_monitor=monitor.analysis is None, temporal_only=monitor.spectrum is None,
                                     analysis=monitor.analysis)
            self.displays.append((monitor.source, analyzer))
            self.retained_bytes += config.temporal_samples*16
            if monitor.spectrum is not None:
                self.retained_bytes += spectrum.nfft*(64+24*config.retained_rows)

    def analyze(self, block):
        values, self.state = self.flow.process_outputs(block, self.state, execution=self.context)
        updated = []
        for source, analyzer in self.displays:
            if block.discontinuity != 'continuous' and (
                    values[source] is None or values[source].discontinuity != block.discontinuity):
                analyzer.start_segment(block.discontinuity)
            if values[source] is not None:
                analyzer.analyze(values[source], receiver_context=block.context, defer_publish=True)
                updated.append(analyzer)
        self._publish_frames(updated, final=False)

    def publish(self, *, final=False):
        self._publish_frames((analyzer for _, analyzer in self.displays), final=final)

    @staticmethod
    def _publish_frames(analyzers, *, final):
        now = monotonic()
        frames = {}
        for analyzer in analyzers:
            frame = analyzer.prepare_frame(now, final=final)
            if frame is not None:
                frames[analyzer.mailbox] = frame
        DisplayMailbox.publish_group(frames)

    def replacements(self):
        return tuple((name, box.replaced) for name, box in self.mailboxes.items())


@dataclass(frozen=True, slots=True)
class AcquisitionResult:
    configuration: object
    telemetry: object
    continuity: object
    queue: object
    finish_reason: str
    requested_samples: int | None
    elapsed_s: float
    display_replacements: int
    records: tuple
    reference: dict | None
    source_reference: dict | None = None
    input_encoding: str | None = None
    recoveries: int = 0
    rx_refill: dict | None = None
    monitor_replacements: tuple[tuple[str, int], ...] = ()


def _run_receiver(device, request, options, queue, stop, ctx, outcome, memory_limit, overflow_policy, monitor=False):
    began = monotonic()
    wall_deadline = math.inf if options.maximum_wall_s is None else began + options.maximum_wall_s
    deadline = wall_deadline
    def expired(now):
        if now < deadline:
            return False
        if deadline < wall_deadline:
            raise SdrError('no_samples','El equipo abrió el flujo RX pero no entregó muestras. Verificá la conexión, Fs y que ninguna otra aplicación esté usando el receptor.')
        outcome['reason'] = 'wall_limit'
        return True

    count = 0
    unqueued = 0
    unknown_unqueued = False
    opened = False
    try:
        ctx.checkpoint()
        device.open()
        opened = True
        def configure_request():
            if options.follow_device_rate:
                rate=device.current_rx_rate(request.channel)
                return device.configure(replace(request,sample_rate_hz=rate))
            return device.configure(request)
        config = configure_request()
        outcome['configuration'] = config
        target = options.sample_target(config.effective.sample_rate_hz)
        outcome['target'] = target
        if memory_limit is not None and target > memory_limit:
            raise ResourceLimitError('La adquisición supera 4.194.304 muestras. Elegí grabación en SigMF.')
        ctx.checkpoint()
        if stop.is_set():
            outcome['reason'] = 'user_stop'
            return
        if expired(monotonic()):
            return
        device.start_rx(execution=ctx)
        outcome['input_encoding'] = getattr(device,'input_encoding',None)
        if options.first_sample_timeout_s is not None:
            deadline = min(wall_deadline,monotonic()+options.first_sample_timeout_s)
        resume_pending = False
        context_override = None
        last_sample = monotonic()
        recovery_enabled = monitor and options.recover_monitor and not device.descriptor.virtual
        def recover(failure):
            nonlocal opened, resume_pending, last_sample
            for attempt in range(3):
                ctx.checkpoint()
                if stop.is_set():return False
                if opened:
                    try:
                        device.close()
                    except Exception as close_error:
                        failure.add_note(f'No se pudo cerrar el receptor para reconectar: {close_error}')
                        raise failure from close_error
                    opened=False
                now = monotonic()
                if expired(now):return False
                if stop.wait(min(.15*(attempt+1),deadline-now)):return False
                ctx.checkpoint()
                if stop.is_set() or expired(monotonic()):return False
                try:
                    device.open();opened=True
                    ctx.checkpoint()
                    if stop.is_set() or expired(monotonic()):return False
                    configured=configure_request()
                    ctx.checkpoint()
                    if stop.is_set() or expired(monotonic()):return False
                    device.start_rx(execution=ctx)
                    outcome['configuration']=configured
                    outcome['input_encoding']=getattr(device,'input_encoding',None)
                    resume_pending=True
                    outcome['recoveries']=outcome.get('recoveries',0)+1
                    last_sample=monotonic()
                    return True
                except SdrError as error:
                    failure=error
                    if error.code not in ('timeout','disconnected','stream','driver','clock_changed'):
                        raise
            raise failure
        recovered_without_samples=0
        while not stop.is_set():
            ctx.checkpoint()
            timeout = options.timeout_ms
            if deadline != math.inf:
                now = monotonic()
                if expired(now):
                    break
                timeout = math.ceil(min(timeout,1000*(deadline-now)))
            try:
                block = device.read(timeout_ms=timeout, execution=ctx)
            except (TimeoutError,SdrError) as error:
                # A single overflow is recorded by the adapter. Repeated
                # overflows without a single usable block are a stalled RX.
                if isinstance(error,TimeoutError) or error.code=='overrun':
                    if not recovery_enabled or not count or monotonic()-last_sample<2.:
                        continue
                    failure=SdrError('timeout','El receptor dejó de entregar muestras.')
                elif (recovery_enabled and (count or error.code=='clock_changed')
                      and error.code in ('timeout','disconnected','stream','driver','clock_changed')):
                    failure=error
                else:
                    raise
                if stop.is_set() or expired(monotonic()):
                    break
                if recovered_without_samples>=3:
                    failure.add_note('El SDR no volvió a entregar muestras después de tres recuperaciones.')
                    raise failure
                if not recover(failure):break
                recovered_without_samples+=1
                continue
            received = monotonic()
            if stop.is_set() or expired(received):
                break
            if block is None:
                outcome['reason'] = 'source_end'
                break
            deadline = wall_deadline
            if target is not None and len(block.values)>target-count:
                block = SampleBlock(block.values[:target-count], block.first_index, block.context, block.discontinuity, block.lost_before)
            last_sample=received; recovered_without_samples=0
            original_context=block.context
            if context_override is not None:
                original,mapped=context_override
                if original_context==original and block.discontinuity!='restart':
                    block=replace(block,context=mapped)
                else:context_override=None
            size = len(block.values)
            lost = block.lost_before
            if resume_pending or unqueued and (lost is None or unknown_unqueued):
                # Unknown losses cannot retain an absolute sample-count assumption.
                context=block.context;clock=context.clock
                if context.index_basis!='observed' or clock.anchor_time_s is not None and clock.anchor_index!=block.first_index:
                    clock=replace(clock,anchor_index=block.first_index,anchor_time_s=clock.time_at(block.first_index))
                    context=replace(context,index_basis='observed',clock=clock)
                    context_override=(original_context,context)
                block=replace(block,context=context,discontinuity='restart',lost_before=None)
                resume_pending=False
            elif unqueued:
                block=replace(block,discontinuity='restart',lost_before=unqueued+lost)
            if queue.put(block, context=ctx, policy=overflow_policy):
                unqueued = 0;unknown_unqueued=False
            else:
                unqueued += size + (lost or 0)
                unknown_unqueued |= block.lost_before is None
            count += size
            if target is not None and count == target:
                outcome['reason'] = 'sample_limit'
                break
        outcome.setdefault('reason', 'user_stop')
    except Exception as error:
        outcome['error'] = error
    finally:
        def report_error(stage, error):
            if 'error' in outcome:
                outcome['error'].add_note(f'{stage}: {error}')
            else:
                outcome['error'] = error
        try:
            if opened:
                try:
                    if (measure := getattr(device, 'rx_refill_statistics', None)) is not None:
                        outcome['rx_refill'] = measure()
                except Exception as error:
                    report_error('Estadísticas RX',error)
                finally:
                    try:
                        device.close()
                    except Exception as error:
                        report_error('Cierre del SDR',error)
            try:
                outcome['telemetry'] = device.telemetry
            except Exception as error:
                report_error('Telemetría final',error)
            outcome['elapsed_s'] = monotonic()-began
        finally:
            queue.close()


def _receive(queue, stop, options, ctx):
    deadline = (None if options.maximum_wall_s is None
                else monotonic()+options.maximum_wall_s+options.timeout_ms/1000+2.)
    stopped = None
    while True:
        try:
            block = queue.get(context=ctx, timeout=.1)
        except TimeoutError:
            ctx.checkpoint()
            now = monotonic()
            if stop.is_set() and stopped is None:
                stopped = now
            if (deadline is not None and now >= deadline) or (stopped is not None and now-stopped >= 2.):
                raise SdrError('unresponsive_driver', 'El driver excedió su plazo de lectura o de cierre.')
            continue
        if block is None:
            return
        yield block


def acquire(device, request, options: AcquisitionOptions, *, path=None, encoding=None, display=None,
            monitor_mailboxes=None,
            mailbox=None, stop=None, execution=None, monitor=False, on_block=None):
    """Receive through a bounded queue, optionally processing blocks without recording.

    The optional callback receives original SampleBlocks on the consumer's
    thread. The caller owns any data the callback chooses to keep.
    """
    if not isinstance(options, AcquisitionOptions):
        raise TypeError('Se requieren los límites de adquisición.')
    if display is not None and not isinstance(display, DisplayOptions):
        raise TypeError('Se requiere la configuración del visor.')
    if mailbox is not None and not isinstance(mailbox, DisplayMailbox):
        raise TypeError('Se requiere un buzón de cuadros de visualización.')
    if type(monitor) is not bool or (on_block is not None and not callable(on_block)):
        raise TypeError('Configuración de monitoreo inválida.')
    if monitor and (path is not None or encoding is not None):
        raise ValueError('El monitoreo en vivo no se guarda en un archivo.')
    if not monitor and options.maximum_wall_s is None:
        raise ValueError('La recepción sin plazo máximo solo se admite en monitoreo.')
    if path is not None and not isinstance(encoding, IQEncoding):
        raise TypeError('Elegí una codificación IQ para la grabación.')
    memory_limit = MAX_MEMORY_SAMPLES if path is None and not monitor else None
    if memory_limit is not None and options.duration_s is None and (
            options.samples is None or options.samples > memory_limit):
        raise ResourceLimitError('Para captura en memoria indicá una duración o hasta 4.194.304 muestras.')
    ctx = execution or ExecutionContext()
    stop = stop or Event()
    abort = Event()
    if (bind_acquisition:=getattr(device,'bind_acquisition',None)) is not None:
        bind_acquisition(ctx,abort)
    box = mailbox if mailbox is not None else DisplayMailbox()
    if display is not None and isinstance(display.processor, LiveWorkflow) and display.processor.monitors:
        analyzer = _MonitorGroup(display, monitor_mailboxes or {}, ctx)
        retained = analyzer.retained_bytes
    else:
        paced = monitor and not device.descriptor.virtual
        analyzer = (_LiveAnalyzer(display,box,ctx,snapshot_monitor=paced
                                  and not display.full_live_spectrum,paced_history=paced)
                    if display is not None else None)
        retained = 0 if display is None else display.retained_rows*display.fft_point_limit*24
        if display is not None and paced:
            retained += max(display.waterfall_rows,RECENT_SPECTRUM_WINDOWS)*display.fft_point_limit*24
    queue = BoundedBlockQueue(max_blocks=options.queue_blocks, max_bytes=options.queue_bytes)
    tracker = StreamContinuity()
    sink = SigmfWriter(path, encoding, max_bytes=options.data_bytes, execution=ctx) if path is not None else nullcontext()
    outcome = {}
    overflow_policy = 'reject' if monitor and not device.descriptor.virtual and on_block is None else 'wait'
    worker = Thread(target=_run_receiver, args=(device, request, options, queue, stop, ctx, outcome, memory_limit,
                                               overflow_policy, monitor),
                    name='SignalLab SDR RX', daemon=True)
    reserved = options.queue_bytes + retained
    with ctx.reserve(reserved), sink as writer, ExitStack() as memory:
        previous = device.telemetry
        baseline = None if previous == SdrTelemetry(state=previous.state) else previous
        box.begin_acquisition()
        if isinstance(analyzer, _MonitorGroup):
            for monitor_box in analyzer.mailboxes.values():
                monitor_box.begin_acquisition()
        capture = None
        worker.start()
        segments = []
        written = 0
        try:
            for block in _receive(queue, stop, options, ctx):
                tracker.accept(block)
                telemetry = device.telemetry
                box.update_status(telemetry if baseline is None else telemetry.since(baseline),
                                  tracker.progress, queue.progress)
                if writer is not None:
                    writer.write(block)
                elif not monitor:
                    if capture is None:
                        target = outcome['target']
                        ctx.require(reserved+target*48)
                        memory.enter_context(ctx.reserve(target*48))
                        capture = np.empty(target, dtype=np.complex128)
                    if not segments or block.discontinuity != 'continuous':
                        if len(segments) >= MAX_SEGMENTS:
                            raise ResourceLimitError('La captura en memoria alcanzó el límite de segmentos.')
                        segments.append((written, block.first_index, block.context, block.discontinuity, block.lost_before))
                    capture[written:written+len(block.values)] = block.values
                    written += len(block.values)
                if on_block is not None:
                    on_block(block)
                if analyzer is not None:
                    analyzer.analyze(block)
        except BaseException:
            stop.set()
            abort.set()
            queue.close()
            worker.join(2.)
            raise
        worker.join()
        ctx.checkpoint()
        if 'error' in outcome:
            raise outcome['error']
        if not tracker.received_samples and not (monitor and outcome['reason'] == 'user_stop'):
            raise ValueError('La adquisición no produjo muestras.')
        if analyzer is not None:
            analyzer.publish(final=True)
        finish = outcome['reason']
        target = outcome.get('target')
        extras = {'signallab:capture_finish': finish, 'signallab:requested_samples': target,
                  'signallab:target_reached': target is None or tracker.received_samples == target}
        reference = writer.finish(global_metadata=extras) if writer is not None else None
        records = []
        for number, (offset, index, context, discontinuity, lost) in enumerate(segments):
            ctx.checkpoint()
            end = segments[number+1][0] if number+1 < len(segments) else written
            context.clock.validate(index, end-offset)
            metadata = context.signal_metadata(index, discontinuity, lost)
            metadata.update(capture_finish=finish, capture_requested_samples=target, capture_target_reached=extras['signallab:target_reached'])
            records.append(Signal(capture[offset:end], index, name=f'RX · segmento {number+1}', metadata=metadata))
    from .sigmf_storage import SigmfRecording
    source=getattr(device,'source',None)
    source_reference=source.reference() if isinstance(source,SigmfRecording) else None
    monitor_replacements = analyzer.replacements() if isinstance(analyzer, _MonitorGroup) else ()
    replacements = sum(count for _, count in monitor_replacements) if monitor_replacements else box.replaced
    telemetry = outcome['telemetry']
    return AcquisitionResult(outcome['configuration'], telemetry if baseline is None else telemetry.since(baseline),
                             tracker.progress, queue.progress,
                             finish, target, outcome['elapsed_s'], replacements, tuple(records), reference,source_reference,
                             outcome.get('input_encoding'),outcome.get('recoveries',0),outcome.get('rx_refill'),
                             monitor_replacements)
