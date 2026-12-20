"""Preserve integer samples before trigonometric simplification."""
import unittest

import numpy as np
import sympy as sp

from signallab_pc.periodic_signals import ImpulseTrain
from signallab_pc.expression_definition import prepare
from signallab_pc.symbolic import execute,parse,N,W,Z


class DiscreteSingularSupport(unittest.TestCase):
    def test_large_support_keeps_analytic_values_and_compact_limit_notes(self):
        support=(sp.Integer(-500000),sp.Integer(499999))
        for formula in ('cos(pi*n/8)','(1/2)^n','(2+3*i)*exp(i*pi*n/3)','sin(pi*n)/(pi*n)'):
            with self.subTest(formula=formula):
                definition=prepare(formula,N,'discrete',support)
                self.assertEqual(definition.support,support)
                self.assertEqual(sp.simplify(definition.expression.subs(N,0)),2+3*sp.I if '3*i' in formula else 1)
        quotient=prepare('n*sin(pi*n)/sin(pi*n/2)',N,'discrete',support)
        self.assertEqual(quotient.expression,2*N*sp.cos(sp.pi*N/2))
        self.assertEqual(len(quotient.extensions),2)
        for item in quotient.extensions:
            self.assertEqual(item['family'],{'index':'k','first':'-125000','last':'124999'})
            self.assertIn('k',item['latex'])
        for n in (-500000,-499998,0,2,499996,499998):
            self.assertEqual(quotient.expression.subs(N,n),2*n*(-1 if n%4 else 1))

    def test_finite_transforms_match_direct_complex_sum_after_cancellation(self):
        source='n*sin(pi*n)/sin(pi*n/2)'
        lo,hi=-5,6
        indices=np.arange(lo,hi+1)
        samples=2*indices*np.cos(np.pi*indices/2)
        for op in ('dtft_expression','z_expression'):
            result=self.request(source,op,lo,hi)
            self.assertTrue(result['evaluated'])
            self.assertEqual(len(result['input_definition']['extensions']),2)
            formula=parse(result['result'])
            for w in (.15,1.1,-2.3):
                expected=np.dot(samples,np.exp(-1j*w*indices))
                actual=formula.subs(W,w) if op=='dtft_expression' else formula.subs(Z,np.exp(1j*w))
                self.assertAlmostEqual(complex(actual),expected,places=10)

    def test_finite_validation_keeps_domain_errors_and_explicit_overrides(self):
        bounds=(sp.Integer(-4),sp.Integer(4))
        for formula in ('1/(n-3)','1/(n^2-4)','1/(n+1/n-1/n)','tan(pi*n/2)'):
            with self.subTest(formula=formula),self.assertRaises(ValueError):
                prepare(formula,N,'discrete',bounds)
        for formula in ('1/(2*n-1)','1/(n-5)','Piecewise((4,Eq(n,2)),(1/(n-2),True))'):
            definition=prepare(formula,N,'discrete',bounds)
            self.assertTrue(all(definition.expression.subs(N,n).is_finite for n in range(-4,5)))

    def request(self,source,operation='signal_measures_expression',lo=-2,hi=2,mode='interval'):
        return execute(dict(operation=operation,expression=source,domain='discrete',
                            lower=str(lo),upper=str(hi),start=str(lo),stop=str(hi),mode=mode))

    def test_isolated_poles_are_not_zero_energy(self):
        for source,index in [('sin(pi*n)/n^2',0),('1+sin(pi*(n+1))/(n+1)^2',-1),
                             ('sin(pi*n)/(n-2)^2',2)]:
            for op in ('signal_measures_expression','signal_measures_window'):
                with self.subTest(source=source,operation=op),self.assertRaisesRegex(ValueError,f'n={index}'):
                    self.request(source,op)
            with self.assertRaisesRegex(ValueError,f'n={index}'):
                self.request(source,mode='global')

    def test_missing_integer_support_never_becomes_an_implicit_zero_branch(self):
        for source in ('Piecewise((sin(pi*n)/sin(pi*n/2),n>=0))',
                       'Piecewise((1,n<0),(3,n>0))','Piecewise((1,n==0))'):
            with self.subTest(source=source),self.assertRaisesRegex(ValueError,'sin valor'):
                self.request(source,mode='global')
            with self.assertRaisesRegex(ValueError,'sin valor'):
                self.request(source,'dtft_expression','-oo','oo')
        gap='Piecewise((1,n<=0),(2,n>=1))'
        self.assertEqual(self.request(gap)['energy']['exact'],'11')
        positive='Piecewise((sin(pi*n)/sin(pi*n/2),n>=0))'
        self.assertEqual(self.request(positive,lo=0,hi=3)['energy']['exact'],'8')

    def test_explicit_sample_and_inactive_support_override_the_pole(self):
        for source,lo,hi,values in (
            ('sin(pi*n)/n^2',1,2,[0,0]),
            ('sin(pi*n)/n^2*Step(n-1)',-1,1,[0,0,0]),
            ('Piecewise((3+4*i,Eq(n,0)),(sin(pi*n)/n^2,True))',-1,1,[0,3+4j,0]),
            ('1/(2*n-1)',0,1,[-1,1]),
            ('sin(pi*n)/(pi*n)',-1,1,[0,1,0]),
            ('sin(pi*n)/sin(pi*n)',-1,1,[1,1,1]),
        ):
            with self.subTest(source=source):
                energy=sum(abs(x)**2 for x in values)
                result=self.request(source,lo=lo,hi=hi)
                self.assertAlmostEqual(result['energy']['approximation'],energy)
                window=self.request(source,'signal_measures_window',lo,hi)
                np.testing.assert_allclose([complex(*v) for v in window['samples']],values,atol=1e-14)

    def test_periodic_limits_agree_with_samples_and_cycle_means(self):
        for source,cycle in (
            ('sin(pi*n)/sin(pi*n/2)',[2,0,-2,0]),
            ('sin(pi*n)/cos(pi*n/2)',[0,2,0,-2]),
            ('sin(pi*n)/sin(pi*n/3)',[3,0,0,3,0,0]),
            ('sin(pi*n)/sin(3*pi*n/2)',[2/3,0,-2/3,0]),
            ('1/cos(pi*n/3)',[1,2,-2,-1,-2,2]),
        ):
            with self.subTest(source=source):
                expected=[cycle[n%len(cycle)] for n in range(-9,7)]
                window=self.request(source,'signal_measures_window',-9,6)
                np.testing.assert_allclose([complex(*v) for v in window['samples']],expected,atol=1e-13)
                self.assertAlmostEqual(self.request(source,lo=-9,hi=6)['energy']['approximation'],np.dot(expected,expected))
                for mode in ('global','periodic'):
                    result=self.request(source,mode=mode)
                    self.assertEqual(result['energy']['status'],'divergent')
                    self.assertAlmostEqual(result['mean_square']['approximation'],np.mean(np.square(cycle)))

    def test_windowed_periodic_holes_match_direct_numeric_evaluation(self):
        for source,energy in (
            ('sin(pi*n)/sin(pi*n/2)*Step(n)',8),
            ('Piecewise((1,Eq(n,0)),(sin(pi*n)/sin(pi*n/2),True))',9),
            ('n*sin(pi*n)/sin(pi*n/2)',32),
        ):
            with self.subTest(source=source):
                self.assertEqual(self.request(source)['energy']['approximation'],energy)
                for op in ('signal_measures_window','signal_measures_numerical'):
                    self.assertAlmostEqual(self.request(source,op)['energy'],energy)

    def test_recurring_pole_checks_only_active_indices(self):
        source='sin(pi*n)/sin(pi*n/2)^2'
        for op in ('signal_measures_expression','signal_measures_window','z_expression','dtft_expression'):
            with self.subTest(operation=op),self.assertRaises(ValueError):
                self.request(source,op,-4,-2)
        self.assertEqual(self.request(source,lo=3,hi=3)['energy']['exact'],'0')
        with self.assertRaisesRegex(ValueError,'n=-'):
            self.request(source,'z_expression','-oo',-1)

    def test_periodic_pairs_preserve_phase_and_convergence(self):
        source='sin(pi*n)/sin(pi*n/2)'
        for lower,upper,expected in [('0','oo',2*Z**2/(Z**2+1)),('-oo','-1',-2*Z**2/(Z**2+1))]:
            result=self.request(source,'z_expression',lower,upper)
            self.assertTrue(result['evaluated'])
            self.assertEqual(sp.cancel(parse(result['result'])-expected),0)
        bilateral=self.request(source,'z_expression','-oo','oo')
        self.assertTrue(bilateral['convergence_empty'])
        spectrum=self.request(source,'dtft_expression','-oo','oo')
        self.assertTrue(spectrum['evaluated'])
        self.assertEqual(spectrum['result'],bilateral['boundary_dtft'])
        distribution=parse(spectrum['result'])
        train,=distribution.atoms(ImpulseTrain)
        self.assertEqual(train.args[0],W)
        self.assertEqual(sp.simplify(train.args[1]-sp.pi/2),0)
        weight=distribution.xreplace({train:sp.S.One})
        for k in range(-4,5):
            expected=2*sp.pi if k%2 else 0
            self.assertEqual(sp.simplify(weight.subs(W,k*sp.pi/2)),expected)

    def test_unresolved_nonperiodic_poles_need_explanation(self):
        with self.assertRaisesRegex(ValueError,'soporte'):
            self.request('n*sin(pi*n)/sin(pi*n/2)^2',mode='global')

    def test_nonperiodic_envelopes_preserve_harmonic_limits(self):
        for source,expected in (
            ('n*sin(pi*n)/sin(pi*n/2)',lambda n:2*n*np.cos(np.pi*n/2)),
            ('(n-1)*sin(pi*(n-1))/sin(pi*(n-1)/2)',lambda n:2*(n-1)*np.sin(np.pi*n/2)),
            ('n*sin(pi*n)/sin(pi*n)',lambda n:n),
            ('exp(-abs(n))*sin(pi*n)/sin(pi*n/3)',lambda n:np.where(n%3==0,3*np.exp(-np.abs(n)),0)),
            ('(1/2)^n*sin(pi*n)/cos(pi*n/2)',lambda n:2*.5**n*np.sin(np.pi*n/2)),
        ):
            with self.subTest(source=source):
                samples=self.request(source,'signal_measures_window',-8,8)['samples']
                np.testing.assert_allclose([complex(*v) for v in samples],expected(np.arange(-8,9)),atol=1e-12)
        decay=self.request('2^(-abs(n))*sin(pi*n)/sin(pi*n/2)',mode='global')
        # Only even samples remain. Sum 4 + 8 * sum(16**(-k), k>=1).
        self.assertEqual(decay['energy']['exact'],'68/15')
        self.assertEqual(decay['mean_square']['exact'],'0')

    def test_envelope_z_matches_geometric_derivative_and_both_regions(self):
        for source,expected,radius in (
            ('n*sin(pi*n)/sin(pi*n/2)',-4*Z**2/(Z**2+1)**2,1),
            ('(1/2)^n*sin(pi*n)/sin(pi*n/2)',8*Z**2/(4*Z**2+1),sp.S.Half),
        ):
            for lower,upper,sign in [('0','oo',1),('-oo','-1',-1)]:
                with self.subTest(source=source,lower=lower):
                    result=self.request(source,'z_expression',lower,upper)
                    branch,=result['branches']
                    self.assertEqual(sp.cancel(parse(branch['expression'])-sign*expected),0)
                    condition=parse(branch['condition'])
                    for factor in (sp.S.Half,1,2):
                        self.assertEqual(condition.subs(Z,sp.I*radius*factor),sign*(factor-1)>0)

    def test_growth_requires_a_surviving_tone_after_alias_cancellation(self):
        for expr,domain in [('n*sin(pi*n)/sin(pi*n/2)','discrete'),
                            ('n^2*exp(i*n)+n*sin(n)','discrete'),('t*cos(t)','continuous')]:
            with self.subTest(expr=expr):
                result=execute(dict(operation='signal_measures_expression',expression=expr,domain=domain,mode='global'))
                for field in ('energy','mean_square','rms'):
                    self.assertEqual(result[field]['status'],'divergent')
        coherent=self.request('n*(cos(pi*n/4)-cos(9*pi*n/4))+3',mode='global')
        self.assertEqual(coherent['mean_square']['exact'],'9')
