"""Observable contracts for gain, real bandpass sampling and FIR windows."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from signallab_pc.bandpass_sampling import analyze, export_intervals
from signallab_pc.course_tools import normalize_gain
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.windowing import window_frequency_response


class GainReference(TestCase):
    def test_exact_common_factor_stays_removable_after_scaling(self):
        for h in (Transfer([1,-4,3],[1,-1]), Transfer.from_sos([[1,-4,3,1,-1,0]]),
                  Transfer.from_sos([[1,-4,3,1,0,0],[1,0,0,1,-1,0]])):
            h.sample_period_s = .25
            h.roc = {'mode':'right'}
            output = normalize_gain(h, 0., .2)
            restored = Transfer.from_document(output['systems'][0].to_document())
            w = np.array([0., .23, np.pi])
            assert_allclose(restored.response(w), .1*(1-3*np.exp(-1j*w)), atol=1e-15)
            self.assertEqual(restored.sample_period_s, .25)
            self.assertEqual(restored.roc, h.roc)
            self.assertIn('rad/muestra', output['report'])
            self.assertIn('factores comunes', output['report'])
            assert_allclose(h.response([0]), [-2])

    def test_analog_common_factor_is_removed_even_away_from_reference(self):
        h = Transfer([1,3,1,3], [1,0,1], 'analog')
        output = normalize_gain(h, 0., .3)
        self.assertIn('rad/s', output['report'])
        assert_allclose(output['systems'][0].response([0.,1.]), [.3,.3+.1j])

    def test_small_nonzero_reference_keeps_gain_separate(self):
        p = np.nextafter(1.,0.)
        for h in (Transfer([1,-p],[1]), Transfer.from_sos([[1,-p,0,1,0,0]])):
            model = normalize_gain(h, 0., .2)['systems'][0]
            restored = Transfer.from_document(model.to_document())
            assert_allclose(restored.response([0.,np.pi]), [.2,.2*(1+p)/(1-p)], rtol=1e-14)
        with self.assertRaisesRegex(ValueError, 'finita'):
            normalize_gain(h, np.nan, 1.)


class SamplingIntervals(TestCase):
    def test_contact_survives_units_and_export(self):
        for scale in (1., .01, 1e-6, 1e6, np.pi):
            result = analyze(3*scale, 4*scale, 2*scale)['bandpass']
            self.assertIn('borde teórico', result['status'])
            assert_array_equal(result['m'], [1,2,3,4])
            assert_array_equal(result['zero_margin'], [False,False,False,True])
            self.assertEqual(result['lower'][-1], result['upper'][-1])
            with TemporaryDirectory() as directory:
                path = Path(directory)/'zones.csv'
                export_intervals(path, result)
                with path.open(encoding='utf8') as stream:
                    last = list(csv.reader(stream))[-1]
                self.assertEqual(last[0], '4')
                self.assertEqual(last[1], last[2])
                self.assertEqual(last[-1], 'False')

    def test_open_band_does_not_manufacture_an_extra_zone(self):
        self.assertEqual(len(analyze(.029999, .04)['bandpass']['m']), 3)
        # Fold the two edges independently. Interior points must stay
        # strictly within one Nyquist zone, without straddling a turn.
        for rate in (39, 41, 50, 54, 56, 62, 81, 119, 151, 170):
            status = analyze(60.,80.,rate)['bandpass']['status']
            self.assertEqual(status.startswith('Admisible'), 120//rate == 160//rate)


class CustomWindow(TestCase):
    def test_inverse_uses_the_actual_weight_indices_and_grid_capacity(self):
        omega = np.linspace(-np.pi, np.pi, 17)
        spectrum = Signal(2+3*np.exp(1j*omega), -np.pi, np.pi/8, 'rad/muestra', 'H', 'frequency')
        weights = Signal([.5,1,.5], -1, 1, 'n', 'Ventana', 'discrete')
        fir = window_frequency_response(spectrum, custom=weights, length=1, start=0)
        self.assertEqual(fir.original.origin, -1)
        self.assertEqual(fir.delay, 1)
        assert_allclose(fir.system.b, [1.5,2,0], atol=1e-14)
        with self.assertRaisesRegex(ValueError, 'frecuencias independientes'):
            window_frequency_response(spectrum, custom=weights.copy_with(values=np.ones(17)),
                                      length=1, start=0)
