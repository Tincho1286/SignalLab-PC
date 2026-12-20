"""Phase identities against the original factors, independent of polynomial expansion."""
from unittest import TestCase

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.filters import Transfer
from signallab_pc.phase_adjustment import adjustment_summary, factor_phase, linear_phase


class PhaseSections(TestCase):
    def check_cascade(self, h, w, response, delay, shift, reflections):
        factor = factor_phase(h)
        self.assertEqual(factor['phase_adjustment'], dict(
            kind='factor', strict=True, reflected=reflections, shift=shift))
        linear = linear_phase(h)
        self.assertEqual(linear['phase_adjustment']['delay'], delay)
        def evaluate(model):
            restored = Transfer.from_document(model.to_document())
            self.assertEqual(restored.sample_period_s, h.sample_period_s)
            self.assertIsNotNone(restored.sos)
            return restored.response(w)
        minimum, ap, undo = map(evaluate, factor['systems'])
        combined, complement = map(evaluate, linear['systems'])
        assert_allclose(abs(ap), 1, rtol=2e-12)
        assert_allclose(ap*undo, 1, rtol=2e-12)
        assert_allclose(minimum*ap, response, rtol=2e-11)
        assert_allclose(complement, np.exp(-1j*w*delay)*response.conj(), rtol=2e-11)
        assert_allclose(combined, np.exp(-1j*w*delay)*abs(response)**2, rtol=2e-11)

    def test_narrow_passband_keeps_dc_and_stability(self):
        h = Transfer.from_sos([[.001, 0, 0, 1, -.999, 0]]*8, sample_period_s=.01)
        w = np.array([0., .0001, .001, .01, .5, np.pi])
        self.check_cascade(h, w, (.001/(1-.999*np.exp(-1j*w)))**8, 0, 0, 0)

    def test_report_preserves_the_sections_and_advance(self):
        h = Transfer([1], [1], sos=[[1, -2, 0, 1, -.75, 0]], advance=2)
        result = factor_phase(h)
        report = adjustment_summary(h, result['systems'], 1, result['report'], result['phase_adjustment'])
        selected = report.sections[0]
        self.assertEqual(selected.rows[0][1], '2 muestras')
        self.assertIn('A_1(z)', selected.formulas[0].text)
        self.assertIn('0.5', selected.formulas[0].text)
        self.assertIn('H_1(z)', report.plain_text())

    def test_cascade_delay_is_global_and_explicit_advances_are_preserved(self):
        w = np.linspace(-np.pi, np.pi, 97)
        q = np.exp(-1j*w)
        for lag in (3, 0, -2):
            rows = [[1, -2, 0, 1, 0, 0], [1, 0, 4, 1, -.25, .125]]
            rows += [[0, 1, 0, 1, 0, 0]]*max(0, lag)
            h = Transfer([1], [1], sos=rows, advance=max(0, -lag))
            expected = q**lag*(1-2*q)*(1+4*q**2)/(1-.25*q+.125*q**2)
            self.check_cascade(h, w, expected, 1+max(0, lag), lag, 3)

    def test_removable_poles_do_not_change_phase_or_causality(self):
        for h in (Transfer([1, -1], [1, -1]),
                  Transfer.from_sos([[1, -1, 0, 1, 0, 0], [1, 0, 0, 1, -1, 0]])):
            self.assertTrue(factor_phase(h)['phase_adjustment']['strict'])
            result = linear_phase(h)
            self.assertFalse(result['phase_adjustment']['iir'])
            assert_allclose(result['systems'][0].response([0, .3, np.pi]), 1)
        with self.assertRaisesRegex(ValueError, 'círculo'):
            linear_phase(Transfer([1, -1.0000001], [1, -1]))
