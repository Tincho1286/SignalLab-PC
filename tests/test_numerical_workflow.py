import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from numpy.testing import assert_allclose

from signallab_pc import session
from signallab_pc.numerical_application import NumericalRequest, run_numerical, store_numerical
from signallab_pc.project import Project
from test_desktop_session import DesktopSessionFixture


class NumericalWorkflowTests(unittest.TestCase):
    def test_request_schema_cannot_hide_duplicate_or_untyped_options(self):
        for settings in (None,('size',),[(1,4)],[('size',2),('size',4)],[('invalid',1)],
                         [('bounds',[[[0],1]])],[('size',True)]):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                NumericalRequest('integrate','gauss',('x',),settings)
        for operation,method,expressions in (('unknown','gauss',('x',)),('integrate','',('x',)),
                                             ('integrate','gauss',()),('root','brent',(' ',))):
            with self.assertRaises(ValueError):
                NumericalRequest(operation,method,expressions,())
        request = NumericalRequest('root','brent',('x',),(('interval',[0,1]),))
        for invalid in ({'schema':True},{'settings':[]},{'extra':1}):
            with self.assertRaisesRegex(ValueError,'esquema'):
                NumericalRequest.from_document(request.document() | invalid)

    def test_formula_limits_and_lazy_branches(self):
        from signallab_pc.numeric_formula import compile_numeric_formula
        for expression in ('','1e400','x in (1,2)','x is x','Piecewise((x,1),x)','+'.join(['x']*130)):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                compile_numeric_formula(expression,('x',))
        for names in (('x','x'),('pi',)):
            with self.assertRaises(ValueError):
                compile_numeric_formula('x',names)
        fn = compile_numeric_formula('1/x if x != 0 else 0',('x',))
        self.assertEqual(fn(0),0)
        self.assertEqual(fn(2),.5)
        with self.assertRaises(ValueError):
            fn()

    def test_system_without_jacobian_and_diagnosed_shape_errors(self):
        request = NumericalRequest('system','hybrid',('x+y-5','x-y-1'),(('initial',[0,0]),))
        result = run_numerical(request)
        assert_allclose(result.result.estimate,[3,2],atol=1e-10)
        for method,initial,expressions in (('newton',[0,0],('x','y')),('hybrid',[0],('x','y')),
                                            ('hybrid',[],('x',)),('hybrid',0,('x',))):
            with self.assertRaises(ValueError):
                run_numerical(NumericalRequest('system',method,expressions,(('initial',initial),)))

    def test_failed_quadrature_preserves_diagnosis_without_an_estimate(self):
        request = NumericalRequest('integrate','adaptive',('1/x',),(('bounds',[(0,1)]),))
        result = run_numerical(request)
        self.assertIsNone(result.result.value)
        self.assertIn('convergencia',result.document['report'])
        self.assertNotIn('Integral aproximada',result.document['report'])

    def test_request_round_trip_preserves_improper_bounds_and_root_diagnostics(self):
        integral = NumericalRequest('integrate','adaptive',('exp(-x)',),(('bounds',[(0,'inf')]),))
        self.assertEqual(NumericalRequest.from_document(integral.document()),integral)
        self.assertAlmostEqual(run_numerical(integral).result.value.real,1)
        root = NumericalRequest('root','brent',('Where(x<0.2,-1,1)',),(('interval',(0,1)),))
        execution = run_numerical(root)
        self.assertFalse(execution.result.converged)
        self.assertIn('residuo aún fuera',execution.document['report'])
        project = Project()
        key = store_numerical(project,execution)
        restored = Project.from_document(project.document())
        self.assertEqual(restored.get(key)['result']['reason'],'step-with-large-residual')

    def test_cli_runs_a_system_with_supplied_jacobian_without_qt(self):
        request = NumericalRequest('system','hybrid',('x^2+y-2','x+y^2-2'),
                                   (('initial',[.8,1.2]),('jacobian',[['2*x','1'],['1','2*y']])))
        expected = run_numerical(request)
        assert_allclose(expected.result.estimate,[1,1],rtol=1e-8,atol=1e-10)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder,'request.json')
            output = Path(folder,'solved.json')
            source.write_text(json.dumps(request.document()),encoding='utf-8')
            target = (
                "import sys; from signallab_pc.__main__ import main; result = main(sys.argv[1:]); "
                "assert not any(k.startswith(('PySide6', 'PyQt')) for k in sys.modules); raise SystemExit(result)"
            )
            run = subprocess.run(
                [sys.executable,'-B','-X','utf8','-c',target,'numerical','--request',str(source),'--output',str(output)],
                capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            receipt = json.loads(run.stdout)
            project,_ = session.load(output)
            data = project.get(receipt['result_id'])
            self.assertEqual(data['request'],request.document())
            self.assertTrue(data['result']['converged'])
            assert_allclose(data['result']['estimate']['values'],[1,1],rtol=1e-8,atol=1e-10)

    def test_gui_routes_change_fields_context_and_report(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.library_catalog import sections
        from signallab_pc.numerical_methods_panel import NumericalMethodsPanel
        from signallab_pc.operation_guides import panel_guide
        from test_workflow_contracts import Host

        app = QApplication.instance() or QApplication([])
        host = Host()
        calculus,roots = (NumericalMethodsPanel(host,family) for family in ('calculus','roots'))
        try:
            modes = {article['article_id']: {guide.when.get('operation') for guide in article.get('operations',[])}
                     for article in sections()}
            self.assertEqual(modes['tool:numerical_methods:calculus'],
                             {'gradient','jacobian','hessian','directional','adaptive','trapezoid','simpson','gauss'})
            self.assertEqual(modes['tool:numerical_methods:roots'],{'brent','bisection','secant','newton','fixedpoint','hybrid'})
            calculus.operation.setCurrentIndex(calculus.operation.findData('hessian'))
            calculus.load_example()
            self.assertEqual(panel_guide(('numerical_methods','calculus'),calculus).key,'hessian')
            self.assertFalse(calculus.fields['start'].property('calculationInput'))
            calculus.calculate()
            self.assertIn('Indicador de error',calculus.report.toPlainText())
            roots.load_example()
            roots.calculate()
            self.assertTrue(roots.tabs.isTabVisible(1))
            self.assertIn('Raíz dentro de tolerancia',roots.report.toPlainText())
            saved = host.project.get(host.project.headers('calculation')[-1]['id'])
            self.assertAlmostEqual(saved['result']['estimate']['values'][0],math.sqrt(2),places=8)
        finally:
            for panel in (calculus,roots):
                panel.close()
                panel.deleteLater()
            host.bar.close()
            app.processEvents()


class WorkedNumericalExamples(DesktopSessionFixture):
    def test_library_examples_match_derivatives_integrals_and_roots(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records
        from signallab_pc.workspaces import ROUTES

        derivatives = {'gradient':[15,10],'jacobian':[[3,2],[4,6]],'hessian':[[6,4],[4,2]],'directional':118}
        fixed = {('trapezoid',False):1/3+1/(6*8**2),('trapezoid',True):1/6+1/(12*8**2),
                 ('simpson',False):1/3,('simpson',True):1/6,('gauss',False):1/6,('gauss',True):1/24}
        cases = [item for item in guided_example_records() if item['id'].startswith(('calculo-','raiz-numerica-'))]
        self.assertEqual(len(cases),23)
        window=self.window()
        for example in cases:
            with self.subTest(example=example['id']):
                route=ROUTES[tuple(example['tool'])]
                apply_example(window,example)
                page=window.pages[route]
                panel=getattr(page,'panel',page)
                guide=configured_guide(route,page).operation
                self.assertEqual(guide.key,example['guide'])
                self.assertEqual(field_in_focus(page,panel.expression,guide),guide.field_labels['expression'])
                before={row['id'] for row in window.project.headers('calculation')}
                window.calculate_active()
                self.wait_for_calculation(window)
                record,=(item for row in window.project.headers('calculation') if row['id'] not in before
                         if (item:=window.project.get(row['id'])).get('kind')=='numerical-method')
                output=record['result']
                form=example['form']
                operation=form['operation']
                if operation in derivatives:
                    value=output['value']
                    if 'values' in value:
                        numbers=np.asarray(value['values'])
                        if value['dtype'].startswith('complex'):
                            numbers=numbers[:,0]+1j*numbers[:,1]
                        numbers=numbers.reshape(value['shape'])
                    else:
                        numbers=complex(value['real'],value['imag'])
                    assert_allclose(numbers,derivatives[operation],atol=1e-7)
                    self.assertEqual(output['method'],form['derivative_method'])
                    self.assertIn('Indicador de error',panel.report.toPlainText())
                elif operation=='adaptive' or (operation,form.get('second_axis')) in fixed:
                    expected=(.25 if form['points'] else 1.) if operation=='adaptive' else fixed[operation,form['second_axis']]
                    self.assertAlmostEqual(output['value']['real'],expected)
                    self.assertAlmostEqual(output['value']['imag'],0.)
                    self.assertEqual(panel.tabs.isTabVisible(1),operation!='adaptive')
                elif example['id']=='raiz-numerica-discontinuidad':
                    self.assertFalse(output['converged'])
                    self.assertAlmostEqual(output['estimate']['values'][0],.2)
                    self.assertEqual(abs(output['residual']['values'][0]),1.)
                else:
                    expected={'hybrid':[1,1],'fixedpoint':[.7390851332]}.get(operation,[math.sqrt(2)])
                    assert_allclose(output['estimate']['values'],expected,atol=2e-9)
                    self.assertTrue(output['converged'])
                    self.assertLessEqual(max(abs(v) for v in output['residual']['values']),1e-9)
        self.warning.assert_not_called()


if __name__ == '__main__':
    unittest.main()
