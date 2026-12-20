"""Continuous inverse Fourier oracles from individual line areas."""
import unittest

import sympy as sp

from signallab_pc.impulse_pairs import fourier_pairs
from signallab_pc.periodic_signals import ImpulseTrain
from signallab_pc.symbolic import T, W, execute, parse


class FourierLineBands(unittest.TestCase):
    def inverse(self, source):
        response = execute(dict(operation='inverse_fourier_angular', expression=source))
        self.assertTrue(response['evaluated'], response['result'])
        return parse(response['result'])

    def test_symmetric_passband_and_equivalent_steps(self):
        for gate in ('where(abs(w)<5,1,0)', '(Step(w+5)-Step(w-5))'):
            with self.subTest(gate=gate):
                actual = self.inverse(gate+'*ImpulseTrain(w,2)')
                expected = (1+2*sp.cos(2*T)+2*sp.cos(4*T))/(2*sp.pi)
                self.assertEqual(sp.expand(actual-expected.rewrite(sp.exp)), 0)

    def test_scaled_shifted_train_preserves_area_and_phase(self):
        actual = self.inverse('where(abs(w)<3,w^2,0)*ImpulseTrain(2*w-1,4)')
        # Roots at -3/2, 1/2 and 5/2. Each delta has half the original area.
        expected = sum(k*k*sp.exp(sp.I*k*T/2) for k in (-3,1,5))/(16*sp.pi)
        self.assertEqual(sp.expand(actual-expected), 0)

    def test_notch_keeps_the_unbounded_part(self):
        actual = self.inverse('where(abs(w)<3,0,1)*ImpulseTrain(w,2)')
        missing = (1+2*sp.cos(2*T))/(2*sp.pi)
        self.assertEqual(sp.expand(actual-ImpulseTrain(T,sp.pi)/2+missing.rewrite(sp.exp)), 0)

    def test_removable_dc_and_continuous_cut(self):
        actual = self.inverse('where(abs(w)<3,sin(w)/w,0)*ImpulseTrain(w,2)')
        expected = (1+sp.sin(2)*sp.cos(2*T))/(2*sp.pi)
        self.assertEqual(sp.simplify((actual-expected).rewrite(sp.exp)), 0)
        self.assertEqual(self.inverse('where(abs(w)<2,4-w^2,0)*ImpulseTrain(w,2)'), 2/sp.pi)

    def test_jump_on_line_rejected_for_both_endpoint_conventions(self):
        for gate in ('where(abs(w)<4,1,0)', 'where(abs(w)<=4,1,0)', '(Step(w+4)-Step(w-4))'):
            with self.subTest(gate=gate), self.assertRaisesRegex(ValueError,'discontinuo'):
                self.inverse(gate+'*ImpulseTrain(w,2)')

    def test_disjoint_bands_do_not_expand_gap(self):
        carrier = 10**10
        gate = sp.Piecewise((1, sp.Abs(W-carrier)<1), (2, sp.Abs(W+carrier)<1), (0, True))
        answer, rest = fourier_pairs(gate*ImpulseTrain(W,2), W, T, inverse=True)
        self.assertEqual(rest, 0)
        self.assertEqual(answer, (sp.exp(sp.I*carrier*T)+2*sp.exp(-sp.I*carrier*T))/(2*sp.pi))

    def test_no_lines_and_unbounded_asymmetric_tail(self):
        self.assertEqual(self.inverse('where(abs(w-1)<1/2,1,0)*ImpulseTrain(w,2)'), 0)
        tail = sp.Heaviside(W-1)*ImpulseTrain(W,2)
        self.assertEqual(fourier_pairs(tail, W, T, inverse=True), (0, tail))
