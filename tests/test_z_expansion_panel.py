"""Exercise the worksheet's rational expansion in its real Qt panel."""
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QPushButton

from signallab_pc.symbolic import execute
from signallab_pc.symbolic_panel import SymbolicPanel
from test_desktop_session import DesktopSessionFixture


class ExpansionPanel(DesktopSessionFixture):
    def test_unavailable_prefix_preserves_last_signal_and_retry_restores_origin(self):
        window=self.window()
        panel=SymbolicPanel(window)
        self.addCleanup(panel.deleteLater)
        panel.operation.setCurrentIndex(3)
        panel.count.setText('4')
        buttons={button.text():button for button in panel.findChildren(QPushButton)}
        calculate=buttons['Calcular']
        reuse=buttons['Ver las muestras de Z inversa']
        signals=[]
        with patch.object(window,'_run_operation',side_effect=lambda title,task,accept:accept(task())), \
             patch.object(window,'_set_signal',side_effect=signals.append,create=True), \
             patch('signallab_pc.symbolic_panel.run_request',side_effect=lambda req,**kw:execute(req)), \
             patch('signallab_pc.symbolic_panel.show_input_error') as error:
            panel.expression.setText('z/(z-q)')
            calculate.click()
            error.assert_not_called()
            reuse.click()
            self.assertIn('parámetros',str(error.call_args.args[-1]))
            self.assertEqual(signals,[])
            error.reset_mock()
            panel.expression.setText('-18/(z+1)')
            calculate.click()
            reuse.click()
            error.assert_not_called()
            self.assertEqual(len(signals),1)
            self.assertEqual(signals[0].origin,1)
            np.testing.assert_array_equal(signals[0].values,[-18,18,-18,18])
