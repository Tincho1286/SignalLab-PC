"""From a bilateral Z series to its ordinary Fourier boundary and consumers."""
import unittest
import numpy as np
from numpy.testing import assert_allclose
import sympy as sp

from signallab_pc.analytic_frequency import _sample, analyze_expression
from signallab_pc.cas_engine import calculate, restore
from signallab_pc.cas_import import import_result
from signallab_pc.cas_transfer import payload
from signallab_pc.result_expressions import expression_result, frequency_validity
from signallab_pc.result_summary import transform_summary
from signallab_pc.symbolic import execute, parse, W


def direct(source, lower='-oo', upper='oo', operation='z_expression'):
    request = dict(operation=operation, expression=source, lower=lower, upper=upper)
    return dict(request=request, result=execute(request))


def analyze(record, omega):
    request = dict(operation='system_frequency_expression', domain='digital',
                   expression=record['result']['boundary_dtft'], source_calculation=record)
    return analyze_expression(execute(request), request, np.array(omega,dtype=float))


class UnitCircle(unittest.TestCase):
    def test_absolute_convergence_only_on_the_unit_circle(self):
        record = direct('1/(1+abs(n))^2')
        result = record['result']
        self.assertTrue(result['convergence_empty'])
        self.assertFalse(result['evaluated'])
        self.assertEqual(frequency_validity(record),'True')
        self.assertEqual(expression_result(record).units,'rad/muestra')
        self.assertNotIn('inverse_roc_spec',result)
        # At DC use Basel's sum twice minus the double-counted centre.
        # At pi the alternating sum gives pi²/12 on each half.
        exact,data = analyze(record,[0,np.pi,2*np.pi])
        self.assertEqual(exact['masked_frequency_samples'],0)
        assert_allclose(data.response, np.pi**2 / np.array([3,6,3])-1, atol=1e-13)
        self.assertTrue(np.isnan(data.delay[[0,2]]).all())
        self.assertAlmostEqual(data.delay[1],0)
        imported = import_result(dict(cell=1,payload=payload(record)))
        answer = calculate(dict(cell=2,state=imported['state'],source='subst(r1,w,0)'))
        self.assertEqual(restore(answer['state']['results']['2']),sp.pi**2/3-1)

    def test_conditional_resonances_propagate_to_report_cas_and_graph(self):
        record = direct('1/(1+abs(n))')
        result = record['result']
        condition = frequency_validity(record)
        self.assertNotEqual(condition,'True')
        self.assertIn(condition,transform_summary(**record).plain_text())
        self.assertIn(condition,expression_result(record).conditions)
        self.assertEqual(result['boundary_dtft'],direct('1/(1+abs(n))',operation='dtft_expression')['result']['result'])
        exact,data = analyze(record,[-2*np.pi,-np.pi,0,np.pi,2*np.pi])
        self.assertEqual(exact['masked_frequency_samples'],3)
        self.assertTrue(np.isnan(data.response[::2]).all())
        assert_allclose(data.response[1::2],2*np.log(2)-1,atol=1e-14)
        imported = import_result(dict(cell=1,payload=payload(record)))
        with self.assertRaisesRegex(ValueError,'dominio'):
            calculate(dict(cell=2,state=imported['state'],source='subst(r1,w,0)'))
        answer = calculate(dict(cell=2,state=imported['state'],source='subst(r1,w,pi)'))
        self.assertEqual(restore(answer['state']['results']['2']),2*sp.log(2)-1)

    def test_growth_is_not_pending_or_a_transfer_on_the_unit_circle(self):
        for source,lo,hi in [('2^n','0','oo'),('(1/2)^n','-oo','0'),
                             ('n*2^n','0','oo'),('2^abs(n)','-oo','oo'),
                             ('2^n*step(n)','-oo','oo')]:
            with self.subTest(source=source):
                record = direct(source,lo,hi,'dtft_expression')
                self.assertEqual(record['result']['calculation_status']['code'],'no_convergence')
                self.assertIsNone(expression_result(record))
        self.assertNotIn('boundary_dtft',direct('2^abs(n)')['result'])
        with self.assertRaisesRegex(ValueError,'diverge'):
            calculate(dict(cell=1,source='dtft(2^n,n,w,0,oo)'))

    def test_finite_window_and_opposite_tail_remain_valid(self):
        finite = direct('2^n','-2','4','dtft_expression')['result']
        left = direct('2^n','-oo','0','dtft_expression')['result']
        for response,reference in [(finite,sum(2**n for n in range(-2,5))),(left,2)]:
            self.assertTrue(response['evaluated'])
            self.assertEqual(float(parse(response['result']).subs(W,0)),reference)
        shifted = direct('(1/2)^abs(n-3)')['result']
        self.assertEqual(shifted['inverse_roc_spec']['mode'],'radius')
        radius = shifted['inverse_roc_spec']['radius']
        self.assertTrue(0.5 < radius < 2)

    def test_complex_polylog_vectorization_and_branch(self):
        import mpmath as mp
        points = np.array([-1.,-0.01,1e-30,0.1,0.5,2.])
        for order in (1,2,3):
            actual = _sample(sp.polylog(order,W),points)
            with mp.workdps(65):
                expected = [complex(mp.polylog(order,float(x))) for x in points]
            assert_allclose(actual,expected,atol=0,rtol=2e-13)
        varying = _sample(sp.polylog(W,sp.Rational(1,2)),np.array([0.,1.,2.]))
        assert_allclose(varying,[1,np.log(2),np.pi**2/12-np.log(2)**2/2],rtol=2e-14)

    def test_absolute_tail_matches_a_finite_sum_with_certified_remainder(self):
        omega = np.linspace(-np.pi,np.pi,4097)
        _, data = analyze(direct('1/(1+abs(n))^2'),omega)
        # Fold the finite series into N bins before applying an independent
        # FFT. The integral test bounds both missing tails uniformly in w.
        half = 262144
        n = np.arange(-half,half+1)
        folded = np.bincount(n%4096,weights=1/(1+abs(n))**2,minlength=4096)
        reference = np.fft.fftshift(np.fft.fft(folded))
        assert_allclose(data.response[:-1],reference,atol=2/half,rtol=0)
        self.assertAlmostEqual(data.response[-1],data.response[0])
