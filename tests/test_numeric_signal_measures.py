"""Scale, support and quadrature oracles shared with the Fourier tools."""

import math
import unittest

import numpy as np

from signallab_pc.symbolic import execute


class NumericSignalMeasures(unittest.TestCase):
    def test_breakpoints_preserve_wrapped_edges_and_reject_unresolvable_phase(self):
        import sympy as sp
        from signallab_pc.numeric_integration import breakpoints, integration_spans
        from signallab_pc.symbolic import T, parse

        wrapped = parse('PulseTrain(t,1/4,1/16)')
        self.assertEqual(breakpoints(wrapped, T, 0., 1.),
                         [.0625, .25, .3125, .5, .5625, .75, .8125])
        self.assertEqual(breakpoints(parse('Step(a)+Step(t-1/4)'), T, 0., 1.), [.25])
        self.assertEqual(breakpoints(parse('Step(t^2+1)'), T, 0., 1.), [])
        self.assertEqual(breakpoints(parse('Step(Mod(t,1/2)-1/4)'), T, 0., 1.), [.25, .5, .75])
        self.assertEqual(breakpoints(parse('sin(t)+Mod(t^2,1)'), T, 0., 1.), [])
        with self.assertRaisesRegex(ValueError, 'bordes trigonométricos'):
            breakpoints(parse('Step(cos(4*pi*t)-1+1/10**40)'), T, 0., 1.)
        for expression in ('Step(sin(t)*cos(t))', 'exp(-abs(t**2-1))', 'exp(-a*t)', 'exp(t**2)'):
            with self.subTest(expression=expression):
                self.assertEqual(breakpoints(parse(expression), T, 0., 1.), [])
        start = sp.Integer(10**16)
        with self.assertRaisesRegex(ValueError, 'precisión temporal'):
            list(integration_spans(sp.sin(T), T, start, start + 1, relative_time=True))
        spans = list(integration_spans(sp.sin(T - start), T, start, start + 1, relative_time=True))
        function, left, right, _ = spans[0]
        self.assertEqual((left, right), (0., 1.))
        np.testing.assert_allclose(function(np.array([.25, .5])), np.sin([.25, .5]))
        shifted = sp.cos((T-start)**2+1)
        function, left, right, _ = next(integration_spans(shifted, T, start, start+1, relative_time=True))
        self.assertEqual((left, right), (0., 1.))
        np.testing.assert_allclose(function(np.array([.25, .5])), np.cos([1.0625, 1.25]))

    def calculate(self, expression, lower=0, upper=1, **overrides):
        request=dict(operation='signal_measures_numerical',expression=expression,
                     lower=lower,upper=upper,start=lower,stop=upper,count=65,
                     domain='continuous',mode='interval')
        return execute(request | overrides)

    def test_binary_scale_applied_after_integration_and_before_rounding(self):
        for operation in ('signal_measures_window','signal_measures_numerical'):
            for expression,duration,energy,power,rms in (
                ('1e154', '1/10',1e307,1e308,1e154),
                ('1e-160','10^20',1e-300,1e-320,1e-160),
                ('(3+4*i)*10^-160',1,2.5e-319,2.5e-319,5e-160),
                ('0',1,0.,0.,0.),
            ):
                with self.subTest(operation=operation,expression=expression):
                    result=self.calculate(expression,upper=duration,operation=operation)
                    for key,target in zip(('energy','mean_square','rms'),(energy,power,rms)):
                        self.assertTrue(math.isclose(result[key],target,rel_tol=3e-14),result)
            for expression in ('1e-400','1e-400*t','1e-170','1e200'):
                with self.subTest(operation=operation,expression=expression),self.assertRaisesRegex(ValueError,'rango'):
                    self.calculate(expression,operation=operation)

    def test_discrete_sum_rounds_only_after_including_both_ends(self):
        for operation in ('signal_measures_window','signal_measures_numerical'):
            result=self.calculate('2e-162',-50,50,domain='discrete',operation=operation)
            self.assertEqual(result['energy'],4.04e-322)
            self.assertEqual(result['mean_square'],5e-324)
            self.assertAlmostEqual(result['rms']/2e-162,1)

    def test_local_time_preserves_short_spans_at_large_exact_origins(self):
        for formula,energy in (('1',3), ('t-10^16',9), ('where(t<10^16+1,2,1)',6),
                               ('cos(t-10^16)',1.5+math.sin(6)/4)):
            with self.subTest(formula=formula):
                result=self.calculate(formula,'10^16','10^16+3')
                self.assertAlmostEqual(result['energy'],energy,places=12)
                self.assertAlmostEqual(result['mean_square'],energy/3,places=12)
        with self.assertRaisesRegex(ValueError,'origen local'):
            self.calculate('cos(2*t)','10^16','10^16+3')
        with self.assertRaisesRegex(ValueError,'duración'):
            self.calculate('1','10^16','10^16+3',operation='signal_measures_window',count=2)

    def test_periodic_pulses_and_explicit_period_multiples(self):
        for domain,formula,period,energy in (('continuous','PulseTrain(t,2,1)',4,2),
                                            ('discrete','cos(pi*n/2)',8,4)):
            with self.subTest(domain=domain):
                result=self.calculate(formula,mode='periodic',period=period,domain=domain)
                self.assertAlmostEqual(result['energy'],energy)
                self.assertAlmostEqual(result['mean_square'],.5)

    def test_narrow_decay_and_short_pulse_are_not_missed(self):
        for formula,expected in (('exp(-10^6*t)',5e-7), ('exp(10^6*(t-1))',5e-7),
                                 ('exp(-10^6*abs(t-1/2))',1e-6),
                                 ('(1-t)^100',1/201),
                                 ('where(t<1e-20,1e160,0)',1e300)):
            with self.subTest(formula=formula):
                result=self.calculate(formula)
                self.assertTrue(math.isclose(result['energy'],expected,rel_tol=2e-9))

    def test_modulation_leaves_energy_unchanged_across_scales_and_rates(self):
        for rate in (1,25,500,10**4,10**7):
            for amplitude in ('1','1e-140','1e140'):
                for argument in ('t','1-t','abs(t-1/2)'):
                    source=f'{amplitude}*exp(-{rate}*({argument}))*exp(i*7*t)'
                    with self.subTest(source=source):
                        decay=rate if 'abs' in argument else 2*rate
                        expected=-math.expm1(-decay)/decay*float(amplitude)**2
                        actual=self.calculate(source)['energy']
                        self.assertTrue(math.isclose(actual,expected,rel_tol=1e-7))

    def test_interior_and_endpoint_poles_respect_active_support(self):
        for expr in ('1/sqrt(t)','1/t','1/(t-1/2)','1/(1-t)'):
            with self.subTest(expr=expr),self.assertRaisesRegex(ValueError,'diverge'):
                self.calculate(expr)
        self.assertAlmostEqual(self.calculate('t^(-1/4)')['energy'],2)
        self.assertAlmostEqual(self.calculate('where(t<1,0,1/t)',upper=2)['energy'],.5)

    def test_period_detection_uses_the_same_time_axis_as_the_exact_method(self):
        for domain,expr,energy in (('continuous','cos(t)',math.pi),('discrete','cos(pi*n/3)',3)):
            with self.subTest(domain=domain):
                result=self.calculate(expr,domain=domain,mode='periodic',period='')
                self.assertAlmostEqual(result['energy'],energy)
                self.assertAlmostEqual(result['mean_square'],.5)
        window=self.calculate('cos(t)','-pi','pi',operation='signal_measures_window',count='2^8+1')
        self.assertEqual(len(window['samples']),257)
        self.assertAlmostEqual(window['energy'],math.pi)

    def test_quadrature_respects_symbolic_boundaries_and_refuses_invalid_integrands(self):
        import sympy as sp
        from signallab_pc.numeric_integration import breakpoints, expression_function, integrate, integration_spans
        from signallab_pc.resources import ResourceLimitError
        from signallab_pc.symbolic import T, parse

        for expression, message in ((T*sp.Symbol('a'), 'parámetros'), (sp.DiracDelta(T), 'distribución'),
                                    (sp.Integral(sp.cos(T), T), 'integral pendiente')):
            with self.assertRaisesRegex(ValueError, message):
                expression_function(expression, T)
        with self.assertRaisesRegex(ValueError, 'sin definir'):
            expression_function(1/T, T)(np.array([-1., 0., 1.]))
        with self.assertRaisesRegex(ResourceLimitError, 'subdivisiones'):
            integrate(lambda t: t, 0., 1., np.arange(1, 2049)/2049)
        with self.assertRaisesRegex(ValueError, 'precisión del eje'):
            list(integration_spans(T, T, sp.Integer(10**16), sp.Integer(10**16+1)))
        with self.assertRaisesRegex(ValueError, 'decaimiento exponencial'):
            breakpoints(sp.exp(-10**18*T), T, 1., 2.)
        self.assertEqual(breakpoints(parse('Step(sin(4*pi*t))'), T, 0., 1.), [.25, .5, .75])
        for source, energy in (('Step(sin(4*pi*t))', .5), ('PulseTrain(t,1/4,1/16)', .25),
                               ('exp(-10^6*(t-1/2)^2)', math.sqrt(math.pi/2e6))):
            with self.subTest(source=source):
                result = self.calculate(source)
                self.assertTrue(math.isclose(result['energy'], energy, rel_tol=1e-8))
        with self.assertRaisesRegex(ValueError, 'período indicado'):
            self.calculate('cos(t)', mode='periodic', period='1')

    def test_incompatible_requests_cannot_be_interpreted_as_default_windows(self):
        for changes in (dict(domain='frequency'),dict(mode='global'),dict(mode='periodic',period=''),
                        dict(mode='periodic',period='0'),dict(mode='periodic',period='1'),
                        dict(lower='pi',upper='-pi'),dict(lower='a'),dict(input_conditions=['t>0']),
                        dict(expression='a*t'),dict(upper='1e-400'),dict(upper='1e400'),
                        dict(domain='discrete',upper='1/2',expression='n'),
                        dict(domain='discrete',upper=2**53+1,expression='n')):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.calculate(**({'expression':'t'} | changes))
        for changes in (dict(domain='other'),dict(count=True),dict(count=1.5),dict(count=1),
                        dict(expression='Dirac(t)'),dict(expression='a*t'),
                        dict(lower=-1e308,upper=1e308),dict(lower=1e16,upper=1e16+2),
                        dict(domain='discrete',lower='3/2'),dict(domain='discrete',lower=1,upper=0),
                        dict(domain='discrete',lower=2**53,upper=2**53+1)):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.calculate(operation='signal_measures_window',**({'expression':'1'} | changes))

    def test_fast_two_sided_and_causal_fourier_against_laplace_pairs(self):
        omega=np.array([-1.,0.,1.])
        for source,expected in (
            ('exp(-10^6*t)*Step(t)',1/(1e6+1j*omega)),
            ('exp(10^6*t)*Step(-t)',1/(1e6-1j*omega)),
            ('exp(-10^6*abs(t-1))',2e6*np.exp(-1j*omega)/(1e12+omega**2)),
        ):
            with self.subTest(source=source):
                result=execute(dict(operation='fourier_numerical',transform='fourier_angular',
                                    expression=source,grid=['-1','1','3']))
                samples=np.array([complex(*pair) for pair in result['samples']])
                np.testing.assert_allclose(samples,expected,rtol=2e-9,atol=0)
