"""Mathematical oracles for exact transfer and response commands."""
import unittest

import sympy as sp

from signallab_pc.cas_engine import calculate, empty_state, restore
from signallab_pc.cas_import import import_result
from signallab_pc.cas_transfer import payload
from signallab_pc.filters import Transfer
from signallab_pc.symbolic import N, S, T, Z, execute


class WorksheetLTI(unittest.TestCase):
    def setUp(self):
        self.state = empty_state()
        self.cell = 0

    def run_cas(self, source):
        self.cell += 1
        self.answer = calculate(dict(source=source,cell=self.cell,state=self.state))
        self.state = self.answer['state']
        return restore(self.state['results'][str(self.cell)])

    def test_transfer_conventions_parameter_guard_and_exact_desktop_export(self):
        analog = self.run_cas('tf([1,0,4],[1,0,2],s)')
        self.assertEqual(analog,(S**2+4)/(S**2+2))
        digital = self.run_cas('tf([1,0,4],[1,0,2],z)')
        self.assertEqual(digital,(Z**2+4)/(Z**2+2))
        delayed = self.run_cas('tf([0,1],[1],z)')
        self.assertEqual(delayed,1/Z)
        self.run_cas('tf([a],[a,2*a],z)')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.run_cas('subst(r4,a,0)')
        with self.assertRaisesRegex(ValueError,'a0'):
            self.run_cas('tf([1],[0,1],z)')
        desktop = execute(dict(operation='system_formula',expression='z^2/(z-1/2)',domain='digital'))
        self.assertEqual(desktop['advance'],1)
        imported = import_result(dict(payload=payload({'result':desktop,'request':{'domain':'digital'}}),cell=1))
        self.assertEqual(sp.cancel(restore(imported['encoded_value'])-Z**2/(Z-sp.S.Half)),0)

    def test_roots_count_multiplicity_after_exact_cancellation_and_include_origin(self):
        self.assertEqual(self.run_cas('poles(tf([1,-1],[1,-2,1],s),s)'),{1:1})
        self.assertEqual(self.run_cas('poles(1/(s^2+1)^2,s)'),{-sp.I:2,sp.I:2})
        self.assertEqual(self.run_cas('poles(1/z^2,z)'),{0:2})
        self.assertEqual(self.run_cas('zeros_of(z^3/(z+1),z)'),{0:3})
        with self.assertRaisesRegex(ValueError,'transferencia nula'):
            self.run_cas('zeros_of(0,z)')

    def test_bibo_requires_the_right_region_and_uses_exact_boundaries(self):
        for formula,expected in (
            ('bibo(1/(s-1),s,right)',sp.false),('bibo(1/(s-1),s,left)',sp.true),
            ('bibo(1/s,s,right)',sp.false),('bibo(s^2+1,s)',sp.false),
            ('bibo(z/(z-2),z,left)',sp.true),('bibo(z/(z-1),z,right)',sp.false),
            ('bibo(z/(z-1+10^(-30)),z,right)',sp.true),
            ('bibo(z/(z-1-10^(-30)),z,right)',sp.false),
        ):
            with self.subTest(formula=formula):
                self.assertIs(self.run_cas(formula),expected)
        with self.assertRaisesRegex(ValueError,'ROC'):
            self.run_cas('bibo(1/(s+1),s)')

    def test_adjacent_z_poles_do_not_round_to_the_same_roc_endpoint(self):
        eps=sp.Rational(1,10**90)
        larger=1-eps
        closer_to_zero=1-2*eps
        # Both denominators are indistinguishable at the numerical
        # precision used for the samples and the abbreviated display.
        for expression in (Z/(Z-larger)+Z/(Z-closer_to_zero),
                           1/((Z-larger)*(Z-closer_to_zero))):
            for mode,exact in (('right',sp.Tuple(larger,sp.oo)),
                               ('left',sp.Tuple(0,closer_to_zero))):
                with self.subTest(expression=expression,mode=mode):
                    result=execute(dict(operation='z_inverse_expression',expression=expression,roc=mode,include_samples=False))
                    self.assertEqual(restore(result['roc_bounds_encoded']),exact)

    def test_discrete_responses_match_a_running_geometric_sum(self):
        impulse = self.run_cas('impulse_response(tf([1],[1,-1/2],z),z,right)')
        step = self.run_cas('step_response(tf([1],[1,-1/2],z),z,right)')
        self.assertEqual(step,(2-2**(-N))*sp.Heaviside(N,1))
        for index in range(-2,7):
            self.assertEqual(impulse.subs(N,index),sp.S.Half**index if index>=0 else 0)
            self.assertEqual(step.subs(N,index),sum(sp.S.Half**k for k in range(index+1)))
        self.assertEqual(self.run_cas('step_response(1-z^(-1),z,right)'),sp.KroneckerDelta(N,0))

    def test_twosided_system_step_inversion_uses_the_intersection(self):
        response = self.run_cas('step_response(1/(s+1)+1/(s-2),s,0)')
        # Integrate the original impulse from minus infinity to the moving time.
        t = sp.Symbol('point',positive=True)
        self.assertEqual(sp.simplify(response.subs(T,-t)+sp.exp(-2*t)/2),0)
        self.assertEqual(sp.simplify(response.subs(T,t)-(sp.S.Half-sp.exp(-t))),0)
        self.assertEqual(self.run_cas('step_response(1,s,left)'),sp.Heaviside(T))
        with self.assertRaisesRegex(ValueError,'no se superponen'):
            self.run_cas('step_response(1/(s+2),s,left)')
        with self.assertRaisesRegex(ValueError,'no se superponen'):
            self.run_cas('step_response(z/(z-1/2),z,left)')

    def test_response_reuses_imported_roc_and_numerical_provenance(self):
        model = Transfer([1],[1,-2],roc={'mode':'left'},sample_period_s=.125)
        restored = import_result(dict(payload=payload(model),cell=1))
        self.state,self.cell = restored['state'],1
        self.assertEqual(self.state['result_contexts']['1']['system_context']['period'],.125)
        self.assertEqual(self.run_cas('impulse_response(r1,z)').subs(N,-2),-sp.Rational(1,4))
        self.assertEqual(self.answer['result_status'],'approximate')
        response = self.run_cas('step_response(r1,z)')
        self.assertEqual([sp.simplify(response.subs(N,index)) for index in (-3,-1,0,1)],
                         [-sp.Rational(1,4),-1,-1,-1])
        self.assertIs(self.run_cas('bibo(r1,z)'),sp.true)

    def test_response_inherits_a_certified_laplace_strip_from_the_worksheet(self):
        self.run_cas('laplace(exp(2*t)*Step(-t),t,s,bilateral)')
        response = self.run_cas('impulse_response(r1,s)')
        self.assertEqual(response,sp.exp(2*T)*sp.Heaviside(-T))
        with self.assertRaisesRegex(ValueError,'no coincide con la de origen'):
            self.run_cas('impulse_response(r1,s,right)')
