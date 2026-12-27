"""One-sided oracles for projected signals, CAS, Dirac weights and impulse trains."""
import unittest

import sympy as sp

from signallab_pc.cas_engine import calculate, restore
from signallab_pc.cas_integrals import integrate, nonintegrable_pole
from signallab_pc.impulse_pairs import (distribution_parts, fourier_pairs, impulse_integral,
                                        inverse_periodic_impulses, unilateral_laplace)
from signallab_pc.local_limits import directional_limit
from signallab_pc.periodic_signals import ImpulseTrain, weighted_lines
from signallab_pc.singularities import finite_extension

t, w = sp.symbols('t w', real=True)
s = sp.Symbol('s')
n = sp.Symbol('n', integer=True)
delta = sp.DiracDelta


def cas(command):
    return restore(calculate(dict(source=command, cell=1))['state']['results']['1'])


class LocalLimits(unittest.TestCase):
    def test_mixed_periodic_terms_have_the_same_pole_checks_as_an_isolated_cycle(self):
        for value in (1/sp.Mod(t,2)+sp.cos(t), 1/(sp.Mod(t,2)-1)+delta(t-1)):
            with self.subTest(value=value),self.assertRaisesRegex(ValueError,'polo no integrable'):
                fourier_pairs(value,t,w)
        spectrum, remaining = fourier_pairs(sp.Mod(t,2)-1+delta(t-1),t,w)
        self.assertEqual(remaining,0)
        ordinary, lines = distribution_parts(spectrum,w,-sp.pi,sp.pi)
        self.assertEqual(ordinary,sp.exp(-sp.I*w))
        self.assertEqual(dict(lines),{-sp.pi:-2*sp.I,sp.pi:2*sp.I})
        # An inverse transform uses the opposite exponential sign and 1/(2π).
        inverse, remaining = fourier_pairs(sp.Mod(w,2)-1,w,t,inverse=True)
        self.assertEqual(remaining,0)
        ordinary, lines = distribution_parts(inverse,t,-sp.pi,sp.pi)
        self.assertEqual(ordinary,0)
        self.assertEqual(dict(lines),{-sp.pi:sp.I/sp.pi,sp.pi:-sp.I/sp.pi})

    def test_piecewise_integrals_do_not_continue_across_an_inactive_pole(self):
        for formula, expected in (
            ('where(t<0,1/t,0)', -sp.oo),
            ('where(t<0,1/t^2,0)', sp.oo),
            ('where(t>0,1/t,0)+Dirac(t)', sp.oo),
            ('where(t=0,5,t^2)', sp.Rational(2,3)),
            ('where(t<0,1/sqrt(-t),0)', 2),
            ('where(t<0,1/t,0)+where(t<0,-1/t,0)', 0),
            ('where(t^2<1/4,t^2,1)', sp.Rational(13,12)),
        ):
            with self.subTest(formula=formula):
                self.assertEqual(cas(f'integrate({formula},t,-1,1)'), expected)
                self.assertEqual(cas(f'integrate({formula},t,1,-1)'), -expected)
        for condition in (t<0,t<=0):
            left = sp.Piecewise((1/t,condition),(0,True))
            self.assertEqual(integrate(left,t,0,1), 0)
            self.assertEqual(integrate(left,t,-1,0), -sp.oo)
            self.assertEqual(integrate(left,t,0,0), 0)
            self.assertIs(integrate(left-left.subs(t,-t),t,-1,1), sp.nan)

    def test_integral_checks_only_the_active_side_of_each_pole(self):
        for condition in (t<0,t<=0):
            value = sp.Piecewise((1/t,condition),(0,True))
            self.assertEqual(nonintegrable_pole(value,t,-1,1),0)
            self.assertEqual(nonintegrable_pole(value,t,-1,0),0)
            self.assertIsNone(nonintegrable_pole(value,t,0,1))
            self.assertEqual(nonintegrable_pole(value.subs(t,-t),t,0,1),0)

    def test_one_sided_limits_ignore_endpoint_ownership(self):
        for formula, point, left, right in (
            ('where(x<0,1,3)', '0', 1, 3),
            ('where(x<=0,1,3)', '0', 1, 3),
            ('where(x^2<1,7,3)', '1', 7, 3),
            ('where(x^2<1,7,3)', '-1', 3, 7),
            ('where(x=0,5,sin(x)/x)', '0', 1, 1),
            ('where(x<2,x+1,where(x=2,4,2*x+1))', '2', 3, 5),
            ('where(sin(x)>0,2,7)', '0', 7, 2),
        ):
            with self.subTest(formula=formula, point=point):
                self.assertEqual(cas(f'limit({formula},x,{point},left)'), left)
                self.assertEqual(cas(f'limit({formula},x,{point})'), right)
        self.assertEqual(cas('limit(where(x<0,2,3),x,-oo)'), 2)
        self.assertEqual(cas('limit(where(x<0,2,3),x,oo)'), 3)

    def test_missing_or_oscillating_branch_cannot_certify_a_limit(self):
        for expression in (sp.Piecewise((1,t<0)),
                           sp.Piecewise((1,sp.sin(1/t)>0),(3,True)), sp.sin(1/t)):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                finite_extension(expression,t,0)
        with self.assertRaises(ValueError):
            directional_limit(sp.Piecewise((t,t>0)),t,0,'-')

    def test_removable_extension_is_continuous_or_index_local(self):
        def gated(axis):
            return sp.Piecewise((0,axis<0),(sp.sin(axis)/axis,True))
        with self.assertRaisesRegex(ValueError,'laterales'):
            finite_extension(gated(t),t,0)
        self.assertEqual(finite_extension(gated(n),n,0),1)
        self.assertEqual(finite_extension(sp.Piecewise((sp.sin(t)/t,t<0),((sp.exp(t)-1)/t,True)),t,0),1)
        with self.assertRaises(ValueError):
            finite_extension(sp.Piecewise((1/n,n>=0),(1,True)),n,0)

    def test_cas_no_arbitrary_jump_weights(self):
        for cmd in ('integrate(where(t<0,1,3)*Dirac(t),t,-1,1)',
                    'laplace(where(t<=0,1,3)*Dirac(t),t,s)',
                    'fourier_transform(floor(t)*Dirac(t),t,w)',
                    'integrate(Max(t,0)*Dirac(t,1),t,-1,1)'):
            with self.subTest(cmd=cmd), self.assertRaisesRegex(ValueError,'discontinuo|suave'):
                cas(cmd)
        self.assertEqual(cas('integrate(abs(t-2)*Dirac(t,2),t,-1,1)'),0)


class DistributionWeights(unittest.TestCase):
    def test_function_and_first_derivative_must_match_at_the_support(self):
        for weight in (sp.floor(t),sp.ceiling(t),sp.Mod(t,2),sp.log(-1+sp.I*t),
                       sp.sqrt(-1+sp.I*t), sp.asin(2+sp.I*t),
                       sp.Piecewise((7,sp.Eq(t,0)),(1,True))):
            with self.subTest(weight=weight), self.assertRaisesRegex(ValueError,'discontinuo'):
                distribution_parts(weight*delta(t),t,-1,1)
        for weight in (sp.Abs(t),sp.Max(0,t),sp.Piecewise((t,t<0),(2*t,True))):
            self.assertEqual(impulse_integral(weight*delta(t),t,sp.S.One),0)
            with self.subTest(weight=weight), self.assertRaisesRegex(ValueError,'suave'):
                impulse_integral(weight*delta(t,1),t,sp.S.One)
        # C1 at zero but the second derivative jumps.
        weight = sp.Piecewise((t+t**2,t<0),(t+3*t**2,True))
        self.assertEqual(impulse_integral(weight*delta(t,1),t,sp.S.One),-1)
        with self.assertRaisesRegex(ValueError,'suave'):
            impulse_integral(weight*delta(t,2),t,sp.S.One)

    def test_derivative_only_needs_smoothness_near_the_impulse(self):
        # sin(t)/t = 1 - t²/6 + ... . The second derivative at zero is -1/3.
        sinc = sp.Piecewise((1,sp.Eq(t,0)),(sp.sin(t)/t,True))
        actual = impulse_integral(sinc*delta(t,2),t,sp.exp(-s*t))
        self.assertEqual(actual,s**2-sp.Rational(1,3))
        for factor, derivative in ((sp.Mod(t+1,3),1),(sp.frac(t+sp.S.Half),1),
                                   (sp.Max(2,t),0),(sp.Min(2,t),1),
                                   (sp.floor(t+sp.S.Half),0),(sp.Heaviside(sp.sin(t+1)),0)):
            with self.subTest(weight=factor):
                self.assertEqual(impulse_integral(factor*delta(t,1),t,sp.S.One),-derivative)
        # |t-2| = 2-t around zero. The second derivative of (2-t)exp(-st)
        # there is 2s + 2s². The scaled derivative of delta contributes 1/8.
        actual = impulse_integral(sp.Abs(t-2)*delta(-2*t,2),t,sp.exp(-s*t))
        self.assertEqual(sp.expand(actual),(s+s**2).expand()/4)
        self.assertEqual(impulse_integral((1+t)*delta(-2*t,1),t,sp.S.One),sp.Rational(1,4))

    def test_observation_windows_and_invalid_products(self):
        value = t**2 + 4*delta(2*t+2) - 2*delta(t+1) + 3*delta(t-1)
        self.assertEqual(distribution_parts(value,t,-1,1),(t**2,[(1,3)]))
        self.assertEqual(distribution_parts(value,t,-1,1,right_open=True),(t**2,[]))
        for invalid in (delta(t)*delta(t-1),delta(t,1),delta(sp.sin(t)),ImpulseTrain(t**2,1)):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                distribution_parts(invalid,t,-1,1)
        with self.assertRaisesRegex(ValueError,'ubicar'):
            distribution_parts(delta(t-sp.Symbol('a',real=True)),t,-1,1)

    def test_comb_lines_and_periodic_seam(self):
        train = ImpulseTrain(w,sp.pi)
        for factor in (sp.floor(w),sp.Piecewise((2,w<=0),(3,True))):
            with self.subTest(factor=factor), self.assertRaisesRegex(ValueError,'discontinuo'):
                weighted_lines(factor*train,w,-sp.pi,sp.pi)
        self.assertEqual(weighted_lines(sp.sin(w)/w*train,w,-sp.pi,sp.pi),[(0,1)])
        # Period 3π/2 gives three lines in [-2π, 2π), not an integer comb of the DTFT.
        v = ImpulseTrain(w,3*sp.pi/2)
        actual, rest = inverse_periodic_impulses(v,w,n,-2*sp.pi,2*sp.pi)
        self.assertEqual(rest,0)
        for k in range(-3,4):
            self.assertEqual(sp.simplify(actual.subs(n,k)-(1+2*sp.cos(3*sp.pi*k/2))/(2*sp.pi)),0)
        pair = delta(w-sp.pi)+delta(w+sp.pi)+2*delta(w)
        answer, rest = inverse_periodic_impulses(pair,w,n,-sp.pi,sp.pi)
        self.assertEqual(rest,0)
        self.assertEqual(sp.simplify(answer-((-1)**n+2)/(2*sp.pi)),0)

    def test_laplace_train_tail_and_finite_window(self):
        for decay in (0,3,-2):
            value = sp.exp(-decay*t)*ImpulseTrain(t,2)
            result, plane, conditions = unilateral_laplace(value,t,s)
            self.assertEqual(plane,-decay)
            self.assertIs(conditions,sp.true)
            self.assertEqual(sp.simplify(result*(1-sp.exp(-2*(s+decay)))-1),0)
        value = ImpulseTrain(t+1,2)*sp.Heaviside(4-t)
        result, plane, _ = unilateral_laplace(value,t,s)
        self.assertEqual(plane,-sp.oo)
        for point in (0,1,sp.I*sp.pi):
            self.assertEqual(sp.simplify(result.subs(s,point)-sp.exp(-point)-sp.exp(-3*point)),0)

    def test_affine_derivative_transform_and_nonlinear_remainder(self):
        actual, rest = fourier_pairs(delta(3*t-6,1),t,w)
        self.assertEqual(rest,0)
        self.assertEqual(sp.simplify(actual-sp.I*w*sp.exp(-2*sp.I*w)/9),0)
        unresolved = delta(sp.sin(t))
        self.assertEqual(fourier_pairs(unresolved,t,w),(0,unresolved))
