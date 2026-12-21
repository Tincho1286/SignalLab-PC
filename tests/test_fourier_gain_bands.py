"""Independent quadrature for amplitude-shaped Fourier filters."""

import unittest

import numpy as np
import sympy as sp

from signallab_pc.cas_engine import restore
from signallab_pc.fourier_bands import discrete_band_energy, inverse_bands
from signallab_pc.symbolic import N, T, W, execute, parse


class FourierGainBands(unittest.TestCase):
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
