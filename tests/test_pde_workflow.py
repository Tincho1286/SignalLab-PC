import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc import session
from signallab_pc.numerical_application import NumericalRequest,run_numerical


class FieldWorkflowTests(unittest.TestCase):
    def test_headless_cli_reopens_a_harmonic_field_with_axis_order(self):
        request=NumericalRequest('field','laplace',('x+2*y',),
                                 (('width',2),('height',1),('nodes',9),('nodes_y',5)))
        result=run_numerical(request).result
        x,y=np.meshgrid(result.x,result.y)
        assert_allclose(result.values,x+2*y,atol=1e-12)
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder,'field.json')
            output=Path(folder,'session.json')
            source.write_text(json.dumps(request.document()),encoding='utf-8')
            bootstrap=(
                "import sys; from signallab_pc.__main__ import main; result=main(sys.argv[1:]); "
                "assert not any(k.startswith(('PySide6','PyQt')) for k in sys.modules); raise SystemExit(result)"
            )
            run=subprocess.run([sys.executable,'-B','-X','utf8','-c',bootstrap,'numerical',
                                '--request',str(source),'--output',str(output)],
                               capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)
            receipt=json.loads(run.stdout)
            project,_=session.load(output)
            record=project.get(receipt['result_id'])
            self.assertEqual(record['request'],request.document())
            values=record['result']['values']
            self.assertEqual(values['shape'],[5,9])
            assert_allclose(np.array(values['values']).reshape(5,9),x+2*y,atol=1e-12)

    def test_workbench_profiles_follow_time_and_switch_to_stationary_field(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.library_catalog import sections
        from signallab_pc.operation_guides import panel_guide
        from signallab_pc.pde_panel import FieldPanel
        from test_workflow_contracts import Host

        app=QApplication.instance() or QApplication([])
        host=Host()
        panel=FieldPanel(host)
        try:
            self.assertTrue(any(row['article_id']=='tool:numerical_field:0' for row in sections()))
            self.assertEqual(panel_guide(('numerical_field',0),panel).key,'heat')
            panel.load_example()
            panel.calculate()
            self.assertTrue(panel.tabs.isTabVisible(panel.profile_tab))
            self.assertIn('Relación de estabilidad',panel.report.toPlainText())
            panel.frame.setValue(0)
            profile=panel.profile.figure.axes[0].lines[0]
            assert_allclose(profile.get_ydata(),np.sin(np.pi*panel.field.space),atol=1e-12)
            panel.equation.setCurrentIndex(panel.equation.findData('laplace'))
            panel.load_example()
            panel.calculate()
            self.assertFalse(panel.tabs.isTabVisible(panel.profile_tab))
            self.assertTrue(panel.tabs.isTabVisible(panel.map_tab))
            self.assertIn('Residuo máximo',panel.report.toPlainText())
        finally:
            panel.close()
            panel.deleteLater()
            host.bar.close()
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
