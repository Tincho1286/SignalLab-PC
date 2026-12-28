"""Continuous inverse Fourier oracles from individual line areas."""
import unittest

import numpy as np
import sympy as sp

from signallab_pc.impulse_pairs import fourier_pairs
from signallab_pc.periodic_signals import ImpulseTrain
from signallab_pc.symbolic import T, W, execute, parse


class FourierLineBands(unittest.TestCase):
    def test_weighted_comb_support_and_uncertain_geometry(self):
        from signallab_pc.periodic_comb_inverse import inverse_weighted_comb
        train=ImpulseTrain(W,2)
        for term in (sp.sin(W),train*ImpulseTrain(W-1,2),sp.exp(-W**2)*ImpulseTrain(W,sp.Symbol('P',positive=True)),
                     sp.Piecewise((1,W<0))*train,sp.Piecewise((1,W<0),(2,True))*train):
            with self.subTest(term=term):
                self.assertIsNone(inverse_weighted_comb(term,W,T))
        zero_band=sp.Piecewise((5,sp.Eq(W,0)),(0,True))
        with self.assertRaisesRegex(ValueError,'discontinuo'):
            inverse_weighted_comb(zero_band*train,W,T)
        weight=sp.Piecewise((3,sp.Eq(W,0)),(sp.sin(W)/W,True))
        with self.assertRaisesRegex(ValueError,'límite'):
            inverse_weighted_comb(weight*train,W,T)
        # A delayed pair of impulses with a carrier halfway between the comb lines.
        shifted=ImpulseTrain(W-1,2)
        value=inverse_weighted_comb((2+sp.exp(-sp.I*W/3))*shifted,W,T)
        expected=sp.exp(sp.I*T)*ImpulseTrain(T,sp.pi)+sp.exp(sp.I*(T-sp.Rational(1,3)))*ImpulseTrain(T-sp.Rational(1,3),sp.pi)/2
        self.assertEqual(sp.simplify(value-expected),0)

    def test_principal_half_train_rejects_overlapping_or_noncompact_cycles(self):
        from signallab_pc.periodic_comb_inverse import inverse_principal_spectrum
        from signallab_pc.periodic_signals import PVCot
        right=(1-sp.I*PVCot(W,sp.pi))/2+ImpulseTrain(W,2)
        for weight in (sp.exp(-W**2),sp.sin(2*W)/W,sp.Piecewise((1,W<0),(0,True))):
            with self.subTest(weight=weight):
                self.assertIsNone(inverse_principal_spectrum(right*weight,W,T))
        regular=sp.sin(W)/W
        actual,remainder=inverse_principal_spectrum(regular*right,W,T)
        self.assertEqual(remainder,0)
        for point,expected in ((-2,0),(0,sp.S.Half),(1,sp.Rational(1,4)),(2,0),(sp.pi,sp.S.Half)):
            self.assertEqual(sp.simplify(actual.subs(T,point)),expected)
        extra=sp.exp(-W**2)
        result,remainder=inverse_principal_spectrum(regular*right+extra,W,T)
        self.assertEqual(remainder,extra)
        self.assertEqual(sp.simplify(result-actual),0)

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

    def test_carrier_on_nonreference_line_and_explicit_limit(self):
        for weight in ('sin(w-2)/(w-2)', 'where(Eq(w,2),1,sin(w-2)/(w-2))'):
            actual = self.inverse(weight+'*ImpulseTrain(w,2)')
            # A unit half-width rectangular pulse has spectrum 2 sin(w)/w.
            # Sampling that spectrum every 2 rad/s divides the height by two.
            for k in (-2,0,1):
                for offset,height in ((0,sp.Rational(1,4)),(-1,sp.Rational(1,8)),
                                      (1,sp.Rational(1,8)),(sp.Rational(3,2),0)):
                    point = k*sp.pi+offset
                    with self.subTest(weight=weight, t=point):
                        self.assertEqual(sp.simplify(actual.subs(T,point)-height*sp.exp(2*sp.I*point)),0)
        with self.assertRaisesRegex(ValueError,'difiere del límite'):
            self.inverse('where(Eq(w,2),4,sin(w-2)/(w-2))*ImpulseTrain(w,2)')

    def test_missing_carrier_line_has_no_point_mass(self):
        actual = self.inverse('where(Eq(w,1),9,sin(w-1)/(w-1))*ImpulseTrain(w,2)')
        for k in (-1,0,1,2):
            # The comb, not the carrier, determines the period of the result.
            point = k*sp.pi+sp.Rational(1,3)
            self.assertEqual(sp.simplify(actual.subs(T,point)-sp.exp(sp.I/3)/4),0)

    def test_shifted_sinc_squared_with_overlapping_images_against_fourier_sum(self):
        # Compare the closed form with a direct sum of the actual spectral
        # masses. Samples occur off the discontinuities of the underlying box.
        times = np.array([-6.2,-3.8,-2.4,-1.6,-.65,.3,1.3,1.8,3.4,5.5])
        for carrier,scale,offset in ((1,1,0),(-2,2,1),(3,-2,1)):
            with self.subTest(carrier=carrier,scale=scale):
                weight = f'(sin(w-({carrier}))/(w-({carrier})))^2'
                actual = self.inverse(f'{weight}*ImpulseTrain({scale}*w-({offset}),{2*abs(scale)})')
                lines = offset/scale+2*np.arange(-8000,8001)
                masses = np.sinc((lines-carrier)/np.pi)**2/abs(scale)
                expected = np.exp(1j*np.outer(times,lines))@masses/(2*np.pi)
                sampled = sp.lambdify(T,actual,'numpy')(times)
                np.testing.assert_allclose(sampled,expected,rtol=0,atol=2e-7)

    def test_modulated_half_train_keeps_pole_sign_and_dirac_area(self):
        for source in ('(1-i*PVCot(w-1,pi))/2+ImpulseTrain(w-1,2)',
                       '(1+i*PVCot(2-2*w,pi/2))/2+2*ImpulseTrain(2*w-6,4)'):
            with self.subTest(source=source):
                actual = self.inverse(source)
                self.assertEqual(actual.atoms(ImpulseTrain), {ImpulseTrain(T,sp.pi)})
                amplitudes = actual.xreplace({ImpulseTrain(T,sp.pi):sp.S.One})
                for k in range(-4,5):
                    self.assertEqual(amplitudes.subs(T,k*sp.pi), (-1)**k if k>=0 else 0)

    def test_half_pulses_distinguish_cycle_phase_from_intrapulse_phase(self):
        for direction,origin,carrier in ((1,0,1),(-1,1,0),(1,1,1)):
            kernel = f'((1-({direction})*i*PVCot(w-{origin},pi))/2+ImpulseTrain(w-{origin},2))'
            actual = self.inverse(f'sin(w-{carrier})/(w-{carrier})*{kernel}')
            for k in range(-2,3):
                for offset in (-1,0,sp.Rational(1,2),1,sp.Rational(3,2)):
                    height = 0 if k*direction<0 or abs(offset)>1 else sp.Rational(1,4 if abs(offset)==1 else 2)
                    expected = height*sp.exp(sp.I*(origin*k*sp.pi+carrier*offset))
                    with self.subTest(direction=direction,origin=origin,carrier=carrier,k=k,offset=offset):
                        self.assertEqual(sp.simplify(actual.subs(T,k*sp.pi+offset)-expected),0)

    def test_unsupported_products_and_non_affine_poles_are_not_reinterpreted(self):
        for spectrum in ('PVCot(w^2,pi)', 'PVCot(w,pi)*ImpulseTrain(w,2)',
                         'PVCot(w,pi)*PVCot(w-1,pi)', 'PVCot(w,pi)^2'):
            with self.subTest(spectrum=spectrum), self.assertRaisesRegex(ValueError,'valor principal'):
                self.inverse(spectrum)

    def test_isolated_point_between_principal_poles_does_not_change_a_cycle(self):
        weight = 'where(Eq(w,1),9,sin(w-1)/(w-1))'
        actual = self.inverse(weight+'*((1-i*PVCot(w,pi))/2+ImpulseTrain(w,2))')
        for point,expected in ((-sp.pi,0), (0,sp.S.Half), (sp.pi,sp.S.Half)):
            self.assertEqual(sp.simplify(actual.subs(T,point)),expected)
        with self.assertRaisesRegex(ValueError,'difiere del límite'):
            self.inverse(weight+'*((1-i*PVCot(w-1,pi))/2+ImpulseTrain(w-1,2))')

    def test_isolated_values_may_be_discarded_only_for_ordinary_integrals(self):
        gate = 'where(Eq(w,2),9,0)'
        self.assertEqual(self.inverse(gate),0)
        self.assertEqual(self.inverse(gate+'*ImpulseTrain(w-1,2)'),0)
        for line in ('Dirac(w-2)','ImpulseTrain(w,2)'):
            for operation in ('inverse_fourier_angular','inverse_dtft_expression'):
                with self.subTest(line=line,operation=operation),self.assertRaisesRegex(ValueError,'discontinuo'):
                    execute(dict(operation=operation,expression=gate+'*'+line))

    def test_finite_modulated_pulse_added_to_a_right_tail(self):
        actual = self.inverse('sin(w-1)/(w-1)+(1-i*PVCot(w-1,pi))/2+ImpulseTrain(w-1,2)')
        continuous = actual.xreplace({ImpulseTrain(T,sp.pi):sp.S.Zero})
        for point,height in ((-2,0),(-1,sp.Rational(1,4)),(0,sp.S.Half),(1,sp.Rational(1,4)),(2,0)):
            self.assertEqual(sp.simplify(continuous.subs(T,point)-height*sp.exp(sp.I*point)),0)

    def test_noncompact_or_singular_envelopes_are_not_converted_to_pulses(self):
        train = ImpulseTrain(W,2)
        for weight in (1/W,1/(W-1),1/(W-sp.I),1/(W**2+1),sp.exp(W),sp.exp(W**2)/W,
                       W,sp.sin(W)/(W-1),1/(W-1)+1/(W+1)):
            with self.subTest(weight=weight):
                self.assertEqual(fourier_pairs(weight*train,W,T,inverse=True),(0,weight*train))
