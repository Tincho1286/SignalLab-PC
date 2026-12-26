"""Check new report expressions at the numerical entry points."""

from unittest import TestCase

import numpy as np

from signallab_pc import fourier
from signallab_pc.dsp_application import PSDRequest, estimate_psd
from signallab_pc.dsp_extensions import analytic_signal, block_convolution
from signallab_pc.finite_formula import sections, stored
from signallab_pc.model import Signal
from signallab_pc.sampled_formulas import bilinear_cell, linear_record
from signallab_pc.statistical_spectra import advanced_density
from signallab_pc.symbolic import parse
from test_result_formula_correlation import cas_model


class ComputedFormulaTests(TestCase):
    def assert_matches_bins(self, signal):
        expression, variable = cas_model(stored(signal))
        for coordinate, expected in zip(signal.axis,signal.values,strict=True):
            actual = complex(expression.subs(variable,coordinate))
            self.assertAlmostEqual(actual,expected,places=10)

    def test_continuous_fourier_expansion_and_energy_density_are_evaluable(self):
        signal = Signal([1,2-1j,0],-.2,.1,'s',domain='continuous')
        spectrum = fourier.ctft(signal,-3.,3.,5)
        self.assert_matches_bins(spectrum)
        self.assert_matches_bins(fourier.energy_density(spectrum))

    def test_windowed_periodogram_sum_matches_two_and_one_sided_results(self):
        signal = Signal([1,2,3,4,-1,2])
        for sidedness in ('two-sided','one-sided'):
            request = PSDRequest(signal,6.,method='welch',segment=4,overlap=2,
                                 window='boxcar',remove_mean=True,sidedness=sidedness)
            self.assert_matches_bins(estimate_psd(request))

    def test_removing_a_large_offset_preserves_the_power_and_the_exported_formula(self):
        for base in (1e15, 1e16, complex(1e16, -1e16)):
            with self.subTest(base=base):
                offset = 2 if isinstance(base, float) else 2+2j
                signal = Signal([base, base+offset, base-offset, base],
                                metadata={'sample_rate_hz': 4, 'amplitude_units': 'mV'})
                result = estimate_psd(PSDRequest(signal, method='periodogram', window='boxcar',
                                                 remove_mean=True))
                # The two nonzero centered samples are +a and -a. Their DFT
                # has squared magnitudes 4|a|², 2|a|², 0, 2|a|² in centered order.
                expected = np.array([4, 2, 0, 2])*abs(offset)**2/16
                np.testing.assert_allclose(result.values, expected, rtol=1e-14)
                self.assertEqual(result.metadata['density_units'], 'mV²/Hz')
                self.assert_matches_bins(result)

        constant = Signal([1e308]*4)
        result = fourier.spectral_density(constant, 4, method='periodogram', window='boxcar',
                                          remove_mean=True)
        np.testing.assert_array_equal(result.values, np.zeros(4))
        self.assertEqual(complex(parse(stored(result)['source'])), 0)

    def test_advanced_psd_formulas_are_evaluable_with_the_actual_coefficients(self):
        signal = Signal([2, 1, -4, 3, 0, 1, -2], metadata={'sample_rate_hz': 12})
        for method, options in (
            ('blackman_tukey', {'max_lag': 2, 'remove_mean': True}),
            ('multitaper', {'bandwidth': 1.5, 'tapers': 2}),
            ('ar', {'order': 1}),
        ):
            with self.subTest(method=method):
                self.assert_matches_bins(advanced_density(signal, method=method, nfft=8, **options))

    def test_large_advanced_psds_report_the_sum_without_truncating_the_estimate(self):
        samples = np.random.default_rng(13).standard_normal(300)
        signal = Signal(samples, metadata={'sample_rate_hz': 600})
        lag_density = advanced_density(signal, method='blackman_tukey', max_lag=140)
        model = stored(lag_density)
        self.assertIsNone(model['source'])
        self.assertEqual(model['terms'], 281)
        self.assertIn('(m,-140,140)', model['display'])
        self.assertAlmostEqual(float(lag_density.values.real.sum() * lag_density.step), np.mean(samples**2))

        multitaper = advanced_density(signal, method='multitaper', bandwidth=0.5, tapers=1)
        model = stored(multitaper)
        self.assertIsNone(model['source'])
        self.assertIn('(m,0,299)', model['display'])
        self.assertAlmostEqual(float(multitaper.values.real.sum() * multitaper.step),
                               self._single_taper_power(samples))

    def test_one_sided_advanced_psd_defines_its_bilateral_estimator_in_the_report(self):
        signal = Signal([2, 1, -4, 3, 0, 1, -2], metadata={'sample_rate_hz': 12})
        result = estimate_psd(PSDRequest(signal, method='blackman_tukey', maximum_lag=3,
                                         nfft=8, sidedness='one-sided'))
        self.assert_matches_bins(result)
        formulas = sections(result)[0].formulas
        self.assertIn('P_b(f)', formulas[0].expression)
        self.assertIn('P_b(f) = re(Sum(c[m]', formulas[1].expression)

    @staticmethod
    def _single_taper_power(samples):
        difference = np.subtract.outer(np.arange(len(samples)), np.arange(len(samples)))
        normalized_bandwidth = 1 / len(samples)
        _, vectors = np.linalg.eigh(np.sinc(normalized_bandwidth * difference))
        return float(np.dot(samples**2, vectors[:, -1]**2))

    def test_block_convolution_and_hilbert_return_their_calculated_sequences(self):
        left = Signal([1,2],-2)
        right = Signal([1,-1],3)
        self.assert_matches_bins(block_convolution(left,right,1,'ols'))
        Hilbert = analytic_signal(Signal([1,0,-1,0]))[1]
        self.assert_matches_bins(Hilbert)

    def test_interpolants_match_independent_linear_and_bilinear_fields(self):
        line = parse(linear_record([0.,.5,2.],[0.,1.,4.],variable='t'))
        t, = line.free_symbols
        self.assertAlmostEqual(float(line.subs(t,1.5)),3.)
        cell = bilinear_cell([0.,1.],[0.,2.],np.array([[0.,1.],[2.,5.]]),column=0,row=0,variable='y')
        field, _ = cas_model(dict(source=cell,variable='mixed',scope='Celda de interpolación'))
        symbols = {symbol.name:symbol for symbol in field.free_symbols}
        self.assertAlmostEqual(float(field.subs({symbols['x']:.5,symbols['y']:1.})),2.)
