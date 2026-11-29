import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import unittest

from numpy.testing import assert_allclose

from signallab_pc import session
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.matrix_application import MatrixRequest, run_matrix, store_matrix
from signallab_pc.operation_guides import panel_guide
from signallab_pc.project import Project


class MatrixWorkflowTests(unittest.TestCase):
    def test_prepared_result_is_atomic_on_cancel_and_remains_verified_after_publication(self):
        working, live = Project(), Project()
        calculation = run_matrix(MatrixRequest('solve', [[2]], [4]))
        key = store_matrix(working, calculation)
        stop = Event()
        stop.set()
        with self.assertRaises(OperationCancelled):
            live.publish_prepared(working,before_commit=ExecutionContext(cancel=stop).checkpoint)
        self.assertEqual(live.headers(), [])
        live.publish_prepared(working,before_commit=ExecutionContext().checkpoint)
        restored = Project.from_document(live.document())
        self.assertEqual(restored.get(key),calculation.document)
        with self.assertRaisesRegex(ValueError, 'ya contiene'):
            live.publish_prepared(working,before_commit=ExecutionContext().checkpoint)
        self.assertEqual(len(live.headers()),1)

    def test_cli_reopens_verified_complex_solution_and_matches_the_python_engine(self):
        request = MatrixRequest('solve', [[1,1j],[0,2]], [3+2j,4])
        expected = run_matrix(request)
        assert_allclose(expected.study.arrays['solution'].ravel(), [3,2], rtol=1e-10, atol=1e-12)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, 'request.json')
            output = Path(folder, 'result.json')
            source.write_text(json.dumps(request.document()), encoding='utf-8')
            bootstrap = (
                "import sys; from signallab_pc.__main__ import main; result = main(sys.argv[1:]); "
                "assert not any(x.startswith(('PySide6', 'PyQt')) for x in sys.modules); raise SystemExit(result)"
            )
            cli = subprocess.run(
                [sys.executable,'-B','-X','utf8','-c',bootstrap,'matrix','--request',str(source),'--output',str(output)],
                capture_output=True,text=True,encoding='utf-8',timeout=30,
            )
            self.assertEqual(cli.returncode,0,cli.stderr)
            receipt = json.loads(cli.stdout)
            project, _ = session.load(output)
            saved = project.get(receipt['result_id'])
            self.assertEqual(saved['request'],request.document())
            self.assertEqual(saved['study']['rank'],2)
            self.assertEqual(saved['request_sha256'],expected.document['request_sha256'])
            assert_allclose(saved['study']['arrays']['solution']['values'], [[3,0],[2,0]],
                            rtol=1e-10,atol=1e-12)

    def test_matrix_tool_is_registered_and_guides_follow_the_selected_variant(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.library_catalog import sections
        from signallab_pc.matrix_panel import MatrixPanel
        from signallab_pc.workspaces import ROUTES
        from test_workflow_contracts import Host

        app = QApplication.instance() or QApplication([])
        host = Host()
        panel = MatrixPanel(host)
        try:
            self.assertEqual(ROUTES['numerical_matrix',0][0],'Álgebra lineal numérica')
            article = next(row for row in sections() if row['article_id']=='tool:numerical_matrix:0')
            self.assertEqual(len(article['operations']),10)
            panel.operation.setCurrentIndex(panel.operation.findData('least_squares'))
            self.assertEqual(panel_guide(('numerical_matrix',0),panel).key,'least-squares')
            self.assertTrue(panel.matrix_b.property('calculationInput'))
            panel.load_example()
            panel.calculate()
            self.assertIn('Residuo relativo',panel.report.toPlainText())
            saved = host.project.get(host.project.headers('calculation')[0]['id'])
            assert_allclose(saved['study']['arrays']['solution']['values'],[[-.5,0],[1.5,0]],atol=1e-12)
            panel.operation.setCurrentIndex(panel.operation.findData('qr'))
            self.assertEqual(panel_guide(('numerical_matrix',0),panel).key,'qr')
            self.assertFalse(panel.matrix_b.property('calculationInput'))
        finally:
            panel.close()
            panel.deleteLater()
            host.bar.close()
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
