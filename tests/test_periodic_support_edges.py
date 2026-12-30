import unittest

import sympy as sp

from signallab_pc.periodic_fourier import (
    finite_harmonic_spectrum, gated_periodic_laplace, has_nonzero_periodic_tail,
    periodic_fourier_pair, periodic_integral, periodic_laplace,
)
from signallab_pc.symbolic import S, T, W, execute, parse


class PeriodicSupportEdges(unittest.TestCase):
    def test_periodic_cycles_distinguish_isolated_values_gaps_and_poles(self):
        from signallab_pc.cas_integrals import NonintegrablePole

        isolated = parse('Repeat(Piecewise((1,Eq(t,1)),(0,True)),t,2)')
        self.assertEqual(periodic_integral(isolated, T, 0, 4), 0)
        self.assertEqual(periodic_laplace(isolated, T, S), 0)
        gap = parse('Repeat(Piecewise((1,t<1)),t,2)')
        self.assertIsNone(periodic_fourier_pair(gap, T, W))
        for formula in ('Repeat(1/t,t,2)', 'Repeat(1/(t-1),t,2)'):
            with self.subTest(formula=formula), self.assertRaises(NonintegrablePole):
                periodic_laplace(parse(formula), T, S)
        integrable = parse('Repeat(1/sqrt(t),t,2)')
        self.assertIsNone(periodic_fourier_pair(integrable, T, W))
        self.assertEqual(periodic_integral(integrable, T, 0, 2), 2*sp.sqrt(2))

    def test_mixed_wrapped_and_harmonic_laplace_keeps_each_component(self):
        value = parse('Repeat(t,t,2)+cos(t)+sin(2*t)')
        transform = periodic_laplace(value, T, S)
        ramp = (1 - (1+2*S)*sp.exp(-2*S)) / (S**2*(1-sp.exp(-2*S)))
        expected = ramp + S/(S**2+1) + 2/(S**2+4)
        self.assertEqual(sp.simplify(transform - expected), 0)

    def test_polynomial_vanishing_at_quarters_still_has_a_periodic_tail(self):
        expression = 'Step(t)*Repeat((t-1)*(t-2)*(t-3),t,4)'
        signal = parse(expression)
        self.assertEqual([signal.subs(T, k) for k in (1, 2, 3)], [0, 0, 0])
        self.assertEqual(signal.subs(T, sp.S.Half), -sp.Rational(15, 8))
        self.assertTrue(has_nonzero_periodic_tail(signal, T))
        result = execute(dict(operation='fourier_angular', expression=expression))
        self.assertEqual(result['method'], 'periodic_abel_limit')
        # A decaying left tail prevents the purely periodic Abel shortcut.
        mixed = 'Piecewise((exp(t),t<0),(Repeat((t-1)*(t-2)*(t-3),t,4),True))'
        result = execute(dict(operation='fourier_angular', expression=mixed))
        self.assertFalse(result['evaluated'])
        self.assertEqual(result['condition'], 'False')
        self.assertIn('cola periódica', result['scope'])

    def test_finite_and_one_sided_cycles(self):
        for expression, expected in (
            ('t', False),
            ('Step(t)*PulseTrain(t,2,1)', True),
            ('Step(-t)*Repeat(t-1,t,2)', True),
            ('(Step(t)-Step(t-4))*Repeat(t,t,2)', False),
            ('Step(t)*Repeat((t+1)**2-t**2-2*t-1,t,2)', False),
        ):
            with self.subTest(expression=expression):
                self.assertEqual(has_nonzero_periodic_tail(parse(expression), T), expected)

    def test_ramp_mean_at_wrap_and_laplace_area(self):
        ramp = parse('Repeat(t,t,2)')
        spectrum, inverse = periodic_fourier_pair(ramp, T, W)
        self.assertEqual([inverse.subs(T, t) for t in (-2, 0, 2, sp.S.Half)],
                         [1, 1, 1, sp.S.Half])
        self.assertTrue(spectrum.has(W))
        laplace = periodic_laplace(ramp, T, S)
        expected = (1 - (1+2*S)*sp.exp(-2*S)) / (S**2*(1-sp.exp(-2*S)))
        self.assertEqual(sp.simplify(laplace - expected), 0)
        self.assertEqual(periodic_integral(ramp, T, -sp.S.One, sp.Integer(4)), sp.Rational(11, 2))

    def test_constant_tail_after_a_single_ramp(self):
        signal = parse('Piecewise((Repeat(t,t,2),t<2),(3,True))')
        finite, tail = gated_periodic_laplace(signal, T, S)
        self.assertEqual(finite.subs(S, 0), 2)
        positive = sp.Symbol('a', positive=True)
        expected = (1-(1+2*positive)*sp.exp(-2*positive))/positive**2
        self.assertEqual(sp.simplify(finite.subs(S, positive) - expected), 0)
        self.assertEqual(sp.simplify(tail - 3*sp.exp(-2*S)/S), 0)
        growing = parse('Piecewise((Repeat(t,t,2),t<2),(t,True))')
        self.assertIsNone(gated_periodic_laplace(growing, T, S))

    def test_finite_tone_resonance_and_unsupported_windows(self):
        tone = sp.Piecewise((sp.exp(2*sp.I*T), (T >= 1) & (T < 4)), (0, True))
        spectrum = finite_harmonic_spectrum(tone, T, W)
        self.assertEqual(spectrum.subs(W, 2), 3)
        self.assertEqual(sp.simplify(spectrum.subs(W, 2+2*sp.pi/3)), 0)
        for value in (sp.cos(T), tone + sp.DiracDelta(T), sp.Piecewise((1, T < 0), (0, True)),
                      sp.Piecewise((1, T < sp.Symbol('a')), (0, True)), T*tone, sp.exp(T)*tone):
            with self.subTest(value=value):
                self.assertIsNone(finite_harmonic_spectrum(value, T, W))
