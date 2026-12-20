"""Fresnel normalization and reuse in a real worksheet."""
import math
from unittest import TestCase

from scipy.integrate import quad
import sympy as sp

from signallab_pc.cas_engine import calculate,empty_state,restore


class FresnelContracts(TestCase):
    def setUp(self):
        self.state=empty_state()

    def evaluate(self,source):
        cell=len(self.state['results'])+1
        self.state=calculate(dict(source=source,state=self.state,cell=cell))['state']
        return restore(self.state['results'][str(cell)])

    def test_integral_normalization_symmetry_and_worksheet_reuse(self):
        for name,fn in [('fresnelc',math.cos),('fresnels',math.sin)]:
            for end in (-3,-.125,0,.5,1,2.75):
                with self.subTest(command=name,end=end):
                    expected,error=quad(lambda t:fn(math.pi*t*t/2),0,end,epsabs=1e-13,epsrel=1e-13)
                    self.assertLess(error,2e-13)
                    exact=self.evaluate(f'{name}({end})')
                    self.assertFalse(exact.has(sp.Float))
                    approx=self.evaluate('approx(ans,17)')
                    self.assertAlmostEqual(float(approx),expected,delta=2e-14)
                    self.assertEqual(self.evaluate(f'{name}({-end})'),-exact)

    def test_derivatives_endpoints_and_nonstandard_scaling(self):
        x=sp.Symbol('x')
        for name,fn in [('fresnelc',sp.cos),('fresnels',sp.sin)]:
            self.assertEqual(self.evaluate(f'diff({name}(2*x),x)'),2*fn(2*sp.pi*x*x))
            self.assertEqual(self.evaluate(f'{name}(0)'),0)
            self.assertEqual(self.evaluate(f'{name}(oo)'),sp.Rational(1,2))
            self.assertEqual(self.evaluate(f'{name}(-oo)'),-sp.Rational(1,2))
