"""The experimental generator is available from the ordinary tool catalog."""

from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QComboBox, QLineEdit

from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class ExperimentalDesktopTests(DesktopSessionFixture):
    def test_chirp_form_generates_a_clocked_record_on_the_requested_grid(self):
        window = self.window()
        route = ROUTES['experimental_generate', 0]
        window.open_tool(route)
        panel = window.pages[route].panel
        mode = next(field for field in panel.parameters.findChildren(QComboBox) if field.findData('chirp_linear') >= 0)
        mode.setCurrentIndex(mode.findData('chirp_linear'))
        self.app.processEvents()
        named_fields = {field.accessibleName(): field for field in panel.parameters.findChildren(QLineEdit)}
        for name, value in (('Cantidad de muestras', '32'), ('Tasa de muestreo (Hz)', '256'),
                            ('Primer índice n₀', '-4'), ('Tiempo de n₀ (s)', '.05'),
                            ('Frecuencia (Hz)', '16'), ('Frecuencia final (Hz)', '48')):
            named_fields[name].setText(value)
        with patch('signallab_pc.runtime_diagnostics.report_error') as diagnostics:
            panel.calculate()
            self.wait_for_calculation(window)
        self.assertFalse(diagnostics.called, diagnostics.call_args)
        key, = panel.view.result_ids
        value = window.project.get(key)
        t = np.arange(32)/256
        phase = 2*np.pi*(16*t + .5*(48-16)/(.125)*t**2)
        np.testing.assert_allclose(value.values, np.exp(1j*phase), atol=1e-13)
        self.assertEqual(value.metadata['time_start_s'], .05)
        self.assertEqual(value.origin, -4)
        self.assertEqual(panel.view.table_view.signals[0].step, 1/256)
        self.assertIn('Chirp lineal', panel.report.toPlainText())
