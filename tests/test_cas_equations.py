"""Check exact initial-value solutions and their valid time intervals."""
import unittest

import numpy as np
import sympy as sp
from scipy.integrate import quad

from signallab_pc.cas_engine import calculate, empty_state, restore
from signallab_pc.cas_import import import_result
from signallab_pc.cas_transfer import can_send,payload
from signallab_pc.continuous_expression import sample_continuous
from signallab_pc.result_expressions import destination_bound
from signallab_pc.symbolic import N,T,execute


class WorksheetEquations(unittest.TestCase):
    def setUp(self):
        self.state=empty_state()
        self.cell=0

    def evaluate(self, source):
        self.cell+=1
        self.answer=calculate(dict(source=source,cell=self.cell,state=self.state))
        self.state=self.answer['state']
        return restore(self.state['results'][str(self.cell)])

    def test_impulsive_ode_keeps_the_domain_and_distinguishes_the_jump(self):
        result=self.evaluate('ode_solve([1,1],3*Dirac(t),[2])')
        self.assertEqual(result,5*sp.exp(-T)*sp.Heaviside(T))
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(r1,t,-1)')
        self.assertEqual(self.evaluate('limit(r1,t,0,right)'),5)
        self.assertEqual(self.evaluate('subst(r1,t,1)'),5/sp.E)

    def test_finite_time_integration_resolves_cases_without_a_closed_laplace_route(self):
        for coefficients,source,forcing,initial in (
            ('[0,1]','exp(t^2)',lambda t: np.exp(t*t),2),
            ('[1,1]','1/(1+t)',lambda t: np.exp(t)/(1+t),0),
        ):
            with self.subTest(source=source):
                result=self.evaluate(f'ode_solve({coefficients},{source},[{initial}])')
                self.assertFalse(result.has(sp.Integral,sp.InverseLaplaceTransform))
                self.assertEqual(self.answer['result_status'],'conditioned')
                times=np.linspace(.125,.625,5)
                expected=[initial+quad(forcing,0,t)[0] for t in times]
                if initial==0:expected=np.exp(-times)*expected
                sampled=sample_continuous(self.answer['expression'],times[0],times[1]-times[0],len(times))
                np.testing.assert_allclose(sampled.values,expected,rtol=2e-13)
                self.assertIsNone(execute(dict(operation='ode',expression=source,
                                               coefficients=['0','1'] if initial else ['1','1'],
                                               initial=[str(initial)]))['Y(s)'])

    def test_nonzero_start_history_and_removable_sample_match_direct_recurrence(self):
        result=self.evaluate('recurrence([1,-1/2],1,4,[4])')
        last=sp.Integer(4)
        for index in range(4,8):
            last=1+last/2
            self.assertEqual(result.subs(N,index),last)
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(r1,n,3)')
        with self.assertRaisesRegex(ValueError,'índices|índice inicial'):
            self.evaluate('recurrence([1,-1/2],1,1/2)')
        sinc=self.evaluate('recurrence([1,-1/2],sin(pi*(n-4))/(pi*(n-4)),4)')
        self.assertEqual(sinc.subs(N,4),1)
        self.assertEqual(sinc.subs(N,5),sp.S.Half)

    def test_parameter_change_requires_recomputing_degenerate_modes(self):
        self.evaluate('recurrence([1,-1-a,a],0,0,[1,0])')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(r1,a,1)')
        self.assertEqual(self.evaluate('recurrence([1,-2,1],0,0,[1,0])'),N+2)
        self.evaluate('ode_solve([a],1,[])')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(r4,a,0)')

    def test_sheet_import_preserves_bound_and_pending_equation_definition(self):
        request=dict(operation='difference_equation',coefficients=['1','-1/2'],
                     expression='sin(n^2)',start=4,include_samples=False)
        result=execute(request)
        record={'request':request,'result':result}
        self.assertFalse(result['closed_form'])
        self.assertTrue(can_send(record))
        imported=import_result(dict(payload=payload(record),cell=1))
        self.state,self.cell=imported['state'],1
        self.assertEqual(imported['result_status'],'pending')
        self.assertIsInstance(restore(imported['encoded_value']),sp.Sum)
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(r1,n,3)')
        with self.assertRaisesRegex(ValueError,'condiciones de validez'):
            destination_bound({'request':request,'result':result},'fourier_direct')

    def test_an_unevaluated_integral_can_roundtrip_without_losing_its_bound(self):
        result=self.evaluate('ode_solve([1,1],1/(t^2+1),[0])')
        self.assertTrue(result.has(sp.Integral))
        self.assertEqual(self.answer['result_status'],'pending')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(r1,t,-1)')
