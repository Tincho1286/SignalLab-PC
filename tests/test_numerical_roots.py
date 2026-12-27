import math
from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.numerical_application import NumericalRequest, run_numerical
from signallab_pc.numerical_roots import solve_scalar_root, solve_system_root


class NumericalRootTests(unittest.TestCase):
    def test_endpoint_roots_and_unrepresentable_updates(self):
        for method in ('brent','bisection'):
            for target in (-1,2):
                result = solve_scalar_root(lambda x:x-target,method=method,interval=(-1,2))
                self.assertEqual(result.estimate[0],target)
                self.assertEqual(result.iterations,0)
        result = solve_scalar_root(lambda x:x-2,method='secant',initial=(1,2))
        self.assertEqual(result.estimate[0],2)
        self.assertEqual(result.iterations,0)
        for initial,derivative in ((float(np.finfo(float).max),None),(1,lambda x:1e-310)):
            with np.errstate(over='ignore'):
                result = solve_scalar_root(lambda x:1.,method='newton',initial=initial,derivative=derivative)
            self.assertFalse(result.converged)
            self.assertEqual(result.reason,'out-of-range-update')
            self.assertEqual(result.estimate[0],initial)
        result = solve_scalar_root(lambda x:1.,method='newton',initial=1,derivative=lambda x:1e16)
        self.assertEqual(result.reason,'step-with-large-residual')
        with self.assertRaisesRegex(FloatingPointError,'residuo'):
            solve_scalar_root(lambda x:-1e308,method='fixedpoint',initial=1e308)

    def test_request_solves_coupled_equations_with_a_nonconstant_jacobian(self):
        settings = dict(initial=[1.9, .9], jacobian=[['2*x','2*y'],['1','-1']])
        request = NumericalRequest('system','hybrid',('x^2+y^2-5','x-y-1'),tuple(settings.items()))
        result = run_numerical(request)
        self.assertTrue(result.result.converged)
        assert_allclose(result.result.estimate, [2,1], atol=1e-10)
        self.assertLess(np.max(abs(result.result.residual)),1e-10)
        for changes, message in ((dict(jacobian=[['1','-1']]),'Jacobiano'),
                                 (dict(initial=[0]),'ecuación por incógnita'),
                                 (dict(initial=[]),'dimensión'),
                                 (dict(initial=0),'estimación inicial')):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError,message):
                run_numerical(NumericalRequest('system','hybrid',request.expressions,
                                               tuple((settings|changes).items())))

    def test_scalar_methods_accredit_a_known_root_with_evaluation_history(self):
        cases = [
            ('bisection',{'interval':(0,2)}),('brent',{'interval':(0,2)}),
            ('secant',{'initial':(1,2)}),('newton',{'initial':1.5,'derivative':lambda x:2*x}),
            ('newton',{'initial':1.5}),
        ]
        for method,options in cases:
            with self.subTest(method=method,options=tuple(options)):
                result = solve_scalar_root(lambda x:x*x-2,method=method,**options)
                self.assertTrue(result.converged,result.reason)
                self.assertAlmostEqual(result.estimate[0],math.sqrt(2),places=8)
                self.assertLessEqual(abs(result.residual[0]),1e-9)
                self.assertEqual(len(result.coordinates),result.evaluations)
        fixed = solve_scalar_root(np.cos,method='fixedpoint',initial=1,max_iterations=150)
        self.assertTrue(fixed.converged)
        self.assertAlmostEqual(fixed.estimate[0],.7390851332151607,places=8)

    def test_brackets_cannot_accredit_discontinuities_or_imply_uniqueness(self):
        for method in ('bisection','brent'):
            result = solve_scalar_root(lambda x:-1 if x < .2 else 1,method=method,interval=(0,1))
            self.assertFalse(result.converged)
            self.assertEqual(result.reason,'step-with-large-residual')
            self.assertEqual(abs(result.residual[0]),1)
        repeated = solve_scalar_root(lambda x:(x-1)**2,interval=(0,2))
        self.assertEqual(repeated.reason,'no-sign-change')
        self.assertFalse(repeated.converged)
        root = solve_scalar_root(lambda x:(x-1)**2,method='newton',initial=1.1,ftol=1e-14)
        self.assertTrue(root.converged)
        self.assertLess(abs(root.estimate[0]-1),1e-7)

    def test_iteration_limit_and_singular_updates_are_reported_separately(self):
        limit = solve_scalar_root(lambda x:x*x-2,method='bisection',interval=(0,2),max_iterations=1)
        self.assertFalse(limit.converged)
        self.assertEqual(limit.reason,'iteration-limit')
        singular = solve_scalar_root(lambda x:x*x-2,method='newton',initial=0)
        self.assertFalse(singular.converged)
        self.assertEqual(singular.reason,'singular-update')
        mapped = solve_scalar_root(lambda x:1,method='fixedpoint',initial=1e200,max_iterations=1)
        self.assertTrue(mapped.converged)
        self.assertEqual(mapped.estimate[0],1)

    def test_hybrid_system_checks_nonlinear_residual_and_evaluation_limits(self):
        def f(x,y):
            return x*x+y-2,x+y*y-2
        result = solve_system_root(f,[.8,1.2],jacobian=lambda x,y:[[2*x,1],[1,2*y]])
        self.assertTrue(result.converged)
        assert_allclose(result.estimate,[1,1],rtol=1e-8,atol=1e-10)
        self.assertLess(max(abs(result.residual)),1e-9)
        self.assertEqual(result.coordinates.shape[1],2)
        no_root = solve_system_root(lambda x:[x*x+1],[.2],max_evaluations=5)
        self.assertFalse(no_root.converged)
        self.assertGreaterEqual(abs(no_root.residual[0]),1)
        self.assertLessEqual(no_root.evaluations,5)

    def test_system_cancellation_does_not_report_an_estimate(self):
        stop = Event()
        def f(x):
            if x > 1.1:
                stop.set()
            return [x*x-2]
        with self.assertRaises(OperationCancelled):
            solve_system_root(f,[1],context=ExecutionContext(cancel=stop))


if __name__ == '__main__':
    unittest.main()
