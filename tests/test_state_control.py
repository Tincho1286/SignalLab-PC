import math
from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.state_control import design_lqr
from signallab_pc.state_space import StateModel


class LQRTests(unittest.TestCase):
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
