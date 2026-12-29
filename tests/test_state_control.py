import math
from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.state_control import design_lqr, design_placement
from signallab_pc.state_space import StateModel


class LQRTests(unittest.TestCase):
    def test_lqr_rejects_unreliable_riccati_solutions_and_unstable_closure(self):
        from unittest.mock import patch
        from signallab_pc import state_control

        model = StateModel([[1]], [[1]], [[1]], [[0]])
        with self.assertRaises(TypeError):
            design_lqr(None, [[1]], [[1]])
        for value, error, reason in ((np.nan, FloatingPointError, 'rango numérico'),
                                     (-1., ValueError, 'semidefinido'),
                                     (1., ValueError, 'residuo')):
            with self.subTest(value=value), patch.object(
                    state_control, 'solve_continuous_are', return_value=np.array([[value]])):
                with self.assertRaisesRegex(error, reason):
                    design_lqr(model, [[1]], [[1]])
        with patch.object(state_control, 'solve_continuous_are', side_effect=np.linalg.LinAlgError):
            with self.assertRaisesRegex(ValueError, 'estabilizante'):
                design_lqr(model, [[1]], [[1]])
        with patch.object(np.linalg, 'eigvals', return_value=np.array([0.])):
            with self.assertRaisesRegex(ValueError, 'frontera'):
                design_lqr(model, [[1]], [[1]])
        with self.assertRaises(FloatingPointError):
            state_control._relative_residual([np.array([[np.inf]])])

    def test_continuous_scalar_riccati_solution_and_output_feedthrough(self):
        model = StateModel([[1]], [[1]], [[2]], [[.5]])
        design = design_lqr(model, [[1]], [[1]])
        gain = 1 + math.sqrt(2)
        assert_allclose(design.cost_to_go, [[gain]], rtol=1e-10, atol=1e-12)
        assert_allclose(design.gain, [[gain]], rtol=1e-10, atol=1e-12)
        self.assertLess(design.riccati_residual, 1e-10)
        self.assertAlmostEqual(design.stability_margin, math.sqrt(2))
        time, y, x = design.closed_loop.simulate([1, 1, 1], step=.25, initial=[2])
        expected = 1/math.sqrt(2) + (2 - 1/math.sqrt(2))*np.exp(-math.sqrt(2)*time)
        assert_allclose(x[:,0], expected, rtol=1e-10, atol=1e-12)
        assert_allclose(y[:,0], 2*expected + .5*(1-gain*expected), rtol=1e-10, atol=1e-12)

    def test_discrete_scalar_matches_the_positive_root_of_the_cost_equation(self):
        model = StateModel([[1]], [[1]], [[1]], [[0]], .125)
        design = design_lqr(model, [[1]], [[1]])
        expected = (1+math.sqrt(5))/2
        assert_allclose(design.cost_to_go, [[expected]], rtol=1e-10, atol=1e-12)
        assert_allclose(design.gain, [[expected/(1+expected)]], rtol=1e-10, atol=1e-12)
        assert_allclose(design.poles, [1/(1+expected)], rtol=1e-10, atol=1e-12)
        self.assertLess(design.riccati_residual, 1e-10)
        self.assertEqual(design.closed_loop.dt, .125)

    def test_complex_mimo_cost_and_poles_in_unitary_coordinates(self):
        U = np.array([[1, 1j], [1j, 1]]) / math.sqrt(2)
        A = U @ np.diag([1, -2]) @ U.conj().T
        model = StateModel(A, U, np.eye(2), np.zeros((2,2)))
        design = design_lqr(model, np.eye(2), np.eye(2))
        p = np.array([1+math.sqrt(2), -2+math.sqrt(5)])
        assert_allclose(design.cost_to_go, (U*p) @ U.conj().T, rtol=1e-10, atol=1e-12)
        assert_allclose(design.gain, p[:,None]*U.conj().T, rtol=1e-10, atol=1e-12)
        assert_allclose(np.sort(design.poles.real), [-math.sqrt(5), -math.sqrt(2)],
                        rtol=1e-10, atol=1e-12)

    def test_cost_conditions_and_unreachable_unstable_mode(self):
        stable = StateModel([[-1]], [[0]], [[0]], [[0]])
        assert_allclose(design_lqr(stable, [[0]], [[1]]).gain, [[0]])
        unreachable = StateModel([[1]], [[0]], [[1]], [[0]])
        with self.assertRaisesRegex(ValueError, 'estabilizable'):
            design_lqr(unreachable, [[1]], [[1]])
        controllable = StateModel([[1]], [[1]], [[1]], [[0]])
        with self.assertRaisesRegex(ValueError, 'detectabilidad'):
            design_lqr(controllable, [[0]], [[1]])
        with self.assertRaisesRegex(ValueError, 'positiva'):
            design_lqr(controllable, [[1]], [[0]])
        with self.assertRaisesRegex(ValueError, 'hermítica'):
            design_lqr(controllable, [[1j]], [[1]])

    def test_cancellation_during_design_does_not_produce_a_model(self):
        model = StateModel([[0]], [[1]], [[1]], [[0]])
        stop = Event()
        context = ExecutionContext(cancel=stop, progress=lambda value: stop.set() if value >= 25 else None)
        with self.assertRaises(OperationCancelled):
            design_lqr(model, [[1]], [[1]], context=context)
        assert_allclose(model.A, [[0]])


class PlacementTests(unittest.TestCase):
    def test_pole_placement_rejects_a_nonconverged_or_inaccurate_solution(self):
        from unittest.mock import patch
        from signallab_pc import state_control

        model = StateModel([[1]], [[1]], [[1]], [[0]])
        with patch.object(state_control, 'place_poles', side_effect=UserWarning('Sin convergencia')):
            with self.assertRaisesRegex(ValueError, 'asignación'):
                design_placement(model, [-2])
        with patch.object(np.linalg, 'eigvals', return_value=np.array([-0.2])):
            with self.assertRaisesRegex(ValueError, 'objetivos'):
                design_placement(model, [-2])

    def test_repeated_siso_poles_match_characteristic_coefficients(self):
        plant=StateModel([[0,1],[-1,-2]],[[0],[1]],[[1,0]],[[.25]])
        feedback=design_placement(plant,[-3,-3])
        self.assertEqual(feedback.method,'ackermann')
        assert_allclose(feedback.gain,[[8,4]],atol=1e-12)
        assert_allclose(np.linalg.det(feedback.realization.A),9,atol=1e-12)
        assert_allclose(np.trace(feedback.realization.A),-6,atol=1e-12)
        assert_allclose(feedback.realization.C,[[-1,-1]],atol=1e-12)
        self.assertLess(feedback.pole_residual,1e-7)

    def test_mimo_complex_pair_and_clock(self):
        plant=StateModel(np.eye(2),np.eye(2),np.eye(2),np.zeros((2,2)),dt=.125)
        target=(.5+.25j,.5-.25j)
        result=design_placement(plant,target)
        matrix=result.realization.A
        assert_allclose(np.trace(matrix),1,atol=1e-12)
        assert_allclose(np.linalg.det(matrix),.3125,atol=1e-12)
        self.assertTrue(np.isrealobj(result.gain))
        self.assertEqual(result.realization.dt,.125)
        self.assertAlmostEqual(result.stability_margin,1-abs(target[0]))

    def test_observer_uses_measured_output_without_double_counting_feedthrough(self):
        plant=StateModel([[.8]],[[2]],[[3]],[[.5]],dt=.1)
        result=design_placement(plant,[.2],observer=True)
        assert_allclose(result.gain,[[.2]])
        u=np.array([1.,0,1,2,0])
        _,y,x=plant.simulate(u,initial=[4])
        _,estimate,_=result.realization.simulate(np.c_[u,y[:,0]],initial=[1])
        assert_allclose(x[:,0]-estimate[:,0],3*.2**np.arange(len(u)),atol=2e-15)
        self.assertEqual(result.realization.dt,.1)

    def test_invalid_conjugates_rank_and_interruption(self):
        plant=StateModel([[0,1],[0,0]],[[0],[1]],[[0,1]],[[0]])
        with self.assertRaisesRegex(ValueError,'conjugados'):
            design_placement(plant,[-1+2j,-2])
        with self.assertRaisesRegex(ValueError,'observabilidad'):
            design_placement(plant,[-1,-2],observer=True)
        unreachable=StateModel([[.5,0],[0,.6]],[[1],[0]],[[0,1]],[[0]],dt=.1)
        with self.assertRaisesRegex(ValueError,'controlabilidad'):
            design_placement(unreachable,[.2,.3])
        stop=Event()
        with self.assertRaises(OperationCancelled):
            design_placement(plant,[-1,-2],context=ExecutionContext(cancel=stop,progress=lambda value:stop.set() if value>=25 else None))

    def test_workbench_design_and_headless_request_store_the_same_realization(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.state_application import StateRequest,run_state
        from signallab_pc.state_control_panel import StateControlPanel
        from test_workflow_contracts import Host

        app=QApplication.instance() or QApplication([])
        host=Host()
        plant=StateModel([[.8]],[[2]],[[3]],[[.5]],dt=.1)
        key=host.project.add(plant)
        request=StateRequest('observer',poles=(.2,))
        computed=run_state(plant,StateRequest.from_document(request.document())).result
        panel=StateControlPanel(host)
        try:
            panel.set_model(plant,key)
            panel.method.setCurrentIndex(panel.method.findData('observer'))
            panel.poles.setText('1/5')
            panel.calculate()
            self.assertIn('observador de orden completo',panel.report.toPlainText().lower())
            record=host.project.headers('state_space')[-1]
            self.assertEqual(record['parents'],[key])
            saved=host.project.get(record['id'])
            assert_allclose(saved.A,computed.realization.A)
            assert_allclose(saved.B,computed.realization.B)
        finally:
            panel.close()
            app.processEvents()
