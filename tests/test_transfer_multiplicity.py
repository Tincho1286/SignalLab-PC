"""Repeated roots must not manufacture stability changes or new ROCs."""
from math import comb, exp, factorial
from threading import Event
from unittest import TestCase

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from signallab_pc import jobs
from signallab_pc.filters import Transfer
from signallab_pc.phase_adjustment import factor_phase, linear_phase
from signallab_pc.phase_compensation import design_compensator
from signallab_pc.root_locus import study
from signallab_pc.temporal_analysis import suggest_window
from signallab_pc.transfer_plane import convergence, plane_poles


def repeated(root, order):
    return [comb(order, i)*(-root)**i for i in range(order+1)]


class TransferMultiplicity(TestCase):
    def test_repeated_root_does_not_generate_an_annular_roc(self):
        for radius, order in ((.5, 8), (1023/1024, 5), (2, 7)):
            with self.subTest(radius=radius):
                h = Transfer([1], repeated(radius, order), roc={'mode':'right'})
                assert_array_equal(h.poles_zeros()[1], np.full(order, radius))
                info = convergence(h)
                self.assertEqual(info['inner'], radius)
                self.assertEqual(info['unit'], radius < 1)
                self.assertEqual(h.causal_pole_stability().startswith('Estable'), radius < 1)
                self.assertEqual(factor_phase(h)['phase_adjustment']['strict'], radius < 1)
                h.roc = {'mode':'radius', 'radius':radius}
                with self.assertRaisesRegex(ValueError, 'polo'):
                    convergence(h)

    def test_complex_factors_preserve_zeros_poles_and_exact_cancellation(self):
        c = .5 + .25j
        h = Transfer(repeated(c, 3), repeated(c, 6), roc={'mode':'right'})
        zeros, poles = h.poles_zeros()
        # Clearing negative powers adds three genuine zeros at z=0.
        assert_array_equal(zeros, [c]*3 + [0]*3)
        assert_array_equal(poles, np.full(6, c))
        assert_array_equal(convergence(h)['poles'], np.full(3, c))
        delayed = Transfer([0, 0, 1], [1])
        assert_array_equal(delayed.poles_zeros()[1], [0, 0])
        assert_array_equal(Transfer([0], [1]).poles_zeros()[0], [])

    def test_real_strip_and_locus_start_at_the_repeated_pole(self):
        h = Transfer([1], repeated(-1., 12), 'analog', roc={'mode':'right'})
        self.assertEqual(convergence(h)['inner'], -1)
        t = suggest_window(h)['duration']
        self.assertAlmostEqual(exp(-t)*sum(t**k/factorial(k) for k in range(12)), .001, places=14)
        h.roc = {'mode':'line', 'sigma':-1}
        with self.assertRaisesRegex(ValueError, 'polo'):
            convergence(h)
        locus = study(Transfer([1], repeated(-2., 4), 'analog'), 0, 1, 11)
        assert_array_equal(locus.poles[0], [-2]*4)
        assert_allclose((locus.poles[-1]+2)**4, -1, atol=1e-12)

    def test_repeated_oscillators_exclude_the_fourier_boundary(self):
        for domain in ('analog', 'digital'):
            h = Transfer([1], [1, 0, 3, 0, 3, 0, 1], domain, roc={'mode':'right'})
            assert_array_equal(np.sort_complex(plane_poles(h)), [-1j]*3 + [1j]*3)
            self.assertTrue(convergence(h)['boundary'])
            self.assertFalse(convergence(h)['unit'])
            self.assertFalse(suggest_window(h)['stable'])
            h.roc = {'mode':'radius','radius':1} if domain=='digital' else {'mode':'line','sigma':0}
            with self.assertRaisesRegex(ValueError, 'polo'):
                convergence(h)

    def test_tiny_radius_error_does_not_certify_a_stable_oscillator(self):
        # (z²+z/2+1)³ has conjugate poles whose product is exactly one.
        h = Transfer([1], [1, 1.5, 3.75, 3.125, 3.75, 1.5, 1], roc={'mode':'right'})
        self.assertTrue(convergence(h)['boundary'])
        self.assertFalse(h.causal_pole_stability().startswith('Estable'))
        self.assertFalse(factor_phase(h)['phase_adjustment']['strict'])
        with self.assertRaisesRegex(ValueError, 'círculo'):
            linear_phase(h)
        with self.assertRaisesRegex(ValueError, 'polos'):
            design_compensator(h, 0, 1, 5, 2)
        window = suggest_window(h)
        self.assertFalse(window['stable'])
        self.assertLess(window['count'], 100)

    def test_distinct_roots_are_not_clustered_even_when_modular_images_coincide(self):
        for a, b in ((.5, .5 + 2**-20), (1, 1+65537*257)):
            h = Transfer([1], [1, -(a+b), a*b])
            assert_allclose(np.sort_complex(plane_poles(h)), [a, b], rtol=1e-10)
            h.roc = {'mode':'radius', 'radius':(a+b)/2}
            self.assertLess(convergence(h)['inner'], convergence(h)['outer'])

    def test_cancellation_does_not_poison_subsequent_analysis(self):
        h = Transfer([1], repeated(-.25, 9))
        stop = Event()
        stop.set()
        jobs.bind(stop, None)
        try:
            with self.assertRaises(jobs.OperationCancelled):
                h.poles_zeros()
        finally:
            jobs.clear()
        assert_array_equal(plane_poles(h), [-.25]*9)
