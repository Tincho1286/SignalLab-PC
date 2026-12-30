"""Trace calibration, safe query transport and malformed instrument replies."""

from hashlib import sha256
from threading import Event
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from signallab_pc.execution import ExecutionContext
from signallab_pc.instrument_scope import PROFILE, WAVEFORM_QUERY, capture_scope
from signallab_pc.instrument_scpi import InstrumentError, ReadOnlyScpi
from signallab_pc.instrument_virtual import VirtualInstrument
from signallab_pc.jobs import OperationCancelled
from signallab_pc.resources import ResourceLimitError


class ScopeTests(TestCase):
    def test_incomplete_transport_cannot_report_a_successful_query_or_close(self):
        from signallab_pc.instrument_scpi import MessageTransport

        class IncompleteTransport(MessageTransport):
            endpoint = 'virtual'
            simulated = True

        source = IncompleteTransport()
        with self.assertRaisesRegex(NotImplementedError, 'envío') as error:
            ReadOnlyScpi(source, ()).identify()
        self.assertIn('cierre', error.exception.__notes__[0])
        with self.assertRaisesRegex(NotImplementedError, 'lectura'):
            source.read(1, 100)

    def test_invalid_deadlines_and_frame_bounds_cannot_reach_the_instrument(self):
        source = VirtualInstrument()
        for timeout in (0, 30001, True, 0.5):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                ReadOnlyScpi(source, (), timeout_ms=timeout)
        with ReadOnlyScpi(source, ('CURVE?',)) as scpi:
            for bounds in (dict(max_bytes=0), dict(max_bytes=True), dict(max_bytes=9000000),
                           dict(expected_bytes=0), dict(expected_bytes=1.5),
                           dict(expected_bytes=11, max_bytes=10)):
                with self.subTest(bounds=bounds), self.assertRaises(ValueError):
                    scpi.block('CURVE?', **bounds)
        self.assertEqual(source.sent, [])
        for options in (dict(channel='CH5'), dict(channel=1), dict(max_points=0), dict(max_points=True)):
            scope = VirtualInstrument()
            with self.subTest(options=options), self.assertRaises(ValueError):
                capture_scope(scope, **options)
            self.assertEqual(scope.sent, [])
            self.assertTrue(scope.closed)

    def test_failed_transport_close_preserves_the_primary_read_error(self):
        source = VirtualInstrument()
        with patch.object(source, 'read', side_effect=OSError('Lectura fallida')), \
                patch.object(source, 'close', side_effect=OSError('Cierre fallido')):
            with ReadOnlyScpi(source, ()) as scpi:
                with self.assertRaisesRegex(InstrumentError, 'Lectura fallida') as failure:
                    scpi.identify()
                self.assertIn('Cierre fallido', failure.exception.__cause__.__notes__[0])
                with self.assertRaises(InstrumentError) as retired:
                    scpi.identify()
                self.assertEqual(retired.exception.code, 'disconnected')

    def test_virtual_transport_does_not_accept_a_second_command_with_unread_bytes(self):
        with self.assertRaises(ValueError):
            VirtualInstrument(fragment_size=0)
        instrument=VirtualInstrument(fragment_size=3)
        instrument.send('*IDN?',100)
        self.assertEqual(instrument.read(10,100),b'TEK')
        with self.assertRaisesRegex(OSError,'sin leer'):
            instrument.send('HEADER?',100)
        self.assertEqual(instrument.sent,['*IDN?'])
        instrument.close()
        with self.assertRaises(OSError):
            instrument.send('*IDN?',100)
        with self.assertRaises(OSError):
            instrument.read(1,100)
    def test_capture_independent_clock_scale_endian_and_line_separator_bytes(self):
        instrument = VirtualInstrument(fragment_size=3)
        output = capture_scope(instrument, channel='CH1')
        signal = output.signal
        np.testing.assert_allclose(signal.values, [.125, .375, -.125, .15, .1575, .75], rtol=0, atol=1e-15)
        self.assertEqual(signal.metadata['time_start_s'], -.00125)
        self.assertEqual(signal.metadata['sample_rate_hz'], 4000.)
        self.assertEqual(signal.metadata['amplitude_units'], 'V')
        self.assertEqual(output.data_sha256, sha256(bytes.fromhex('00000064ff9c000a000d00fa')).hexdigest())
        definition = signal.metadata['experimental']
        self.assertEqual(definition['representation'], 'real')
        self.assertEqual(definition['configuration']['profile'], PROFILE)
        self.assertTrue(definition['configuration']['simulated'])
        self.assertTrue(instrument.closed)
        self.assertTrue(all(command.endswith('?') for command in instrument.sent))

    def test_unsigned_little_endian_and_both_terminators(self):
        instrument = VirtualInstrument(replies={
            'WFMOUTPRE:BN_FMT?': b'RP\n', 'WFMOUTPRE:BYT_OR?': b'LSB\r\n',
            'WFMOUTPRE:NR_PT?': b'2\n',
            WAVEFORM_QUERY: b'#14'+bytes.fromhex('feff0001')+b'\r\n',
        }, fragment_size=2)
        values = capture_scope(instrument).signal.values
        np.testing.assert_allclose(values, [.125+.0025*65534, .125+.0025*256])

    def test_output_activations_and_command_chaining_cannot_reach_transport(self):
        source = VirtualInstrument()
        with self.assertRaises(ValueError):
            ReadOnlyScpi(source, ('OUTP ON',))
        with ReadOnlyScpi(source, ('CURVE?',)) as scpi:
            for value in ('OUTP ON', 'OUTP?', 'CURVE?;OUTP ON', 'CURVE?\nOUTP ON', 'CURVE? '):
                with self.assertRaises(InstrumentError) as failure:
                    scpi.text(value)
                self.assertEqual(failure.exception.code, 'query_denied')
        self.assertEqual(source.sent, [])

    def test_unsafe_or_unsupported_setup_does_not_request_waveform(self):
        examples = (
            ('*IDN?', b'OTHER,MDO3014,TEST,FIRMWARE\n', 'profile'),
            ('HEADER?', b':HEADER 1\n', 'configuration'),
            ('ACQUIRE:STATE?', b'1\n', 'configuration'),
            ('DATA:SOURCE?', b'MATH\n', 'configuration'),
            ('WFMOUTPRE:PT_FMT?', b'ENV\n', 'configuration'),
            ('WFMOUTPRE:XUNIT?', b'"Hz"\n', 'configuration'),
            ('WFMOUTPRE:NR_PT?', b'-1\n', 'response'),
            ('WFMOUTPRE:YMULT?', b'nan\n', 'response'),
            ('WFMOUTPRE:YMULT?', b'not-a-number\n', 'response'),
            ('WFMOUTPRE:BYT_NR?', b'4\n', 'response'),
        )
        for query, reply, code in examples:
            with self.subTest(query=query):
                scope = VirtualInstrument(replies={query: reply})
                with self.assertRaises(InstrumentError) as failure:
                    capture_scope(scope)
                self.assertEqual(failure.exception.code, code)
                self.assertNotIn(WAVEFORM_QUERY, scope.sent)
                self.assertTrue(scope.closed)
        scope = VirtualInstrument()
        with self.assertRaises(ResourceLimitError):
            capture_scope(scope, max_points=5)
        self.assertNotIn(WAVEFORM_QUERY, scope.sent)

    def test_changes_to_the_calibration_in_flight_abort_capture(self):
        class ChangedScope(VirtualInstrument):
            def send(self, query, timeout_ms):
                if query == 'WFMOUTPRE:YMULT?' and query in self.sent:
                    self.replies[query] = b'.005\n'
                super().send(query, timeout_ms)

        scope = ChangedScope()
        with self.assertRaises(InstrumentError) as failure:
            capture_scope(scope)
        self.assertEqual(failure.exception.code, 'changed')
        self.assertTrue(scope.closed)

    def test_transport_timeout_disconnect_truncation_and_corrupt_headers_close(self):
        for fault, code in (('timeout','timeout'), ('disconnect','disconnected'), ('truncated','incomplete')):
            with self.subTest(fault=fault):
                transport = VirtualInstrument(faults={WAVEFORM_QUERY: fault})
                with self.assertRaises(InstrumentError) as failure:
                    capture_scope(transport)
                self.assertEqual(failure.exception.code, code)
                self.assertTrue(transport.closed)
        for reply, code in ((b'#0', 'response'), (b'#2x0', 'response'), (b'#13abc\n', 'incomplete'),
                            (b'#212123456789012x', 'response')):
            with self.subTest(reply=reply):
                transport = VirtualInstrument(replies={WAVEFORM_QUERY: reply})
                with self.assertRaises(InstrumentError) as failure:
                    capture_scope(transport)
                self.assertEqual(failure.exception.code, code)
                self.assertTrue(transport.closed)
        transport = VirtualInstrument(replies={WAVEFORM_QUERY: b'#9999999999'})
        with self.assertRaises(ResourceLimitError):
            capture_scope(transport)
        self.assertTrue(transport.closed)

    def test_cancellation_during_a_fragment_discards_the_result(self):
        cancel = Event()

        class InterruptedScope(VirtualInstrument):
            def read(self, size, timeout_ms, *, text=False):
                fragment = super().read(size, timeout_ms, text=text)
                if self.sent[-1] == WAVEFORM_QUERY:
                    cancel.set()
                return fragment

        interrupted = InterruptedScope()
        with self.assertRaises(OperationCancelled):
            capture_scope(interrupted, execution=ExecutionContext(cancel=cancel))
        self.assertTrue(interrupted.closed)
        self.assertEqual(capture_scope(VirtualInstrument()).channel, 'CH1')

    def test_read_deadline_cannot_be_reset_by_slow_fragments(self):
        instrument = VirtualInstrument(fragment_size=1)
        clock = iter(n*.005 for n in range(50))
        with patch('signallab_pc.instrument_scpi.monotonic', side_effect=lambda: next(clock)):
            with ReadOnlyScpi(instrument, (), timeout_ms=20) as scpi:
                with self.assertRaises(InstrumentError) as failure:
                    scpi.identify()
                self.assertEqual(failure.exception.code, 'timeout')
        self.assertTrue(instrument.closed)

    def test_corrupt_text_stops_the_session_before_a_second_query(self):
        for response in (b'A\nB\n', b'\x80\n', b'  \n'):
            source = VirtualInstrument(replies={'*IDN?': response})
            with ReadOnlyScpi(source, ()) as scpi:
                with self.assertRaises(InstrumentError) as failure:
                    scpi.identify()
                self.assertEqual(failure.exception.code, 'response')
                with self.assertRaises(InstrumentError) as disconnected:
                    scpi.identify()
                self.assertEqual(disconnected.exception.code, 'disconnected')
                self.assertEqual(source.sent, ['*IDN?'])
        long_reply = VirtualInstrument(replies={'*IDN?': b'A'*4097+b'\n'})
        with ReadOnlyScpi(long_reply, ()) as scpi:
            with self.assertRaises(ResourceLimitError):
                scpi.identify()
        self.assertTrue(long_reply.closed)

    def test_invalid_identity_and_overflowing_calibration_are_not_published(self):
        invalid = VirtualInstrument(replies={'*IDN?': b'TEKTRONIX,MDO3014\n'})
        with self.assertRaisesRegex(InstrumentError, 'identificación'):
            capture_scope(invalid)
        self.assertEqual(invalid.sent, ['*IDN?'])
        overflowing = VirtualInstrument(replies={'WFMOUTPRE:YMULT?': b'1e308\n'})
        with self.assertRaisesRegex(InstrumentError, 'no finita'):
            capture_scope(overflowing)
        self.assertTrue(overflowing.closed)
        self.assertIn(WAVEFORM_QUERY, overflowing.sent)
