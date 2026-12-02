"""Independent observable clock, transport, and provenance contracts for Phase 10."""

from dataclasses import replace
from threading import Event, Thread
from time import monotonic
import unittest

import numpy as np

from signallab_pc.execution import ExecutionContext
from signallab_pc.experimental_signal import (ExperimentalClock, ExperimentalContext, SampleBlock,
                                               concatenate_blocks, MAX_BLOCK_SAMPLES)
from signallab_pc.experimental_stream import BoundedBlockQueue, StreamContinuity
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.resources import ResourceLimitError


class ExperimentalContractTests(unittest.TestCase):
    def setUp(self):
        self.clock = ExperimentalClock(2e6, -5, 0.125, 'synthetic', 1e-9, '2026-12-02T00:00:00Z')
        self.ctx = ExperimentalContext(self.clock, center_hz=433e6, bandwidth_hz=1.5e6,
                                       amplitude_units='V', gain_db=10, full_scale=1,
                                       calibrated_watts_per_unit2=.02, configuration_json='{"antenna":"A","requested_rate":2000000}')

    def test_iq_record_preserves_indices_and_physical_calibration(self):
        values = np.exp(2j * np.pi * np.arange(9) / 4)
        first = SampleBlock(values[:4], -5, self.ctx)
        second = SampleBlock(values[4:], -1, self.ctx)
        values[0] = 0
        self.assertEqual(first.values[0], 1)
        self.assertFalse(first.values.flags.writeable)
        with self.assertRaises(ValueError):
            first.values.setflags(write=True)
        record = concatenate_blocks([first, second], max_samples=9)
        np.testing.assert_allclose(record.values, np.exp(2j*np.pi*np.arange(9)/4))
        np.testing.assert_array_equal(record.axis, np.arange(-5, 4))
        self.assertEqual(record.metadata['sample_rate_hz'], 2e6)
        self.assertEqual(record.metadata['time_start_s'], .125)
        self.assertEqual(self.ctx.clock.time_at(-1), .125 + 4/2e6)
        self.assertEqual(self.ctx.nyquist_interval_hz, (-1e6, 1e6))
        self.assertEqual(record.metadata['experimental']['center_hz'], 433e6)
        self.assertEqual(record.metadata['center_frequency_hz'], 433e6)
        self.assertEqual(record.metadata['communications_representation'], 'complex_baseband')
        from signallab_pc.operations import dft
        from signallab_pc.project import encode, decode
        spectrum = dft(record, centered=True)
        self.assertEqual(spectrum.metadata['input_clock']['center_frequency_hz'], 433e6)
        self.assertEqual(spectrum.metadata['input_clock']['sample_rate_hz'], 2e6)
        restored = decode(*encode(record))
        self.assertEqual(restored.metadata, record.metadata)
        np.testing.assert_array_equal(restored.values, record.values)
        self.assertEqual(SampleBlock.from_signal(record, start=4).context, self.ctx)
        self.assertEqual(SampleBlock.from_signal(record, start=4).to_signal().metadata['time_start_s'], .125 + 4/2e6)
        self.assertEqual(ExperimentalContext.from_document(self.ctx.document()), self.ctx)
        copy = self.ctx.configuration
        copy['antenna'] = 'B'
        self.assertEqual(self.ctx.configuration['antenna'], 'A')

    def test_legacy_signal_with_known_rate_and_no_anchor_is_not_given_fake_time(self):
        signal = Signal([1, 2, 3], -4, metadata={'sample_rate_hz': 8000})
        block = SampleBlock.from_signal(signal, start=1)
        self.assertEqual(block.first_index, -3)
        self.assertIsNone(block.context.clock.anchor_time_s)
        self.assertNotIn('time_start_s', block.to_signal(metadata={'time_start_s': 100}).metadata)
        with self.assertRaisesRegex(ValueError, 'Fs'):
            SampleBlock.from_signal(Signal([1]))
        with self.assertRaisesRegex(ValueError, 'Fs'):
            SampleBlock.from_signal(signal, context=self.ctx)
        with self.assertRaisesRegex(ValueError, 'origen temporal'):
            SampleBlock.from_signal(Signal([1], -5, metadata={'sample_rate_hz': 2e6, 'time_start_s': 0}), context=self.ctx)
        with self.assertRaisesRegex(ValueError, 'frecuencia central'):
            SampleBlock.from_signal(Signal([1], -5, metadata={'sample_rate_hz': 2e6, 'center_frequency_hz': 400e6}), context=self.ctx)

    def test_validation_rejects_nonphysical_metadata_and_vectors(self):
        for args in ({'sample_rate_hz': True}, {'sample_rate_hz': 0}, {'sample_rate_hz': float('nan')},
                     {'sample_rate_hz': 1, 'anchor_index': 1.5}, {'sample_rate_hz': 1, 'anchor_time_s': float('inf')},
                     {'sample_rate_hz': 1, 'source': 'GPS-ish'}, {'sample_rate_hz': 1, 'uncertainty_s': -1},
                     {'sample_rate_hz': 1, 'timestamp_utc': 'not-a-date'}, {'sample_rate_hz': 1, 'timestamp_utc': '2026-12-02T00:00:00'}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                ExperimentalClock(**args)
        for args in ({'representation': 'imaginary'}, {'index_basis': 'guess'}, {'center_hz': float('inf')},
                     {'bandwidth_hz': 0}, {'full_scale': -1}, {'scale': 0}, {'device': ''},
                     {'configuration_json': '{'}, {'configuration_json': '[]'}, {'configuration_json': '{"x":NaN}'},
                     {'configuration_json': 'x' * 65537}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                replace(self.ctx, **args)
        for doc in (None, {'schema': True}, {'schema': 2}, {'schema': 1, 'clock': {}}):
            with self.subTest(doc=doc), self.assertRaises(ValueError):
                ExperimentalContext.from_document(doc)
        for values in ([float('inf')], [[1, 2]], ['2'], [True]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                SampleBlock(values, 0, self.ctx)
        for values in ([], np.zeros(MAX_BLOCK_SAMPLES+1), np.asarray(1)):
            with self.assertRaises(ResourceLimitError):
                SampleBlock(values, 0, self.ctx)
        real = replace(self.ctx, representation='real')
        np.testing.assert_array_equal(SampleBlock([1+0j, 2], 0, real).values, [1, 2])
        with self.assertRaisesRegex(ValueError, 'componente Q'):
            SampleBlock([1+1j], 0, real)
        with self.assertRaisesRegex(ValueError, '64 bits'):
            SampleBlock([1, 2], 2**63-1, self.ctx)
        with self.assertRaisesRegex(ValueError, 'resolución'):
            SampleBlock([1, 2], 0, replace(self.ctx, clock=ExperimentalClock(2e6, anchor_time_s=1e17)))
        with self.assertRaises(ValueError):
            self.clock.validate(0, 0)

    def test_gaps_restarts_and_unknown_loss_are_not_filled_or_hidden(self):
        guard = StreamContinuity()
        block = SampleBlock([1, 2], -5, self.ctx)
        guard.accept(block)
        before = guard.progress
        for invalid in (SampleBlock([3], -2, self.ctx), block,
                        SampleBlock([3], -3, replace(self.ctx, gain_db=12)),
                        SampleBlock([3], -2, self.ctx, 'gap', 2)):
            with self.assertRaises(ValueError):
                guard.accept(invalid)
            self.assertEqual(guard.progress, before)
        gap = SampleBlock([7], 1, self.ctx, 'gap', 4)
        self.assertEqual(guard.accept(gap).known_lost_samples, 4)
        observed = replace(self.ctx, index_basis='observed', clock=ExperimentalClock(2e6))
        guard.accept(SampleBlock([8], 10, observed, 'restart'))
        progress = guard.accept(SampleBlock([9, 10], 11, observed, 'gap', None))
        self.assertEqual((progress.received_samples, progress.known_lost_samples, progress.unknown_loss_events, progress.restarts, progress.next_index), (6, 4, 1, 1, 13))
        for invalid in (SampleBlock([3], 14, observed, 'gap', None), SampleBlock([3], 13, self.ctx)):
            with self.assertRaises(ValueError):
                guard.accept(invalid)
        with self.assertRaises(ValueError):
            concatenate_blocks([block, gap], max_samples=8)
        with self.assertRaises(ValueError):
            SampleBlock([1], 0, self.ctx, 'gap', None)
        with self.assertRaises(ValueError):
            SampleBlock([1], 0, replace(self.ctx,index_basis='observed'), 'gap', None)
        with self.assertRaises(ValueError):
            SampleBlock([1], 0, self.ctx, 'anything')
        with self.assertRaises(ValueError):
            SampleBlock([1], 0, self.ctx, 'continuous', 1)
        with self.assertRaises(ValueError):
            SampleBlock([1], 0, self.ctx, 'gap', -1)
        with self.assertRaises(TypeError):
            guard.accept(None)

    def test_capture_rejects_empty_over_budget_and_cancelled(self):
        block = SampleBlock([1, 2, 3], 0, self.ctx)
        with self.assertRaises(ResourceLimitError):
            concatenate_blocks([block], max_samples=2)
        with self.assertRaises(ResourceLimitError):
            concatenate_blocks([block], max_samples=3, context=ExecutionContext(max_work_bytes=191))
        with self.assertRaises(ValueError):
            concatenate_blocks([], max_samples=1)
        with self.assertRaises(ValueError):
            concatenate_blocks([block], max_samples=0)
        cancel = Event()
        def blocks():
            yield block
            cancel.set()
            yield SampleBlock([4], 3, self.ctx)
        with self.assertRaises(OperationCancelled):
            concatenate_blocks(blocks(), max_samples=4, context=ExecutionContext(cancel=cancel))

    def test_queue_fifo_saturation_and_close(self):
        q = BoundedBlockQueue(max_blocks=2, max_bytes=32)
        a = SampleBlock([1], 0, self.ctx)
        b = SampleBlock([2], 1, self.ctx)
        c = SampleBlock([3], 2, self.ctx)
        self.assertTrue(q.put(a))
        self.assertTrue(q.put(b))
        self.assertFalse(q.put(c, policy='reject'))
        self.assertEqual(q.progress.queued_bytes, 32)
        self.assertEqual(q.progress.rejected_samples, 1)
        with self.assertRaises(TimeoutError):
            q.put(c, timeout=0)
        q.close()
        self.assertIs(q.get(), a)
        self.assertIs(q.get(), b)
        self.assertIsNone(q.get())
        self.assertEqual((q.progress.delivered_samples, q.progress.peak_bytes, q.progress.queued_bytes), (2, 32, 0))
        with self.assertRaises(RuntimeError):
            q.put(c)
        for args in ({'max_blocks': True}, {'max_bytes': 0}, {'max_blocks': 1025}):
            with self.assertRaises(ValueError):
                BoundedBlockQueue(**args)
        with self.assertRaises(TypeError):
            q.put(None)
        with self.assertRaises(ValueError):
            q.put(a, policy='silent')
        with self.assertRaises(ValueError):
            q.get(timeout=-1)
        with self.assertRaises(ResourceLimitError):
            BoundedBlockQueue(max_bytes=1).put(a)

    def test_backpressure_delivers_in_order_and_cancellation_never_admits_new_data(self):
        q = BoundedBlockQueue(max_blocks=1, max_bytes=64)
        a, b = (SampleBlock([value], value, self.ctx) for value in (0, 1))
        q.put(a)
        started = Event()
        delivered = []
        def producer():
            started.set()
            delivered.append(q.put(b, timeout=3))
        thread = Thread(target=producer)
        thread.start()
        self.assertTrue(started.wait(2))
        self.assertIs(q.get(timeout=2), a)
        thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(delivered, [True])
        self.assertIs(q.get(timeout=1), b)
        cancelled = Event()
        cancelled.set()
        ctx = ExecutionContext(cancel=cancelled)
        with self.assertRaises(OperationCancelled):
            q.put(a, context=ctx)
        with self.assertRaises(OperationCancelled):
            q.get(context=ctx)
        with self.assertRaises(TimeoutError):
            q.get(timeout=0)
        self.assertEqual(q.progress.accepted_samples, 2)
        with self.assertRaises(TimeoutError):
            q.put(a, context=ExecutionContext(deadline=monotonic()-1))
