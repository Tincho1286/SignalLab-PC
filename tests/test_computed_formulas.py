"""Check new report expressions at the numerical entry points."""

from unittest import TestCase

import numpy as np

from signallab_pc import fourier
from signallab_pc.dsp_application import PSDRequest, estimate_psd
from signallab_pc.dsp_extensions import analytic_signal, block_convolution
from signallab_pc.finite_formula import stored
from signallab_pc.model import Signal
from signallab_pc.sampled_formulas import bilinear_cell, linear_record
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
