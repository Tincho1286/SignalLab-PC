"""Continuous transfer oracles in physical time, including direct feedthrough."""
from math import comb, factorial
from unittest import TestCase

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from signallab_pc import control
from signallab_pc.distributions import dirac_terms
from signallab_pc.filters import Transfer, rc
from signallab_pc.model import Signal
from signallab_pc.temporal_analysis import step_metrics


class AnalogScaling(TestCase):
    def test_repeated_poles_keep_physical_time_and_impulse_area(self):
        u = np.linspace(0, 30, 1001)
        for m in (2, 4, 8, 12):
            tail = np.exp(-u)*sum(u**k/factorial(k) for k in range(m))
            density = np.exp(-u)*u**(m-1)/factorial(m-1)
            for rate in (1e-10, 1e-6, 1., 1e3, 1e6, 1e10):
                with self.subTest(order=m, rate=rate):
                    h = Transfer([rate**m], [comb(m,k)*rate**k for k in range(m+1)], 'analog')
                    y = control.analog_response(h, 30/rate, len(u))
                    g = control.analog_response(h, 30/rate, len(u), 'impulse')
                    assert_allclose(y.axis*rate, u, atol=1e-14, rtol=1e-15)
                    assert_allclose(y.values, 1-tail, rtol=0, atol=3e-12)
                    assert_allclose(g.values/rate, density, rtol=0, atol=3e-12)
                    self.assertFalse(dirac_terms(g))

    def test_physical_rc_step_and_forced_input_agree(self):
        u = np.linspace(0, 22, 501)
        for tau in (2.**-20, 2.**20):
            h = rc('lowpass', 2., tau/2, 8)
            source = Signal(np.ones(len(u)), -tau, tau*u[1], 's', 'Entrada', 'continuous')
            expected = 1 - np.exp(-u)*sum(u**k/factorial(k) for k in range(8))
            step = control.analog_response(h, tau*u[-1], len(u))
            for interpolation in ('linear', 'hold'):
                y = control.forced_response(h, source, interpolation)
                assert_array_equal(y.axis, source.axis)
                assert_allclose(y.values, expected, atol=1e-12)
            metrics = step_metrics(h, step)
            settled = metrics['settling_from_start']/tau
            self.assertAlmostEqual(np.exp(-settled)*sum(settled**k/factorial(k) for k in range(8)),
                                   .02, delta=4e-6)

    def test_tiny_direct_term_and_delayed_impulse_keep_their_weights(self):
        direct = 1e-18 - 3e-19j
        h = Transfer([direct, 1], [1, 2], 'analog')
        step = control.analog_response(h, 1, 9)
        self.assertEqual(step.values[0], direct)
        impulse = control.analog_response(h, 1, 9, 'impulse')
        self.assertEqual(dirac_terms(impulse), [(0., direct)])
        assert_allclose(impulse.values, (1-2*direct)*np.exp(-2*impulse.axis), atol=1e-15)
        source = Signal(np.zeros(9), 0, .125, 's', 'Impulso', 'continuous',
                        metadata={'dirac_terms': [[.4375, [3., 0.]]]})
        y = control.forced_response(h, source)
        self.assertEqual(dirac_terms(y), [(.4375, 3*direct)])
        t = source.axis-.4375
        assert_allclose(y.values, 3*(1-2*direct)*(t>=0)*np.exp(-2*t), atol=1e-15)

    def test_complex_ramp_for_a_rotating_decay(self):
        u = np.linspace(0, 10, 501)
        for rate in (1e-10, 1e10):
            pole = (1+1j)*rate
            h = Transfer([pole], [1, pole], 'analog')
            x = Signal((1+2j)*u, 0., u[1]/rate, 's', 'Rampa', 'continuous')
            y = control.forced_response(h, x)
            expected = (1+2j)*(u+np.expm1(-(1+1j)*u)/(1+1j))
            assert_allclose(y.values, expected, rtol=1e-13, atol=1e-13)

    def test_feedthrough_subtraction_does_not_erase_a_small_regular_tail(self):
        eps = 2.**-27
        # 1 - (1-eps)*(1+eps) is eps², even if the product rounds to 1.
        h = Transfer([1-eps, 1], [1, 1+eps], 'analog')
        y = control.analog_response(h, 2, 101, 'impulse')
        self.assertEqual(dirac_terms(y), [(0., 1-eps)])
        assert_allclose(y.values, eps**2*np.exp(-(1+eps)*y.axis), rtol=2e-14, atol=0)
        for rate in (1e-100, 1e100):
            h = Transfer([1e-200, 0], [1, rate], 'analog')
            y = control.analog_response(h, 1/rate, 101)
            assert_allclose(y.values, 1e-200*np.exp(-rate*y.axis), rtol=2e-14, atol=0)

    def test_conflicting_exponents_are_reported_instead_of_erasing_a_mode(self):
        h = Transfer([1e300, 0, 0], [1, 1e300, 1e-300], 'analog')
        with self.assertRaisesRegex(FloatingPointError, 'escalas de tiempo y ganancia'):
            control.analog_response(h, 1., 10)

    def test_second_order_preserves_scale_or_rejects_lost_coefficients(self):
        for rate in (1e-100, 1., 1e100):
            h = control.second_order(rate, 1.)
            y = control.analog_response(h, 10/rate, 101)
            self.assertAlmostEqual(y.values[-1].real, 1-11*np.exp(-10), places=12)
        self.assertAlmostEqual(control.second_order(.25, 1e308).a[1].real, 5e307)
        for args in ((1e-200, 1), (1e200, 1), (1e-100, 1, 1e-200), (1e-100, 1e-300)):
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, 'segundo orden'):
                control.second_order(*args)
