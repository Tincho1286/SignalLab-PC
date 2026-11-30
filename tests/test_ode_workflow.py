import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc import session
from signallab_pc.numeric_formula import compile_numeric_formula
from signallab_pc.ode_application import OdeRequest, run_ode, store_ode
from signallab_pc.project import Project


class OdeWorkflowTests(unittest.TestCase):
    def test_numerical_formula_binds_math_variables_and_only_evaluates_active_branch(self):
        function = compile_numeric_formula('Where(t <= 0, -y1, y2+2 pi/t)',('t','y1','y2'))
        self.assertEqual(function(0,2,3),-2)
        self.assertAlmostEqual(function(2,2,3),3+math.pi)
        for source in ('z+y1','sin(t','t[0]','(1).real','Dirac(t)'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                compile_numeric_formula(source,('t','y1'))

    def test_cli_computes_the_initial_value_problem_without_qt(self):
        request = OdeRequest(('y2','-y1'),(1,0),(0,2*math.pi),'rk4',(('steps',128),('estimate_error',True)))
        expected = run_ode(request)
        assert_allclose(expected.trajectory.states[-1],[1,0],atol=5e-7)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder,'request.json')
            path.write_text(json.dumps(request.document()),encoding='utf-8')
            result = Path(folder,'solved.json')
            program = (
                "import sys; from signallab_pc.__main__ import main; result = main(sys.argv[1:]); "
                "assert not any(k.startswith(('PySide6','PyQt')) for k in sys.modules); raise SystemExit(result)"
            )
            cli = subprocess.run(
                [sys.executable,'-B','-X','utf8','-c',program,'ode','--request',str(path),'--output',str(result)],
                capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(cli.returncode,0,cli.stderr)
            receipt = json.loads(cli.stdout)
            opened,_ = session.load(result)
            stored = opened.get(receipt['result_id'])
            self.assertEqual(stored['request'],request.document())
            self.assertEqual(len(receipt['signal_ids']),2)
            signal = opened.get(receipt['signal_ids'][0])
            self.assertEqual(signal.units,'s')
            self.assertEqual(signal.step,2*math.pi/128)
            assert_allclose(signal.values,expected.trajectory.states[:,0],atol=1e-12)

    def test_adaptive_irregular_grid_and_fixed_backward_clock_are_preserved(self):
        adaptive = run_ode(OdeRequest(('1',),(1,),(0,3),event_expression='y1^2-4'))
        project = Project()
        receipt = store_ode(project,adaptive)
        self.assertEqual(adaptive.trajectory.reason,'event')
        self.assertAlmostEqual(adaptive.trajectory.time[-1],1)
        self.assertEqual(receipt['signal_ids'],[])
        stored = project.get(receipt['result_id'])
        self.assertTrue(len(np.unique(np.diff(stored['trajectory']['time']['values'])))>1)
        backward = run_ode(OdeRequest(('1',),(2,),(2,0),'heun',(('steps',5),)))
        receipt = store_ode(project,backward)
        signal = project.get(receipt['signal_ids'][0])
        self.assertEqual(signal.origin,0)
        self.assertEqual(signal.step,.4)
        assert_allclose(signal.values,signal.axis,atol=1e-12)

    def test_workbench_loads_the_oscillator_and_preserves_the_plot_choices(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.library_catalog import sections
        from signallab_pc.ode_panel import OdePanel
        from signallab_pc.operation_guides import panel_guide
        from signallab_pc.session_fields import field_values, restore_fields
        from test_workflow_contracts import Host

        app = QApplication.instance() or QApplication([])
        host = Host()
        panel = OdePanel(host)
        try:
            self.assertTrue(any(row['article_id']=='tool:numerical_ode:0' for row in sections()))
            panel.load_example()
            panel.method.setCurrentIndex(panel.method.findData('rk4'))
            draft = field_values(panel,set())
            panel.equations.clear()
            restore_fields(panel,draft,host.project)
            self.assertEqual(panel.equations.toPlainText(),'y2\n-y1')
            self.assertEqual(panel_guide(('numerical_ode',0),panel).key,'rk4')
            self.assertTrue(panel.fields['steps'].property('calculationInput'))
            self.assertFalse(panel.fields['atol'].property('calculationInput'))
            panel.calculate()
            self.assertIn('Pasos aceptados',panel.report.toPlainText())
            self.assertTrue(panel.tabs.isTabVisible(panel.plots[1][1]))
            self.assertTrue(panel.tabs.isTabVisible(panel.plots[2][1]))
            self.assertEqual(len(host.project.headers('signal')),2)
            panel.component.setCurrentIndex(2)
            line = panel.plots[0][0].figure.axes[0].lines[0]
            self.assertEqual(line.get_label(),'y2')
        finally:
            panel.close()
            panel.deleteLater()
            host.bar.close()
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
