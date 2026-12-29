"""Independent finite-record and symbolic checks for the RC2 spectral tools."""
import unittest

import numpy as np
import sympy as sp
from numpy.testing import assert_allclose

from signallab_pc import difference_equations, inverse_dtft_algebra, stft_tools
from signallab_pc.cas_engine import encode
from signallab_pc.model import Signal
from signallab_pc.signal_transformations import transform_definition, transform_signal
from signallab_pc.symbolic import N, T, parse


class SpectralInputBoundaries(unittest.TestCase):
    def test_stft_rejects_invalid_analysis_geometry(self):
        signal = Signal([1, 2, 3, 4])
        defaults = dict(length=4, overlap=2, nfft=4, window='boxcar')
        for change, message in (
            (dict(length=5), 'entrada'), (dict(overlap=4), 'solapamiento'),
            (dict(nfft=3), 'FFT'), (dict(boundary='wrap'), 'extremos'),
            (dict(window='invalid'), 'Ventana'), (dict(beta=-1), 'finito'),
            (dict(beta=np.nan), 'finito'),
        ):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                stft_tools.analyze(signal, **(defaults | change))
        descending = Signal([1, 2, 3, 4], 1., -.25, 's', domain='continuous')
        with self.assertRaisesRegex(ValueError, 'positivo'):
            stft_tools.analyze(descending, **defaults)

    def test_window_gain_density_and_inverse_match_direct_sum(self):
        source = Signal([1, 1j, -1, -1j], -2)
        result = stft_tools.analyze(source, 4, 0, 8, 'boxcar')
        omega = np.arange(-4, 4)*np.pi/4
        expected = np.exp(-1j*np.outer(omega, np.arange(4))) @ source.values / 4
        amplitude, _, _ = stft_tools.map_values(result, 'amplitude')
        density, _, _ = stft_tools.map_values(result, 'density')
        assert_allclose(amplitude[:, 0], abs(expected), atol=1e-14)
        assert_allclose(density[:, 0], abs(expected)**2 * 4/(2*np.pi), atol=1e-14)
        self.assertAlmostEqual(float(density.sum())*np.pi/4, 1.)
        assert_allclose(stft_tools.synthesize(result).values, source.values, atol=1e-14)
        for method in (stft_tools.frame_signals, stft_tools.spectrum):
            with self.assertRaisesRegex(ValueError, 'ventana'):
                method(result, 1)
        with self.assertRaisesRegex(ValueError, 'fase'):
            stft_tools.spectrum(result, 0, phase='unknown')
        for options in (dict(dynamic_range=0), dict(dynamic_range=np.inf), dict(scale='unknown')):
            with self.assertRaises(ValueError):
                stft_tools.map_values(result, **options)
        for broken in (result['values'][:-1], np.full_like(result['values'], np.nan)):
            with self.assertRaisesRegex(ValueError, 'matriz STFT'):
                stft_tools.synthesize(dict(result, values=broken))

    def test_inverse_dtft_checks_period_variables_and_sample_support(self):
        inverse = inverse_dtft_algebra.inverse_expression
        sample = inverse_dtft_algebra.sample_expression
        for request in (dict(expression='1', period_origin='I'), dict(expression='n'),
                        dict(expression='z'), dict(expression='1', period_origin='w')):
            with self.subTest(request=request), self.assertRaises(ValueError):
                inverse(request)
        for start, count in ((True, 3), (0, False), (.5, 1), (2**53, 2), (0, 0)):
            with self.assertRaises(ValueError):
                sample(dict(start=start, count=count, expression='1'))
        for solution in (dict(evaluated=False),
                         dict(evaluated=True, cas_encoded=encode(sp.Symbol('a')*N)),
                         dict(evaluated=True, cas_encoded=encode(sp.DiracDelta(N)))):
            with self.assertRaises(ValueError):
                sample(dict(start=-1, count=3, solved=solution))
        result = sample(dict(start=-1, count=4, expression='exp(-I*w)'))
        self.assertEqual(result['origin'], -1)
        assert_allclose(result['samples'], [[0, 0], [0, 0], [1, 0], [0, 0]], atol=1e-13)

    def test_time_transforms_preserve_values_on_the_new_coordinates(self):
        for signal in (Signal([1, 2, 3], -1),
                       Signal([1, 2, 3], -.5, .5, 's', domain='continuous')):
            shifted = transform_signal(signal, 'shift', delay=2)
            assert_allclose(shifted.axis, signal.axis + 2)
            reverse = transform_signal(signal, 'reverse')
            assert_allclose(reverse.axis, -signal.axis[::-1])
            assert_allclose(reverse.values, [3, 2, 1])
            scaled = transform_signal(signal, 'scale', amplitude=2j, offset=1)
            assert_allclose(scaled.values, [1+2j, 1+4j, 1+6j])
            even, odd = transform_signal(signal, 'parity')
            assert_allclose(even.values, [2, 2, 2])
            assert_allclose(odd.values, [-1, 0, 1])
        with self.assertRaises(ValueError):
            transform_signal(Signal([1]), 'affine')
        with self.assertRaises(ValueError):
            transform_signal(Signal([1], units='s', domain='continuous'), 'parity')
        with self.assertRaises(ValueError):
            transform_signal(Signal([1, 2], units='Hz', domain='frequency'), 'shift')

    def test_affine_formula_matches_reflected_record_and_exact_parameter(self):
        signal = Signal([0, 1, 2], 0., 1., 's', domain='continuous')
        settings = dict(amplitude=1/3, delay=1, time_scale=-2, offset=2)
        transformed = transform_signal(signal, 'affine', **settings)
        self.assertIs(transform_definition(signal, transformed, 'affine', **settings), transformed)
        defined = signal.copy_with(expression='t', metadata={'full_axis_definition': 't'})
        result = transform_definition(defined, transformed, 'affine', **settings,
                                      parameter_sources={'amplitude': '1/3', 'delay': 't'})
        self.assertEqual(sp.simplify(parse(result.full_definition) - (2-2*(T-1)/3)), 0)
        assert_allclose(result.axis, [0, .5, 1])
        assert_allclose(result.values, [8/3, 7/3, 2])
        even, odd = transform_signal(defined, 'parity')
        assert_allclose(even.values, 0.)
        assert_allclose(odd.values, [-2, -1, 0, 1, 2])

    def test_recurrence_requires_resolved_data_and_preserves_initial_state(self):
        request = dict(coefficients=['1', '-1/2'], expression='1', start=-2, count=4,
                       initial=['4'], rest=False)
        result = difference_equations.numerical(request)
        self.assertEqual(result['origin'], -2)
        assert_allclose(result['numeric_samples'], [[3, 0], [2.5, 0], [2.25, 0], [2.125, 0]])
        for changed in (dict(input_conditions=['a>0']), dict(initial=['n']), dict(initial=['w']),
                        dict(coefficients=['t', '1']), dict(coefficients=['1', 'n'])):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                difference_equations.numerical(request | changed)
