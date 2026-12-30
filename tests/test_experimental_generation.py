"""Reference oracles for Phase 10 finite and block-generated records."""

import json
import math
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

import numpy as np

from signallab_pc.execution import ExecutionContext
from signallab_pc.experimental_editing import apply_envelope, concatenate_records, fractional_delay, repeat_record
from signallab_pc.experimental_generation import (
    GeneratorPlan, MAX_RECORD_SAMPLES, _tone_turns, generate_blocks, generate_signal,
)
from signallab_pc.experimental_measurements import measure_record, normalize_record
from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.resources import ResourceLimitError


class ExperimentalGenerationTests(unittest.TestCase):
    def test_adjacent_chirp_frequencies_with_identical_logs_keep_the_tone_limit(self):
        start = 1e200
        stop = math.nextafter(start, math.inf)
        self.assertEqual(math.log(start), math.log(stop))
        plan = GeneratorPlan('chirp_exponential', 1e201, 8, frequency_hz=start, end_frequency_hz=stop)
        expected = np.exp(2j*np.pi*np.arange(8)*.1)
        np.testing.assert_allclose(generate_signal(plan, block_size=3).values, expected, atol=2e-15)

    def test_cli_roundtrip_uses_existing_project_and_matches_python(self):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from signallab_pc.__main__ import main
        from signallab_pc.session import load

        settings = {'kind': 'tone', 'sample_rate_hz': 64, 'samples': 16, 'frequency_hz': 12, 'first_index': -2}
        with TemporaryDirectory() as tmp:
            request, initial, measured, normalized = (Path(tmp) / name for name in (
                'request.json', 'generated.slproj', 'measured.slproj', 'normalized.slproj'))
            request.write_text(json.dumps(settings), encoding='utf-8')

            def invoke(*arguments):
                stdout = StringIO()
                with redirect_stdout(stdout):
                    status = main(['experiment', *(str(argument) for argument in arguments)])
                self.assertEqual(status, 0)
                return json.loads(stdout.getvalue())['result_id']

            key = invoke('generate', '--request', request, '--output', initial, '--block-size', 3)
            input_project, _ = load(initial)
            python_signal = generate_signal(GeneratorPlan(**settings))
            np.testing.assert_array_equal(input_project.get(key).values, python_signal.values)
            self.assertEqual(input_project.get(key).metadata, python_signal.metadata)
            report_id = invoke('measure', '--session', initial, '--record', key, '--output', measured)
            report_project, _ = load(measured)
            self.assertEqual(report_project.get(report_id), measure_record(python_signal))
            normalized_id = invoke('normalize', '--mode', 'power', '--target', 2,
                                   '--session', initial, '--record', key, '--output', normalized)
            result_project, _ = load(normalized)
            np.testing.assert_array_equal(result_project.get(normalized_id).values,
                                          normalize_record(python_signal, 'power', target=2).values)
            data = initial.read_bytes()
            stderr = StringIO()
            with redirect_stderr(stderr):
                self.assertEqual(main(['experiment', 'generate', '--request', str(request), '--output', str(request)]), 1)
                request.write_text('[]', encoding='utf-8')
                self.assertEqual(main(['experiment', 'generate', '--request', str(request), '--output', str(initial)]), 1)
            self.assertIn('ruta distinta', stderr.getvalue())
            self.assertIn('objeto JSON', stderr.getvalue())
            self.assertEqual(initial.read_bytes(), data)

    def test_cli_envelope_uses_exact_index_alignment_and_both_records_as_parents(self):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from signallab_pc import session
        from signallab_pc.experimental_cli import main
        from signallab_pc.project import Project

        project = Project()
        source = Signal([1, 2j, -3, 4], -3, metadata={'sample_rate_hz':16.,'time_start_s':.25,'amplitude_units':'V'})
        envelope = [0., .5, .25, 0.]
        first = project.add(source)
        aligned = project.add(Signal(envelope, -3, metadata={'amplitude_units':'1'}))
        shifted = project.add(Signal(envelope, -2, metadata={'amplitude_units':'1'}))
        with TemporaryDirectory() as folder:
            input_path, target = (Path(folder)/name for name in ('input.slproj','output.slproj'))
            session.save(input_path, project, session.empty_workspace())
            arguments = ['envelope','--session',str(input_path),'--record',first,'--output',str(target),'--second-record']
            stdout = StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main([*arguments, aligned]),0)
            saved, _ = session.load(target)
            key = json.loads(stdout.getvalue())['result_id']
            result = saved.get(key)
            np.testing.assert_array_equal(result.values, [0,1j,-.75,0])
            self.assertEqual((result.origin,result.metadata['time_start_s'],result.metadata['amplitude_units']),(-3,.25,'V'))
            self.assertEqual(saved.headers()[-1]['parents'],[first,aligned])
            earlier = target.read_bytes()
            errors = StringIO()
            with redirect_stderr(errors):
                self.assertEqual(main([*arguments, shifted]),1)
            self.assertIn('mismos índices',errors.getvalue())
            self.assertEqual(target.read_bytes(),earlier)

    def test_tone_phase_signed_frequency_and_existing_dft_clock(self):
        from signallab_pc.operations import dft
        plan = GeneratorPlan('tone', 128, 32, first_index=-24, start_s=4.0, frequency_hz=-20,
                             phase_rad=.63, amplitude=.75, units='V', center_hz=433e6)
        record = generate_signal(plan, block_size=7)
        np.testing.assert_allclose(record.values, .75*np.exp(1j*(.63-2*np.pi*5*np.arange(32)/32)), atol=6e-15)
        self.assertEqual((record.origin, record.metadata['sample_rate_hz'], record.metadata['time_start_s']), (-24, 128, 4.0))
        self.assertEqual(record.metadata['amplitude_units'], 'V')
        blocks = list(generate_blocks(plan, 7))
        self.assertEqual([block.first_index for block in blocks], [-24, -17, -10, -3, 4])
        spectrum = dft(record, centered=True)
        self.assertEqual(spectrum.metadata['input_clock']['center_frequency_hz'], 433e6)
        self.assertAlmostEqual(spectrum.axis[np.argmax(np.abs(spectrum.values))], -5 * math.tau / 32)
        self.assertAlmostEqual(abs(spectrum.values).max(), 24)

    def test_tone_precision_at_long_stream_indices(self):
        indices = np.array([2**40 - 100, 2**40 - 99, 2**40 - 1])
        frequency = .31234567890123
        numerator, denominator = frequency.as_integer_ratio()
        expected = np.array([(int(i)*numerator % denominator) / denominator for i in indices])
        actual = np.remainder(_tone_turns(indices, frequency), 1)
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-10)

    def test_multitone_exponential_and_gaussian(self):
        n = np.arange(9)
        multi = generate_signal(GeneratorPlan('multitone', 32, 9, tones=[(3, 8, .1), (1, -4, .2)], representation='real'))
        np.testing.assert_allclose(multi.values, 3*np.cos(n*np.pi/2+.1) + np.cos(-n*np.pi/4+.2), atol=5e-15)
        exponential = GeneratorPlan('exponential', 32, 9, amplitude=3., frequency_hz=4, exponential_rate_per_s=-16)
        np.testing.assert_allclose(generate_signal(exponential).values, 3*np.exp((-0.5+1j*np.pi/4)*n), atol=2e-15)
        np.testing.assert_array_equal(generate_signal(replace(exponential, amplitude=0.)).values, np.zeros(9))
        gaussian = generate_signal(GeneratorPlan('gaussian', 32, 9, representation='real', gaussian_center_s=.125, gaussian_sigma_s=1/32))
        np.testing.assert_allclose(gaussian.values, np.exp(-.5*(n-4)**2))

    def test_three_chirp_phase_integrals_and_partition_independence(self):
        t = np.arange(64)/64
        laws = {
            'chirp_linear': (2, 18, 2*t + 8*t**2),
            'chirp_quadratic': (-2, -18, -2*t - 16*t**3/3),
            'chirp_exponential': (2, 16, 2*(8**t - 1)/math.log(8)),
        }
        for mode, (f0, f1, cycles) in laws.items():
            with self.subTest(mode=mode):
                plan = GeneratorPlan(mode, 64, 64, frequency_hz=f0, end_frequency_hz=f1)
                expected = np.exp(2j*np.pi*cycles)
                np.testing.assert_allclose(generate_signal(plan, block_size=13).values, expected, atol=2e-14, rtol=0)
                np.testing.assert_array_equal(generate_signal(plan, block_size=13).values, generate_signal(plan, block_size=64).values)
        for start, stop in ((16., 2.), (3., 3.001), (-10., -10.)):
            plan = GeneratorPlan('chirp_exponential', 64, 64, frequency_hz=start, end_frequency_hz=stop)
            ref = start*t if start == stop else start*np.expm1(t*np.log(stop/start))/np.log(stop/start)
            np.testing.assert_allclose(generate_signal(plan).values, np.exp(2j*np.pi*ref), atol=4e-14, rtol=0)

    def test_pulses_can_reset_phase_or_preserve_it(self):
        base = GeneratorPlan('pulse_train', 16, 14, pulse_start=2, pulse_width=2, pulse_period=5, frequency_hz=4)
        n = np.arange(14)
        mask = np.isin(n, [2, 3, 7, 8, 12, 13])
        continued = generate_signal(base, block_size=3).values
        reset = generate_signal(replace(base, phase_continuous=False)).values
        np.testing.assert_allclose(continued, mask*np.exp(1j*np.pi*n/2), atol=2e-15)
        np.testing.assert_allclose(reset, mask*np.exp(1j*np.pi*((n-2)%5)/2), atol=2e-15)
        burst = generate_signal(replace(base, kind='burst')).values
        self.assertEqual(np.flatnonzero(burst).tolist(), [2, 3])

    def test_mls_circular_autocorrelation_period_and_seed(self):
        plan = GeneratorPlan('mls', 64, 14, order=3, seed=5, representation='real')
        result = generate_signal(plan, block_size=2).values.real
        np.testing.assert_array_equal(result[:7], result[7:])
        np.testing.assert_array_equal([np.dot(result[:7], np.roll(result[:7], k)) for k in range(7)], [7]+[-1]*6)
        # x^3+x^2+1 in SciPy's documented LFSR tap indexing.
        prbs = GeneratorPlan('prbs', 64, 14, order=3, seed=5, taps=[2], representation='real')
        np.testing.assert_array_equal(generate_signal(prbs, block_size=4).values, result)
        self.assertIsNone(prbs.context.configuration['period'])
        self.assertEqual(plan.context.configuration['period'], 7)
        self.assertFalse(np.array_equal(generate_signal(replace(plan, seed=1)).values, result))

    def test_generation_bounds_validation_and_cancellation(self):
        base = GeneratorPlan('tone', 64, 4)
        for invalid in ({'kind': 'bad'}, {'samples': 0}, {'amplitude': -1}, {'frequency_hz': 32},
                        {'kind': 'chirp_exponential', 'end_frequency_hz': -4}, {'kind': 'gaussian', 'gaussian_sigma_s': 0},
                        {'kind': 'multitone'}, {'kind': 'multitone', 'tones': [(1, 2)]},
                        {'kind': 'burst', 'pulse_width': 5}, {'kind': 'pulse_train', 'pulse_width': 3},
                        {'kind': 'burst', 'phase_continuous': 1}, {'kind': 'mls', 'order': 1},
                        {'kind': 'prbs', 'seed': 0}, {'kind': 'prbs', 'taps': [9]}, {'kind': 'mls', 'taps': [2]}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                replace(base, **invalid)
        with self.assertRaises(ValueError):
            next(generate_blocks(base, 0))
        with self.assertRaises(TypeError):
            next(generate_blocks(None))
        with self.assertRaises(TypeError):
            generate_signal(None)
        with self.assertRaises(ResourceLimitError):
            generate_signal(replace(base, samples=MAX_RECORD_SAMPLES+1))
        with self.assertRaises(ResourceLimitError):
            next(generate_blocks(base, 4, execution=ExecutionContext(max_work_bytes=511)))
        with self.assertRaises(ValueError):
            generate_signal(replace(base, kind='exponential', exponential_rate_per_s=1e6))
        cancel = Event()
        stream = generate_blocks(base, 2, execution=ExecutionContext(cancel=cancel))
        self.assertEqual(len(next(stream).values), 2)
        cancel.set()
        with self.assertRaises(OperationCancelled):
            next(stream)


class ExperimentalMeasurementAndEditingTests(unittest.TestCase):
    def test_measures_of_complex_record_at_explicit_calibration(self):
        context = ExperimentalContext(ExperimentalClock(8, -3, 2.0), amplitude_units='V', full_scale=4,
                                      calibrated_watts_per_unit2=.01)
        samples = [1j, -3j, 1j, 0j]
        source = SampleBlock(samples, -3, context).to_signal()
        result = measure_record(source, zero_component='imag')
        self.assertEqual(result['mean'], [0, -.25])
        self.assertEqual(result['record_energy']['value'], 11)
        self.assertAlmostEqual(result['trend_per_sample'][1], .1)
        self.assertEqual(result['average_power']['value'], 11/4)
        self.assertEqual(result['held_record_energy']['value'], 11/8)
        self.assertEqual(result['duration_s'], .5)
        self.assertAlmostEqual(result['crest_factor'], 3/math.sqrt(11/4))
        self.assertAlmostEqual(result['papr'], 9/(11/4))
        self.assertAlmostEqual(result['average_power_dbfs'], 10*math.log10(11/64))
        self.assertAlmostEqual(result['average_power_dbm'], 10*math.log10(27.5))
        self.assertEqual(result['peaks'][0]['index'], -2)
        self.assertEqual([event['start'] for event in result['zero_crossings']], [-2, -1, 0])
        tied = measure_record(Signal([0,2,0,3,0,2,0,4,0],-10),maximum_peaks=3)
        self.assertEqual([peak['index'] for peak in tied['peaks']],[-3,-7,-9])

    def test_extremes_zeros_and_explicit_normalization_contract(self):
        context = ExperimentalContext(ExperimentalClock(100), amplitude_units='V', full_scale=2,
                                      calibrated_watts_per_unit2=.02)
        source = SampleBlock([1e308+1e308j, 1e308j], 0, context).to_signal()
        report = measure_record(source)
        self.assertIsNone(report['record_energy']['value'])
        self.assertTrue(math.isfinite(report['average_power_dbm']))
        self.assertAlmostEqual(report['crest_factor'], math.sqrt(4/3))
        for method, oracle in (('peak', lambda v: max(abs(v))), ('energy', lambda v: sum(abs(v)**2)),
                               ('power', lambda v: np.mean(abs(v)**2))):
            normalized = normalize_record(source, method, target=.75)
            self.assertAlmostEqual(oracle(normalized.values), .75)
            self.assertEqual(normalized.metadata['sample_rate_hz'], 100)
            self.assertEqual(normalized.metadata['amplitude_units'], '1')
            self.assertNotIn('average_power_dbm', measure_record(normalized))
        silence = SampleBlock([0.], 0, context).to_signal()
        empty = measure_record(silence, maximum_peaks=0)
        self.assertEqual((empty['rms']['value'], empty['crest_factor'], empty['average_power_dbfs'], empty['average_power_dbm']), (0, None, None, None))
        with self.assertRaises(ValueError):
            normalize_record(silence)
        for mode in ('bad', 0):
            with self.assertRaises(ValueError):
                normalize_record(source, mode)
        with self.assertRaises(ValueError):
            measure_record(source, maximum_peaks=-1)
        with self.assertRaises(ValueError):
            measure_record(source, zero_component='magnitude')

    def test_plain_discrete_records_expose_no_inferred_physical_properties(self):
        record = Signal([1, 2, 3], -1)
        measured = measure_record(record)
        self.assertEqual(measured['record_energy']['value'], 14)
        self.assertIsNone(measured['sample_rate_hz'])
        self.assertNotIn('duration_s', measured)
        self.assertNotIn('average_power_dbfs', measured)
        self.assertNotIn('average_power_dbm', measured)
        self.assertEqual(normalize_record(record).metadata['amplitude_units'], '1')
        with self.assertRaisesRegex(ValueError, 'duración física'):
            measure_record(Signal([1, 2, 3], metadata={'sample_rate_hz': 1e-309}))

    def test_concatenate_and_repeat_preserve_grid_and_record_reindexing(self):
        context = ExperimentalContext(ExperimentalClock(16, -4, .5, 'hardware', timestamp_utc='2026-12-02T12:00:00Z'))
        first = SampleBlock([1, 2], -4, context).to_signal()
        second = SampleBlock([3, 4], -2, context).to_signal()
        combined = concatenate_records([first, second])
        np.testing.assert_array_equal(combined.values, [1, 2, 3, 4])
        self.assertEqual(combined.metadata['experimental']['clock']['source'], 'hardware')
        with self.assertRaises(ValueError):
            concatenate_records([first, first])
        appended = concatenate_records([first, first], placement='append')
        repeated = repeat_record(first, 2)
        for result in (appended, repeated):
            np.testing.assert_array_equal(result.values, [1, 2, 1, 2])
            self.assertEqual(result.origin, -4)
            self.assertEqual(result.metadata['time_start_s'], .5)
            self.assertIsNone(result.metadata['experimental']['clock']['timestamp_utc'])
            self.assertEqual(result.metadata['experimental']['clock']['source'], 'synthetic')
        with self.assertRaises(ValueError):
            concatenate_records([first, SampleBlock([1], -2, replace(context, amplitude_units='V')).to_signal()])
        with self.assertRaises(ValueError):
            concatenate_records([], placement='append')
        with self.assertRaises(ValueError):
            concatenate_records([first], placement='guess')
        with self.assertRaises(ValueError):
            repeat_record(first, 0)
        with self.assertRaises(ResourceLimitError):
            repeat_record(first, MAX_RECORD_SAMPLES)

    def test_envelope_and_fractional_delay_have_independent_oracles(self):
        plan = GeneratorPlan('tone', 1024, 256, frequency_hz=64, first_index=-4, representation='real')
        source = generate_signal(plan)
        delayed = fractional_delay(source, 2.25, half_length=32)
        self.assertEqual(delayed.origin, -2)
        self.assertEqual(delayed.metadata['time_start_s'], 2/1024)
        n = np.arange(32, 224)
        np.testing.assert_allclose(delayed.values[n], np.cos(2*np.pi*(n-.25)/16), atol=2e-5)
        integer = fractional_delay(source, -2)
        self.assertEqual(integer.origin, -6)
        np.testing.assert_array_equal(integer.values, source.values)
        gains = np.arange(256)/255
        enveloped = apply_envelope(source, gains*1j)
        np.testing.assert_allclose(enveloped.values, 1j*gains*source.values)
        self.assertEqual(enveloped.metadata['experimental']['representation'], 'iq')
        for invalid in ([1], [[1]]*256, ['wrong']*256, np.full(256, float('inf'))):
            with self.assertRaises(ValueError):
                apply_envelope(source, invalid)
        with self.assertRaises(ValueError):
            fractional_delay(source, 1, half_length=2)
        with self.assertRaises(ValueError):
            fractional_delay(source, 1, beta=31)
        with self.assertRaises(ValueError):
            measure_record(Signal([1], 0, domain='frequency'))

    def test_gain_and_shift_keep_regular_data_and_consistent_clock_after_restart(self):
        from signallab_pc.experimental_editing import apply_gain

        clock = ExperimentalClock(16., -4, .5, 'hardware')
        context = ExperimentalContext(clock, representation='real', sample_format='rf64_le',
                                      index_basis='observed', calibrated_watts_per_unit2=.5)
        source = SampleBlock([1., -2., 3.], -4, context, 'restart', None).to_signal()
        result = apply_gain(source,2.,np.pi)
        np.testing.assert_array_equal(result.values,[-2.,4.,-6.])
        self.assertEqual(SampleBlock.from_signal(result).context.representation,'real')
        rotated = SampleBlock.from_signal(apply_gain(source,2.,np.pi/2))
        np.testing.assert_array_equal(rotated.values,[2j,-4j,6j])
        self.assertIsNone(rotated.context.calibrated_watts_per_unit2)
        delayed = SampleBlock.from_signal(fractional_delay(source,2.))
        self.assertEqual(delayed.context.clock.time_at(-2),.625)
        self.assertIsNone(delayed.lost_before)
        self.assertEqual(delayed.discontinuity,'restart')
        with self.assertRaisesRegex(ValueError,'Dirac'):
            apply_gain(source.copy_with(metadata=dict(source.metadata,dirac_at_zero=[1,0])))
