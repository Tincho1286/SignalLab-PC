import json
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.channels import prepare_batch
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project


class ChannelComparison(TestCase):
    def setUp(self):
        self.p = Project()

    def add(self, samples, **fields):
        return self.p.add(Signal(samples, -2, metadata={'sample_rate_hz':1024., 'amplitude_units':'V', **fields}))

    def compare(self, x, *outputs):
        return prepare_batch(self.p, outputs, 'compare', reference_key=x)

    def test_legacy_clock_preserves_delay_and_welch_grid(self):
        x = self.add(np.eye(16)[3], sample_rate_hz='4.8e4', time_start_s='0')
        y = self.add(np.eye(16)[4], sample_rate_hz=48000, time_start_s=0.)
        ids = self.compare(x, y).commit(self.p)
        output = self.p.get(ids[-1])['calculated_data']['outputs'][0]
        self.assertEqual(output['delay_samples'], 1)
        self.assertEqual(output['delay_s'], 1/48000)
        self.assertEqual(output['welch']['step_hz'], 6000)
        self.assertEqual(self.p.get(x).metadata['sample_rate_hz'], '4.8e4')

    def test_invalid_time_alignment_never_publishes_a_partial_batch(self):
        for rate, left, right in ((None, 1., 2.), (48000, 1e18, 1e18)):
            x = self.add([1,0,0], sample_rate_hz=rate, time_start_s=left)
            y = self.add([0,1,0], sample_rate_hz=rate, time_start_s=right)
            before = self.p.document()
            with self.assertRaisesRegex(ValueError, 'tiempos físicos|resolución'):
                self.compare(x, y).commit(self.p)
            self.assertEqual(before, self.p.document())

    def test_legacy_clock_produces_identical_physical_maps_and_checks_before_fft(self):
        from signallab_pc.channels import load_maps
        x = self.add(np.arange(64), sample_rate_hz='4.8e4', time_start_s='0')
        y = self.add(np.arange(64), sample_rate_hz=48000, time_start_s=0.)
        ids = prepare_batch(self.p, [x,y], 'stft').commit(self.p)
        a,b = load_maps(self.p, ids)
        self.assertEqual(a[4:6], ('s','Hz'))
        self.assertAlmostEqual(a[6], a[1][1]-a[1][0])
        for i in (1,2,3,6):
            np.testing.assert_array_equal(a[i], b[i])
        z = self.add(np.arange(64), sample_rate_hz=48000, time_start_s=1.)
        with patch('signallab_pc.experimental_time_frequency.analyze_stft') as analyze:
            with self.assertRaisesRegex(ValueError, 'tiempos físicos'):
                prepare_batch(self.p, [x,z], 'stft')
            analyze.assert_not_called()

    def test_external_welch_rate_must_explain_offset_between_first_samples(self):
        from signallab_pc.statistical_spectra import cross_spectra
        from signallab_pc.stochastic_covariance import covariance_matrix
        x = Signal(np.arange(17), -1, metadata={'time_start_s':-.125})
        y = Signal(np.arange(1,17), 0, metadata={'time_start_s':0.})
        spectrum = cross_spectra(x, y, rate=8, segment=8)
        self.assertEqual(spectrum.coherence['step_hz'], 1.)
        with self.assertRaisesRegex(ValueError, 'tiempos físicos'):
            cross_spectra(x, y, rate=16, segment=8)
        z = y.copy_with(metadata={'time_start_s':.125,'sample_rate_hz':8.})
        for records in ([x,y,z], [z,y,x]):
            with self.assertRaisesRegex(ValueError, 'tiempos físicos'):
                covariance_matrix(records)

    def test_complex_gain_and_multiple_outputs_roundtrip(self):
        rng = np.random.default_rng(102)
        v = rng.normal(size=1025)+1j*rng.normal(size=1025)
        gain = .5*np.exp(.3j)
        x,y,z = map(self.add,(v, v*gain, -v))
        keys = self.compare(x,x,y,z).commit(self.p)
        self.assertEqual(len(keys),7)
        restored = Project.from_document(json.loads(json.dumps(self.p.document(),allow_nan=False)))
        data = restored.get(keys[-1])['calculated_data']
        self.assertEqual(data['reference']['result_id'],x)
        self.assertEqual(data['outputs'][1]['delay_samples'],0)
        destination=Project()
        mapping=destination.incorporate(restored,root=keys[-1])
        transferred=destination.get(mapping[keys[-1]])['calculated_data']
        self.assertEqual(transferred['reference']['result_id'],mapping[x])
        self.assertEqual([o['source']['result_id'] for o in transferred['outputs']],[mapping[y],mapping[z]])
        covariance = data['matrices']['covariance']
        assert_allclose(np.array(covariance['real'])+1j*np.array(covariance['imag']),np.cov([v,v*gain,-v]))
        output = data['outputs'][0]
        self.assertAlmostEqual(output['differences']['energy'], -.75*np.vdot(v,v).real)
        self.assertEqual(output['welch']['unused_tail'],1)
        self.assertEqual(len(output['bins']),256)
        for row in output['bins']:
            for name in ('h1','h2'):
                self.assertAlmostEqual(complex(*row[name]),gain)
            self.assertAlmostEqual(row['coherence_squared'],1)
            self.assertAlmostEqual(row['phase_rad'],.3)

    def test_scale_independent_transfer_and_delays_at_extreme_powers(self):
        v = np.random.default_rng(23).normal(size=513)
        for exponent in (-700,700):
            with self.subTest(exponent=exponent):
                source = np.ldexp(v,exponent)
                gain = -.25+.75j
                x,y = self.add(source),self.add(gain*source)
                keys = self.compare(x,y).commit(self.p)
                restored = Project.from_document(json.loads(json.dumps(self.p.document(),allow_nan=False)))
                self.assertEqual(len(keys),2)
                relative = restored.get(keys[0])
                self.assertAlmostEqual(relative.values[len(v)-1],gain/abs(gain))
                self.assertNotIn('underflowed_samples',relative.metadata)
                report = restored.get(keys[-1])
                self.assertIn('fuera del rango',report['report'])
                data = report['calculated_data']
                self.assertIsNone(data['matrices']['covariance']['real'][0][0])
                self.assertEqual(data['matrices']['correlation']['real'][0][0],1.)
                output = data['outputs'][0]
                self.assertEqual(output['delay_samples'],0)
                self.assertEqual(len(output['welch']['unrepresentable_outputs']),3)
                for row in output['bins']:
                    self.assertAlmostEqual(complex(*row['h1']),gain)
                    self.assertAlmostEqual(complex(*row['h2']),gain)
                    self.assertAlmostEqual(row['phase_rad'],np.angle(gain))
                    self.assertAlmostEqual(row['coherence_squared'],1)

    def test_one_correlation_fft_matches_explicit_overlap_sums(self):
        from scipy.signal import correlate
        a = np.array([1+2j,3,-2,4j,0,1,-1,0])
        b = np.array([0,1j,2,5,-.5j,1,1,0])
        x,y = self.add(a),self.add(b)
        with patch('signallab_pc.stochastic_covariance.correlate',wraps=correlate) as fft:
            keys = self.compare(x,y).commit(self.p)
            self.assertEqual(fft.call_count,1)
        sums = np.array([sum(b[n+k]*a[n].conjugate() for n in range(8) if 0<=n+k<8)
                         for k in range(-7,8)])
        assert_allclose(self.p.get(keys[0]).values,sums/8,atol=1e-14)
        assert_allclose(self.p.get(keys[1]).values,sums/np.sqrt(sum(abs(a)**2)*sum(abs(b)**2)),atol=1e-14)

    def test_lag_sign_and_ambiguity(self):
        a = np.zeros(32)
        a[4] = 2
        x,y,z = map(self.add,(a, np.roll(a,5), a+np.roll(a,8)))
        keys = self.compare(x,y,z).commit(self.p)
        outputs = self.p.get(keys[-1])['calculated_data']['outputs']
        self.assertEqual(outputs[0]['delay_samples'],5)
        self.assertEqual(outputs[0]['delay_s'],5/1024)
        self.assertIsNone(outputs[1]['delay_samples'])
        raw = self.p.get(keys[0])
        self.assertAlmostEqual(raw.values[5-raw.origin],4/32)
        self.assertAlmostEqual(self.p.get(keys[1]).values[5-raw.origin],1)

    def test_silence_and_missing_clock(self):
        x,y = map(self.add,(np.arange(16),np.zeros(16)))
        keys = self.compare(x,y).commit(self.p)
        output = self.p.get(keys[-1])['calculated_data']['outputs'][0]
        self.assertIsNone(output['delay_samples'])
        for row in output['bins']:
            for field in ('h2','phase_rad','coherence_squared'):
                self.assertIsNone(row[field])
        self.assertTrue(any(row['h1']==[0.,0.] for row in output['bins']))
        a,b = (self.add(np.arange(9)*k,sample_rate_hz=None) for k in (1,2))
        keys = self.compare(a,b).commit(self.p)
        self.assertIn('requiere Fs',self.p.get(keys[-1])['report'])

    def test_reject_mismatches_and_cancel_after_first_pair(self):
        a = np.arange(16)
        x,y,z = map(self.add,(a,2*a,3*a))
        for extra in [dict(sample_rate_hz=512),dict(amplitude_units='A'),dict(center_frequency_hz=100.)]:
            bad = self.add(a,**extra)
            with self.assertRaises(ValueError):
                self.compare(x,y,bad)
        for ref,outputs in [(None,[y]), (x,[x]), (x,[y,y])]:
            with self.assertRaises(ValueError):
                self.compare(ref,*outputs)
        with patch('signallab_pc.channel_analysis.checkpoint',side_effect=[None,OperationCancelled()]):
            with self.assertRaises(OperationCancelled):
                self.compare(x,y,z)
        self.assertEqual(self.p.active_count(),6)
