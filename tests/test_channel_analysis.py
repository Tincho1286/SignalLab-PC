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
