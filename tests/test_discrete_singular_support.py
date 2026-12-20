"""Preserve integer samples before trigonometric simplification."""
import unittest

import numpy as np
import sympy as sp

from signallab_pc.periodic_signals import ImpulseTrain
from signallab_pc.symbolic import execute,parse,W,Z


class DiscreteSingularSupport(unittest.TestCase):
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

    def test_nonperiodic_infinite_support_needs_explanation(self):
        with self.assertRaisesRegex(ValueError,'soporte'):
            self.request('n*sin(pi*n)/sin(pi*n/2)',mode='global')
