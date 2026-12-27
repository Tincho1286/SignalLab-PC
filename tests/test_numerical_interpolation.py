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
    def test_imaginary_only_and_constant_segments_with_invalid_piece_index(self):
        result = interpolate_samples([0,1,2],[1j,1j,3j],[.5,1.5],method='linear')
        assert_allclose(result.values,[1j,2j])
        self.assertIn('i',result.model.formula(0))
        with self.assertRaisesRegex(ValueError,'tramo'):
            result.model.formula(2)
        with self.assertRaisesRegex(ValueError,'separación'):
            interpolate_samples([0,1,1e20],[0,1,2],[1])
        with self.assertRaisesRegex(FloatingPointError,'fuera del rango'):
            interpolate_samples([0,1],[0,1e308],[2],extrapolate=True)
        with self.assertRaisesRegex(FloatingPointError,'coeficientes'):
            interpolate_samples([0,1,2],[1e308,-1e308,1e308],[1],method='newton')
        fit = interpolate_samples([0,1e-12,1e-10,1],[1,0,1,2],[.5],method='polynomial',degree=3)
        self.assertIsNone(fit.condition)
        self.assertTrue(any('rango deficiente' in warning for warning in fit.warnings))

    def test_invalid_query_bounds_reject_collapsed_or_untyped_grids(self):
        settings = dict(nodes=[0,1],samples=[[0,0],[1,0]],count=3)
        for options in (dict(start=[0]),dict(start=1e16,stop=1e16+2),dict(stop='inf')):
            with self.assertRaises(ValueError):
                run_numerical(NumericalRequest('interpolate','linear',(),tuple((settings|options).items())))

    def test_incomplete_synthetic_grid_and_missing_channels_fail_before_interpolation(self):
        samples = [[0,0], [1,2]]
        valid = dict(nodes=[0,1],samples=samples)
        for settings, message in ((dict(nodes=[0,1]),'pares'),
                                  (dict(samples=samples),'pares'),
                                  (dict(valid,nodes=[0,'1']),'nodos reales'),
                                  (dict(valid,samples=[[0,0],[1]]),'pares'),
                                  (dict(valid,count=1),'cuadrícula'),
                                  (dict(valid,count=4,start=1e16,stop=1e16+2),'distinguir')):
            with self.subTest(settings=settings), self.assertRaisesRegex(ValueError,message):
                run_numerical(NumericalRequest('interpolate','linear',(),tuple(settings.items())))
        with self.assertRaisesRegex(ValueError,'pares de nodo'):
            run_numerical(NumericalRequest('interpolate','linear',('x',),tuple(valid.items())))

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
        from signallab_pc.cas_engine import restore
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload
        imported=import_result({'payload':payload(restored.get(key)),'cell':1})
        self.assertIn('approximate',{imported['result_status'],*imported['result_qualifiers']})
        value=restore(imported['encoded_value'])
        x=next(iter(value.free_symbols))
        self.assertEqual(complex(value.subs(x,.5)),1+.5j)
        self.assertEqual(str(value.subs(x,1.5)),'nan')

    def test_exported_formulas_follow_the_sampled_models(self):
        from signallab_pc.cas_import import _value
        from signallab_pc.cas_transfer import payload
        from signallab_pc.numeric_formula import compile_numeric_formula
        nodes=[-.5,.25,1,2]
        queries=[-1,*nodes,1.5,2.3]
        for method in ('linear','barycentric','newton','cubic','pchip','polynomial'):
            for extrapolate in (False,True):
                with self.subTest(method=method,extrapolate=extrapolate):
                    result=interpolate_samples(nodes,[2,0,-1,3],queries,method=method,extrapolate=extrapolate)
                    data=payload({'result':result.model.expression_fields()})
                    expression=_value(data,[])
                    x=next(iter(expression.free_symbols))
                    values=[complex(expression.subs(x,value)) for value in queries]
                    assert_allclose(values,result.values,atol=1e-12)
                    evaluate=compile_numeric_formula(data['source'],('x',))
                    for coordinate,expected in zip(queries,result.values,strict=True):
                        if np.isfinite(expected):assert_allclose(evaluate(coordinate),expected,atol=1e-12)
                        else:
                            with self.assertRaises(FloatingPointError):evaluate(coordinate)

    def test_fixed_data_columns_survive_paste_and_session_restore(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.session_fields import restore_matrix
        from signallab_pc.matrix_editor import MatrixEditor

        app=QApplication.instance() or QApplication([])
        editor=MatrixEditor(fixed_columns=('x (nodo)','y (valor)'),initial_rows=2)
        try:
            self.assertEqual((editor.model.rowCount(),editor.model.columnCount()),(2,2))
            self.assertTrue(editor.columns.isHidden())
            editor.paste_text('0\t1\n1\t2\n2\t4')
            self.assertEqual(editor.text(),'0, 1; 1, 2; 2, 4')
            for replace in (lambda:editor.paste_text('0\t1\t2'),lambda:editor.setText('1, 2, 3'),
                            lambda:restore_matrix(editor,{'shape':[2,1],'cells':[[0,0,'1']]})):
                with self.assertRaises(ValueError):replace()
                self.assertEqual(editor.text(),'0, 1; 1, 2; 2, 4')
            restore_matrix(editor,{'shape':[0,0],'cells':[]})
            self.assertEqual((editor.model.rowCount(),editor.model.columnCount()),(0,2))
        finally:
            editor.deleteLater();app.processEvents()

    def test_large_piecewise_model_keeps_every_interval_and_last_formula(self):
        from signallab_pc.numeric_formula import compile_numeric_formula
        nodes=np.arange(101)
        result=interpolate_samples(nodes,nodes**2,[99.5],method='cubic')
        model=result.model
        self.assertEqual(model.piece_count,100)
        formula=model.formula()
        self.assertIn('0 <= x < 1',formula)
        self.assertIn('99 <= x <= 100',formula)
        last=compile_numeric_formula(model.formula(99),('x',))
        self.assertAlmostEqual(last(99.5).real,99.5**2,places=10)
        with self.assertRaises(FloatingPointError):last(98.5)
        request = NumericalRequest('interpolate','cubic',(),(
            ('nodes',nodes.tolist()),('samples',[(int(k*k),0) for k in nodes]),('count',201)))
        run = run_numerical(request)
        assert_allclose(run.result.values,np.linspace(0,100,201)**2,atol=1e-10)
        self.assertFalse(run.document['result']['evaluated'])
        self.assertEqual(run.document['result']['scope'],run.result.model.scope())
        self.assertEqual(run.result.model.piece_count,100)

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
            self.assertIn('Función resultante',panel.report.toPlainText())
            self.assertIsNotNone(host.project.expression(panel.result_key))
            panel.copy_formula()
            self.assertEqual(QApplication.clipboard().text(),panel.model.formula())
        finally:
            panel.close()
            panel.deleteLater()
            host.bar.close()
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
