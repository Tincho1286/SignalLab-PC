"""Quantization measurements are checked against hand-computed code grids."""

from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from signallab_pc import session
from signallab_pc.execution import ExecutionContext
from signallab_pc.fixed_quantization import QuantizationSpec, quantify, store_quantization
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.precision import Encoding
from signallab_pc.project import Project


class FixedQuantizationTests(unittest.TestCase):
    def setUp(self):
        self.source = Signal([-.125, .375, .625, 1.125], origin=-3,
                             metadata={'sample_rate_hz': 8000, 'time_start_s': .25, 'amplitude_units': 'V'})
        self.encoding = Encoding('fixed', 1, 2, 'nearest_even')

    def test_measured_error_and_clock_under_saturation_and_wrap(self):
        saturated, wrapped = quantify(self.source, [QuantizationSpec(self.encoding), QuantizationSpec(self.encoding, 'wrap')])
        self.assertEqual(saturated.codes, (0, 2, 2, 3))
        self.assertEqual(wrapped.codes, (0, 2, 2, -4))
        self.assertEqual(list(saturated.error.values.real), [1/8, 1/8, -1/8, -3/8])
        self.assertEqual(saturated.metrics['bias_exact'], '-1/16')
        self.assertEqual(saturated.metrics['mean_squared_error_exact'], '3/64')
        self.assertEqual(saturated.metrics['signal_power_exact'], '29/64')
        self.assertAlmostEqual(saturated.metrics['snr']['db'], 10*math.log10(29/3))
        self.assertEqual(wrapped.metrics['overflow_count'], 1)
        self.assertEqual(wrapped.metrics['max_absolute_error_exact'], '17/8')
        self.assertEqual(saturated.metrics['float_comparison']['mse_exact'], '0')
        self.assertEqual(sum(saturated.metrics['distribution']['bin_counts']), 4)
        self.assertEqual(saturated.output.origin, -3)
        self.assertEqual(saturated.document()['clock']['sample_rate_hz'], 8000)
        self.assertEqual(saturated.error.metadata['time_start_s'], .25)
        self.assertEqual(saturated.document()['amplitude_units'], 'V')

    def test_scaled_samples_remain_exact_and_zeros_have_no_relative_error(self):
        source = Signal([0, .75, 1.5])
        [result] = quantify(source, [QuantizationSpec(self.encoding, amplitude=Fraction(1, 3))])
        self.assertEqual(result.codes, (0, 1, 2))
        self.assertEqual(result.metrics['mean_squared_error_exact'], '0')
        self.assertEqual(result.metrics['snr']['status'], 'plus_infinity')
        self.assertEqual(result.metrics['relative_error_excludes_zeros'], 1)
        [zero] = quantify(source, [QuantizationSpec(self.encoding, amplitude=Fraction(0))])
        self.assertIsNone(zero.metrics['max_relative_error_exact'])
        self.assertEqual(zero.metrics['snr']['status'], 'undefined')

    def test_canceled_sweep_or_modified_output_cannot_publish_a_partial_lineage(self):
        project = Project()
        specs = [QuantizationSpec(self.encoding), QuantizationSpec(self.encoding, 'wrap')]
        stop = Event()
        with self.assertRaises(OperationCancelled):
            quantify(self.source, specs, context=ExecutionContext(cancel=stop, progress=lambda _: stop.set()))
        results = quantify(self.source, specs)
        results[1].output.values[0] = 9
        with self.assertRaises(ValueError):
            store_quantization(project, self.source, results)
        self.assertEqual(project.records(), [])
        with self.assertRaisesRegex(OverflowError, 'n=0'):
            quantify(self.source, [QuantizationSpec(self.encoding, 'error')])

    def test_console_reuses_existing_signal_and_roundtrips_exact_codes(self):
        spec = QuantizationSpec(self.encoding)
        project = Project()
        source_id = project.add(self.source)
        with TemporaryDirectory() as folder:
            existing, output, request = (Path(folder, name) for name in ('existing.json', 'output.slproj', 'request.json'))
            session.save(existing, project, session.empty_workspace())
            request.write_text(json.dumps({'schema': 1, 'operation': 'quantize', 'profiles': [spec.document()]}), encoding='utf-8')
            process = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-m', 'signallab_pc', 'fixed',
                                      '--session', str(existing), '--record', source_id, '--request', str(request),
                                      '--output', str(output)], capture_output=True, text=True, encoding='utf-8', timeout=30)
            self.assertEqual(process.returncode, 0, process.stderr)
            result, _ = session.load(output)
            receipt = json.loads(process.stdout)
            self.assertEqual(receipt['source_id'], source_id)
            [stored] = receipt['profiles']
            self.assertEqual(result.get(stored['result_id']), quantify(self.source, [spec])[0].document())
            self.assertEqual(result.get(stored['signal_id']).origin, -3)
