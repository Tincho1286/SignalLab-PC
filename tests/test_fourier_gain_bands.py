"""Independent quadrature for amplitude-shaped Fourier filters."""

import unittest

import numpy as np
import sympy as sp

from signallab_pc.cas_engine import restore
from signallab_pc.fourier_bands import discrete_band_energy, frequency_definition, inverse_bands
from signallab_pc.symbolic import N, T, W, execute, parse


class FourierGainBands(unittest.TestCase):
    def test_frequency_definition_distinguishes_a_partial_view_from_a_periodic_system(self):
        for variable in ('n', 's', 'z', 't'):
            with self.subTest(variable=variable), self.assertRaisesRegex(ValueError, 'usa w'):
                frequency_definition(dict(domain='discrete', expression='w+'+variable))
        response = '1/(1-exp(-i*w)/2)'
        partial = frequency_definition(dict(domain='discrete', expression=response, canonical_period=False))
        self.assertIsNone(partial['inverse'])
        recovered = frequency_definition(dict(domain='discrete', expression=response, canonical_period=False,
                                              period_origin='0'))
        inverse = restore(recovered['inverse']['cas_encoded'])
        for index in range(-3, 5):
            self.assertEqual(inverse.subs(N, index), sp.S.Half**index if index >= 0 else 0)
        high_order = frequency_definition(dict(domain='discrete', expression='1/(1-exp(-7*i*w)/2)'))
        self.assertIsNone(high_order['inverse'])
        exact = restore(high_order['definition']['cas_encoded'])
        self.assertEqual(sp.simplify(exact.subs(W, 2*sp.pi)-2), 0)
        asymmetrical = frequency_definition(dict(domain='continuous', expression='where(w>0,1,0)'))
        self.assertIsNone(asymmetrical['inverse'])
        self.assertEqual(asymmetrical['definition']['frequency_units'], 'rad/s')

    def test_modular_bands_reject_unsupported_coordinates_without_inventing_energy(self):
        for expression in ('where(Mod(w,a)<1,1,0)', 'where(Mod(w^2,2*pi)<1,1,0)',
                           'where(Mod(w,2*pi)<a,1,0)', 'where(Mod(300*w,2*pi)<1,1,0)'):
            with self.subTest(expression=expression):
                value = parse(expression)
                self.assertIsNone(discrete_band_energy(value, W))
                self.assertIsNone(inverse_bands(value, W, N, discrete=True))
        # Point values have zero measure, but an impulse on the same point does not.
        isolated = sp.Piecewise((3, sp.Eq(W, 0)), (0, True))
        self.assertEqual(discrete_band_energy(isolated, W), 0)
        self.assertEqual(inverse_bands(isolated, W, N, discrete=True), 0)
        self.assertIsNone(discrete_band_energy(isolated + sp.DiracDelta(W), W))
        self.assertIsNone(inverse_bands(isolated + sp.DiracDelta(W), W, N, discrete=True))

    def test_folded_negative_slope_and_non_affine_guards_match_exact_fourier_coefficients(self):
        # Mod(-2w+π/3,2π) < π covers a half period twice. Only
        # even indices remain, with the phase of the shift π/6.
        folded = parse('where(Mod(-2*w+pi/3,2*pi)<pi,3,0)')
        result = inverse_bands(folded, W, N, discrete=True)
        self.assertEqual(discrete_band_energy(folded, W), sp.Rational(9, 2))
        for n in range(-8, 9):
            expected = (sp.Rational(3, 2) if n == 0 else
                        6*sp.sin(n*sp.pi/4)*sp.exp(-sp.I*n*sp.pi/12)/(sp.pi*n) if n % 2 == 0 else 0)
            self.assertAlmostEqual(abs(complex(result.subs(N, n)-expected)), 0., places=14)
        # A quadratic guard may enclose a real interval or have no crossings.
        for source, energy, expected in (
                ('where(w^2 < pi^2/4,1,2)', sp.Rational(5, 2),
                 lambda n: sp.Rational(3, 2) if not n else -sp.sin(n*sp.pi/2)/(sp.pi*n)),
                ('where(w^2+1>0,1,0)', 1, lambda n: int(n==0)),
                ('where(sin(w)>0,2,0)', 2, lambda n: 1 if not n else (sp.S.NegativeOne**n-1)/(sp.I*sp.pi*n))):
            with self.subTest(source=source):
                value = parse(source)
                inverse = inverse_bands(value, W, N, discrete=True)
                self.assertEqual(discrete_band_energy(value, W), energy)
                for n in range(-3, 4):
                    self.assertAlmostEqual(abs(complex(inverse.subs(N, n)-expected(n))), 0., places=14)

    def test_undefined_intervals_and_over_budget_guards_never_gain_a_false_inverse(self):
        for source in ('where(cos(200*w)>0,1,0)', 'where(w^6<1,1,0)',
                       'where(Mod(200*w,2*pi)<pi,1,0)', 'where(Mod(w^2,pi)>1,1,0)'):
            with self.subTest(source=source):
                value = parse(source)
                self.assertIsNone(inverse_bands(value, W, N, discrete=True))
                self.assertIsNone(discrete_band_energy(value, W))
        partial = sp.Piecewise((1, W**2 < 1))
        self.assertIsNone(inverse_bands(partial, W, N, discrete=True))
        self.assertIsNone(discrete_band_energy(partial, W))
        for origin in ('i', 'oo', 'a'):
            with self.subTest(origin=origin), self.assertRaisesRegex(ValueError, 'origen del período'):
                frequency_definition(dict(domain='discrete', expression='1', period_origin=origin))

    def test_rational_frequency_response_requires_a_unit_circle_in_the_roc(self):
        for pole in (sp.S.Half, sp.Integer(2), sp.S.One):
            with self.subTest(pole=pole):
                result = frequency_definition(dict(domain='discrete', expression=f'1/(1-({pole})*exp(-i*w))'))
                inverse = result['inverse']
                if pole == 1:
                    self.assertIsNone(inverse)
                    continue
                signal = restore(inverse['cas_encoded'])
                for n in range(-5, 6):
                    expected = (pole**n if n>=0 else 0) if pole<1 else (-pole**n if n<0 else 0)
                    self.assertEqual(sp.simplify(signal.subs(N,n)-expected), 0)

    def test_inverse_and_parseval_against_direct_quadrature(self):
        nodes, weights = np.polynomial.legendre.leggauss(64)
        omega = nodes*np.pi/2
        # dω/(2π) on [-π/2,π/2] gives dx/4.
        for formula, response in (
            ('cos(w)', np.cos(omega)),
            ('sin(2*w+pi/4)^2', np.sin(2*omega+np.pi/4)**2),
            ('cos(w)*exp(-i*w)', np.cos(omega)*np.exp(-1j*omega)),
            ('sin(w/2)*cos(w)', np.sin(omega/2)*np.cos(omega)),
        ):
            source = 'where(abs(w)<=pi/2,'+formula+',0)'
            with self.subTest(formula=formula):
                energy = discrete_band_energy(parse(source),W)
                self.assertAlmostEqual(float(energy),weights@np.abs(response)**2/4,places=13)
            for domain,variable in (('continuous',T),('discrete',N)):
                with self.subTest(formula=formula,domain=domain):
                    report = execute(dict(operation='frequency_definition',domain=domain,expression=source))
                    self.assertIsNotNone(report['inverse'])
                    exact = restore(report['inverse']['cas_encoded'])
                    points = list(range(-5,6))
                    if domain=='continuous':
                        points.extend((sp.Rational(-3,2),sp.S.Half,sp.Rational(7,3)))
                    samples = [complex(exact.subs(variable,p)) for p in points]
                    basis = np.exp(1j*np.outer(np.asarray(points,dtype=float),omega))
                    np.testing.assert_allclose(samples,basis@(weights*response)/4,atol=2e-14,rtol=0)

    def test_continuous_background_and_discrete_full_band(self):
        transfer = sp.cos(W)**2
        for discrete,variable,unit in ((False,T,lambda k:sp.DiracDelta(T-k)),
                                       (True,N,lambda k:sp.KroneckerDelta(N,k))):
            impulse = inverse_bands(transfer,W,variable,discrete=discrete)
            expected = (unit(2)+2*unit(0)+unit(-2))/4
            self.assertEqual(sp.simplify(impulse-expected),0)
        self.assertEqual(discrete_band_energy(transfer,W),sp.Rational(3,8))

    def test_phase_and_real_delay_requirements(self):
        for gain in (sp.cos(W**2),sp.cosh(W),sp.sin(W)**1024,1/sp.sin(W)):
            with self.subTest(gain=gain):
                self.assertIsNone(inverse_bands(gain,W,T,discrete=False))
                self.assertIsNone(discrete_band_energy(gain,W))

    def test_response_restricted_to_one_period_is_reusable_after_wrapping(self):
        result = execute(dict(operation='frequency_definition',expression='where(w<pi,cos(w),0)',
                              domain='discrete',period_origin='0'))
        periodic = restore(result['definition']['cas_encoded'])
        for k in range(-3,4):
            self.assertEqual(periodic.subs(W,2*sp.pi*k+sp.pi/3),sp.S.Half)
            self.assertEqual(periodic.subs(W,2*sp.pi*k-sp.pi/3),0)
        expected = restore(result['inverse']['cas_encoded'])
        recovered = inverse_bands(periodic,W,N,discrete=True)
        for k in range(-4,5):
            self.assertEqual(sp.simplify(expected.subs(N,k)-recovered.subs(N,k)),0)
