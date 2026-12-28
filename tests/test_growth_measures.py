"""Exact whole-axis measures for growing and decaying carriers."""

import unittest

import sympy as sp

from signallab_pc.harmonic_measures import polynomial_tone_power
from signallab_pc.symbolic import N, T, execute, parse


class GrowthMeasures(unittest.TestCase):
    def measure(self, source, domain='discrete'):
        return execute(dict(operation='signal_measures_expression', expression=source,
                            domain=domain, mode='global'))

    def test_growth_on_either_tail_survives_symmetric_averaging(self):
        for domain, variable in (('discrete','n'), ('continuous','t')):
            for source in ('cosh(u)', 'sinh(2*u)', 'exp(u)*sin(u)', 'u^2*cos(u)*Step(-u)',
                           '2^u*Step(u)', 'where(u<=-3,exp(-u),1)',
                           'where(u>2,u*cos(u),0)', 'u*exp(-u)*Step(-u)'):
                with self.subTest(domain=domain,source=source):
                    result = self.measure(source.replace('u',variable),domain)
                    for key in ('energy','mean_square','rms'):
                        self.assertEqual(result[key], {'exact':'oo','status':'divergent'})

    def test_rational_envelopes_distinguish_growth_from_alias_cancellation(self):
        for variable, domain in (('t', 'continuous'), ('n', 'discrete')):
            for expression in ('sqrt(1+u^2)*cos(u)', 'sqrt(1+u^4)*sin(2*u)',
                               'sqrt(1+u^2)*cos(u)*Step(-u)'):
                with self.subTest(domain=domain, expression=expression):
                    result = self.measure(expression.replace('u', variable), domain)
                    for key in ('energy', 'mean_square', 'rms'):
                        self.assertEqual(result[key], {'exact': 'oo', 'status': 'divergent'})
        result = self.measure('sqrt(1+n^2)*sin(pi*n)')
        self.assertEqual(result['energy']['exact'], '0')
        self.assertEqual(result['mean_square']['exact'], '0')
        result = self.measure('sqrt(1+n^2)*(cos(n)-cos((1+2*pi)*n))')
        self.assertEqual(result['energy']['exact'], '0')
        self.assertEqual(result['mean_square']['exact'], '0')

    def test_rational_envelopes_have_the_correct_energy_and_tail_power(self):
        for expression, expected in (
            ('cos(t)/(1+t^2)', sp.pi*(1+3*sp.exp(-2))/4),
            ('sin(t)/(1+t^2)', sp.pi*(1-3*sp.exp(-2))/4),
            ('cos(t)/sqrt(1+(t-1)^2)', sp.pi*(1+sp.cos(2)*sp.exp(-2))/2),
        ):
            result = self.measure(expression, 'continuous')
            self.assertEqual(result['mean_square']['exact'], '0')
            self.assertEqual(sp.simplify(parse(result['energy']['exact'])-expected), 0)
        result = self.measure('cos(n)/(1+n^2)')
        self.assertEqual(result['mean_square']['exact'], '0')
        # The bilateral remainder beyond |n|=500 is bounded by 2/(3*500³).
        import numpy as np
        indices = np.arange(-500, 501)
        expected = np.sum((np.cos(indices)/(1+indices**2))**2)
        self.assertLess(abs(result['energy']['approximation']-expected), 2/(3*500**3))
        for expression, mean in (('t*cos(t)/sqrt(1+t^2)', '1/2'),
                                 ('t*cos(t)^2/sqrt(1+t^2)', '3/8')):
            result = self.measure(expression, 'continuous')
            self.assertEqual(result['energy']['exact'], 'oo')
            self.assertEqual(result['mean_square']['exact'], mean)

    def test_exponentially_decaying_polynomial_is_not_classified_as_zero_energy(self):
        # Sum n² r^n = r(1+r)/(1-r)^3 at r=1/4. Integral t² exp(-2t) = 2!/2³.
        for source,domain,expected in (('n*2^(-n)*Step(n)','discrete',sp.Rational(20,27)),
                                       ('n*2^n*Step(-n)','discrete',sp.Rational(20,27)),
                                       ('t*exp(-t)*Step(t)','continuous',sp.Rational(1,4))):
            with self.subTest(source=source):
                result = self.measure(source,domain)
                self.assertEqual(result['mean_square']['exact'],'0')
                self.assertEqual(sp.simplify(parse(result['energy']['exact'])-expected),0)
        mixed = self.measure('where(n<0,2,1+n*exp(-n))')
        self.assertEqual(mixed['mean_square']['exact'],'5/2')

    def test_discrete_aliases_cancel_before_classifying_growth(self):
        for power in (1,2,3):
            source = f'n^{power}*(2^n*cos(pi*n)-(-2)^n)'
            with self.subTest(power=power):
                self.assertEqual(polynomial_tone_power(parse(source),N),0)
                self.assertEqual(self.measure(source+'+3')['mean_square']['exact'],'9')
                self.assertEqual(self.measure('('+source+'+3)*Step(n)')['mean_square']['exact'],'9/2')
                self.assertEqual(polynomial_tone_power(parse(source+'+n'),N),sp.oo)
        # Frequencies differing by 2π are distinguishable in continuous time.
        for x,expected in ((T,sp.oo),(N,0)):
            wave = x*sp.exp(x)*(sp.exp(sp.I*x)-sp.exp(sp.I*(1+2*sp.pi)*x))
            self.assertEqual(polynomial_tone_power(wave,x),expected)

    def test_table_does_not_certify_unknown_rates_or_nonpolynomial_weights(self):
        for value in (sp.exp(sp.Symbol('a')*T), sp.cos(T)/T, sp.sqrt(T)*sp.sin(T),
                      sp.exp(T**2), sp.cos(T)**1024, sp.log(T)):
            with self.subTest(value=value):
                self.assertIsNone(polynomial_tone_power(value,T))
