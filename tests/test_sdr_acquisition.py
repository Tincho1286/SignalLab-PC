"""Capture lifecycle, bounded previews, replay and destination recovery."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np

from signallab_pc.execution import ExecutionContext
from signallab_pc.experimental_dsp import ConversionPlan, StreamingFilter
from signallab_pc.experimental_generation import GeneratorPlan
from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
from signallab_pc.experimental_stream_analysis import StreamingSpectrumPlan
from signallab_pc.iq_encoding import IQEncoding
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.multirate_stream import PolyphasePlan
from signallab_pc.resources import ResourceLimitError
from signallab_pc.sdr_acquisition import AcquisitionOptions, DisplayMailbox, DisplayOptions, acquire, virtual_tone_source
from signallab_pc.sdr_device import ConfiguredSdr, DeviceDescriptor, SdrConfiguration, SdrError, SdrTelemetry
from signallab_pc.sdr_virtual import VirtualFault, VirtualSdr
from signallab_pc.sigmf_storage import SigmfWriter, open_sigmf


class ScriptedReceiver:
    """Simulate device errors and elapsed read time without sleeping or opening hardware."""
    descriptor = DeviceDescriptor('soapy', 'fixture', 'Fixture', 'plutosdr')

    def __init__(self, reads, *, open_results=(), rates=(8192.,)):
        self.reads = iter(reads)
        self.open_results = iter(open_results)
        self.rates = rates
        self.configured_rates = []
        self.opens = self.starts = 0
        self.elapsed = 0.
        self.telemetry = SdrTelemetry()

    def open(self):
        self.opens += 1
        error = next(self.open_results, None)
        if error is not None:
            raise error
        self.telemetry = replace(self.telemetry, state='idle')

    def current_rx_rate(self, channel):
        return self.rates[min(self.starts, len(self.rates)-1)]

    def configure(self, request):
        self.configured_rates.append(request.sample_rate_hz)
        return ConfiguredSdr(request, request, request)

    def start_rx(self, *, execution):
        self.starts += 1
        self.telemetry = replace(self.telemetry, state='receiving')

    def close(self):
        self.telemetry = replace(self.telemetry, state='closed')

    def read(self, *, timeout_ms, execution):
        value = next(self.reads)
        if isinstance(value, TimeoutError):
            self.elapsed += 2.25
        if isinstance(value, Exception):
            raise value
        if value is not None:
            counters = self.telemetry
            self.telemetry = replace(counters, samples=counters.samples+len(value.values),
                                     known_lost_samples=counters.known_lost_samples+(value.lost_before or 0),
                                     unknown_loss_events=counters.unknown_loss_events+int(value.lost_before is None))
        return value


class AcquisitionTests(unittest.TestCase):
    def test_monitor_stops_before_reopening_on_a_read_failure_or_reached_deadline(self):
        block = SampleBlock([1, 2j], 0, ExperimentalContext(ExperimentalClock(8192.)))
        for reason in ('user_stop', 'wall_limit'):
            with self.subTest(reason=reason):
                stop = Event()
                receiver = ScriptedReceiver((block, SdrError('disconnected', 'lost')))
                original_read = receiver.read

                def read(**kwargs):
                    if receiver.telemetry.samples:
                        if reason == 'user_stop':
                            stop.set()
                        else:
                            receiver.elapsed = 1.
                    return original_read(**kwargs)

                receiver.read = read
                settings = AcquisitionOptions(maximum_wall_s=.5)
                with patch('signallab_pc.sdr_acquisition.monotonic', side_effect=lambda: receiver.elapsed):
                    result = acquire(receiver, self.config, settings, monitor=True, stop=stop)
                self.assertEqual(result.continuity.received_samples, 2)
                self.assertEqual(result.recoveries, 0)
                self.assertEqual(receiver.opens, 1)
                self.assertEqual(receiver.telemetry.state, 'closed')

    def test_paced_display_keeps_dc_power_without_inventing_a_noise_floor(self):
        from signallab_pc.sdr_acquisition import _LiveAnalyzer

        context = ExperimentalContext(ExperimentalClock(1024.), center_hz=433e6, full_scale=1.)
        mailbox = DisplayMailbox()
        plan = StreamingSpectrumPlan(16, 0, 16, 'boxcar')
        analyzer = _LiveAnalyzer(DisplayOptions(plan, waterfall_rows=8), mailbox, ExecutionContext(),
                                 snapshot_monitor=True, paced_history=True)
        analyzer.analyze(SampleBlock(np.ones(64), 0, context))
        analyzer.publish(final=True)
        data = mailbox.take().measurements
        self.assertAlmostEqual(data['digital_power'], 1.)
        self.assertAlmostEqual(data['digital_power_dbfs'], 0.)
        self.assertEqual(data['peak_rf_hz'], 433e6)
        self.assertNotIn('median_density_dbfs_hz', data)

    def test_paced_peak_keeps_baseband_measurements_when_rf_sum_overflows(self):
        from signallab_pc.sdr_acquisition import _LiveAnalyzer

        rate = 1e308
        context = ExperimentalContext(ExperimentalClock(rate), center_hz=1.7e308, full_scale=1.)
        mailbox = DisplayMailbox()
        plan = StreamingSpectrumPlan(16, 0, 16, 'boxcar')
        analyzer = _LiveAnalyzer(DisplayOptions(plan, waterfall_rows=8), mailbox, ExecutionContext(),
                                 snapshot_monitor=True, paced_history=True)
        analyzer.analyze(SampleBlock(np.tile([1, 1j, -1, -1j], 16), 0, context))
        analyzer.publish(final=True)
        data = mailbox.take().measurements
        self.assertEqual(data['peak_offset_hz'], rate/4)
        self.assertNotIn('peak_rf_hz', data)
        self.assertAlmostEqual(data['digital_power'], 1.)
        self.assertEqual(data['fft_enbw_hz'], rate/16)

    def test_monitor_reserves_paced_history_before_opening_receiver(self):
        receiver = ScriptedReceiver(())
        settings = AcquisitionOptions()
        display = DisplayOptions(StreamingSpectrumPlan(16, 0, 16, 'boxcar'), waterfall_rows=8)
        budget = settings.queue_bytes + display.retained_rows * display.fft_point_limit * 24
        with self.assertRaises(ResourceLimitError):
            acquire(receiver, self.config, settings, monitor=True, display=display,
                    execution=ExecutionContext(max_work_bytes=budget))
        self.assertEqual((receiver.opens, receiver.starts), (0, 0))

    def test_receiver_watchdog_bounds_shutdown_and_missing_driver_responses(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from signallab_pc.sdr_acquisition import _receive

        for stopped, limit, times in ((True, None, [1., 2., 3.]), (False, 1., [0., 1., 3.1])):
            with self.subTest(stopped=stopped):
                queue = Mock()
                queue.get.side_effect = TimeoutError
                stop = Event()
                if stopped:
                    stop.set()
                options = SimpleNamespace(maximum_wall_s=limit, timeout_ms=100)
                with patch('signallab_pc.sdr_acquisition.monotonic', side_effect=times):
                    with self.assertRaises(SdrError) as failure:
                        next(_receive(queue, stop, options, ExecutionContext()))
                self.assertEqual(failure.exception.code, 'unresponsive_driver')

    def test_waterfall_gap_rows_and_restarted_indices_do_not_join_segments(self):
        from signallab_pc.sdr_acquisition import _LiveAnalyzer

        plan = StreamingSpectrumPlan(16, 0, 16, 'boxcar')
        options = DisplayOptions(plan, waterfall_rows=8)
        analyzer = _LiveAnalyzer(options, DisplayMailbox(), ExecutionContext(), paced_history=True)
        context = ExperimentalContext(ExperimentalClock(1024.))
        first = SampleBlock(np.ones(16), 0, context)
        analyzer._history_context(first, False)
        analyzer.history.append((0, np.ones(16), np.ones(16), 1))
        gap = SampleBlock(np.ones(16), 48, context)
        analyzer._history_context(gap, True)
        self.assertEqual(len(analyzer.history), 2)
        self.assertTrue(np.isnan(analyzer.history[-1][1]).all())
        analyzer._history_context(SampleBlock(np.ones(16), 80, context), True)
        self.assertEqual(len(analyzer.history), 2)
        analyzer._history_context(first, True)
        self.assertFalse(analyzer.history)

    def setUp(self):
        self.plan = GeneratorPlan('tone', 8192., 1024, amplitude=.5, frequency_hz=1024, center_hz=433e6, first_index=-16)
        self.config = SdrConfiguration(433e6, 8192., buffer_samples=128)

    def test_statistics_failure_closes_receiver_and_preserves_recording(self):
        block = SampleBlock([1,2j],0,ExperimentalContext(ExperimentalClock(8192.)))
        settings = AcquisitionOptions(samples=2)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'original.sigmf'
            capture = dict(path=path,encoding=IQEncoding('cf32_le'))
            acquire(ScriptedReceiver((block,)),self.config,settings,**capture)
            before = path.read_bytes()
            receiver = ScriptedReceiver((replace(block,values=np.array([3,4j])),))
            def failed_stats():
                raise SdrError('driver','refill failed')
            receiver.rx_refill_statistics = failed_stats
            with self.assertRaisesRegex(SdrError,'refill failed'):
                acquire(receiver,self.config,settings,**capture)
            self.assertEqual(receiver.telemetry.state,'closed')
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(list(Path(folder).iterdir()),[path])

    def test_final_telemetry_does_not_strand_consumer_or_hide_first_error(self):
        class BrokenTelemetry(ScriptedReceiver):
            def __getattribute__(self,name):
                if name=='telemetry' and self.opens and self.closed:
                    raise SdrError('driver','telemetry unavailable')
                return super().__getattribute__(name)
            closed=False
            def close(self):
                self.closed=True
        for error in (None,SdrError('configuration','original error')):
            receiver=BrokenTelemetry((error,))
            with self.subTest(error=error),self.assertRaises(SdrError) as fault:
                acquire(receiver,self.config,AcquisitionOptions(maximum_wall_s=.5),monitor=True)
            self.assertTrue(receiver.closed)
            if error:
                self.assertIs(fault.exception,error)
                self.assertIn('telemetry unavailable',str(error.__notes__))
            else:
                self.assertIn('telemetry unavailable',str(fault.exception))

    def test_recovery_never_reopens_when_close_fails(self):
        class FailedClose(ScriptedReceiver):
            def close(self):
                raise RuntimeError('handle busy')
        block=SampleBlock([1,2j],0,ExperimentalContext(ExperimentalClock(8192.)))
        fault=SdrError('disconnected','link lost')
        receiver=FailedClose((block,fault,None))
        with self.assertRaises(SdrError) as caught:
            acquire(receiver,self.config,AcquisitionOptions(maximum_wall_s=None),monitor=True)
        self.assertIs(caught.exception,fault)
        self.assertIn('handle busy',str(fault.__notes__))
        self.assertEqual((receiver.opens,receiver.starts),(1,1))

    def test_overrun_recovery_depends_on_time_without_valid_samples(self):
        class OverrunSource(ScriptedReceiver):
            def read(self,**kwargs):
                try:
                    return super().read(**kwargs)
                except SdrError:
                    self.elapsed+=1.1
                    raise
        block=SampleBlock([1,2j],0,ExperimentalContext(ExperimentalClock(8192.)))
        overflow=SdrError('overrun','overflow')
        stop=Event()
        receiver=OverrunSource((block,overflow,overflow,block,None))
        blocks=[]
        with patch.object(stop,'wait',return_value=False), patch(
                'signallab_pc.sdr_acquisition.monotonic',side_effect=lambda:receiver.elapsed):
            result=acquire(receiver,self.config,AcquisitionOptions(maximum_wall_s=None),
                           monitor=True,on_block=blocks.append,stop=stop)
        self.assertEqual((receiver.opens,result.recoveries),(2,1))
        self.assertEqual(blocks[1].discontinuity,'restart')
        self.assertIsNone(blocks[1].lost_before)
        self.assertEqual(result.continuity.received_samples,4)

    def test_stop_while_configuring_does_not_activate_or_publish_unstarted_rate(self):
        sample=SampleBlock([1,2j],0,ExperimentalContext(ExperimentalClock(8192.)))
        for stage in ('initial','open','configure','cancel'):
            stop,cancel=Event(),Event()
            class StoppingSource(ScriptedReceiver):
                def open(self):
                    super().open()
                    if stage=='open' and self.opens==2:stop.set()
                def configure(self,request):
                    result=super().configure(request)
                    if stage=='initial' or stage=='configure' and self.opens==2:stop.set()
                    if stage=='cancel' and self.opens==2:cancel.set()
                    return result
            receiver=StoppingSource((sample,SdrError('clock_changed','rate')),rates=(8192.,2048.))
            def run():
                return acquire(receiver,self.config,AcquisitionOptions(maximum_wall_s=None,follow_device_rate=True),
                               monitor=True,stop=stop,execution=ExecutionContext(cancel=cancel))
            with self.subTest(stage=stage),patch.object(stop,'wait',return_value=False):
                if stage=='cancel':
                    with self.assertRaises(OperationCancelled):
                        run()
                else:
                    result=run()
                    self.assertEqual(result.finish_reason,'user_stop')
                    self.assertEqual(result.configuration.effective.sample_rate_hz,8192.)
                    self.assertEqual(result.recoveries,0)
                self.assertEqual(receiver.starts,0 if stage=='initial' else 1)
                self.assertEqual(receiver.telemetry.state,'closed')

    def test_invalid_recorder_or_monitor_options_do_not_open_hardware(self):
        receiver=ScriptedReceiver(())
        for options,kwargs in [
            (AcquisitionOptions(samples=1),dict(monitor=1)),
            (AcquisitionOptions(samples=1),dict(on_block='invalid')),
            (AcquisitionOptions(),dict(monitor=True,path='unused.sigmf')),
            (AcquisitionOptions(maximum_wall_s=None,samples=5),{}),
        ]:
            with self.subTest(kwargs=kwargs),self.assertRaises((TypeError,ValueError)):
                acquire(receiver,self.config,options,**kwargs)
        self.assertEqual(receiver.opens,0)
        spectrum=StreamingSpectrumPlan(4096,0,4096)
        for option in ('automatic_fft','full_live_spectrum'):
            with self.assertRaises(TypeError):
                DisplayOptions(spectrum,**{option:1})
        for automatic in (True,False):
            display=DisplayOptions(spectrum,automatic_fft=automatic)
            self.assertIs(display.spectrum_for_rate(8192.),spectrum)

    def test_live_hardware_recovers_with_new_effective_clock_and_unknown_discontinuity(self):
        initial = ExperimentalContext(ExperimentalClock(8192.))
        reduced = ExperimentalContext(ExperimentalClock(2048., anchor_time_s=.5, source='hardware'))
        new_segment = replace(reduced, index_basis='observed', clock=replace(reduced.clock, anchor_index=6))
        receiver = ScriptedReceiver((SampleBlock(np.ones(8), 0, initial),
                                     SdrError('clock_changed','Dashboard changed decimation'),
                                     SampleBlock(np.ones(8), 6, reduced),
                                     SampleBlock(np.ones(8), 14, reduced),
                                     SampleBlock(np.ones(8), 24, reduced, 'gap', 2),
                                     SampleBlock(np.ones(4), 6, new_segment, 'restart', None), None),
                                    open_results=(None, SdrError('disconnected','USB todavía desconectado'), None),
                                    rates=(8192.,2048.))
        blocks = []
        result = acquire(receiver,self.config,AcquisitionOptions(maximum_wall_s=None,follow_device_rate=True),
                         monitor=True,on_block=blocks.append)
        self.assertEqual((receiver.opens, receiver.starts), (3, 2))
        self.assertEqual(receiver.configured_rates,[8192.,2048.])
        self.assertEqual(result.recoveries,1)
        self.assertEqual(result.continuity.received_samples,36)
        self.assertEqual(result.continuity.known_lost_samples,2)
        self.assertEqual(result.telemetry.known_lost_samples,2)
        self.assertEqual(result.telemetry.unknown_loss_events,1)
        self.assertEqual(result.continuity.unknown_loss_events,2)
        self.assertEqual(result.continuity.restarts,2)
        self.assertEqual(blocks[1].discontinuity,'restart')
        self.assertEqual(blocks[1].context.clock.sample_rate_hz,2048.)
        self.assertIsNone(blocks[1].lost_before)
        self.assertEqual(blocks[1].context.index_basis,'observed')
        self.assertEqual(blocks[1].context.clock.anchor_index,6)
        self.assertEqual(blocks[1].context.clock.anchor_time_s,.5+6/2048)
        self.assertEqual(blocks[2].context,blocks[1].context)
        self.assertEqual((blocks[3].context, blocks[3].lost_before), (blocks[1].context, 2))
        self.assertEqual(blocks[4].context,new_segment)
        self.assertEqual(result.configuration.effective.sample_rate_hz,2048.)

    def test_recovery_keeps_an_already_observed_clock_with_no_absolute_time(self):
        context = ExperimentalContext(ExperimentalClock(8192.), index_basis='observed')
        block = SampleBlock([1, 1j], 0, context)
        receiver = ScriptedReceiver((block, SdrError('disconnected', 'lost'), block,
                                     replace(block, first_index=2), None))
        blocks = []
        result = acquire(receiver, self.config, AcquisitionOptions(maximum_wall_s=None),
                         monitor=True, on_block=blocks.append)
        self.assertEqual(result.continuity.restarts, 1)
        self.assertEqual(result.continuity.unknown_loss_events, 1)
        self.assertEqual(result.recoveries, 1)
        self.assertEqual(blocks[1].context, context)
        self.assertIsNone(blocks[1].lost_before)
        self.assertEqual(blocks[2].context, context)
        self.assertEqual(blocks[2].first_index, 2)

    def test_recovery_retries_transient_open_failures_but_stops_at_configuration_errors(self):
        sample = SampleBlock([1,2j],0,ExperimentalContext(ExperimentalClock(8192.)))
        options = AcquisitionOptions(maximum_wall_s=None)
        for code, attempts in (('disconnected',3), ('configuration',1)):
            with self.subTest(code=code):
                errors = tuple(SdrError(code,f'reconexión {i+1}') for i in range(3))
                receiver = ScriptedReceiver((sample, SdrError('disconnected','conexión inicial perdida')),
                                            open_results=(None,*errors))
                stop = Event()
                with patch.object(stop, 'wait', return_value=False) as backoff:
                    with self.assertRaises(SdrError) as fault:
                        acquire(receiver,self.config,options,monitor=True,stop=stop)
                self.assertIs(fault.exception, errors[attempts-1])
                self.assertEqual((receiver.opens,receiver.starts,backoff.call_count), (attempts+1,1,attempts))
                self.assertEqual(receiver.telemetry.state,'closed')

    def test_receiving_no_samples_after_reconnecting_has_a_three_recovery_limit(self):
        sample = SampleBlock([1,2j],0,ExperimentalContext(ExperimentalClock(8192.)))
        for timeout_factory in (lambda: TimeoutError('lectura vencida'), lambda: SdrError('stream','flujo interrumpido')):
            with self.subTest(error=type(timeout_factory()).__name__):
                receiver = ScriptedReceiver((sample, *(timeout_factory() for _ in range(4))))
                stop = Event()
                with (patch.object(stop,'wait',return_value=False) as backoff,
                      patch('signallab_pc.sdr_acquisition.monotonic',side_effect=lambda:receiver.elapsed)):
                    with self.assertRaises(SdrError) as fault:
                        acquire(receiver,self.config,AcquisitionOptions(maximum_wall_s=None),monitor=True,stop=stop)
                self.assertEqual(fault.exception.code,'timeout' if receiver.elapsed else 'stream')
                self.assertEqual((receiver.opens,receiver.starts,backoff.call_count),(4,4,3))
                self.assertEqual(receiver.telemetry.state,'closed')

    def test_user_stop_during_recovery_does_not_reopen_the_receiver(self):
        sample = SampleBlock([1,2j],0,ExperimentalContext(ExperimentalClock(8192.)))
        options = AcquisitionOptions(maximum_wall_s=None)
        for failure in (TimeoutError('lectura vencida'), SdrError('disconnected','conexión perdida')):
            with self.subTest(error=type(failure).__name__):
                receiver = ScriptedReceiver((sample, failure))
                stop = Event()

                def stop_during_backoff(delay):
                    self.assertGreater(delay,0.)
                    stop.set()
                    return True

                with (patch.object(stop,'wait',side_effect=stop_during_backoff),
                      patch('signallab_pc.sdr_acquisition.monotonic',side_effect=lambda:receiver.elapsed)):
                    result = acquire(receiver,self.config,options,monitor=True,stop=stop)
                self.assertEqual((result.finish_reason,result.recoveries,receiver.opens),('user_stop',0,1))
                self.assertEqual(result.continuity.received_samples,2)
                self.assertEqual(receiver.telemetry.state,'closed')

    def test_first_block_must_arrive_by_deadline_even_if_driver_ignores_timeout(self):
        block = SampleBlock([1,2j],0,ExperimentalContext(ExperimentalClock(8192.)))
        class SlowReceiver(ScriptedReceiver):
            def read(self,**kwargs):
                self.timeout = kwargs['timeout_ms']
                self.elapsed += .2
                return super().read(**kwargs)
        receiver = SlowReceiver((block,None))
        settings = AcquisitionOptions(samples=2,timeout_ms=5000,first_sample_timeout_s=.125)
        with TemporaryDirectory() as folder, patch('signallab_pc.sdr_acquisition.monotonic',
                                                   side_effect=lambda:receiver.elapsed):
            path = Path(folder)/'prior.sigmf'
            path.write_bytes(b'prior')
            with self.assertRaises(SdrError) as fault:
                acquire(receiver,self.config,settings,path=path,encoding=IQEncoding('cf32_le'))
            self.assertEqual(fault.exception.code,'no_samples')
            self.assertEqual(receiver.timeout,125)
            self.assertEqual(path.read_bytes(),b'prior')
            self.assertEqual(list(Path(folder).iterdir()),[path])

    def test_wall_deadline_bounds_reconnect_delays_and_reads(self):
        block = SampleBlock([1,2j],0,ExperimentalContext(ExperimentalClock(8192.)))
        class SlowReceiver(ScriptedReceiver):
            def read(self,**kwargs):
                timeouts.append(kwargs['timeout_ms'])
                self.elapsed += .0625 if len(timeouts)==1 else delay
                return super().read(**kwargs)
        settings = AcquisitionOptions(samples=4,maximum_wall_s=.125,timeout_ms=5000,first_sample_timeout_s=.09375)
        for next_item,delay in ((SdrError('disconnected','lost'),0.),(replace(block,first_index=2),.125)):
            timeouts = []
            receiver = SlowReceiver((block,next_item,None))
            stop = Event()
            def advance(wait):
                receiver.elapsed += wait
                return False
            with self.subTest(delay=delay),patch.object(stop,'wait',side_effect=advance),patch(
                    'signallab_pc.sdr_acquisition.monotonic',side_effect=lambda:receiver.elapsed):
                result = acquire(receiver,self.config,settings,monitor=True,stop=stop)
            self.assertEqual((receiver.opens,result.recoveries),(1,0))
            self.assertEqual(timeouts,[94,63])
            self.assertEqual((result.finish_reason,result.continuity.received_samples),('wall_limit',2))
            if not delay:
                self.assertEqual(receiver.elapsed,.125)

    def test_expired_configuration_never_starts_radio(self):
        class SlowConfiguration(ScriptedReceiver):
            def configure(self,request):
                self.elapsed += .25
                return super().configure(request)
        receiver = SlowConfiguration(())
        with patch('signallab_pc.sdr_acquisition.monotonic',side_effect=lambda:receiver.elapsed):
            with self.assertRaisesRegex(ValueError,'no produjo muestras'):
                acquire(receiver,self.config,AcquisitionOptions(samples=20,maximum_wall_s=.125))
        self.assertEqual((receiver.starts,receiver.telemetry.state),(0,'closed'))

    def test_corrupt_final_block_is_not_a_successful_wall_limited_capture(self):
        class BrokenRead(ScriptedReceiver):
            def read(self,**kwargs):
                self.elapsed += .1
                return super().read(**kwargs)
        first = SampleBlock([1,2j],0,ExperimentalContext(ExperimentalClock(8192.)))
        receiver = BrokenRead((first,SdrError('driver','invalid header')))
        with TemporaryDirectory() as folder,patch('signallab_pc.sdr_acquisition.monotonic',
                                                  side_effect=lambda:receiver.elapsed):
            path = Path(folder)/'old.sigmf'
            path.write_bytes(b'old')
            with self.assertRaisesRegex(SdrError,'invalid header'):
                acquire(receiver,self.config,AcquisitionOptions(samples=4,maximum_wall_s=.15),
                        path=path,encoding=IQEncoding('cf32_le'))
            self.assertEqual(path.read_bytes(),b'old')

    def test_segment_budget_aborts_in_memory_without_publishing_a_partial_result(self):
        context = ExperimentalContext(ExperimentalClock(8192.))
        receiver = ScriptedReceiver((SampleBlock([1,2],0,context),SampleBlock([3,4],4,context,'gap',2)))
        with patch('signallab_pc.sdr_acquisition.MAX_SEGMENTS',1):
            with self.assertRaisesRegex(ResourceLimitError,'segmentos'):
                acquire(receiver,self.config,AcquisitionOptions(samples=4))
        self.assertEqual(receiver.telemetry.state,'closed')

    def test_monitor_that_never_receives_a_first_block_reports_startup_failure(self):
        device=VirtualSdr()
        clock=iter((0.,0.,0.,.1,.2,.3,.4,.5,1.,2.))
        options=AcquisitionOptions(maximum_wall_s=None,first_sample_timeout_s=.25)
        with (patch.object(device,'read',side_effect=TimeoutError),
              patch('signallab_pc.sdr_acquisition.monotonic',side_effect=lambda:next(clock,3.))):
            with self.assertRaises(SdrError) as failure:
                acquire(device,self.config,options,monitor=True)
        self.assertEqual(failure.exception.code,'no_samples')
        self.assertEqual(device.telemetry.state,'closed')

    def test_live_monitor_processes_continuous_blocks_without_recording(self):
        stop = Event()
        publications = []

        class ObservedMailbox(DisplayMailbox):
            def publish(self, frame):
                publications.append(frame.block_index)
                super().publish(frame)

        mailbox = ObservedMailbox()
        # The DDC must preserve phase across both SDR blocks and regenerated
        # tone chunks. A block size other than a multiple of eight matters.
        config = SdrConfiguration(433e6, 8192., buffer_samples=67)
        options = AcquisitionOptions(maximum_wall_s=None, queue_blocks=2, queue_bytes=4096)
        device = virtual_tone_source(config, options)
        view = DisplayOptions(StreamingSpectrumPlan(32, 0, 32, 'boxcar'),
                              waterfall_rows=3, temporal_samples=5,
                              processor=ConversionPlan('ddc', 1024., PolyphasePlan(1, 1, [1.])))
        position = 0
        def process(block):
            nonlocal position
            self.assertEqual(block.first_index, position)
            expected = .5 * np.exp(2j*np.pi*(np.arange(position, block.next_index) % 8)/8)
            np.testing.assert_allclose(block.values, expected, atol=2e-13)
            position = block.next_index
            if position >= 12 * 67:
                stop.set()

        with patch('signallab_pc.sdr_acquisition.SigmfWriter') as writer:
            result = acquire(device, config, options, monitor=True, on_block=process,
                             display=view, mailbox=mailbox, stop=stop)
        writer.assert_not_called()
        self.assertEqual(result.finish_reason, 'user_stop')
        self.assertEqual(result.records, ())
        self.assertIsNone(result.reference)
        self.assertGreaterEqual(result.continuity.received_samples, 12 * 67)
        self.assertEqual(result.continuity.received_samples, position)
        self.assertLessEqual(result.queue.peak_bytes, 4096)
        frame = mailbox.take()
        np.testing.assert_allclose(frame.values, .5, atol=2e-13)
        self.assertEqual(frame.waterfall.shape, (3, 32))
        self.assertEqual(publications[-1], frame.block_index)

    def test_monitor_distinguishes_end_of_source_and_no_recording(self):
        result = acquire(VirtualSdr(self.plan), self.config, AcquisitionOptions(maximum_wall_s=None),
                         monitor=True)
        self.assertEqual(result.finish_reason, 'source_end')
        self.assertEqual(result.continuity.received_samples, self.plan.samples)
        self.assertEqual(result.records, ())

    def test_slow_physical_monitor_drains_rx_and_restarts_after_a_local_gap(self):
        processing_first, dropped_third, processing_second = Event(), Event(), Event()
        checkpoints = []

        class Receiver(VirtualSdr):
            descriptor = replace(VirtualSdr.descriptor, virtual=False)

            def read(self, **options):
                if self.telemetry.samples == 128 and not processing_first.wait(2):
                    raise RuntimeError('El visor no recibió el primer bloque.')
                if self.telemetry.samples == 384:
                    dropped_third.set()
                    if not processing_second.wait(2):
                        raise RuntimeError('El visor no liberó el segundo bloque.')
                return super().read(**options)

        class SlowMailbox(DisplayMailbox):
            def update_status(self, telemetry, continuity, queue):
                checkpoints.append(continuity)
                if continuity.blocks == 1:
                    processing_first.set()
                    if not dropped_third.wait(2):
                        raise RuntimeError('El SDR quedó esperando al visor.')
                elif continuity.blocks == 2:
                    processing_second.set()

        settings = AcquisitionOptions(samples=512,maximum_wall_s=None,queue_blocks=1)
        source = Receiver(self.plan, faults=[VirtualFault(4, 'drop')])
        outcome = acquire(source,self.config,settings,monitor=True,mailbox=SlowMailbox())
        self.assertEqual(outcome.telemetry.samples,512)
        self.assertEqual(outcome.telemetry.known_lost_samples,128)
        self.assertEqual(outcome.queue.rejected_samples,128)
        self.assertEqual(outcome.continuity.received_samples,384)
        self.assertEqual(outcome.continuity.known_lost_samples,256)
        self.assertEqual(outcome.continuity.restarts,1)
        self.assertEqual([item.next_index for item in checkpoints],[112,240,624])

    def test_snapshot_monitor_keeps_iq_bandwidth_and_skips_irrelevant_fft_work(self):
        from signallab_pc.sdr_acquisition import _LiveAnalyzer

        for rate in (2.4e6,45e6):
            with self.subTest(rate=rate):
                mailbox=DisplayMailbox()
                context=ExperimentalContext(ExperimentalClock(rate),center_hz=433e6)
                plan=StreamingSpectrumPlan(256,128,256,'boxcar')
                analyzer=_LiveAnalyzer(DisplayOptions(plan,waterfall_rows=8),mailbox,ExecutionContext(),snapshot_monitor=True)
                start=0
                for _ in range(18):
                    indices=start+np.arange(65_536)
                    values=.5*np.exp(2j*np.pi*(indices%4)/4)
                    analyzer.analyze(SampleBlock(values,start,context))
                    start+=len(values)
                analyzer.publish(final=True)
                result=mailbox.take()
                self.assertTrue(result.measurements['sampled_spectrum'])
                self.assertEqual(result.measurements['peak_offset_hz'],rate/4)
                self.assertEqual(result.frequencies_hz[0],-rate/2)
                self.assertAlmostEqual(result.measurements['digital_power'],.25)
                self.assertGreaterEqual(result.measurements['average_windows'],4)
                self.assertLessEqual(result.measurements['average_windows'],4*(1+18*65_536/(rate/15)))

    def test_restart_waits_for_new_complete_frame_in_direct_and_shared_monitors(self):
        from signallab_pc.live_workflow import LiveAnalysis, LiveMonitor, LiveWorkflow, StreamingDftRoundTrip
        from signallab_pc.sdr_acquisition import _LiveAnalyzer, _MonitorGroup
        plan = StreamingSpectrumPlan(64,0,64,'boxcar')
        stage = StreamingDftRoundTrip(LiveAnalysis('dft',plan))
        monitors = (LiveMonitor('raw','input','time'),LiveMonitor('processed','out','time'))
        flow = LiveWorkflow((('out','input',stage),),'out','input',512,monitors=monitors)
        config = DisplayOptions(plan,processor=flow)
        with self.assertRaisesRegex(ValueError, 'buzón'):
            _MonitorGroup(config, {'raw': DisplayMailbox()}, ExecutionContext())
        old = ExperimentalContext(ExperimentalClock(8192.))
        new = ExperimentalContext(ExperimentalClock(4096.,anchor_index=100),index_basis='observed')
        for shared in (False,True):
            with self.subTest(shared=shared):
                box,raw = DisplayMailbox(), DisplayMailbox()
                analyzer = (_MonitorGroup(config,{'raw':raw,'processed':box},ExecutionContext())
                            if shared else _LiveAnalyzer(config,box,ExecutionContext(),paced_history=True))
                analyzer.analyze(SampleBlock(np.ones(64),0,old))
                analyzer.analyze(SampleBlock(np.arange(8),100,new,'restart',None))
                analyzer.publish(final=True)
                self.assertIsNone(box.take())
                if shared:
                    np.testing.assert_array_equal(raw.take().values,np.arange(8))
                analyzer.analyze(SampleBlock(np.arange(8,64),108,new))
                analyzer.publish(final=True)
                frame = box.take()
                self.assertEqual((frame.block_index,frame.receiver_context),(100,new))
                np.testing.assert_allclose(frame.values,np.arange(64),atol=1e-12)

    def test_monitor_branches_share_one_display_deadline_per_block(self):
        from signallab_pc.live_workflow import LiveMonitor, LiveWorkflow
        from signallab_pc.sdr_acquisition import _MonitorGroup

        monitors = (LiveMonitor('left', 'input', 'time'), LiveMonitor('right', 'input', 'time'))
        flow = LiveWorkflow((), 'input', 'input', 512, monitors=monitors)
        options = DisplayOptions(StreamingSpectrumPlan(64, 0, 64), processor=flow, frames_per_second=10)
        mailboxes = {monitor.name: DisplayMailbox() for monitor in monitors}
        group = _MonitorGroup(options, mailboxes, ExecutionContext())
        context = ExperimentalContext(ExperimentalClock(8192.))
        boxes = list(mailboxes.values())
        second = group.displays[1][1]
        prepare = second.prepare_frame

        def read_during_calculation(*args, **options):
            self.assertEqual(DisplayMailbox.take_group(boxes), [None, None])
            return prepare(*args, **options)

        with (patch('signallab_pc.sdr_acquisition.monotonic', side_effect=[0., .09, .11]),
              patch.object(second, 'prepare_frame', side_effect=read_during_calculation)):
            for start in (0, 64, 128):
                group.analyze(SampleBlock(np.ones(64), start, context))
                frames = DisplayMailbox.take_group(boxes)
                if start == 64:
                    self.assertEqual(frames, [None, None])
                else:
                    self.assertEqual([frame.block_index for frame in frames], [start, start])

    def test_delayed_fft_keeps_one_gap_and_does_not_starve_slow_displays(self):
        from signallab_pc.live_workflow import LiveAnalysis, LiveWorkflow, StreamingDftRoundTrip
        from signallab_pc.sdr_acquisition import _LiveAnalyzer
        plan = StreamingSpectrumPlan(64,0,64,'boxcar')
        step = StreamingDftRoundTrip(LiveAnalysis('dft',plan))
        flow = LiveWorkflow((('out','input',step),),'out','input',512)
        box = DisplayMailbox()
        context = ExperimentalContext(ExperimentalClock(8192.))
        analyzer = _LiveAnalyzer(DisplayOptions(plan,processor=flow),box,ExecutionContext(),paced_history=True)
        with patch('signallab_pc.sdr_acquisition.monotonic',return_value=1.):
            analyzer.analyze(SampleBlock(np.ones(64),0,context))
            analyzer.analyze(SampleBlock(np.zeros(8),80,context,'gap',16))
            self.assertEqual(box.take().block_index,0)
            analyzer.publish(final=True)
            self.assertIsNone(box.take())
            analyzer.analyze(SampleBlock(np.zeros(56),88,context))
            analyzer.publish(final=True)
        frame = box.take()
        self.assertEqual(frame.block_index,80)
        self.assertEqual(frame.waterfall.shape,(3,64))
        self.assertTrue(np.isnan(frame.waterfall[1]).all())
        self.assertEqual(frame.measurements['average_windows'],1)
        np.testing.assert_array_equal(frame.mean_psd,np.zeros(64))

    def test_restart_with_same_clock_does_not_mix_peak_hold_or_partial_waterfall(self):
        from signallab_pc.sdr_acquisition import _LiveAnalyzer
        plan = StreamingSpectrumPlan(64,0,64,'boxcar')
        context = ExperimentalContext(ExperimentalClock(8192.))
        box = DisplayMailbox()
        analyzer = _LiveAnalyzer(DisplayOptions(plan),box,ExecutionContext(),paced_history=True)
        analyzer.analyze(SampleBlock(np.ones(64),0,context))
        self.assertIsNotNone(box.take())
        analyzer.analyze(SampleBlock(np.zeros(8),128,context,'restart',0))
        analyzer.publish(final=True)
        partial = box.take()
        self.assertEqual(partial.waterfall_indices,())
        self.assertEqual(partial.fft.size,0)
        analyzer.analyze(SampleBlock(np.zeros(56),136,context))
        analyzer.publish(final=True)
        frame = box.take()
        self.assertEqual(frame.waterfall_indices,(128,))
        self.assertEqual(frame.measurements['trace_windows'],1)
        np.testing.assert_array_equal(frame.trace_peak,np.zeros(64))

    def test_slow_display_weights_unequal_bursts_by_window_count_and_keeps_the_peak(self):
        from signallab_pc.sdr_acquisition import _LiveAnalyzer
        plan = StreamingSpectrumPlan(64,0,64,'boxcar')
        context = ExperimentalContext(ExperimentalClock(8192.))
        box = DisplayMailbox()
        analyzer = _LiveAnalyzer(DisplayOptions(plan,average_windows=2),box,ExecutionContext(),paced_history=True)
        with patch('signallab_pc.sdr_acquisition.monotonic',return_value=1.):
            analyzer.analyze(SampleBlock(np.zeros(64),0,context))
            box.take()
            analyzer.analyze(SampleBlock(np.ones(64),64,context))
            analyzer.analyze(SampleBlock(np.full(192,.25),128,context))
            self.assertIsNone(box.take())
            analyzer.publish(final=True)
        frame = box.take()
        width = 8192./64
        self.assertEqual(frame.waterfall_indices,(0,256))
        self.assertEqual(frame.measurements['trace_windows'],5)
        self.assertAlmostEqual(frame.waterfall[-1,32]*width,(1+3*.25**2)/4)
        self.assertAlmostEqual(frame.trace_average[32]*width,(1+3*.25**2)/5)
        self.assertAlmostEqual(frame.trace_peak[32]*width,1.)
        self.assertAlmostEqual(frame.mean_psd[32]*width,.25**2)

    def test_live_history_keeps_all_fft_windows_and_marks_a_gap_without_erasing_them(self):
        from signallab_pc.sdr_acquisition import _LiveAnalyzer
        fs = 8192.
        context = ExperimentalContext(ExperimentalClock(fs),center_hz=100e6,full_scale=1.)
        mailbox = DisplayMailbox()
        plan = StreamingSpectrumPlan(64,0,64,'boxcar')
        analyzer = _LiveAnalyzer(DisplayOptions(plan,waterfall_rows=8),mailbox,ExecutionContext(),
                                 paced_history=True)
        n = np.arange(64)
        def data(amplitudes):
            return np.concatenate([a*np.exp(2j*np.pi*n/8)+.01*np.exp(2j*np.pi*n*10/64)
                                   for a in amplitudes])
        analyzer.analyze(SampleBlock(data([.2,.3,.4,.5]),0,context))
        first = mailbox.take()
        self.assertEqual(first.waterfall.shape,(1,64))
        self.assertEqual(first.measurements['trace_windows'],4)
        enbw = fs/64
        self.assertAlmostEqual(first.waterfall[0,40]*enbw,np.mean(np.square([.2,.3,.4,.5])))
        self.assertAlmostEqual(first.trace_peak[40]*enbw,.5**2)
        analyzer.analyze(SampleBlock(data([.1,.2,.3,.4]),272,context,'gap',16))
        analyzer.publish(final=True)
        frame = mailbox.take()
        self.assertEqual(frame.waterfall.shape,(3,64))
        np.testing.assert_array_equal(frame.waterfall[0],first.waterfall[0])
        self.assertTrue(np.isnan(frame.waterfall[1]).all())
        self.assertEqual(frame.measurements['trace_windows'],8)
        self.assertAlmostEqual(frame.trace_average[40]*enbw,np.mean(np.square([.2,.3,.4,.5,.1,.2,.3,.4])))
        self.assertAlmostEqual(frame.trace_average[42]*enbw,.01**2)
        self.assertAlmostEqual(frame.trace_peak[40]*enbw,.5**2)
        self.assertEqual(frame.measurements['average_windows'],4)
        analyzer.publish(final=True)
        self.assertEqual(mailbox.take().waterfall.shape,(3,64))
        analyzer.analyze(SampleBlock(data([.25]),600,replace(context,center_hz=101e6),'restart',0))
        analyzer.publish(final=True)
        self.assertEqual(mailbox.take().waterfall.shape,(1,64))

    def test_automatic_fft_separates_nearby_carriers_without_changing_noise_density(self):
        from scipy.signal import find_peaks
        from signallab_pc.sdr_acquisition import _LiveAnalyzer

        fs = 10e6
        n = np.arange(131072)
        rng = np.random.default_rng(571)
        strong, weak = np.array([1200, 1209])*fs/16384
        values = (.25*np.exp(2j*np.pi*strong*n/fs) + .035*np.exp(2j*np.pi*weak*n/fs)
                  + .12*(rng.standard_normal(n.size)+1j*rng.standard_normal(n.size)))
        context = ExperimentalContext(ExperimentalClock(fs), center_hz=100e6, full_scale=1.)
        frames = []
        for automatic in (False, True):
            mailbox = DisplayMailbox()
            display = DisplayOptions(StreamingSpectrumPlan(1024,512,1024), automatic_fft=automatic)
            analyzer = _LiveAnalyzer(display, mailbox, ExecutionContext(), snapshot_monitor=True)
            analyzer.analyze(SampleBlock(values,0,context))
            analyzer.publish(final=True)
            frames.append(mailbox.take())
        coarse, fine = frames
        self.assertEqual(fine.measurements['fft_length'], 16384)
        self.assertEqual(fine.measurements['fft_bin_spacing_hz'], fs/16384)
        for frame, carriers in ((coarse,[strong]),(fine,[strong,weak])):
            peaks, _ = find_peaks(np.abs(frame.fft), height=.025)
            np.testing.assert_allclose(frame.frequencies_hz[peaks], carriers, atol=fs/16384, rtol=0)
        self.assertAlmostEqual(np.abs(fine.fft).max(), .25, delta=.004)
        self.assertAlmostEqual(coarse.measurements['median_density_dbfs_hz'],
                               fine.measurements['median_density_dbfs_hz'], delta=1.0)
        self.assertAlmostEqual(coarse.measurements['median_bin_dbfs']-fine.measurements['median_bin_dbfs'],
                               10*np.log10(16), delta=1.0)

    def test_capture_duration_and_mailbox_conserve_rate_and_detect_baseband_peak(self):
        device = VirtualSdr(self.plan)
        mailbox = DisplayMailbox()
        shown = DisplayOptions(StreamingSpectrumPlan(64, 32, 64, window='boxcar'), waterfall_rows=4, temporal_samples=12)
        output = acquire(device, self.config, AcquisitionOptions(duration_s=.0625), display=shown, mailbox=mailbox)
        self.assertEqual(output.requested_samples, 512)
        self.assertEqual(output.finish_reason, 'sample_limit')
        self.assertEqual(output.continuity.received_samples, 512)
        self.assertEqual(output.telemetry.state, 'closed')
        self.assertEqual(output.queue.queued_blocks, 0)
        self.assertLessEqual(output.queue.peak_bytes, 32*1024**2)
        record, = output.records
        np.testing.assert_allclose(record.values, .5*np.exp(2j*np.pi*np.arange(512)/8), atol=5e-14)
        self.assertEqual(record.origin, -16)
        self.assertEqual(record.metadata['sample_rate_hz'], 8192.)
        self.assertTrue(record.metadata['capture_target_reached'])
        frame = mailbox.take()
        self.assertEqual(frame.block_index, -16+512-12)
        self.assertEqual(frame.waterfall.shape, (4, 64))
        self.assertEqual(len(frame.waterfall_indices), 4)
        self.assertEqual(frame.measurements['peak_offset_hz'], 1024)
        self.assertEqual(frame.measurements['peak_rf_hz'], 433e6+1024)
        self.assertAlmostEqual(frame.measurements['digital_power'], .25)
        self.assertEqual(frame.measurements['occupied_bandwidth_99_hz'], 8192/64)
        self.assertNotIn('power_dbm', frame.measurements)
        self.assertIsNone(mailbox.take())
        self.assertGreaterEqual(output.display_replacements, 1)

    def test_recent_power_uses_only_the_configured_windows(self):
        n = np.arange(64)
        samples = np.concatenate([a*np.exp(2j*np.pi*n/8) for a in (.125,.25,.5,1.)])
        source = Signal(samples, -64, metadata={'sample_rate_hz':8192., 'center_frequency_hz':433e6})
        mailbox = DisplayMailbox()
        shown = DisplayOptions(StreamingSpectrumPlan(64, 0, 64, window='boxcar'),
                               waterfall_rows=1, average_windows=2)
        acquire(VirtualSdr(source), self.config, AcquisitionOptions(samples=256), display=shown, mailbox=mailbox)
        frame = mailbox.take()
        self.assertEqual(frame.measurements['average_windows'], 2)
        self.assertAlmostEqual(frame.measurements['digital_power'], (.5**2+1.)/2)
        self.assertEqual(frame.waterfall.shape, (1,64))

    def test_replay_uses_recorded_clock_even_outside_synthetic_tuner_range(self):
        source = Signal([1., 2., 3.], -3, metadata={'sample_rate_hz':.5, 'time_start_s':4.,
                                                   'center_frequency_hz':-12.})
        output = acquire(VirtualSdr(source), SdrConfiguration(-12.,.5), AcquisitionOptions(samples=4))
        record, = output.records
        self.assertEqual(output.finish_reason, 'source_end')
        np.testing.assert_array_equal(record.values, source.values)
        self.assertEqual(record.metadata['time_start_s'], 4.)
        self.assertEqual(record.metadata['sample_rate_hz'], .5)
        self.assertEqual(record.metadata['center_frequency_hz'], -12.)

    def test_ddc_visually_changes_clock_without_rewriting_raw_capture(self):
        mailbox = DisplayMailbox()
        plan = ConversionPlan('ddc', 1024., PolyphasePlan(1, 2, [.5, .5]))
        shown = DisplayOptions(StreamingSpectrumPlan(32, 0, 32), processor=plan, temporal_samples=16)
        output = acquire(VirtualSdr(self.plan), self.config, AcquisitionOptions(samples=384), display=shown, mailbox=mailbox)
        displayed = mailbox.take()
        self.assertEqual(displayed.context.clock.sample_rate_hz, 4096)
        self.assertEqual(displayed.measurements['peak_offset_hz'], 0.)
        self.assertEqual(displayed.measurements['peak_rf_hz'], 433e6+1024)
        record, = output.records
        self.assertEqual(record.metadata['sample_rate_hz'], 8192.)
        self.assertGreater(np.max(np.abs(record.values.imag)), .49)

    def test_gaps_in_a_capture_split_memory_records_and_sigmf_segments(self):
        options = AcquisitionOptions(samples=384)
        faults = [VirtualFault(2, 'drop'), VirtualFault(3, 'overflow')]
        acquire_args = (self.config, options)
        data = acquire(VirtualSdr(self.plan, faults=faults), *acquire_args)
        self.assertEqual(len(data.records), 3)
        self.assertEqual(data.records[1].metadata['lost_before'], 128)
        self.assertIsNone(data.records[2].metadata['lost_before'])
        self.assertEqual(data.continuity.known_lost_samples, 128)
        self.assertEqual(data.continuity.unknown_loss_events, 1)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'record.sigmf'
            result = acquire(VirtualSdr(self.plan, faults=faults), *acquire_args, path=path, encoding=IQEncoding('cf64_le'))
            recording = open_sigmf(path)
            self.assertEqual(result.reference, recording.reference())
            self.assertEqual(len(recording.index.captures), 3)
            self.assertEqual(recording.index.document['global']['signallab:capture_finish'], 'sample_limit')
            replay = acquire(VirtualSdr(recording), *acquire_args)
            self.assertEqual(len(replay.records), 3)
            for original, recovered in zip(data.records, replay.records):
                np.testing.assert_array_equal(original.values, recovered.values)
                self.assertEqual(original.origin, recovered.origin)

    def test_virtual_replay_preserves_recorded_gaps_when_injecting_new_loss(self):
        context = ExperimentalContext(ExperimentalClock(8192.), center_hz=433e6)
        config = replace(self.config, buffer_samples=2)
        settings = AcquisitionOptions(samples=10)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'recorded-gap.sigmf'
            with SigmfWriter(path, IQEncoding('cf64_le')) as writer:
                for start, value, gap in ((0,1,0), (2,3,0), (4,5,0), (9,7,3), (11,9,0)):
                    writer.write(SampleBlock([value,value+1], start, context,
                                             'gap' if gap else 'continuous', gap))
                writer.finish()
            recording = open_sigmf(path)
            overflow = acquire(VirtualSdr(recording, faults=[VirtualFault(2,'overflow')]), config, settings)
            dropped = acquire(VirtualSdr(recording, faults=[VirtualFault(4,'drop')]), config, settings)

        self.assertEqual([signal.origin for signal in overflow.records], [0,2,7])
        self.assertEqual([signal.metadata['lost_before'] for signal in overflow.records], [0,None,3])
        self.assertEqual(overflow.telemetry.known_lost_samples, 3)
        self.assertEqual((overflow.telemetry.overflows, overflow.telemetry.unknown_loss_events), (1,1))
        np.testing.assert_array_equal(np.concatenate([signal.values for signal in overflow.records]),
                                      [1,2,5,6,7,8,9,10])
        self.assertEqual([signal.origin for signal in dropped.records], [0,11])
        self.assertEqual([signal.metadata['lost_before'] for signal in dropped.records], [0,5])
        self.assertEqual(dropped.telemetry.known_lost_samples, 5)
        self.assertEqual(dropped.queue.rejected_samples, 0)
        np.testing.assert_array_equal(np.concatenate([signal.values for signal in dropped.records]),
                                      [1,2,3,4,5,6,9,10])

    def test_stop_saves_an_explicit_partial_capture_and_errors_keep_previous_file(self):
        import threading

        stop = threading.Event()

        class StoppedSource(VirtualSdr):
            def read(self, **options):
                result = super().read(**options)
                if self.telemetry.samples == 256:
                    stop.set()
                return result

        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'captura.sigmf'
            settings = AcquisitionOptions(samples=512)
            encoding = IQEncoding('cf32_le')
            output = acquire(StoppedSource(self.plan), self.config, settings, stop=stop, path=path, encoding=encoding)
            self.assertEqual(output.finish_reason, 'user_stop')
            self.assertEqual(output.continuity.received_samples, 128)
            self.assertFalse(open_sigmf(path).index.document['global']['signallab:target_reached'])
            previous = path.read_bytes()
            with self.assertRaises(SdrError):
                acquire(VirtualSdr(self.plan, faults=[VirtualFault(2, 'disconnect')]), self.config,
                        settings, path=path, encoding=encoding)
            self.assertEqual(path.read_bytes(), previous)
            cancel = Event()
            cancel.set()
            with self.assertRaises(OperationCancelled):
                acquire(VirtualSdr(self.plan), self.config, settings, path=path, encoding=encoding,
                        execution=ExecutionContext(cancel=cancel))
            self.assertEqual(path.read_bytes(), previous)

    def test_record_replay_rejects_invalid_configuration_without_starting(self):
        source = SampleBlock([1, 1j], 0, ExperimentalContext(ExperimentalClock(8192.))).to_signal()
        device = VirtualSdr(source)
        device.open()
        try:
            with self.assertRaisesRegex(TypeError, 'configuración SDR'):
                device.configure(None)
            self.assertEqual(device.telemetry.state, 'idle')
            self.assertIsNone(device.configuration)
        finally:
            device.close()

    def test_nominal_replay_timeout_preserves_the_pending_samples(self):
        import signallab_pc.sdr_virtual as module
        plan = GeneratorPlan('tone', 4., 8, frequency_hz=1., center_hz=100.)
        device = VirtualSdr(plan, playback='nominal')
        elapsed = 0.

        def sleep(seconds):
            nonlocal elapsed
            elapsed += seconds

        with patch.object(module, 'monotonic', side_effect=lambda:elapsed), patch.object(module, 'sleep', side_effect=sleep):
            device.open()
            device.configure(SdrConfiguration(100., 4., buffer_samples=2))
            device.start_rx()
            first = device.read()
            self.assertEqual(first.first_index, 0)
            with self.assertRaises(TimeoutError):
                device.read(timeout_ms=10)
            second = device.read(timeout_ms=600)
            self.assertEqual(second.first_index, 2)
            np.testing.assert_allclose(second.values, [-1, -1j], atol=1e-14)
            self.assertEqual(device.telemetry.timeouts, 1)
            self.assertAlmostEqual(elapsed, .5)
            device.close()

    def test_admission_and_no_samples(self):
        for options in ({'samples':0}, {'maximum_wall_s':90_000}, {'data_bytes':0}, {'duration_s':0},
                        {'timeout_ms':6000}, {'recover_monitor':1}, {'follow_device_rate':'automatic'}):
            with self.assertRaises(ValueError):
                AcquisitionOptions(**options)
        with self.assertRaises(ResourceLimitError):
            acquire(VirtualSdr(self.plan), self.config, AcquisitionOptions())
        device = VirtualSdr(self.plan)
        with self.assertRaisesRegex(ResourceLimitError, 'SigMF'):
            acquire(device, self.config, AcquisitionOptions(duration_s=1024))
        self.assertEqual(device.telemetry.samples, 0)
        with self.assertRaises(ResourceLimitError):
            acquire(VirtualSdr(self.plan), self.config, AcquisitionOptions(samples=3, queue_bytes=16))
        stop = Event()
        stop.set()
        with self.assertRaisesRegex(ValueError, 'no produjo muestras'):
            acquire(VirtualSdr(self.plan), self.config, AcquisitionOptions(samples=30), stop=stop)

    def test_duration_uses_decimal_boundaries_including_virtual_generation(self):
        for rate, seconds, expected in [(48000,.017,816),(40e6,.035,1400000),(44100,.01,441),(2.5e6,.00004,100)]:
            config = SdrConfiguration(433e6,rate)
            with self.subTest(rate=rate):
                options = AcquisitionOptions(duration_s=seconds)
                self.assertEqual(options.sample_target(rate), expected)
                self.assertEqual(virtual_tone_source(config, options).source.samples, expected)
                wall = AcquisitionOptions(maximum_wall_s=seconds)
                self.assertEqual(virtual_tone_source(config, wall).source.samples, expected)
                for direction, extra in [(0,0),(np.inf,1)]:
                    adjacent = replace(options,duration_s=np.nextafter(seconds,direction))
                    self.assertEqual(adjacent.sample_target(rate), expected+extra)
        self.assertEqual(AcquisitionOptions(duration_s=.01).sample_target(44100.1),442)
        self.assertEqual(AcquisitionOptions(duration_s=1e-200).sample_target(1e-200),1)
        with self.assertRaises(ValueError):
            AcquisitionOptions(duration_s=1.).sample_target(0)
        with self.assertRaises(ResourceLimitError):
            AcquisitionOptions(duration_s=1.).sample_target(np.inf)

    def test_capture_limits_are_resolved_from_the_effective_clock(self):
        options = AcquisitionOptions(samples=17, duration_s=.1)
        self.assertEqual(options.sample_target(100), 10)
        self.assertEqual(options.sample_target(1000), 17)
        with self.assertRaises(ResourceLimitError):
            AcquisitionOptions(duration_s=2**40).sample_target(2.)
        settings=AcquisitionOptions(maximum_wall_s=.01)
        device=virtual_tone_source(self.config,settings)
        self.assertEqual(device.source.samples,82)
        with self.assertRaises(ResourceLimitError):
            virtual_tone_source(SdrConfiguration(100.,2**39),AcquisitionOptions(maximum_wall_s=4.))
        device=VirtualSdr(self.plan)
        for kwargs in ({'display':{}},{'mailbox':[]},{'path':'unused.sigmf'}):
            with self.assertRaises(TypeError):
                acquire(device,self.config,AcquisitionOptions(samples=3),**kwargs)
        with self.assertRaises(TypeError):
            acquire(device,self.config,{})
        self.assertEqual(device.telemetry.state,'closed')
        spectrum=StreamingSpectrumPlan(64,0,64)
        for kwargs in ({'frames_per_second':61.},{'average_windows':1025},{'waterfall_rows':0},
                       {'temporal_samples':8193},{'processor':'bad'}):
            with self.subTest(kwargs=kwargs), self.assertRaises((ValueError,TypeError)):
                DisplayOptions(spectrum,**kwargs)
        with self.assertRaises(TypeError):
            DisplayOptions(None)

    def test_filter_view_calibrates_power_without_changing_recording(self):
        from signallab_pc.filters import Transfer
        context=ExperimentalContext(ExperimentalClock(8192,0,0.),center_hz=433e6,
                                    full_scale=2.,calibrated_watts_per_unit2=.01,amplitude_units='V')
        values=.5*np.exp(2j*np.pi*np.arange(128)/8)
        source=SampleBlock(values,0,context).to_signal()
        mailbox=DisplayMailbox()
        shown=DisplayOptions(StreamingSpectrumPlan(64,0,64,window='boxcar'),
                             processor=StreamingFilter(Transfer([.5],[1],sample_period_s=1/8192)))
        captured=acquire(VirtualSdr(source),self.config,AcquisitionOptions(samples=128),
                         display=shown,mailbox=mailbox)
        frame=mailbox.take()
        np.testing.assert_allclose(frame.values,.5*values,atol=1e-15)
        np.testing.assert_array_equal(captured.records[0].values,values)
        self.assertAlmostEqual(frame.measurements['digital_power'],.0625)
        self.assertAlmostEqual(frame.measurements['digital_power_dbfs'],10*np.log10(.0625/4))
        self.assertAlmostEqual(frame.measurements['power_dbm'],10*np.log10(.0625*.01/1e-3))

    def test_zero_and_incomplete_fft_frames_remain_valid(self):
        source=Signal(np.zeros(8),metadata={'sample_rate_hz':8192.,'center_frequency_hz':433e6})
        for size in (4,16):
            mailbox=DisplayMailbox()
            acquire(VirtualSdr(source),self.config,AcquisitionOptions(samples=8),
                    display=DisplayOptions(StreamingSpectrumPlan(size,0,size)),mailbox=mailbox)
            frame=mailbox.take()
            self.assertEqual(frame.fft.size,size if size==4 else 0)
            np.testing.assert_array_equal(frame.values,source.values)
            if size==4:
                self.assertEqual(frame.measurements['digital_power'],0.)
                self.assertNotIn('occupied_bandwidth_99_hz',frame.measurements)
            else:
                self.assertEqual(frame.measurements,{})
                self.assertEqual(frame.waterfall.shape,(0,0))
