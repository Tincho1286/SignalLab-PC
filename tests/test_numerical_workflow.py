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


class NumericalWorkflowTests(unittest.TestCase):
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
            names = {article['article_id']: len(article.get('operations',[])) for article in sections()}
            self.assertEqual(names['tool:numerical_methods:calculus'],8)
            self.assertEqual(names['tool:numerical_methods:roots'],6)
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


if __name__ == '__main__':
    unittest.main()
