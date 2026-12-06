"""Exact state-space conversions, mode checks and clock-preserving exchange."""
import unittest

import numpy as np
import sympy as sp

from signallab_pc.cas_engine import calculate, empty_state, restore
from signallab_pc.cas_import import import_result
from signallab_pc.cas_transfer import payload, saved_answer
from signallab_pc.project import decode
from signallab_pc.state_space import StateModel
from signallab_pc.symbolic import S, Z, execute


class WorksheetStates(unittest.TestCase):
    def setUp(self):
        self.state=empty_state()
        self.cell=0

    def evaluate(self, source):
        self.cell+=1
        self.answer=calculate(dict(source=source,state=self.state,cell=self.cell))
        self.state=self.answer['state']
        return restore(self.state['results'][str(self.cell)])

    def import_value(self, value):
        self.cell+=1
        self.answer=import_result(dict(payload=payload(value),state=self.state,cell=self.cell))
        self.state=self.answer['state']

    def test_exact_multiport_channel_and_index_validation(self):
        self.evaluate('ss(matrix([[0,1],[-2,-3]]),eye(2),eye(2),matrix([[0,5],[7,0]]))')
        upper=self.evaluate('ss2tf(r1,2,1)')
        lower=self.evaluate('ss2tf(r1,1,2)')
        # The off-diagonal cofactors of sI−A are 1 and −2.
        self.assertEqual(sp.cancel(upper-5-1/((S+1)*(S+2))),0)
        self.assertEqual(sp.cancel(lower-7+2/((S+1)*(S+2))),0)
        with self.assertRaisesRegex(ValueError,'entrada.*salida'):
            self.evaluate('ss2tf(r1)')
        with self.assertRaisesRegex(ValueError,'entre 1 y 2'):
            self.evaluate('ss2tf(r1,3,1)')

    def test_clock_survives_state_and_transfer_roundtrips(self):
        model=StateModel([[.5]],[[1,2]],[[3],[4]],[[0,3],[0,0]],dt=.125)
        self.import_value(model)
        original=self.evaluate('ss2tf(r1,2,1)')
        np.testing.assert_allclose([complex(original.subs(Z,np.exp(.125j*w))) for w in (0.,1.,4.)],
                                   model.response([0.,1.,4.])[:,0,1],rtol=1e-14)
        self.assertEqual(self.answer['result_status'],'conditioned')
        self.assertIn('approximate', self.answer['result_qualifiers'])
        self.assertEqual(self.answer['system_context']['period'],.125)
        self.evaluate('tf2ss(r2,z)')
        stored={'cas_answer':saved_answer(self.answer,self.state,self.cell)}
        self.import_value(stored)
        recovered=execute(dict(operation='cas_state_record',encoded_value=self.answer['encoded_value'],
                               state_record=self.answer['state_record']))
        exported=decode(recovered['type'],recovered['data'])
        self.assertEqual(exported.dt,.125)
        np.testing.assert_allclose(exported.B,[[1]])
        np.testing.assert_allclose(exported.C,[[6]])
        self.assertEqual(self.evaluate('ss2tf(r4)'),original)
        with self.assertRaisesRegex(ValueError,'difiere del reloj'):
            self.evaluate('tf2ss(r2,z,1/4)')

    def test_causal_realization_handles_delay_but_rejects_advance_and_wrong_region(self):
        realized=self.evaluate('tf2ss(z^(-2),z,1/10)')
        self.assertEqual(realized[0],sp.Matrix([[0,0],[1,0]]))
        self.assertEqual(self.evaluate('ss2tf(r1)'),Z**-2)
        with self.assertRaisesRegex(ValueError,'avance'):
            self.evaluate('tf2ss(z,z,1/10)')
        with self.assertRaisesRegex(ValueError,'derivadores'):
            self.evaluate('tf2ss(s+1,s)')
        with self.assertRaisesRegex(ValueError,'otro dominio'):
            self.evaluate('tf2ss(tf([1],[1],s),z,1/10)')
        self.evaluate('laplace(exp(t)*Step(-t),t,s,bilateral)')
        with self.assertRaisesRegex(ValueError,'anticausal'):
            self.evaluate('tf2ss(r6,s)')

    def test_static_models_and_state_coefficients_have_valid_domains(self):
        self.evaluate('ss([],[],[],[[2]])')
        self.assertEqual(self.evaluate('ss2tf(r1)'),2)
        self.assertEqual(self.answer['coordinate_variable'],'s')
        with self.assertRaisesRegex(ValueError,'fila por salida'):
            self.evaluate('ss([[1]],[[1]],[[1]],[[1,2]])')
        with self.assertRaisesRegex(ValueError,'independientes'):
            self.evaluate('ss([[t]],[[1]],[[1]],[[0]])')
        with self.assertRaisesRegex(ValueError,'período'):
            self.evaluate('tf2ss(1/z,z)')

    def test_an_edited_tuple_does_not_inherit_a_model_clock(self):
        self.evaluate('ss([[1]],[[1]],[[1]],[[0]],1/8)')
        record=self.answer['state_record']
        value=self.evaluate('(r1[0],r1[1],r1[2],matrix([[2]]))')
        self.assertEqual(value[3],sp.Matrix([[2]]))
        self.assertNotIn('state_record',self.answer)
        with self.assertRaisesRegex(ValueError,'asignar su dominio y reloj'):
            self.evaluate('ss2tf(r2)')
        with self.assertRaisesRegex(ValueError,'antes de llevar el modelo'):
            execute(dict(operation='cas_state_record',encoded_value=self.state['results']['2'],state_record=record))

    def test_canonical_roundtrip_does_not_require_solving_the_poles(self):
        transfer='1/(s^5+a*s+1)'
        self.evaluate(f'tf2ss({transfer},s)')
        self.evaluate('ss2tf(r1)')
        self.evaluate('tf2ss(r2,s)')
        self.assertEqual(self.evaluate('ss2tf(r3)'),1/(S**5+sp.Symbol('a')*S+1))

    def test_modes_and_eigenvectors_are_checked_separately_from_channel_cancellation(self):
        self.evaluate('ss(matrix([[-1,0],[0,2]]),matrix([[1],[0]]),matrix([[1,0]]),matrix([[0]]))')
        self.assertEqual(self.evaluate('ss2tf(r1)'),1/(S+1))
        modes=self.evaluate('eigenvectors(r1[0])')
        self.assertEqual({value:multiplicity for value,multiplicity,_ in modes},{-1:1,2:1})
        jordan=sp.Matrix([[2,1],[0,2]])
        (value,multiplicity,basis),=self.evaluate('eigenvectors(matrix([[2,1],[0,2]]))')
        self.assertEqual((value,multiplicity,len(basis)),(2,2,1))
        self.assertEqual(jordan*basis[0],value*basis[0])
        self.assertNotEqual(basis[0],sp.zeros(2,1))
