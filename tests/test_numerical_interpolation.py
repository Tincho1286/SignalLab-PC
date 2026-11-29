from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.numerical_application import NumericalRequest,run_numerical,store_numerical
from signallab_pc.numerical_interpolation import interpolate_samples
from signallab_pc.project import Project


class NumericalInterpolationTests(unittest.TestCase):
    def test_polynomial_interpolants_reproduce_a_known_complex_cubic(self):
        nodes=np.array([-2,-1.2,0,1,3])
        q=np.linspace(-2,3,41)
        def polynomial(x):
            return x**3-2*x+3j*x*x
        for method in ('barycentric','newton','cubic','polynomial'):
            with self.subTest(method=method):
                result=interpolate_samples(nodes,polynomial(nodes),q,method=method)
                assert_allclose(result.values,polynomial(q),rtol=1e-8,atol=1e-10)
                self.assertLess(result.node_residual,1e-10)

    def test_piecewise_and_shape_preserving_methods_and_optional_extrapolation(self):
        nodes=np.array([0,1,2,4])
        values=np.array([0,1,1,2])
        q=np.linspace(0,4,241)
        pchip=interpolate_samples(nodes,values,q,method='pchip')
        self.assertTrue(np.all(np.diff(pchip.values.real)>=-1e-12))
        self.assertAlmostEqual(pchip.values.real.max(),2)
        silent=interpolate_samples(nodes,values,[-1,.5,5])
        self.assertTrue(np.isnan(silent.values[[0,2]]).all())
        self.assertEqual(silent.extrapolated.tolist(),[True,False,True])
        permitted=interpolate_samples(nodes,values,[-1,.5,5],extrapolate=True)
        assert_allclose(permitted.values,[-1,.5,2.5],rtol=1e-8,atol=1e-10)

    def test_regularized_least_squares_and_sensitivity_appear_in_the_report(self):
        fitted=interpolate_samples([-1,0,1],[-1,0,1],[-1,0,1],method='polynomial',degree=1,penalty=2)
        assert_allclose(fitted.values,[-.5,0,.5],rtol=1e-8,atol=1e-10)
        assert_allclose(fitted.coefficients,[0,.5],rtol=1e-8,atol=1e-10)
        self.assertAlmostEqual(fitted.node_residual,.5)
        close=interpolate_samples([0,1e-9,1],[0,1e-9,1],[.5],method='newton')
        self.assertTrue(close.warnings)
        assert_allclose(close.values,[.5],atol=1e-10)

    def test_duplicate_nodes_and_cancelled_model_have_no_curve(self):
        with self.assertRaisesRegex(ValueError,'creciente'):
            interpolate_samples([1,1],[1,2],[1])
        with self.assertRaisesRegex(ValueError,'reales'):
            interpolate_samples([0,1],[0,1j],[.5],method='pchip')
        event=Event()
        context=ExecutionContext(cancel=event,progress=lambda value:event.set() if value>=20 else None)
        with self.assertRaises(OperationCancelled):
            interpolate_samples([0,1,2],[0,1,4],np.linspace(0,2,1500),method='newton',context=context)

    def test_request_reopens_the_masked_points_and_complex_observations(self):
        request=NumericalRequest('interpolate','linear',(),(
            ('nodes',[0,1]),('samples',[[0,0],[2,1]]),('start',-.5),('stop',1.5),('count',5),
        ))
        reopened=NumericalRequest.from_document(request.document())
        self.assertEqual(reopened,request)
        execution=run_numerical(reopened)
        project=Project()
        key=store_numerical(project,execution)
        restored=Project.from_document(project.document())
        curve=restored.get(key)['result']
        self.assertEqual(curve['extrapolated']['values'],[True,False,False,False,True])
        self.assertEqual(curve['values']['values'][2],[1,.5])

    def test_workbench_draws_the_interpolant_and_adapts_help(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.interpolation_panel import InterpolationPanel
        from signallab_pc.operation_guides import panel_guide
        from test_workflow_contracts import Host

        app=QApplication.instance() or QApplication([])
        host=Host()
        panel=InterpolationPanel(host)
        try:
            panel.method.setCurrentIndex(panel.method.findData('polynomial'))
            panel.load_example()
            self.assertEqual(panel_guide(('numerical_interpolation',0),panel).key,'polynomial')
            panel.calculate()
            axis=panel.canvas.figure.axes[0]
            assert_allclose(axis.lines[0].get_ydata(),axis.lines[0].get_xdata()**2,atol=1e-10)
            self.assertIn('Chebyshev',panel.report.toPlainText())
        finally:
            panel.close()
            panel.deleteLater()
            host.bar.close()
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
