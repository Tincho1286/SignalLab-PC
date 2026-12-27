"""Cross-check carrier identities against independently evaluated definitions."""
from unittest import TestCase

import numpy as np
import sympy as sp
from scipy.integrate import quad

from signallab_pc.algebraic_carriers import exponential_expansion
from signallab_pc.cas_engine import restore
from signallab_pc.impulse_pairs import distribution_parts
from signallab_pc.series_algebra import analyze
from signallab_pc.symbolic import N, S, TAU, W, Z, execute, parse


class AlgebraicCarrierTests(TestCase):
    def test_quadratic_inverse_dtft_matches_one_period_quadrature_and_reopens_in_cas(self):
        import json
        from signallab_pc.cas_engine import calculate
        from signallab_pc.inverse_dtft_algebra import sample_expression

        for formula, origin, response in (
                ('cos(w^2)', '-pi', lambda w: np.cos(w*w)),
                ('exp(i*(-2*w^2+3*w+1))', '0', lambda w: np.exp(1j*(-2*w*w+3*w+1))),
                ('2*sin(w^2/3-w)+Dirac(w-1)', '-pi/2', lambda w: 2*np.sin(w*w/3-w))):
            with self.subTest(formula=formula):
                result = execute(dict(operation='inverse_dtft_expression', expression=formula,
                                      period_origin=origin))
                self.assertTrue(result['evaluated'])
                exact = restore(result['cas_encoded'])
                self.assertTrue(exact.has(sp.fresnelc,sp.fresnels))
                self.assertFalse(exact.has(sp.Integral))
                start = float(parse(origin))
                expected = []
                for n in range(-4,5):
                    def integrand(w):
                        return response(w)*np.exp(1j*n*w)
                    real = quad(lambda w:integrand(w).real, start, start+2*np.pi, epsabs=1e-12)[0]
                    imag = quad(lambda w:integrand(w).imag, start, start+2*np.pi, epsabs=1e-12)[0]
                    line = np.exp(1j*n) if 'Dirac' in formula else 0.
                    expected.append((real+1j*imag+line)/(2*np.pi))
                samples = sample_expression(dict(solved=result,start=-4,count=9))
                np.testing.assert_allclose([complex(*v) for v in samples['samples']], expected,
                                           rtol=0,atol=5e-13)
                if origin == '-pi':
                    result = calculate(dict(source='inverse_dtft(cos(w^2),w,n)',cell=1))
                    self.assertEqual(result['result_status'],'exact')
                    reopened = json.loads(json.dumps(result['state']))
                    value = calculate(dict(source='subst(r1,n,2)',state=reopened,cell=2))
                    self.assertAlmostEqual(complex(restore(value['state']['results']['2'])),expected[6],places=13)

    def test_z_uses_power_reduction_with_the_selected_support(self):
        for lower, upper, indices, pole_probe, value in (
            ('0', 'oo', np.arange(90), 2+.3j, lambda n: np.sin(n)**2),
            ('-oo', '-2', np.arange(-90,-1), .4+.2j, lambda n: np.cos(2*n)*np.sin(n)**3),
            ('-oo', 'oo', np.arange(-90,91), 1.25, lambda n: .5**np.abs(n)*np.sin(n)**2),
        ):
            source = ('sin(n)^2' if lower=='0' else 'cos(2*n)*sin(n)^3' if upper=='-2'
                      else '(1/2)^abs(n)*sin(n)^2')
            with self.subTest(source=source, bounds=(lower,upper)):
                result=execute(dict(operation='z_expression',expression=source,lower=lower,upper=upper))
                self.assertTrue(result['evaluated'], result)
                exact=restore(result['cas_encoded'])
                expected=np.dot(value(indices),complex(pole_probe)**(-indices))
                self.assertAlmostEqual(abs(complex(exact.subs(Z,pole_probe))-expected),0,places=10)
                self.assertIs(parse(result['condition']).subs(Z,2 if lower=='0' else .4 if upper=='-2' else 1),sp.true)

    def test_bilateral_z_reports_empty_roc_and_exact_dtft(self):
        request=dict(expression='sin(n)^2',lower='-oo',upper='oo')
        result=execute(dict(request,operation='z_expression'))
        self.assertTrue(result['convergence_empty'])
        spectrum=execute(dict(request,operation='dtft_expression'))
        self.assertEqual(result['boundary_dtft'],spectrum['result'])
        ordinary,lines=distribution_parts(restore(spectrum['cas_encoded']),W,-sp.pi,sp.pi,right_open=True)
        self.assertEqual(ordinary,0)
        self.assertEqual(dict(lines),{-2:-sp.pi/2,0:sp.pi,2:-sp.pi/2})
        gated=execute(dict(request,operation='dtft_expression',expression='sin(n)^2*Step(n-3)'))
        self.assertTrue(gated['evaluated'])
        self.assertEqual(gated['method'],'periodic_abel_limit')

    def test_laplace_and_fourier_modulate_a_decaying_envelope(self):
        result=execute(dict(operation='laplace',expression='Step(t)*exp(-2*t)*sin(t)^4',interpretation='bilateral'))
        self.assertTrue(result['evaluated'])
        self.assertEqual(parse(result['roc_lower']),-2)
        expected=quad(lambda t:np.exp(-3*t)*np.sin(t)**4,0,np.inf,epsabs=1e-12)[0]
        self.assertAlmostEqual(abs(complex(restore(result['cas_encoded']).subs(S,1))-expected),0,places=11)
        result=execute(dict(operation='fourier_angular',expression='exp(-abs(t))*sin(t)^2'))
        self.assertTrue(result['evaluated'], result)
        expected=2*quad(lambda t:np.exp(-t)*np.sin(t)**2*np.cos(t/2),0,np.inf,epsabs=1e-12)[0]
        self.assertAlmostEqual(complex(restore(result['cas_encoded']).subs(W,sp.S.Half)).real,expected,places=10)

    def test_fourier_series_and_power_use_coherent_harmonics(self):
        series=analyze('sin(t)^4')
        self.assertEqual(series.period,sp.pi)
        self.assertEqual([series.at(k) for k in range(3)], [sp.Rational(3,8),-sp.Rational(1,4),sp.Rational(1,16)])
        measures=execute(dict(operation='signal_measures_expression',expression='sin(n)^2',domain='discrete',mode='global'))
        self.assertEqual(sp.simplify(parse(measures['mean_square']['exact'])),sp.Rational(3,8))

    def test_windowed_correlation_keeps_phase_and_overlap(self):
        gate='(Step(t)-Step(t-1))'
        result=execute(dict(operation='continuous_correlation',left=f'{gate}*sin(t)^2',right=f'{gate}*cos(t)'))
        self.assertTrue(result['evaluated'])
        for delay in (-.25,.5,1.5):
            with self.subTest(delay=delay):
                lo,hi=max(0,delay),min(1,delay+1)
                expected=quad(lambda t:np.sin(t)**2*np.cos(t-delay),lo,hi)[0] if lo<hi else 0.
                self.assertAlmostEqual(abs(complex(restore(result['cas_encoded']).subs(TAU,delay))-expected),0,places=11)

    def test_inverse_periodic_frequency_and_expansion_limits(self):
        result=execute(dict(operation='inverse_dtft_expression',expression='sin(w)^2'))
        self.assertTrue(result['evaluated'])
        result=restore(result['cas_encoded'])
        self.assertEqual([result.subs(N,index) for index in range(-3,4)],
                         [0,-sp.Rational(1,4),0,sp.S.Half,0,-sp.Rational(1,4),0])
        self.assertIsNone(exponential_expansion(parse('sin(n)^5000'),N))
        quotient=exponential_expansion(parse('1/(sin(n)^2)'),N)
        self.assertTrue(quotient.subs(N,0).has(sp.zoo))
        regular=exponential_expansion(parse('sin(n)^2/(n+2)^2'),N)
        self.assertEqual(len(sp.Add.make_args(regular)),3)
        for term in sp.Add.make_args(regular):
            self.assertTrue(any(power.exp==-2 and sp.expand(power.base-N)==2 for power in term.atoms(sp.Pow)))
