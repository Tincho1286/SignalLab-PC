"""Independent time and frequency references for analog-to-digital mapping."""
from math import comb, factorial
from threading import Event
from unittest import TestCase

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from signallab_pc import jobs
from signallab_pc.course_tools import convert_system, frequency_mapping
from signallab_pc.filters import Transfer
from signallab_pc.transfer_plane import convergence


def convert(num, den, period, method='impulse'):
    analog = Transfer(num, den, 'analog')
    return convert_system(analog, period, method)['systems'][0]


class ReconstructedImpulse(TestCase):
    def test_strong_damping_preserves_rotation_and_nonzero_radius(self):
        s = 1j*np.array([0., 10., 40.])
        for angle in (0., np.pi/2, np.pi):
            radius = np.exp(-40.)
            den = {0.: [1, -radius], np.pi/2: [1, 0, radius**2], np.pi: [1, radius]}[angle]
            candidates = convert_system(Transfer([1], den), 1., 'impulse_inverse')['systems']
            for k, candidate in enumerate(candidates):
                # exp(-40t) cos((angle + 2 pi k)t) agrees at every integer.
                expected = (s+40)/((s+40)**2+(angle+2*np.pi*k)**2)
                assert_allclose(candidate.response(s.imag), expected, rtol=2e-13)

    def test_units_do_not_merge_distinct_analog_poles(self):
        for period in (.25, 1e5):
            # Geometric sequences .5^n + .25^n
            h = Transfer([2, -.75], [1, -.75, .125])
            analog = convert_system(h, period, 'impulse_inverse')['systems'][0]
            w = np.array([0., .5, 1.])
            expected = sum(1/(1j*w+np.log(k)) for k in (2., 4.))
            assert_allclose(analog.response(w/period), expected, rtol=2e-13)

    def test_mapping_report_only_shows_branches_when_used(self):
        for method in ('bilinear', 'impulse'):
            for direction in ('to_analog', 'to_digital', 'period'):
                report = frequency_mapping(1., 2., .5, method, direction, 3)['report']
                self.assertEqual('Rama k: 3' in report, method=='impulse' and direction!='to_digital')


class SampledImpulse(TestCase):
    def test_small_gains_and_low_rates_do_not_vanish(self):
        n = np.arange(80)
        for gain in (1e-180, 1e-25, 1., -1e25, 1e180):
            with self.subTest(gain=gain):
                h = convert([gain], [1, 2, 1], .2)
                expected = gain*.04*n*np.exp(-.2*n)
                assert_allclose(h.excitation_response(len(n)).values, expected, atol=0., rtol=2e-13)
                self.assertEqual(h.b[0], 0)
                self.assertEqual(h.sample_period_s, .2)
        for rate in (1e-6, 1., 1e6):
            den = [comb(8,k)*rate**k for k in range(9)]
            h = convert([rate**8], den, .5/rate)
            expected = .5*np.exp(-.5*n)*(.5*n)**7/factorial(7)
            assert_allclose(h.excitation_response(len(n)).values, expected, atol=2e-12, rtol=0)

    def test_distinct_modes_and_zeros_agree_with_partial_fractions(self):
        # 2/(s+1) - 3/(s+4) + 1/(s+6) has no jump at t=0.
        den = [1, 11, 34, 24]
        for t in (.125, .7, 2.):
            h = convert([4, 34], den, t)
            n = np.arange(32)
            expected = t*(2*np.exp(-n*t)-3*np.exp(-4*n*t)+np.exp(-6*n*t))
            assert_allclose(h.excitation_response(len(n)).values, expected, atol=1e-14, rtol=2e-12)
            self.assertEqual(h.b[0], 0)
            self.assertEqual(len(h.b), 3)

    def test_oscillatory_modes_preserve_phase_and_right_limit(self):
        for t in (.01, .5, 2.):
            h = convert([1, 7], [1, 2, 10], t)
            u = t*np.arange(60)
            expected = t*np.exp(-u)*(np.cos(3*u)+2*np.sin(3*u))
            assert_allclose(h.excitation_response(len(u)).values, expected, atol=1e-13, rtol=1e-12)
            self.assertEqual(h.b[0], t)

    def test_stable_repeated_poles_survive_sampling_and_round_trip(self):
        a = [comb(8,k) for k in range(9)]
        n = np.arange(3000)
        w = np.linspace(0., .05, 21)
        for method in ('bilinear','impulse'):
            with self.subTest(method=method):
                h = convert([1], a, .01, method)
                self.assertIsNotNone(h.sos)
                restored = Transfer.from_document(h.to_document())
                pole = np.exp(-.01) if method=='impulse' else 1.99/2.01
                assert_allclose(restored.poles_zeros()[1], np.full(8, pole), atol=2e-15, rtol=0)
                self.assertAlmostEqual(restored.response(0.).real, 1., places=11)
                self.assertAlmostEqual(restored.excitation_response(len(n),'step').values[-1].real,
                                       1., delta=1e-6)
                if method=='bilinear':
                    expected = (1+200j*np.tan(w/2))**-8
                    assert_allclose(restored.response(w), expected, atol=3e-13, rtol=3e-12)
                else:
                    self.assertTrue(convergence(restored)['unit'])
                    expected = .01*np.exp(-.01*n)*(.01*n)**7/factorial(7)
                    assert_allclose(restored.excitation_response(len(n)).values, expected,
                                    atol=1e-15, rtol=2e-12)

    def test_high_order_cascade_and_integrator(self):
        m = 33
        n = np.arange(96, dtype=float)
        h = convert([1], [comb(m,k) for k in range(m+1)], 1.)
        expected = np.exp(-n)*n**(m-1)/float(factorial(m-1))
        assert_allclose(h.excitation_response(len(n)).values, expected, rtol=1e-10, atol=1e-14)
        integrator = convert([1], [1,0,0], .125)
        assert_array_equal(integrator.excitation_response(12).values, np.arange(12)/64)

    def test_conjugate_pairs_do_not_create_cancelling_origin_markers(self):
        # H(s) = 1/((s+1)^2 + 2)^2. Each pair survives twice.
        for method in ('impulse', 'bilinear'):
            h = convert([1], [1,4,10,12,9], .1, method)
            zeros, poles = h.poles_zeros()
            self.assertEqual(len(poles), 4)
            self.assertEqual(len(zeros), 3 if method=='impulse' else 4)
            self.assertEqual(np.count_nonzero(zeros == 0), 1 if method=='impulse' else 0)
            p = -1+1j*np.sqrt(2)
            target = np.exp(p*.1) if method=='impulse' else (2+.1*p)/(2-.1*p)
            assert_allclose(np.sort_complex(poles), [target.conjugate()]*2+[target]*2, atol=2e-15)
            if method=='impulse':
                t = np.arange(80)*.1
                w = np.sqrt(2)
                expected = .1*np.exp(-t)*(np.sin(w*t)-w*t*np.cos(w*t))/(2*w**3)
                assert_allclose(h.excitation_response(80).values, expected, atol=2e-15)
            else:
                assert_array_equal(zeros, -1)

    def test_unrepresentable_poles_and_cancellation(self):
        for method in ('bilinear', 'impulse'):
            with self.assertRaisesRegex(ValueError, 'círculo unitario'):
                convert([1], [1,1], 1e-30, method)
        with self.assertRaisesRegex(ValueError, 'rango'):
            convert([1], [1, 1000], 1.)
        cancel = Event()
        cancel.set()
        jobs.bind(cancel, None)
        try:
            with self.assertRaises(jobs.OperationCancelled):
                convert([1], [1,3,2], .1)
        finally:
            jobs.clear()
        h = convert([1], [1,3,2], .1)
        self.assertAlmostEqual(h.b[1].real, .1*(np.exp(-.1)-np.exp(-.2)))
