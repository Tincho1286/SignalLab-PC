"""Exercise public commands and inspect their saved scientific results."""

from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from signallab_pc import session
from signallab_pc.embedded_exchange import import_embedded
from signallab_pc.filters import Transfer
from signallab_pc.fixed_application import FixedRequest, run_fixed
from signallab_pc.fixed_filter import FilterFormats, FixedFilterRequest
from signallab_pc.model import Signal
from signallab_pc.precision import Encoding
from signallab_pc.storage import save_json


class Phase07CLI(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    def document(self, name, value):
        path = self.folder / (name + '.json')
        path.write_text(json.dumps(value), encoding='utf-8')
        return path

    def invoke(self, *arguments, target='result.slproj', expected=0):
        output = self.folder / target
        run = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-m', 'signallab_pc',
                              *map(str, arguments), '--output', str(output)],
                             capture_output=True, encoding='utf-8', timeout=30)
        self.assertEqual(run.returncode, expected, run.stderr)
        if expected:
            return run.stderr
        return output, json.loads(run.stdout)

    def test_exact_project_export_and_endian_conversion(self):
        value = 2**60 + 1
        request = FixedRequest('convert', Encoding('fixed', 72, 0), value=Fraction(value))
        path, receipt = self.invoke('fixed', '--request', self.document('fixed', request.document()))
        project, _ = session.load(path)
        self.assertEqual(project.get(receipt['result_id']), run_fixed(request).document())
        binary, details = self.invoke('embedded', '--session', path, '--record', receipt['result_id'],
                                      '--byte-order', 'big', target='out.bin')
        self.assertEqual(details['vectors'][0]['word_bits'], 72)
        self.assertEqual(binary.read_bytes()[-9:], value.to_bytes(9, 'big'))
        hex_file, _ = self.invoke('embedded', '--input', binary, '--vector', 'output',
                                  '--byte-order', 'little', target='out.hex')
        self.assertEqual(import_embedded(hex_file).vectors[0].codes, (value,))
        self.assertIn('distinto', self.invoke('embedded', '--input', binary, target=binary.name, expected=1))
        self.assertEqual(binary.read_bytes()[-9:], value.to_bytes(9, 'big'))

    def test_realization_sweep_keeps_sources_and_exact_codes(self):
        fmt = Encoding('fixed', 4, 2)
        fixed = FixedFilterRequest(FilterFormats(fmt, fmt, fmt, fmt, accumulator=fmt))
        doc = {'schema': 1, 'operation': 'realize', 'request': fixed.document(), 'accumulator_widths': [4, 6]}
        signal = self.folder / 'samples.json'
        save_json(Signal([1, 2, 2], origin=-3), signal)
        coeffs = self.document('system', Transfer([1, 1], [1]).to_document())
        path, records = self.invoke('fixed', '--request', self.document('realize', doc),
                                    '--signal', signal, '--system', coeffs)
        project, _ = session.load(path)
        self.assertEqual(records[0]['source_ids'], records[1]['source_ids'])
        self.assertEqual(project.get(records[0]['result_id'])['output_codes'], [4, 7, 7])
        self.assertEqual(project.get(records[1]['result_id'])['output_codes'], [4, 12, 16])

    def test_rates_then_adc_then_dac_preserve_origin_and_clock(self):
        signal = self.folder / 'samples.json'
        save_json(Signal([1, 2, 3, 4, 5], origin=7,
                         metadata={'sample_rate_hz': 8, 'time_start_s': 7/8}), signal)
        stage = {'kind':'polyphase', 'up':1, 'down':2, 'phase':0, 'taps':[[1,0]]}
        rates = self.document('rate', {'schema':1, 'stages':[stage], 'block_size':2, 'flush_fir':False})
        rate_project, rate_ids = self.invoke('dsp', 'rate-stream', '--request', rates, '--signal', signal,
                                             target='rate.slproj')
        rate_session, _ = session.load(rate_project)
        rate_values = rate_session.get(rate_ids['result_id'])
        np.testing.assert_array_equal(rate_values.values, [1, 3, 5])
        self.assertEqual(rate_values.metadata['sample_rate_hz'], 4)
        scale = {'bits':3, 'low':0, 'high':8}
        adc = self.document('adc', {'schema':1, 'operation':'adc', 'request':{'model':{'scale':scale}}})
        adc_project, adc_ids = self.invoke('dsp', 'converter', '--request', adc, '--session', rate_project,
                                           '--record', rate_ids['result_id'], target='adc.slproj')
        reopened, _ = session.load(adc_project)
        code_id = adc_ids['outputs']['codes']
        np.testing.assert_array_equal(reopened.get(code_id).values, [1, 3, 5])
        dac = self.document('dac', {'schema':1, 'operation':'dac', 'request':{'model':{'scale':scale}, 'factor':2}})
        result, ids = self.invoke('dsp', 'converter', '--request', dac, '--session', adc_project, '--record', code_id)
        replayed, _ = session.load(result)
        held = replayed.get(ids['outputs']['waveform'])
        np.testing.assert_array_equal(held.values, [1.5, 1.5, 3.5, 3.5, 5.5])
        self.assertAlmostEqual(float(held.axis[0]), 7/8)

    def test_design_and_signal_tools_use_mathematical_oracles(self):
        half = self.document('half', {'method':'halfband', 'taps':19,
                             'bands':[{'start':0, 'stop':.36*math.pi, 'gain':1},
                                      {'start':.64*math.pi, 'stop':math.pi, 'gain':0}]})
        for command in [('fir-bands', '--request', half), ('savitzky', '--taps', 5, '--degree', 2)]:
            output, ids = self.invoke('dsp', *command)
            project, _ = session.load(output)
            taps = project.get(ids['result_id']).b
            if command[0] == 'fir-bands':
                self.assertEqual(taps[9], .5)
                np.testing.assert_allclose(taps[1:9:2], 0, atol=0)
            else:
                np.testing.assert_allclose(taps, np.array([-3, 12, 17, 12, -3])/35, atol=2e-15)
        output, ids = self.invoke('dsp', 'selective-filter', '--method', 'notch', '--omega', math.pi/3, '--q', 9)
        project, _ = session.load(output)
        self.assertAlmostEqual(abs(project.get(ids['result_id']).response(np.array([math.pi/3]))[0]), 0, places=13)
        signal = self.folder / 'samples.json'
        save_json(Signal([1, 2, 25, 4, 5], origin=-5), signal)
        output, ids = self.invoke('dsp', 'median', '--signal', signal)
        project, _ = session.load(output)
        np.testing.assert_array_equal(project.get(ids['result_id']).values, [1, 2, 4, 5, 5])
