"""Integer support, independently sampled at and between every transition."""
import unittest

import numpy as np
import sympy as sp

from signallab_pc.cas_engine import restore
from signallab_pc.difference_equations import (
    NoRationalTransform, intervals, segments, solve, unilateral,
)
from signallab_pc.expression_definition import fold_discrete_gates
from signallab_pc.symbolic import N, Z, parse


class GateSupport(unittest.TestCase):
    def test_gated_transform_pair_matches_independent_finite_fourier_sum(self):
        from signallab_pc.symbolic import W, execute
        source='(1+i)*step(n+2)*step(2-n)-3*impulse(n+1)+step(n-3)'
        indices=np.arange(-4,6)
        samples=np.array([0,0,1+1j,-2+1j,1+1j,1+1j,1+1j,1,1,1])
        for operation in ('dtft_expression','z_expression'):
            result=execute(dict(operation=operation,expression=source,lower='-4',upper='5'))
            self.assertTrue(result['evaluated'])
            formula=parse(result['result'])
            for w in (.32,-.9,2.1):
                expected=np.dot(samples,np.exp(-1j*indices*w))
                actual=formula.subs(W,w) if operation=='dtft_expression' else formula.subs(Z,np.exp(1j*w))
                self.assertAlmostEqual(complex(actual),expected,places=11)

    def test_cancellation_during_transition_sweep_allows_clean_retry(self):
        from signallab_pc.jobs import OperationCancelled, observe
        value=parse('step(n-2)+step(n-1)+step(n)')
        calls=[]
        def interrupt(fraction):
            calls.append(fraction)
            if len(calls)==5:
                raise OperationCancelled()
        with self.assertRaises(OperationCancelled),observe(interrupt):
            fold_discrete_gates(value)
        rebuilt=fold_discrete_gates(value)
        self.assertEqual([rebuilt.subs(N,k) for k in range(-1,4)],[0,1,2,3,3])

    def test_long_staircase_has_only_reachable_integer_intervals(self):
        signal = parse('+'.join(f'{k+1}*step(n-{k})' for k in range(32)))
        grouped = fold_discrete_gates(signal)
        self.assertEqual(len(grouped.args), 33)
        for n in range(-1, 35):
            length = min(32, n+1)
            self.assertEqual(grouped.subs(N,n), length*(length+1)//2)

    def test_closed_solution_matches_direct_feedback_before_and_after_edges(self):
        source = 'step(2*n+3)*step(5-2*n)+3*impulse(n-1)-2*impulse(n+1)'
        result = solve(dict(coefficients=['2','-1'], expression=source,
                            initial=['3'], rest=False, start=-3, count=10))
        exact = restore(result['cas_encoded'])
        self.assertTrue(result['closed_form'])
        previous = sp.Integer(3)
        for i, n in enumerate(range(-3, 7)):
            drive = int(-1 <= n <= 2) + 3*int(n==1) - 2*int(n==-1)
            previous = (previous+drive)/2
            self.assertEqual(sp.simplify(exact.subs(N,n)-previous), 0)
            self.assertEqual(result['numeric_samples'][i],[float(previous),0])

    def test_impulse_and_half_height_share_an_edge(self):
        source = parse('Heaviside(n+2)-Heaviside(n-1)+3*impulse(n-1)')
        expected = [0,sp.S.Half,1,1,sp.Rational(7,2),0]
        actual = fold_discrete_gates(source)
        self.assertEqual([actual.subs(N,n) for n in range(-3,3)],expected)
        self.assertEqual(sp.cancel(unilateral(source,-3)-sum(
            value/Z**i for i,value in enumerate(expected))),0)

    def test_inactive_pole_and_non_geometric_samples(self):
        result=solve(dict(coefficients=['1','-1'],count=8,
                          expression='(step(n-3)-step(n-6))/(n-2)'))
        exact=restore(result['cas_encoded'])
        expected=[0,0,0,1,sp.Rational(3,2)]+[sp.Rational(11,6)]*3
        self.assertEqual([sp.simplify(exact.subs(N,n)) for n in range(8)],expected)
        np.testing.assert_allclose(np.array(result['numeric_samples'])[:,0],list(map(float,expected)))

    def test_interval_decomposition_matches_direct_sums_at_integer_samples(self):
        for source in ('step(n-2)*step(4-n)+impulse(n-3)',
                       'step(n-1)*step(-n-1)', 'step(n-2)*impulse(n+1)',
                       'impulse(n-50)+n*step(-2*n+1)',
                       'Piecewise((n,n<0),(2,n<3),(0,True))',
                       'Piecewise((1,Eq(n,1)),(2,(n<0)|(n>2)),(0,True))'):
            with self.subTest(source=source):
                value=parse(source)
                parts=segments(value,-4,5)
                for n in range(-4,6):
                    computed=sum(a.subs(N,n) for a,l,u in parts if l<=n<=u)
                    self.assertEqual(sp.simplify(computed-value.subs(N,n)),0)

    def test_unknown_endpoints_are_never_silently_discarded(self):
        a=sp.Symbol('a',real=True)
        for region in (sp.FiniteSet(a),sp.Interval(a,sp.oo),sp.S.Integers):
            with self.assertRaises(NoRationalTransform):
                intervals(region)
        self.assertEqual(intervals(sp.S.Reals),[(-sp.oo,sp.oo)])
        self.assertEqual(intervals(sp.FiniteSet(1,sp.S.Half)),[(1,1)])
        for gate in (sp.Heaviside(N-a),sp.Heaviside(N**2-2),sp.Heaviside(sp.sin(N)),
                     sp.Piecewise((N,a>0),(0,True))):
            with self.assertRaises(NoRationalTransform):
                segments(gate,-2,3)
        with self.assertRaisesRegex(ValueError,'sin definir'):
            segments(sp.Piecewise((1,N<0)),-1,2)

    def test_nonlinear_and_parameterized_transitions_keep_their_conditions(self):
        for source in ('step(n^2-3)+step(n-1)','step(n-a)+impulse(n-1)',
                       'step(n/2-1)+step(3-n)', 'step(1-n)+step(n-1)'):
            original=parse(source)
            grouped=fold_discrete_gates(original)
            parameters=original.free_symbols-{N}
            self.assertEqual(grouped.free_symbols-{N},parameters)
            for n in range(-3,6):
                for a in (n-sp.S.Half,n,n+sp.S.Half):
                    point={N:n,**{parameter:a for parameter in parameters}}
                    self.assertEqual(grouped.subs(point),original.subs(point))
