"""SDR contract tests with a virtual source and an injected SoapySDR driver."""

from dataclasses import replace
from types import SimpleNamespace
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np

from signallab_pc.execution import ExecutionContext
from signallab_pc.experimental_generation import GeneratorPlan, generate_signal
from signallab_pc.experimental_stream import StreamContinuity
from signallab_pc.jobs import OperationCancelled
from signallab_pc.sdr_device import SdrConfiguration, SdrError, SettingRange
from signallab_pc.sdr_soapy import SoapySdr, discover_soapy, pluto_network_descriptor
from signallab_pc.sdr_virtual import VirtualFault, VirtualSdr


class VirtualSdrTests(unittest.TestCase):
    def test_virtual_stream_admission_and_faults_on_first_and_last_reads(self):
        with self.assertRaises(TypeError):
            VirtualSdr('stream')
        for options in (dict(continuous_tone=True), dict(playback='unknown'),
                        dict(faults=[None]), dict(faults='bad')):
            with self.subTest(options=options), self.assertRaises(ValueError):
                VirtualSdr(self.plan, **options)
        receiver = VirtualSdr(replace(self.plan, samples=8),
                              faults=[VirtualFault(1, 'overflow'), VirtualFault(2, 'drop')])
        receiver.open()
        receiver.configure(self.settings)
        receiver.start_rx()
        block = receiver.read()
        self.assertEqual(block.context.index_basis, 'observed')
        self.assertEqual(block.first_index, self.plan.first_index)
        self.assertIsNone(receiver.read())
        self.assertEqual(receiver.telemetry.state, 'idle')
        receiver.close()

    def test_incomplete_receiver_cannot_silently_accept_lifecycle_operations(self):
        from signallab_pc.sdr_device import ReceivingDevice

        class IncompleteReceiver(ReceivingDevice):
            pass

        receiver = IncompleteReceiver()
        request = SdrConfiguration(100e6, 1e6)
        with self.assertRaises(NotImplementedError):
            _ = receiver.telemetry
        for operation, args in ((receiver.open, ()), (receiver.configure, (request,)),
                                (receiver.start_rx, ()), (receiver.read, ()),
                                (receiver.stop_rx, ()), (receiver.close, ())):
            with self.subTest(operation=operation.__name__), self.assertRaises(NotImplementedError):
                operation(*args)

    def test_rejects_ambiguous_channel_and_gain_modes_before_configuring_the_receiver(self):
        from signallab_pc.sdr_device import admit_configuration

        for options in (dict(channel=True), dict(channel=-1), dict(agc=1),
                        dict(agc_mode='slow'), dict(agc=True, agc_mode=2),
                        dict(agc=True, agc_mode='invalid')):
            with self.subTest(options=options), self.assertRaises(ValueError):
                SdrConfiguration(100e6, 1e6, **options)
        with self.assertRaisesRegex(TypeError, 'configuración SDR'):
            admit_configuration({}, ())

    def setUp(self):
        self.plan = GeneratorPlan('tone', 64., 32, first_index=-10, start_s=.25, center_hz=100., frequency_hz=8.)
        self.settings = SdrConfiguration(100., 64., buffer_samples=4)

    def test_deterministic_rx_and_replay_match_existing_signal(self):
        source = generate_signal(self.plan)
        for input_source in (self.plan, source):
            receiver = VirtualSdr(input_source)
            receiver.open()
            config = receiver.configure(self.settings)
            self.assertEqual(config.requested, self.settings)
            self.assertEqual(config.effective.gain_db, 0)
            receiver.start_rx()
            blocks = []
            while (block := receiver.read()) is not None:
                blocks.append(block)
            np.testing.assert_array_equal(np.concatenate([block.values for block in blocks]), source.values)
            self.assertEqual(blocks[0].first_index, -10)
            self.assertEqual(blocks[0].context.clock.anchor_time_s, .25)
            self.assertEqual(blocks[0].context.device, 'signallab-vsdr')
            self.assertEqual(receiver.telemetry.samples, 32)
            self.assertEqual(receiver.telemetry.state, 'idle')
            receiver.close()

    def test_replay_preserves_calibration_and_gain_without_inventing_unknown_center(self):
        from signallab_pc.experimental_signal import ExperimentalClock,ExperimentalContext,SampleBlock
        original=ExperimentalContext(ExperimentalClock(64.,-3,.25,'recorded'),amplitude_units='V',
                                     gain_db=17.,calibrated_watts_per_unit2=.5,device='recorded scope')
        source=SampleBlock([1,2j],-3,original).to_signal()
        device=VirtualSdr(source)
        device.open()
        with self.assertRaises(SdrError):device.configure(SdrConfiguration(0.,64.))
        with self.assertRaises(SdrError):device.configure(SdrConfiguration(None,64.,gain_db=6.))
        device.configure(SdrConfiguration(None,64.))
        device.start_rx()
        block=device.read()
        np.testing.assert_array_equal(block.values,source.values)
        self.assertIsNone(block.context.center_hz)
        self.assertEqual(block.context.gain_db,17.)
        self.assertEqual(block.context.calibrated_watts_per_unit2,.5)
        self.assertEqual(block.context.configuration['source_gain_db'],17.)
        device.close()

    def test_faults_report_known_unknown_losses_and_reconnect(self):
        receiver = VirtualSdr(self.plan, faults=[VirtualFault(2, 'timeout'), VirtualFault(3, 'drop'),
                                                 VirtualFault(4, 'overflow'), VirtualFault(6, 'disconnect')])
        receiver.open()
        receiver.configure(self.settings)
        receiver.start_rx()
        continuity = StreamContinuity()
        initial = receiver.read()
        continuity.accept(initial)
        with self.assertRaises(TimeoutError):
            receiver.read()
        gap = receiver.read()
        self.assertEqual((gap.first_index, gap.discontinuity, gap.lost_before), (-2, 'gap', 4))
        continuity.accept(gap)
        lost = receiver.read()
        self.assertEqual((lost.first_index, lost.discontinuity, lost.lost_before), (2, 'restart', None))
        self.assertIsNone(lost.context.clock.anchor_time_s)
        continuity.accept(lost)
        continuity.accept(receiver.read())
        self.assertEqual(continuity.progress.received_samples, 16)
        with self.assertRaisesRegex(SdrError, 'desconectó'):
            receiver.read()
        self.assertEqual((receiver.telemetry.state, receiver.telemetry.known_lost_samples, receiver.telemetry.unknown_loss_events,
                          receiver.telemetry.timeouts, receiver.telemetry.overflows), ('disconnected', 4, 1, 1, 1))
        receiver.open()
        self.assertIsNone(receiver.configuration)
        self.assertEqual(receiver.telemetry.reconnects, 1)
        receiver.configure(replace(self.settings, gain_db=20.))
        receiver.start_rx()
        restarted = receiver.read()
        self.assertEqual(restarted.discontinuity, 'restart')
        np.testing.assert_allclose(restarted.values, 10*initial.values)

    def test_loopback_is_explicit_bounded_and_keeps_source_rate(self):
        source = generate_signal(replace(self.plan, samples=8))
        receiver = VirtualSdr()
        with self.assertRaises(SdrError):
            receiver.start_rx()
        receiver.open()
        with self.assertRaisesRegex(SdrError, 'Configurá'):
            receiver.start_rx()
        with self.assertRaises(TypeError):
            receiver.configure(None)
        receiver.configure(self.settings)
        for change in (dict(sample_rate_hz=32.), dict(center_hz=200.)):
            incompatible = generate_signal(replace(self.plan, samples=8, **change))
            with self.subTest(change=change), self.assertRaisesRegex(SdrError, 'coincidir'):
                receiver.transmit_loopback(incompatible, confirmed=True)
        with self.assertRaises(SdrError):
            receiver.transmit_loopback(source)
        with self.assertRaises(SdrError):
            receiver.transmit_loopback(source, confirmed=True, max_seconds=.1)
        self.assertEqual(receiver.telemetry.transmitted_samples, 0)
        self.assertEqual(receiver.transmit_loopback(source, confirmed=True), 8)
        self.assertEqual(receiver.telemetry.state, 'idle')
        receiver.start_rx()
        np.testing.assert_array_equal(np.r_[receiver.read().values, receiver.read().values], source.values)
        self.assertIsNone(receiver.read())
        cancel = Event()
        cancel.set()
        with self.assertRaises(OperationCancelled):
            receiver.transmit_loopback(source, confirmed=True, execution=ExecutionContext(cancel=cancel))
        self.assertEqual(receiver.telemetry.transmitted_samples, 8)

    def test_capability_errors_are_specific(self):
        with self.assertRaises(ValueError):
            SdrConfiguration(100, 64, agc=True, gain_db=6)
        with self.assertRaises(ValueError):
            SdrConfiguration(100, 64, buffer_samples=0)
        with self.assertRaises(ValueError):
            SettingRange(2, 1)
        with self.assertRaises(ValueError):
            VirtualFault(1, 'unknown')
        with self.assertRaises(ValueError):
            VirtualSdr(faults=[VirtualFault(1, 'drop'), VirtualFault(1, 'timeout')])
        receiver = VirtualSdr(generate_signal(self.plan), faults=[VirtualFault(1, 'error')])
        receiver.open()
        for settings in (replace(self.settings, sample_rate_hz=128), replace(self.settings, channel=1),
                         replace(self.settings, agc=True), replace(self.settings, gain_db=150), replace(self.settings, center_hz=101)):
            with self.assertRaises(SdrError):
                receiver.configure(settings)
        receiver.configure(self.settings)
        receiver.start_rx()
        with self.assertRaises(ValueError):
            receiver.read(timeout_ms=0)
        with self.assertRaisesRegex(SdrError, 'Fallo de transporte'):
            receiver.read()
        self.assertEqual(receiver.telemetry.state, 'idle')

    def test_default_virtual_source_requires_rx_and_reconfigures_between_segments(self):
        receiver = VirtualSdr()
        with self.assertRaises(SdrError):
            receiver.read()
        receiver.open()
        with self.assertRaises(SdrError):
            receiver.open()
        receiver.configure(self.settings)
        receiver.start_rx()
        with self.assertRaises(SdrError):
            receiver.configure(replace(self.settings, center_hz=120.))
        np.testing.assert_allclose(receiver.read().values, .5*np.exp(2j*np.pi*np.arange(4)/8), atol=1e-15)
        receiver.stop_rx()
        receiver.configure(replace(self.settings, sample_rate_hz=128.))
        receiver.start_rx()
        block = receiver.read()
        self.assertEqual((block.discontinuity, block.context.clock.sample_rate_hz), ('restart', 128.))


def _range(low, high):
    return SimpleNamespace(minimum=lambda:low, maximum=lambda:high, step=lambda:0)


class _FakeSoapyDevice:
    @staticmethod
    def enumerate(args):
        return [{'driver': args.get('driver', 'plutosdr'), 'serial': 'P-17', 'label': 'Pluto virtual de pruebas'}]

    def __init__(self, address):
        self.address = address
        self.readings = []
        self.actions = []
        self.rate = 1e6

    def getNumChannels(self, direction): return 1 if direction == 1 else 0
    def getSampleRateRange(self, direction, channel): return [_range(1e6, 4e6)]
    def getFrequencyRange(self, direction, channel): return [_range(90e6, 3e9)]
    def getBandwidthRange(self, direction, channel): return []
    def listBandwidths(self, direction, channel): return [0., 1e6]
    def getGainRange(self, direction, channel): return _range(-30, 80)
    def listAntennas(self, direction, channel): return ['A', 'B']
    def getStreamFormats(self, direction, channel): return ['CF32']
    def hasGainMode(self, direction, channel): return True
    def hasHardwareTime(self): return True
    def setSampleRate(self, direction, channel, value): self.rate = value*.96
    def setFrequency(self, direction, channel, value): self.center = value+25.
    def setBandwidth(self, direction, channel, value): self.bandwidth = value
    def setGainMode(self, direction, channel, value): self.agc = value
    def setGain(self, direction, channel, value): self.gain = value
    def setAntenna(self, direction, channel, value): self.antenna = value
    def getSampleRate(self, direction, channel): return self.rate
    def getFrequency(self, direction, channel): return self.center
    def getBandwidth(self, direction, channel): return getattr(self, 'bandwidth', 0.)
    def getGainMode(self, direction, channel): return self.agc
    def getGain(self, direction, channel): return getattr(self, 'gain', 12.)
    def getAntenna(self, direction, channel): return getattr(self, 'antenna', 'A')
    def setupStream(self, direction, fmt, channels):
        self.actions.append(('setup', direction, fmt, channels))
        return 'stream'
    def getStreamMTU(self, stream): return 1024
    def activateStream(self, stream):
        self.actions.append('activate')
        return 0
    def deactivateStream(self, stream):
        self.actions.append('deactivate')
        return 0
    def closeStream(self, stream): self.actions.append('close')
    def readStream(self, stream, buffers, count, timeoutUs):
        self.actions.append(('read', count, timeoutUs))
        action = self.readings.pop(0)
        if isinstance(action, Exception):
            raise action
        returned, time_ns = action
        if returned > 0:
            buffers[0][:returned] = 1+.25j
        return SimpleNamespace(ret=returned, flags=4 if time_ns is not None else 0, timeNs=time_ns)


class SoapySdrTests(unittest.TestCase):
    def setUp(self):
        self.api = SimpleNamespace(Device=_FakeSoapyDevice, SOAPY_SDR_RX=1, SOAPY_SDR_TX=0, SOAPY_SDR_TIMEOUT=-1,
                                   SOAPY_SDR_OVERFLOW=-4, SOAPY_SDR_HAS_TIME=4, getLibVersion=lambda:'0.8.1')
        self.descriptor, = discover_soapy('plutosdr', binding=self.api)

    def test_pluto_keeps_the_device_clock_until_a_different_rate_is_requested(self):
        sdr = SoapySdr(pluto_network_descriptor('192.168.2.1'), binding=self.api)
        sdr.open()
        self.addCleanup(sdr.close)
        tuner = sdr._device
        tuner.rate = 2e6
        with patch.object(tuner, 'setSampleRate', wraps=tuner.setSampleRate) as write_rate:
            rate = sdr.current_rx_rate(0)
            self.assertEqual(rate, 2e6)
            requested = SdrConfiguration(433e6, rate)
            self.assertEqual(sdr.configure(requested).effective.sample_rate_hz, rate)
            write_rate.assert_not_called()
            changed = sdr.configure(replace(requested, sample_rate_hz=3e6))
            write_rate.assert_called_once_with(self.api.SOAPY_SDR_RX, 0, 3e6)
            self.assertEqual(changed.effective.sample_rate_hz, 3e6 * .96)

    def test_reading_the_device_clock_rejects_unavailable_channels_and_invalid_rates(self):
        sdr = SoapySdr(self.descriptor, binding=self.api)
        with self.assertRaisesRegex(SdrError, 'canal RX'):
            sdr.current_rx_rate(0)
        sdr.open()
        self.addCleanup(sdr.close)
        with patch.object(sdr._device, 'getSampleRate', wraps=sdr._device.getSampleRate) as read_rate:
            with self.assertRaisesRegex(SdrError, 'canal RX'):
                sdr.current_rx_rate(1)
            read_rate.assert_not_called()
        for rate in (0., -1., np.nan, np.inf):
            with self.subTest(rate=rate), patch.object(sdr._device, 'getSampleRate', return_value=rate):
                with self.assertRaises(SdrError) as caught:
                    sdr.current_rx_rate(0)
                self.assertEqual(caught.exception.code, 'configuration')
        with patch.object(sdr._device, 'getSampleRate', side_effect=OSError('No such device')):
            with self.assertRaisesRegex(SdrError, 'No se pudo leer Fs') as caught:
                sdr.current_rx_rate(0)
        self.assertEqual(caught.exception.code, 'disconnected')

    def test_pluto_bandwidth_presets_defer_to_firmware_and_verify_the_readback(self):
        sdr = SoapySdr(self.descriptor, binding=self.api)
        with patch.object(_FakeSoapyDevice,'listBandwidths',return_value=[200e3,1e6,10e6]):
            sdr.open()
        self.addCleanup(sdr.close)
        request = SdrConfiguration(433e6,2e6,bandwidth_hz=40e6)
        self.assertEqual(sdr.configure(request).effective.bandwidth_hz,40e6)
        with patch.object(sdr._device,'getBandwidth',return_value=20e6):
            with self.assertRaisesRegex(SdrError,'no confirmó.*40 MHz.*20 MHz'):
                sdr.configure(request)
        with self.assertRaisesRegex(SdrError,'fuera del rango'):
            sdr.configure(SdrConfiguration(433e6,2e6,bandwidth_hz=57e6))

    def test_malformed_rx_frames_are_rejected_before_advancing_clock_or_samples(self):
        cases=(SimpleNamespace(ret=True,flags=0,timeNs=None),
               SimpleNamespace(ret=1.5,flags=0,timeNs=None),
               SimpleNamespace(ret=2,flags=0,timeNs=None),
               SimpleNamespace(ret=2,flags=4,timeNs=None),
               SimpleNamespace(ret=2,flags=4,timeNs=2**63))
        for i,reply in enumerate(cases):
            with self.subTest(reply=reply):
                sdr=SoapySdr(self.descriptor,binding=self.api)
                sdr.open();device=sdr._device
                with self.assertRaises(SdrError):
                    sdr.configure(SdrConfiguration(None,2e6))
                sdr.configure(SdrConfiguration(433e6,2e6,buffer_samples=2))
                sdr.start_rx()
                def malformed(stream,buffers,count,timeoutUs):
                    if i>=3:buffers[0][:]=.25
                    return reply
                with patch.object(device,'readStream',side_effect=malformed):
                    with self.assertRaises(SdrError) as failure:sdr.read()
                self.assertEqual(failure.exception.code,'response')
                self.assertEqual(sdr.telemetry.samples,0)
                self.assertEqual(device.actions[-2:],['deactivate','close'])
                self.assertEqual(sdr.telemetry.state,'idle')
                sdr.close()

    def test_device_effective_readback_and_loss_timestamp_reanchor(self):
        sdr = SoapySdr(self.descriptor, binding=self.api)
        sdr.open()
        self.assertEqual(sdr.capabilities.tx, ())
        self.assertTrue(sdr.capabilities.hardware_time)
        settings = SdrConfiguration(433e6, 2e6, bandwidth_hz=1e6, gain_db=6., antenna='B', buffer_samples=4)
        readback = sdr.configure(settings)
        self.assertEqual(readback.accepted, settings)
        self.assertEqual((readback.effective.sample_rate_hz, readback.effective.center_hz), (1.92e6, 433000025.))
        sdr.start_rx()
        device = sdr._device
        device.readings.extend([(4, 10**14), (-1, None), (-4, None), (4, 10**14+4096), (4, 10**14+8000)])
        first = sdr.read(timeout_ms=20)
        self.assertEqual(first.context.clock.source, 'hardware')
        self.assertEqual(first.context.clock.anchor_time_s, 0.)
        self.assertEqual(first.context.configuration['device_time_anchor_ns'], 10**14)
        np.testing.assert_array_equal(first.values, [1+.25j]*4)
        self.assertIn(('read', 4, 20_000), device.actions)
        with self.assertRaises(TimeoutError):
            sdr.read()
        with self.assertRaises(SdrError) as overrun:
            sdr.read()
        self.assertEqual(overrun.exception.code, 'overrun')
        second = sdr.read()
        third = sdr.read()
        self.assertEqual((second.first_index, second.discontinuity, second.lost_before), (4, 'restart', None))
        self.assertEqual((third.first_index, third.discontinuity, third.lost_before), (8, 'restart', None))
        self.assertEqual((sdr.telemetry.samples, sdr.telemetry.timeouts, sdr.telemetry.unknown_loss_events, sdr.telemetry.overflows), (12, 1, 2, 1))
        sdr.close()
        self.assertEqual(device.actions[-2:], ['deactivate', 'close'])

    def test_soapy_discovery_open_and_configuration_preserve_cancellation(self):
        with patch('signallab_pc.sdr_soapy.import_module',
                   side_effect=ModuleNotFoundError(name='missing_dependency')):
            with self.assertRaises(SdrError) as caught:
                discover_soapy()
            self.assertEqual(caught.exception.code, 'incompatible_driver')
        with patch.object(self.api.Device, 'enumerate', side_effect=OperationCancelled):
            with self.assertRaises(OperationCancelled):
                discover_soapy(binding=self.api)
        sdr = SoapySdr(self.descriptor, binding=self.api)
        with patch.object(self.api, 'Device', side_effect=OperationCancelled):
            with self.assertRaises(OperationCancelled):
                sdr.open()
        self.assertIsNone(sdr._device)
        sdr.open()
        self.addCleanup(sdr.close)
        settings = SdrConfiguration(433e6, 2e6, agc=True, agc_mode='slow_attack')
        with self.assertRaisesRegex(SdrError, 'AGC'):
            sdr.configure(settings)
        with patch.object(sdr._device, 'setFrequency', side_effect=OperationCancelled):
            with self.assertRaises(OperationCancelled):
                sdr.configure(settings)
        self.assertIsNone(sdr.configuration)
        self.assertEqual(sdr.telemetry.state, 'idle')
        self.assertEqual(sdr._device.actions, [])

    def test_driver_missing_configuration_and_disconnect_are_distinguishable(self):
        with patch('signallab_pc.sdr_soapy.import_module', side_effect=ModuleNotFoundError(name='SoapySDR')):
            with self.assertRaises(SdrError) as caught:
                discover_soapy()
            self.assertEqual(caught.exception.code, 'missing_driver')
        with patch('signallab_pc.sdr_soapy.import_module', side_effect=ImportError('ABI')):
            with self.assertRaises(SdrError) as caught:
                discover_soapy()
            self.assertEqual(caught.exception.code, 'incompatible_driver')
        with patch('signallab_pc.sdr_soapy.import_module', return_value=SimpleNamespace()):
            with self.assertRaises(SdrError) as caught:
                discover_soapy()
            self.assertEqual(caught.exception.code, 'incompatible_driver')
        with self.assertRaises(ValueError):
            discover_soapy('bad?key', binding=self.api)
        sdr = SoapySdr(self.descriptor, binding=self.api)
        with self.assertRaises(SdrError):
            sdr.read()
        sdr.open()
        with self.assertRaises(SdrError):
            sdr.open()
        with self.assertRaises(SdrError):
            sdr.start_rx()
        with self.assertRaises(SdrError):
            sdr.configure(SdrConfiguration(433e6, 20e6))
        sdr.configure(SdrConfiguration(433e6, 2e6))
        device=sdr._device
        sdr.start_rx()
        device = sdr._device
        device.readings.append(OSError('no such device'))
        with self.assertRaises(SdrError) as failure:
            sdr.read()
        self.assertEqual(failure.exception.code, 'disconnected')
        self.assertEqual(sdr.telemetry.state, 'disconnected')
        self.assertEqual(device.actions[-2:], ['deactivate', 'close'])
        sdr.open()
        self.assertEqual(sdr.telemetry.reconnects, 1)

    def test_driver_rejected_activation_still_releases_the_stream(self):
        class Rejecting(_FakeSoapyDevice):
            def activateStream(self, stream): return -1
            def deactivateStream(self, stream): return -2

        self.api.Device = Rejecting
        sdr = SoapySdr(self.descriptor, binding=self.api)
        sdr.open()
        with self.assertRaisesRegex(SdrError, 'detené|Detené'):
            SoapySdr(self.descriptor, binding=self.api).configure(SdrConfiguration(433e6, 2e6))
        sdr.configure(SdrConfiguration(433e6, 2e6))
        device=sdr._device
        with self.assertRaisesRegex(SdrError, 'activación') as rejected:
            sdr.start_rx()
        self.assertTrue(rejected.exception.__notes__)
        self.assertEqual(device.actions[-1], 'close')
        self.assertEqual(sdr.telemetry.state, 'disconnected')
        self.assertIsNone(sdr._device)

    def test_discovery_and_open_errors_preserve_meaning(self):
        class NoPermission(_FakeSoapyDevice):
            def __init__(self, address): raise OSError('permission denied')

        self.api.Device = NoPermission
        with self.assertRaises(SdrError) as caught:
            SoapySdr(self.descriptor, binding=self.api).open()
        self.assertEqual(caught.exception.code, 'permission')

        class Busy(_FakeSoapyDevice):
            @staticmethod
            def enumerate(args): raise OSError('USB busy')

        self.api.Device = Busy
        with self.assertRaises(SdrError) as caught:
            discover_soapy(binding=self.api)
        self.assertEqual(caught.exception.code, 'busy')

    def test_driver_format_capability_and_configuration_failure_disable_rx(self):
        class Tunable(_FakeSoapyDevice):
            def getSampleRateRange(self, direction, channel): return []
            def listSampleRates(self, direction, channel): return [1e6, 2e6]
            def getStreamFormats(self, direction, channel): return ['CF32', 'CS16']
            def setFrequency(self, direction, channel, value):
                if value == 435e6:
                    raise OSError('tuner rejected value')
                super().setFrequency(direction, channel, value)

        self.api.Device = Tunable
        with patch('signallab_pc.sdr_soapy.import_module', return_value=self.api):
            descriptor, = discover_soapy()
            sdr = SoapySdr(descriptor)
            sdr.open()
        self.assertEqual([bounds.minimum for bounds in sdr.capabilities.rx[0].rate_hz], [1e6, 2e6])
        agc = SdrConfiguration(433e6, 2e6, agc=True)
        report = sdr.configure(agc)
        self.assertTrue(report.effective.agc)
        self.assertIsNone(report.effective.gain_db)
        with self.assertRaisesRegex(SdrError, 'requiere CF32'):
            sdr.configure(replace(agc, format='CS16'))
        self.assertIsNone(sdr.configuration)
        with self.assertRaisesRegex(SdrError, 'tuner rejected value'):
            sdr.configure(replace(agc, center_hz=435e6))
        with self.assertRaises(SdrError):
            sdr.start_rx()
        sdr.close()
        self.assertEqual(sdr.telemetry.state, 'closed')

    def test_timestamp_may_appear_after_untimed_read_and_stop_restarts(self):
        sdr = SoapySdr(self.descriptor, binding=self.api)
        sdr.open()
        sdr.configure(SdrConfiguration(433e6, 2e6, buffer_samples=4))
        sdr.start_rx()
        device = sdr._device
        device.readings.extend([(4, None), (4, 1234), (4, 3317), (5, None)])
        self.assertIsNone(sdr.read().context.clock.anchor_time_s)
        now_timed = sdr.read()
        self.assertEqual((now_timed.discontinuity, now_timed.lost_before, now_timed.first_index), ('restart', 0, 4))
        self.assertEqual(sdr.read().discontinuity, 'continuous')
        with self.assertRaisesRegex(SdrError, 'estado de lectura inválido'):
            sdr.read()
        sdr.start_rx()
        device.readings.append((4, None))
        self.assertEqual(sdr.read().discontinuity, 'restart')
        sdr.stop_rx()

    def test_reported_channel_without_agc_or_mtu_uses_requested_buffer(self):
        class BasicReceiver(_FakeSoapyDevice):
            def getStreamMTU(self, stream): return 0
            def hasGainMode(self, direction, channel): return False
            def getBandwidthRange(self, direction, channel): return [_range(1e5, 2e6)]

        self.api.Device = BasicReceiver
        sdr = SoapySdr(self.descriptor, binding=self.api)
        sdr.open()
        settings = SdrConfiguration(433e6, 2e6, bandwidth_hz=.5e6, buffer_samples=17)
        report = sdr.configure(settings)
        self.assertFalse(report.effective.agc)
        self.assertEqual(report.effective.bandwidth_hz, .5e6)
        sdr.start_rx()
        device = sdr._device
        device.readings.append((3, None))
        self.assertEqual(len(sdr.read().values), 3)
        self.assertIn(('read', 17, 100_000), device.actions)
        sdr.close()

    def test_soapy_input_discovery_and_failed_setup_leave_no_active_stream(self):
        from signallab_pc.sdr_soapy import pluto_packed_rx
        with self.assertRaisesRegex(ValueError,'SoapySDR'):
            SoapySdr(replace(self.descriptor,provider='virtual'),binding=self.api)
        with self.assertRaisesRegex(ValueError,'USB'):
            pluto_packed_rx(self.descriptor)
        with patch.object(self.api.Device,'getNumChannels',return_value=257):
            with self.assertRaises(SdrError):
                SoapySdr(self.descriptor,binding=self.api).open()
        sdr=SoapySdr(replace(self.descriptor,driver='unknown'),binding=self.api)
        sdr.open()
        device=sdr._device
        self.assertNotEqual(device.address.get('driver'),'unknown')
        settings=SdrConfiguration(433e6,2e6)
        sdr.configure(settings)
        for failure,expected in ((OperationCancelled('Cancelado'),OperationCancelled),
                                 (OSError('Error de configuración'),SdrError)):
            with patch.object(device,'setupStream',side_effect=failure):
                with self.assertRaises(expected):sdr.start_rx()
            self.assertEqual(sdr.telemetry.state,'idle')
            self.assertEqual(device.actions,[])
        sdr.start_rx()
        self.assertEqual(sdr.telemetry.state,'receiving')
        sdr.close()
        self.assertEqual(device.actions[-2:],['deactivate','close'])

    def test_tx_bounds_and_cancelled_preparation_do_not_start_transmission(self):
        sdr,settings,source=self.tx_fixture()
        device=sdr._device
        for changes,reason in (({'maximum_seconds':1.5},'1 segundo'),
                               ({'maximum_seconds':1e-6},'duración')):
            with self.assertRaisesRegex(SdrError,reason):
                sdr.transmit_burst(settings,source,confirmed=True,**changes)
        from signallab_pc.sdr_transmission import transmit_record
        inconsistent=source.copy_with(metadata={**source.metadata,'amplitude_units':'V'})
        with self.assertRaisesRegex(ValueError,'unidades de amplitud'):
            transmit_record(sdr,inconsistent,settings,confirmed=True)
        with self.assertRaisesRegex(ValueError,'unidades de amplitud'):
            sdr.transmit_burst(settings,inconsistent,confirmed=True)
        volts=generate_signal(GeneratorPlan('tone',2e6,8,center_hz=433e6,frequency_hz=100e3,amplitude=.5,units='V'))
        with self.assertRaisesRegex(SdrError,'adimensionales'):
            sdr.transmit_burst(settings,volts,confirmed=True)
        stop=Event()
        stop.set()
        with self.assertRaises(OperationCancelled):
            sdr.transmit_burst(settings,source,confirmed=True,stop=stop)
        self.assertEqual(device.actions,[])
        for method,actions in (('getGain',[]),('getStreamMTU',['setup','close'])):
            stop.clear()
            device.actions.clear()
            original=getattr(device,method)
            def stop_after_read(*args):
                stop.set()
                return original(*args)
            with patch.object(device,method,side_effect=stop_after_read):
                receipt=sdr.transmit_burst(settings,source,confirmed=True,stop=stop)
            self.assertEqual(receipt.accepted_samples,0)
            self.assertEqual([a[0] if isinstance(a,tuple) else a for a in device.actions],actions)
            self.assertEqual(sdr.telemetry.state,'idle')
        sdr.close()
        with self.assertRaisesRegex(SdrError,'detenido'):
            sdr.transmit_burst(settings,source,confirmed=True)

    def test_tx_invalid_driver_acknowledgements_and_deadlines_close_the_stream(self):
        sdr,settings,source=self.tx_fixture()
        device=sdr._device
        for method,value,reason in (('activateStream',-1,'activación'),('writeStream',SimpleNamespace(ret=True),'entero')):
            with patch.object(device,method,return_value=value),self.assertRaisesRegex(SdrError,reason):
                sdr.transmit_burst(settings,source,confirmed=True)
            self.assertEqual(device.actions[-2:],['deactivate','close'])
            self.assertEqual(sdr.telemetry.state,'idle')
        with patch('signallab_pc.sdr_soapy.monotonic',side_effect=[1.,2.]):
            with self.assertRaisesRegex(TimeoutError,'plazo'):
                sdr.transmit_burst(settings,source,confirmed=True)
        self.assertEqual(device.actions[-2:],['deactivate','close'])
        self.assertEqual(sdr.telemetry.transmitted_samples,0)
        self.assertEqual(sdr.transmit_burst(settings,source,confirmed=True).accepted_samples,8)
        sdr.close()

    def tx_fixture(self):
        class TxDevice(_FakeSoapyDevice):
            def getNumChannels(self, direction): return 1
            def setSampleRate(self, direction, channel, value): self.rate = value
            def setFrequency(self, direction, channel, value): self.center = value

            def writeStream(self, stream, buffers, count, flags, timeoutUs):
                self.actions.append(('write', flags, count, timeoutUs, buffers[0].copy()))
                event = self.readings.pop(0) if self.readings else count
                if callable(event):
                    event = event()
                if isinstance(event, Exception):
                    raise event
                return SimpleNamespace(ret=event)

        self.api.Device = TxDevice
        self.api.SOAPY_SDR_END_BURST = 2
        sdr = SoapySdr(self.descriptor, binding=self.api)
        sdr.open()
        settings = SdrConfiguration(433e6, 2e6, gain_db=6.,buffer_samples=3)
        source = generate_signal(GeneratorPlan('tone', 2e6, 8, center_hz=433e6, frequency_hz=100e3, amplitude=.5))
        return sdr,settings,source

    def test_fake_driver_configuration_failure_never_opens_a_stream(self):
        sdr, settings, source = self.tx_fixture()
        self.addCleanup(sdr.close)
        for error, expected in ((RuntimeError('bad setting'), SdrError),
                                (OperationCancelled(), OperationCancelled)):
            with self.subTest(error=error), patch.object(sdr._device, 'setFrequency', side_effect=error):
                with self.assertRaises(expected):
                    sdr.transmit_burst(settings, source, confirmed=True)
            self.assertEqual(sdr._device.actions, [])
            self.assertEqual(sdr.telemetry.transmitted_samples, 0)
            self.assertEqual(sdr.telemetry.state, 'idle')

    def test_tx_burst_requires_explicit_request_and_closes_on_all_outcomes(self):
        sdr,settings,source=self.tx_fixture()
        device = sdr._device
        with self.assertRaises(SdrError):
            sdr.transmit_burst(settings, source)
        self.assertEqual(device.actions, [])
        with self.assertRaises(SdrError):
            sdr.transmit_burst(replace(settings,gain_db=None),source,confirmed=True)
        with patch.object(device,'getGain',return_value=7.):
            with self.assertRaisesRegex(SdrError,'ganancia'):
                sdr.transmit_burst(settings,source,confirmed=True)
        self.assertEqual(device.actions, [])
        device.readings.extend([-1, 2])
        receipt = sdr.transmit_burst(settings, source, confirmed=True, maximum_seconds=.25)
        self.assertEqual(receipt.accepted_samples, 8)
        self.assertEqual(device.actions[0], ('setup', 0, 'CF32', [0]))
        self.assertEqual(device.actions[-3][:3], ('write', 2, 1))
        self.assertEqual(device.actions[-2:], ['deactivate', 'close'])
        self.assertEqual((sdr.telemetry.state, sdr.telemetry.transmitted_samples, sdr.telemetry.timeouts), ('idle', 8, 1))

        def stop_during_write():
            self.assertEqual(sdr.telemetry.state, 'transmitting')
            sdr.stop_tx()
            return 2

        device.readings.append(stop_during_write)
        receipt = sdr.transmit_burst(settings, source, confirmed=True)
        self.assertEqual(receipt.accepted_samples, 2)
        self.assertEqual(device.actions[-2:], ['deactivate', 'close'])
        with self.assertRaises(SdrError):
            sdr.transmit_burst(replace(settings, sample_rate_hz=2.5e6), source, confirmed=True)
        with self.assertRaises(SdrError):
            sdr.transmit_burst(replace(settings, center_hz=434e6), source, confirmed=True)
        overdrive = source.copy_with(values=source.values*10)
        with self.assertRaises(SdrError):
            sdr.transmit_burst(settings, overdrive, confirmed=True)
        self.assertEqual(sdr.telemetry.transmitted_samples, 10)
        with patch.object(device, 'getFrequency', return_value=settings.center_hz+2000):
            with self.assertRaisesRegex(SdrError, 'difieren'):
                sdr.transmit_burst(settings, source, confirmed=True)
        self.assertEqual(sdr.telemetry.transmitted_samples, 10)

        cancel = Event()
        def cancel_during_write():
            cancel.set()
            return 1

        device.readings.append(cancel_during_write)
        with self.assertRaises(OperationCancelled):
            sdr.transmit_burst(settings, source, confirmed=True, execution=ExecutionContext(cancel=cancel))
        self.assertEqual(device.actions[-2:], ['deactivate', 'close'])
        self.assertEqual(sdr.telemetry.transmitted_samples, 11)
        device.readings.append(-7)
        with self.assertRaisesRegex(SdrError, 'error de escritura TX'):
            sdr.transmit_burst(settings, source, confirmed=True)
        self.assertEqual(sdr.telemetry.state, 'idle')

        def close_during_write():
            with self.assertRaisesRegex(SdrError, 'detener TX'):
                sdr.close()
            return 1

        device.readings.append(close_during_write)
        self.assertEqual(sdr.transmit_burst(settings, source, confirmed=True).accepted_samples, 1)
        self.assertEqual(device.actions[-2:], ['deactivate', 'close'])
        with patch.object(device, 'deactivateStream', return_value=-6):
            with self.assertRaisesRegex(SdrError, 'cerrar TX'):
                sdr.transmit_burst(settings, source, confirmed=True)
        self.assertEqual(device.actions[-1], 'close')
        self.assertEqual(sdr.telemetry.state, 'disconnected')
        self.assertIsNone(sdr._device)
        sdr.open()
        device=sdr._device
        device.readings.append(OSError('disconnected'))
        with self.assertRaises(SdrError):
            sdr.transmit_burst(settings, source, confirmed=True)
        self.assertEqual(device.actions[-2:], ['deactivate', 'close'])
        self.assertEqual(sdr.telemetry.state, 'disconnected')
