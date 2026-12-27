from threading import Event
import unittest
import numpy as np

from numpy.testing import assert_allclose

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.numerical_optimization import Constraint,optimize
from signallab_pc.numerical_application import NumericalRequest,run_numerical,store_numerical
from signallab_pc.project import Project


class NumericalOptimizationTests(unittest.TestCase):
    def test_constrained_optimum_and_least_squares(self):
        request = NumericalRequest('optimize','slsqp',('(x-3)^2+(y-2)^2',),
                                   (('initial',[0,0]),('constraints',[['ineq','2-x-y']]),
                                    ('gradient',['2*(x-3)','2*(y-2)'])))
        result = run_numerical(request)
        assert_allclose(result.result.point,[1.5,.5],atol=1e-8)
        self.assertAlmostEqual(result.result.objective,4.5)
        self.assertTrue(result.result.converged)
        self.assertIn('complementariedad',result.document['report'])
        request = NumericalRequest('optimize','least_squares',('x-2','2*x-4'),(('initial',[0]),))
        result = run_numerical(request)
        assert_allclose(result.result.point,[2],atol=1e-8)
        self.assertAlmostEqual(result.result.objective,0)
        with np.errstate(over='ignore'), self.assertRaisesRegex(FloatingPointError,'residuos'):
            optimize(lambda x:[1e200*x],method='least_squares',initial=[1])

    def test_inconsistent_direction_is_not_a_converged_minimum(self):
        result = optimize(lambda x:x*x,method='gradient',initial=[1],gradient=lambda x:[-2*x])
        self.assertFalse(result.converged)
        self.assertIn('descenso suficiente',result.reason)
        self.assertIn('estacionariedad',result.reason)
        self.assertEqual(result.point[0],1)
        self.assertEqual(result.objective,1)
        with np.errstate(over='ignore',invalid='ignore'), self.assertRaisesRegex(FloatingPointError,'estacionariedad'):
            optimize(lambda x:1.,initial=[1e308],method='bfgs',gradient=lambda x:[-1e308])

    def test_skips_unrepresentable_steps_and_reports_unresolved_gradient(self):
        result = optimize(lambda x:x*x,method='gradient',initial=[1.],gradient=lambda x:[-1e-12],tolerance=1e-15)
        self.assertFalse(result.converged)
        self.assertEqual(result.point[0],1)
        self.assertIn('descenso',result.reason)
        with np.errstate(over='ignore'), self.assertRaisesRegex(ValueError,'pendiente'):
            optimize(lambda x:1.,method='gradient',initial=[np.finfo(float).max])

    def test_rejects_invalid_bounds_and_constraint_structure(self):
        for options in (dict(initial=[1],constraints=['x']),dict(initial=[1],bounds=[0,1])):
            with self.assertRaises(ValueError):
                run_numerical(NumericalRequest('optimize','slsqp',('x^2',),tuple(options.items())))

    def test_request_uses_analytic_curvature_and_projected_bounds(self):
        expr = ('(x-2)^2+3*(y+1)^2',)
        settings = dict(initial=[0,0],gradient=['2*(x-2)','6*(y+1)'])
        for method, options, expected, objective in (
                ('newton',dict(hessian=[['2','0'],['0','6']]),[2,-1],0),
                ('lbfgsb',dict(bounds=[[0,1],[-3,0]]),[1,-1],1)):
            with self.subTest(method=method):
                request = NumericalRequest('optimize',method,expr,tuple((settings|options).items()))
                result = run_numerical(NumericalRequest.from_document(request.document()))
                self.assertTrue(result.result.converged)
                assert_allclose(result.result.point,expected,atol=1e-8)
                self.assertAlmostEqual(result.result.objective,objective,places=10)
                if method=='newton':
                    self.assertAlmostEqual(result.result.minimum_curvature,2.)
                    self.assertIn('Menor autovalor del Hessiano',result.document['report'])
                else:
                    self.assertLess(result.result.stationarity,1e-7)

    def test_optimization_rejects_inconsistent_derivatives_and_constraints(self):
        for options, message in ((dict(initial=[]),'estimación inicial'),
                                 (dict(initial=[1,2],bounds=[[-1,2]]),'límites'),
                                 (dict(initial=[1,2],gradient=['x']),'gradiente'),
                                 (dict(initial=[1,2],hessian=[['2','0'],['0']]),'Hessiano'),
                                 (dict(initial=[1,2],constraints=[['gt','x']]),'restricciones'),
                                 (dict(initial=[1,2],constraints=[['eq']]),'restricciones')):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError,message):
                run_numerical(NumericalRequest('optimize','newton',('x^2+y^2',),tuple(options.items())))
        with self.assertRaisesRegex(ValueError,'una sola función'):
            run_numerical(NumericalRequest('optimize','bfgs',('x','y'),(('initial',[1,2]),)))

    def test_scalar_method_considers_interval_endpoints(self):
        interior=optimize(lambda x:(x-.3)**2,method='bounded',bounds=[(-2,3)])
        self.assertTrue(interior.converged)
        self.assertAlmostEqual(interior.point[0],.3,places=8)
        endpoint=optimize(lambda x:x*x+3*x,method='bounded',bounds=[(0,3)])
        self.assertTrue(endpoint.converged)
        self.assertEqual(endpoint.point[0],0)
        self.assertEqual(endpoint.history_kind,'evaluation')

    def test_quadratic_models_share_the_known_local_optimum(self):
        def cost(x,y):return (x-1)**2+2*(y+2)**2
        def gradient(x,y):return [2*(x-1),4*(y+2)]
        for method in ('gradient','bfgs','newton'):
            with self.subTest(method=method):
                options={'hessian':lambda x,y:[[2,0],[0,4]]} if method=='newton' else {}
                result=optimize(cost,method=method,initial=[3,4],gradient=gradient,**options)
                self.assertTrue(result.converged,result.reason)
                assert_allclose(result.point,[1,-2],rtol=1e-7,atol=1e-8)
                self.assertLessEqual(result.stationarity,1e-6)

    def test_bound_stationarity_uses_the_projected_gradient(self):
        result=optimize(lambda x:(x+1)**2,method='lbfgsb',initial=[2],bounds=[(0,5)],
                        gradient=lambda x:[2*(x+1)])
        self.assertTrue(result.feasible and result.converged)
        self.assertEqual(result.stationarity,0)
        assert_allclose(result.point,[0],atol=1e-8)
        self.assertAlmostEqual(result.objective,1)

    def test_newton_rejects_a_stationary_point_with_negative_curvature(self):
        result=optimize(lambda x:-x*x,method='newton',initial=[0],gradient=lambda x:[-2*x],
                        hessian=lambda x:[[-2]],max_iterations=10)
        self.assertFalse(result.converged)
        self.assertLess(result.minimum_curvature,0)

    def test_slsqp_distinguishes_active_constraints_and_an_infeasible_problem(self):
        eq=Constraint(lambda x,y:x+y-1,'eq')
        lower=Constraint(lambda x,y:x-.8,'ineq')
        result=optimize(lambda x,y:x*x+y*y,method='slsqp',initial=[.5,.5],
                        constraints=[eq,lower],gradient=lambda x,y:[2*x,2*y])
        self.assertTrue(result.converged,result.reason)
        assert_allclose(result.point,[.8,.2],rtol=1e-7,atol=1e-8)
        self.assertLess(result.violation,1e-8)
        self.assertLess(result.dual_violation,1e-8)
        self.assertLess(result.complementarity,1e-8)
        impossible=optimize(lambda x:x*x,method='slsqp',initial=[.5],bounds=[(0,1)],
                            constraints=[Constraint(lambda x:x-2,'ineq')],max_iterations=15)
        self.assertFalse(impossible.feasible)
        self.assertFalse(impossible.converged)
        self.assertGreaterEqual(impossible.violation,1)

    def test_nonlinear_least_squares_keeps_the_residual_and_work_limit_qualification(self):
        result=optimize(lambda x:[x-1,x-3],method='least_squares',initial=[0])
        self.assertTrue(result.converged,result.reason)
        assert_allclose(result.point,[2],atol=1e-7)
        assert_allclose(result.residual,[1,-1],atol=1e-7)
        self.assertAlmostEqual(result.objective,1)
        limited=optimize(lambda x:(x-2)**2,method='bfgs',initial=[8],max_evaluations=2)
        self.assertFalse(limited.converged)
        self.assertIn('presupuesto',limited.reason)

    def test_cancellation_in_a_gradient_study(self):
        stopped=Event()
        def cost(x):
            stopped.set()
            return (x-2)**2
        with self.assertRaises(OperationCancelled):
            optimize(cost,method='gradient',initial=[8],context=ExecutionContext(cancel=stopped))

    def test_saved_request_and_workbench_both_report_active_constraints(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.optimization_panel import OptimizationPanel
        from signallab_pc.operation_guides import panel_guide
        from test_workflow_contracts import Host

        app=QApplication.instance() or QApplication([])
        host=Host()
        panel=OptimizationPanel(host)
        try:
            panel.method.setCurrentIndex(panel.method.findData('slsqp'))
            panel.load_example()
            self.assertEqual(panel_guide(('numerical_optimization',0),panel).key,'slsqp')
            request=panel.request()
            reopened=NumericalRequest.from_document(request.document())
            engine=run_numerical(reopened)
            project=Project()
            key=store_numerical(project,engine)
            self.assertEqual(Project.from_document(project.document()).get(key)['request'],request.document())
            panel.calculate()
            self.assertIn('Convergencia local',panel.report.toPlainText())
            record=host.project.get(host.project.headers('calculation')[-1]['id'])
            assert_allclose(record['result']['point']['values'],[.8,.2],atol=1e-8)
            self.assertAlmostEqual(record['result']['objective'],.68)
            self.assertTrue(panel.tabs.isTabVisible(1))
        finally:
            panel.close()
            panel.deleteLater()
            host.bar.close()
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
