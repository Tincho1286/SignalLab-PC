"""Scientific oracles for processing experimental streams with preserved state."""

from dataclasses import replace
from fractions import Fraction
import math
from threading import Event
import unittest

import numpy as np

from signallab_pc.execution import ExecutionContext
from signallab_pc.experimental_dsp import (
    ConversionPlan, OscillatorState, StreamingFilter, convert_frequency, convert_record, filter_record,
    finish_conversion, oscillate,
)
from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock, concatenate_blocks
from signallab_pc.experimental_stream_analysis import (
    StatisticsState, StreamingSpectrumPlan, finish_spectrum, process_spectrum, process_statistics,
)
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.multirate_stream import PolyphasePlan
from signallab_pc.resources import ResourceLimitError


def chunks(values, boundaries, origin, context):
    return [SampleBlock(values[a:b], origin+a, context) for a, b in zip(boundaries[:-1], boundaries[1:])]


class ExperimentalDspTests(unittest.TestCase):
    def setUp(self):
        self.context = ExperimentalContext(ExperimentalClock(64., -17, 2.125, 'synthetic'), center_hz=100e6)

    def test_clocked_record_slice_keeps_origin_and_rejects_context_substitution(self):
        source = Signal([1, 2, 3], origin=-17, metadata={'sample_rate_hz': 64.,
                        'time_start_s': 2.125, 'center_frequency_hz': 100e6})
        for invalid in ('reloj', replace(self.context, clock=ExperimentalClock(32)),
                        replace(self.context, clock=ExperimentalClock(64, -17, 0.0)),
                        replace(self.context, center_hz=99e6)):
            with self.assertRaisesRegex(ValueError, 'contexto|reloj|frecuencia central'):
                SampleBlock.from_signal(source, context=invalid)
        for start, stop in ((.5, 2), (0, 3.0), (-1, 2), (1, 4), (2, 2)):
            with self.assertRaisesRegex(ValueError, 'intervalo'):
                SampleBlock.from_signal(source, start=start, stop=stop)
        part = SampleBlock.from_signal(source, context=self.context, start=1, stop=3)
        self.assertEqual(part.first_index, -16)
        self.assertEqual(part.context.clock.time_at(part.first_index), 2.125 + 1/64)
        np.testing.assert_array_equal(part.values, [2, 3])
        self.assertFalse(part.values.flags.writeable)
        np.testing.assert_array_equal(source.values, [1, 2, 3])

    def test_block_schema_rejects_unrepresentable_clocks_and_real_iq_mismatch(self):
        from signallab_pc.experimental_signal import MAX_METADATA_BYTES

        with self.assertRaisesRegex(ValueError, 'contrato de reloj'):
            ExperimentalContext(None)
        with self.assertRaisesRegex(ValueError, 'longitud acotada'):
            replace(self.context, configuration_json='{"name":"' + 'a'*MAX_METADATA_BYTES + '"}')
        with self.assertRaisesRegex(ResourceLimitError, 'metadatos'):
            replace(self.context, configuration_json='{"name":"' + 'ñ'*(MAX_METADATA_BYTES//2) + '"}')
        clock = ExperimentalClock(1e-300, anchor_time_s=0.)
        with self.assertRaisesRegex(ValueError, 'no representa'):
            clock.time_at(10**10)
        with self.assertRaisesRegex(ValueError, 'contexto'):
            SampleBlock([1], 0, None)
        real = replace(self.context, representation='real')
        with self.assertRaisesRegex(ValueError, 'componente Q'):
            SampleBlock([1+1j], 0, real)
        np.testing.assert_array_equal(SampleBlock([1+0j], 0, real).values, [1.])

    def test_filter_rejects_overflow_without_poisoning_the_previous_state(self):
        transfer = Transfer([2], [1])
        source = Signal([1, -2, 3], metadata={'sample_rate_hz': 64.})
        for size in (0, 1.5, True):
            with self.assertRaisesRegex(ValueError, 'por bloque'):
                filter_record(source, transfer, block_size=size)
        np.testing.assert_array_equal(filter_record(source, transfer, block_size=1).values, [2, -4, 6])
        stream = StreamingFilter(transfer)
        _, state = stream.process(SampleBlock([1], 0, self.context))
        with np.errstate(over='ignore'), self.assertRaisesRegex(FloatingPointError, 'float64'):
            stream.process(SampleBlock([1e308], 1, self.context), state)
        recovered, _ = stream.process(SampleBlock([-3], 1, self.context), state)
        np.testing.assert_array_equal(recovered.values, [-6])

    def test_conversion_requires_an_explicit_tail_policy_and_a_positive_record(self):
        plan = ConversionPlan('ddc', 0., PolyphasePlan(1, 2, [1., .5, .25]))
        for count, flush in ((0, False), (True, True), (3, 1)):
            with self.assertRaisesRegex(ValueError, 'vaciado explícito'):
                plan.output_count(count, flush=flush)
        self.assertEqual(plan.output_count(4), 2)
        self.assertEqual(plan.output_count(4, flush=True), 3)

    def test_oscillator_is_partition_invariant_and_retunes_at_next_sample(self):
        full, final = oscillate(OscillatorState.start(32, 7, .4), 20)
        start, state = oscillate(OscillatorState.start(32, 7, .4), 8)
        append, end = oscillate(state, 12)
        np.testing.assert_array_equal(full, np.r_[start, append])
        self.assertEqual(end, final)
        shifted, after = oscillate(state.retune(-3), 5)
        expected = np.exp(1j*(.4 + 8*math.tau*7/32 - np.arange(5)*math.tau*3/32))
        np.testing.assert_allclose(shifted, expected, atol=2e-15)
        self.assertEqual(after.frequency_hz, -3)

    def test_oscillator_phase_quantization_bound_at_large_index(self):
        rate, frequency = 48e6, 1_234_567.125
        index = 10**12
        cycle = (Fraction(frequency) * index / Fraction(rate)) % 1
        samples, _ = oscillate(OscillatorState.start(rate, frequency).advance(index), 3)
        expected = np.exp(1j*math.tau*(float(cycle) + np.arange(3)*frequency/rate))
        np.testing.assert_allclose(samples, expected, atol=2e-7)
        with self.assertRaises(ValueError):
            OscillatorState.start(rate, rate)
        with self.assertRaises(ValueError):
            OscillatorState(rate, frequency, -1)
        with self.assertRaises(ValueError):
            OscillatorState.start(rate, frequency).advance(-1)
        with self.assertRaises(TypeError):
            oscillate(None, 1)
        with self.assertRaises(ResourceLimitError):
            oscillate(OscillatorState.start(rate, frequency), 0)

    def test_fir_and_iir_blocks_match_independent_convolution_and_recurrence(self):
        values = 1j*np.arange(24)/8 + np.cos(np.arange(24)*.3)
        pieces = chunks(values, [0, 1, 9, 11, 24], -17, self.context)
        for transfer in (Transfer([.2, .5, .3], [1]), Transfer([.5], [1, -.75])):
            with self.subTest(a=transfer.a):
                processor = StreamingFilter(transfer)
                outputs = []
                state = None
                for piece in pieces:
                    result, state = processor.process(piece, state)
                    outputs.append(result)
                expected = np.convolve(values, transfer.b)[:len(values)]
                if len(transfer.a) > 1:
                    for pos in range(1, len(values)):
                        expected[pos] += .75*expected[pos-1]
                replay = concatenate_blocks(outputs, max_samples=24)
                np.testing.assert_allclose(replay.values, expected, atol=1e-15)
                self.assertEqual(replay.origin, -17)
                self.assertEqual(replay.metadata['time_start_s'], 2.125)
                self.assertEqual(state.next_index, 7)

    def test_sos_filter_initial_conditions_and_invalid_continuation(self):
        transfer = Transfer.from_sos([[.5, 0, 0, 1, -.75, 0]], sample_period_s=1/64)
        processor = StreamingFilter(transfer)
        piece = SampleBlock(np.zeros(6), -17, self.context)
        response, continuation = processor.process(piece, initial_state=[[1j, 0]])
        np.testing.assert_allclose(response.values, 1j*.75**np.arange(6))
        with self.assertRaises(ValueError):
            processor.process(piece, continuation)
        with self.assertRaises(ValueError):
            processor.process(piece, initial_state=[0, 0])
        with self.assertRaises(ValueError):
            StreamingFilter(Transfer([1], [1], advance=1))
        with self.assertRaises(ValueError):
            StreamingFilter(Transfer([1], [1], sample_period_s=1/128)).process(piece)
        with self.assertRaises(ValueError):
            StreamingFilter(Transfer([1], [1])).process(piece, continuation)
        with self.assertRaises(TypeError):
            processor.process(None)
        with self.assertRaises(ResourceLimitError):
            StreamingFilter(Transfer(np.ones(1026), [1]))

    def test_ddc_and_duc_clock_with_phase_and_polyphase_oracle(self):
        data = np.exp(1j*math.tau*.125*np.arange(25))
        parts = chunks(data, [0, 1, 5, 11, 12, 25], -17, self.context)
        for mode, up, down, shift, phase in (('ddc', 2, 3, 8, 2), ('duc', 3, 2, 12, 1)):
            with self.subTest(mode=mode):
                output_rate = 64*up/down
                taps = [1/8, 1/4, 1/4, 1/4, 1/8, .05, .05]
                plan = ConversionPlan(mode, shift, PolyphasePlan(up, down, taps, phase), output_origin=-3)
                result = []
                state = None
                for part in parts:
                    out, state = convert_frequency(plan, part, state)
                    if out is not None:
                        result.append(out)
                tail, finalized = finish_conversion(state, flush=True)
                if tail is not None:
                    result.append(tail)
                whole = concatenate_blocks(result, max_samples=50)
                source = data*np.exp(-1j*math.tau*shift/64*np.arange(len(data))) if mode == 'ddc' else data
                inserted = np.zeros((len(data)-1)*up+1, dtype=np.complex128)
                inserted[::up] = source
                reference = np.convolve(inserted, taps)[phase::down]
                if mode == 'duc':
                    reference *= np.exp(1j*math.tau*shift/output_rate*np.arange(len(reference)))
                np.testing.assert_allclose(whole.values, reference, atol=2e-14)
                finite = convert_record(SampleBlock(data, -17, self.context).to_signal(), plan, block_size=4, flush=True)
                np.testing.assert_array_equal(finite.values, whole.values)
                self.assertEqual(whole.origin, -3)
                self.assertAlmostEqual(whole.metadata['sample_rate_hz'], output_rate)
                self.assertAlmostEqual(whole.metadata['time_start_s'], 2.125+phase/(up*64))
                self.assertEqual(whole.metadata['center_frequency_hz'], 100e6+(shift if mode == 'ddc' else -shift))
                self.assertTrue(finalized.resampling.finalized)
                with self.assertRaises(ValueError):
                    convert_frequency(plan, parts[-1], finalized)

    def test_finite_conversion_reports_limits_without_padding_or_guessing(self):
        from signallab_pc.model import Signal
        source = SampleBlock([1], -17, self.context).to_signal()
        with self.assertRaises(ValueError):
            convert_record(source, ConversionPlan('ddc', 0, PolyphasePlan(1, 3, [1], 2)))
        with self.assertRaises(ValueError):
            convert_record(source, ConversionPlan('ddc', 0, PolyphasePlan(1, 3, [1])), block_size=0)
        huge = Signal(np.ones(17000), metadata={'sample_rate_hz': 16.})
        with self.assertRaises(ResourceLimitError):
            convert_record(huge, ConversionPlan('duc', 0, PolyphasePlan(1024, 1, np.ones(1024))))

    def test_discontinuity_cancels_cleanly_and_requires_new_segment(self):
        start = SampleBlock([1, 2, 3], -17, self.context)
        plan = ConversionPlan('ddc', 4, PolyphasePlan(1, 1, [1]))
        _, state = convert_frequency(plan, start)
        gap = SampleBlock([4, 5, 6], -10, self.context, 'gap', 4)
        with self.assertRaisesRegex(ValueError, 'continuidad'):
            convert_frequency(plan, gap, state)
        output, _ = convert_frequency(plan, gap)
        self.assertEqual(output.discontinuity, 'restart')
        self.assertEqual(output.context.configuration['processing']['input_lost_before'], 4)
        self.assertEqual(state.next_index, -14)
        cancel = Event()
        cancel.set()
        next_block = SampleBlock([4, 5, 6], -14, self.context)
        with self.assertRaises(OperationCancelled):
            convert_frequency(plan, next_block, state, execution=ExecutionContext(cancel=cancel))
        recovered, updated = convert_frequency(plan, next_block, state)
        self.assertEqual(recovered.first_index, 3)
        self.assertEqual(updated.next_index, -11)
        tail, end = finish_conversion(updated)
        self.assertIsNone(tail)
        self.assertTrue(end.resampling.finalized)
        with self.assertRaises(ValueError):
            finish_conversion(end)
        with self.assertRaises(ValueError):
            convert_frequency(replace(plan, offset_hz=5), next_block, state)
        with self.assertRaises(ValueError):
            ConversionPlan('analog', 0, plan.rate_plan)
        with self.assertRaises(ValueError):
            ConversionPlan('ddc', 0, None)
        with self.assertRaises(TypeError):
            convert_frequency(plan, None)

    def test_streaming_stft_psd_and_padding_match_direct_finite_definition(self):
        source = np.sin(np.arange(37)*.38)+.5j*np.cos(np.arange(37)*2.1)
        plan = StreamingSpectrumPlan(8, 3, 16, window='hann')
        state = None
        batches = []
        for piece in chunks(source, [0, 2, 5, 6, 19, 28, 37], -17, self.context):
            batch, state = process_spectrum(plan, piece, state)
            self.assertLess(len(state.tail), 8)
            batches.append(batch)
        padded, finalized = finish_spectrum(state, pad_tail=True)
        self.assertEqual(padded.zero_padded_samples, 1)
        batches.append(padded)
        bins = np.arange(-8, 8)
        windows = [np.pad(source[start:start+8], (0, max(0, start+8-len(source)))) for start in range(0, 31, 5)]
        win = .5-.5*np.cos(math.tau*np.arange(8)/8)
        exponentials = np.exp(-1j*math.tau*bins[:, None]*np.arange(8)/16)
        transformed = (exponentials @ (np.asarray(windows)*win).T).T
        density = abs(transformed)**2/(64*np.dot(win, win))
        np.testing.assert_allclose(np.concatenate([batch.coefficients for batch in batches]), transformed/sum(win), atol=2e-15)
        np.testing.assert_allclose(np.concatenate([batch.densities for batch in batches]), density, atol=1e-17)
        np.testing.assert_allclose(finalized.mean_density, density.mean(axis=0), atol=1e-17)
        self.assertEqual(sum((batch.frame_starts for batch in batches), ()), tuple(range(-17, 14, 5)))
        np.testing.assert_array_equal(padded.frequencies_hz, bins*4)
        self.assertTrue(finalized.finished)
        self.assertEqual(finalized.frame_count, 7)
        with self.assertRaises(ValueError):
            process_spectrum(plan, SampleBlock([1], 20, self.context), finalized)
        with self.assertRaises(ValueError):
            finish_spectrum(finalized)

    def test_spectrum_bounds_gaps_and_unpadded_finish(self):
        plan = StreamingSpectrumPlan(4, 2, 4, window='boxcar')
        block = SampleBlock([1, 2, 3, 4], -17, self.context)
        _, state = process_spectrum(plan, block)
        output, end = finish_spectrum(state, pad_tail=True)
        self.assertIsNone(output)
        self.assertEqual(end.frame_count, 1)
        with self.assertRaisesRegex(ValueError, 'continuidad'):
            process_spectrum(plan, block, state)
        with self.assertRaises(TypeError):
            process_spectrum(plan, None)
        with self.assertRaises(ValueError):
            StreamingSpectrumPlan(4, 4, 4)
        with self.assertRaises(ValueError):
            StreamingSpectrumPlan(4, 0, 4, window='bad')
        with self.assertRaises(ResourceLimitError):
            process_spectrum(StreamingSpectrumPlan(2, 1, 65536), SampleBlock(np.ones(34), -17, self.context))
        with self.assertRaises(FloatingPointError):
            process_spectrum(plan, SampleBlock([1e200]*4, -17, self.context))

    def test_batched_fft_matches_direct_frames_and_is_partition_invariant_at_extreme_scales(self):
        plan=StreamingSpectrumPlan(8,0,16,window='boxcar')
        # More than one internal batch; a second group includes extreme
        # finite values that must use the exponent-safe transform.
        rng=np.random.default_rng(106)
        values=(rng.standard_normal((72,8))+1j*rng.standard_normal((72,8)))*.125
        values[65]*=1e150
        values[66]*=1e-150
        values[67]=0
        all_rows,final=process_spectrum(plan,SampleBlock(values.ravel(),-17,self.context))
        pieces=chunks(values.ravel(),[0,5,41,511,535,576],-17,self.context)
        state=None
        results=[]
        for piece in pieces:
            batch,state=process_spectrum(plan,piece,state)
            results.append(batch)
        np.testing.assert_array_equal(np.concatenate([item.coefficients for item in results]),all_rows.coefficients)
        np.testing.assert_array_equal(np.concatenate([item.densities for item in results]),all_rows.densities)
        np.testing.assert_array_equal(state.mean_density,final.mean_density)
        # Independent direct DFT matrix, with rowwise comparison so tiny
        # values cannot be hidden by a large absolute tolerance.
        matrix=np.exp(-2j*np.pi*np.arange(-8,8)[:,None]*np.arange(8)/16)
        reference=values@matrix.T
        for row,oracle in enumerate(reference):
            scale=float(np.max(np.abs(oracle)))
            if not scale:
                np.testing.assert_array_equal(all_rows.densities[row],0.)
                continue
            np.testing.assert_allclose(all_rows.coefficients[row]/scale,oracle/scale/8.,atol=1e-14,rtol=0)
            expected_density=(np.abs(oracle)/scale)**2
            np.testing.assert_allclose(all_rows.densities[row]/(scale*scale/512),expected_density,atol=1e-12,rtol=0)

    def test_stream_statistics_find_boundary_crossings_and_keep_exact_cancellation(self):
        data = [0j, 2j, 0j, .5, 2, 0]
        state = None
        events = ()
        for piece in chunks(data, [0, 2, 3, 6], -17, self.context):
            found, state = process_statistics(piece, state, threshold=1)
            events += found
        report = state.measurements()
        self.assertEqual(events, ((-16, 'rising'), (-15, 'falling'), (-13, 'rising'), (-12, 'falling')))
        self.assertEqual(report['mean'], complex(2.5, 2)/6)
        squared = np.abs(data)**2
        self.assertAlmostEqual(report['energy']['value'], float(sum(squared)))
        self.assertAlmostEqual(report['power']['value'], np.mean(squared))
        self.assertEqual(report['crossings'], 4)
        sparse = [complex(1e308, -1e308), complex(1., 3.), complex(-1e308, 1e308)]
        state = None
        for piece in chunks(sparse, [0, 2, 3], -17, self.context):
            _, state = process_statistics(piece, state)
        self.assertEqual(state.measurements()['mean'], complex(1/3, 1))
        self.assertIsNone(state.measurements()['energy']['value'])
        _, small = process_statistics(SampleBlock([math.ulp(0.), 3*math.ulp(0.)], -17, self.context))
        self.assertEqual(small.mean.real, 2*math.ulp(0.))
        self.assertEqual(small.measurements()['rms']['value'], 2*math.ulp(0.))

    def test_statistics_bounded_event_payload_and_rejected_inputs(self):
        block = SampleBlock([0, 2, 0, 2, 0], -17, self.context)
        events, state = process_statistics(block, threshold=1, max_events=1)
        self.assertEqual(events, ((-16, 'rising'),))
        self.assertEqual(state.crossings, 4)
        with self.assertRaises(ValueError):
            StatisticsState(self.context, -17).measurements()
        with self.assertRaises(ValueError):
            process_statistics(block, max_events=-1)
        with self.assertRaises(ValueError):
            process_statistics(block, state, threshold=3)
        with self.assertRaises(TypeError):
            process_statistics(block, 'incorrecto')
        with self.assertRaises(TypeError):
            process_statistics(None)
