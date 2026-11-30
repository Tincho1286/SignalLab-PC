import math
from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.ode_numerical import OdeEvent, integrate_ode
from signallab_pc.resources import ResourceLimitError


class NumericalOdeTests(unittest.TestCase):
    def test_explicit_methods_have_the_expected_order_and_refinement_estimate(self):
        for method, order in [('euler',1),('heun',2),('rk4',4)]:
            with self.subTest(method=method):
                resolutions = (16,32,64)
                errors = [abs(integrate_ode(lambda t,y:y,(0,1),[1],method=method,
                                            steps=n).states[-1,0]-math.e) for n in resolutions]
                for a,b in zip(errors,errors[1:]):
                    self.assertAlmostEqual(math.log2(a/b),order,delta=.2)
                run = integrate_ode(lambda t,y:y,(0,1),[1],method=method,steps=32,estimate_error=True)
                self.assertEqual(run.rhs_evaluations,3*32*order)
                self.assertAlmostEqual(run.estimated_final_error[0]/errors[1],1,delta=.12)

    def test_adaptive_logistic_model_and_backward_complex_oscillation(self):
        logistic = integrate_ode(lambda t,y:y*(1-y),(0,3),[.25],rtol=1e-9,atol=1e-12,max_step=.17)
        assert_allclose(logistic.states[:,0],1/(1+3*np.exp(-logistic.time)),rtol=1e-8,atol=1e-10)
        self.assertLessEqual(np.diff(logistic.time).max(),.17+1e-15)
        self.assertEqual(logistic.reason,'end')
        harmonic = integrate_ode(lambda t,y:1j*y,(1,0),[np.exp(1j)],complex_state=True,rtol=1e-10,atol=1e-12)
        self.assertTrue(np.all(np.diff(harmonic.time)<0))
        assert_allclose(harmonic.states[:,0],np.exp(1j*harmonic.time),rtol=1e-8,atol=1e-10)

    def test_implicit_methods_track_a_known_stiff_solution(self):
        for method in ('radau','bdf'):
            with self.subTest(method=method):
                rhs = lambda t,y:-1000*(y-np.cos(t))-np.sin(t)
                run = integrate_ode(rhs,(0,2),[1],method=method,rtol=1e-8,atol=1e-10)
                assert_allclose(run.states[:,0],np.cos(run.time),rtol=1e-7,atol=1e-8)
                self.assertGreater(run.jacobian_evaluations,0)
                self.assertGreater(run.linear_factorizations,0)
                self.assertGreaterEqual(run.rhs_evaluations,run.time.size)

    def test_events_follow_direction_and_keep_a_single_terminal_point(self):
        rise = OdeEvent(lambda t,y:y[0]-3.5,direction=1)
        run = integrate_ode(lambda t,y:[1],(2,5),[2],event=rise,max_step=.3)
        self.assertEqual(run.reason,'event')
        assert_allclose(run.event_times,[3.5],atol=1e-12)
        self.assertAlmostEqual(run.states[-1,0],3.5)
        self.assertTrue(np.all(np.diff(run.time)>0))
        fall = OdeEvent(lambda t,y:y[0]-2,direction=-1)
        run = integrate_ode(lambda t,y:[1],(2,5),[2],event=fall)
        self.assertEqual(run.reason,'end')
        self.assertEqual(run.event_times,())

    def test_false_convergence_numeric_limits_and_cooperative_cancellation(self):
        with self.assertRaises(ResourceLimitError):
            integrate_ode(lambda t,y:y,(0,1),[1],max_steps=1,max_step=.01)
        with self.assertRaises(ResourceLimitError):
            integrate_ode(lambda t,y:y,(0,1),[1],method='rk4',steps=5,max_evaluations=19)
        with self.assertRaises(ResourceLimitError):
            integrate_ode(lambda t,y:y,(0,1),[1],max_evaluations=1)
        with self.assertRaisesRegex(ValueError,'compleja'):
            integrate_ode(lambda t,y:1j*y,(0,1),[1])
        with self.assertRaises(FloatingPointError):
            integrate_ode(lambda t,y:[float('nan')],(0,1),[1])
        stop = Event()
        def derivative(t,y):
            if t > .02:
                stop.set()
            return y
        with self.assertRaises(OperationCancelled):
            integrate_ode(derivative,(0,1),[1],context=ExecutionContext(cancel=stop))

    def test_euler_outside_its_stability_region_follows_the_unstable_recurrence(self):
        run = integrate_ode(lambda t,y:-50*y,(0,1),[1],method='euler',steps=10)
        assert_allclose(run.states[:,0],(-4.)**np.arange(11),rtol=1e-10,atol=1e-12)
        self.assertGreater(abs(run.states[-1,0]),1e6)
        stable = integrate_ode(lambda t,y:-50*y,(0,1),[1],method='radau')
        self.assertLess(abs(stable.states[-1,0]),1e-9)


if __name__ == '__main__':
    unittest.main()
