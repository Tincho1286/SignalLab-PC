"""The real desktop exposes the same instrument record as the headless service."""

from unittest.mock import patch

import numpy as np

from signallab_pc.instrument_application import ScopeRequest, read_scope
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class InstrumentDesktopTests(DesktopSessionFixture):
    route = ROUTES['instrument_scope', 0]

    def setUp(self):
        super().setUp()
        self.errors = self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error'))

    def tearDown(self):
        if self.errors.called:
            self.fail(self.errors.call_args.kwargs.get('details') or str(self.errors.call_args.args[2]))

    def test_discovery_preserves_manual_address_and_ignores_a_stale_backend(self):
        from PySide6.QtWidgets import QInputDialog
        from signallab_pc.instrument_scpi import InstrumentError

        window = self.window()
        window.open_tool(self.route)
        panel = window.pages[self.route].panel
        panel.source.setCurrentIndex(panel.source.findData('visa'))
        panel.address.setText('manual')
        address = 'USB0::0x1234::0x5678::TEST::INSTR'
        with patch('signallab_pc.instrument_panel.configured_driver_python', return_value=None), \
                patch('signallab_pc.instrument_panel.discover_isolated_visa') as discover, \
                patch.object(QInputDialog, 'getItem') as choose:
            for response in ((), InstrumentError('driver', 'Sin controlador')):
                discover.side_effect = [response]
                panel.find()
                self.wait_for_calculation(window)
                self.assertEqual(panel.address.text(), 'manual')
            choose.assert_not_called()
            discover.side_effect = None
            discover.return_value = (address,)
            choose.return_value = ('', False)
            panel.find()
            self.wait_for_calculation(window)
            self.assertEqual(panel.address.text(), 'manual')
            choose.return_value = (address, True)
            panel.find()
            self.wait_for_calculation(window)
            self.assertEqual(panel.address.text(), address)
            panel.find()
            panel.source.setCurrentIndex(panel.source.findData('virtual'))
            self.wait_for_calculation(window)
            self.assertEqual(choose.call_count, 2)
        with patch('signallab_pc.instrument_panel.choose_driver_python', return_value='test-python'):
            panel.select_driver()
            self.assertEqual(panel.driver_button.toolTip(), 'test-python')

    def test_simulated_scope_capture_preserves_clock_through_figure_and_dft_handoff(self):
        from PySide6.QtCore import QUrl
        from signallab_pc.plot_actions import PlotLauncher

        window = self.window()
        window.show()
        window.show_menu('Biblioteca')
        library = window.pages['menu', 'Biblioteca']
        library.follow_reference(QUrl('library:example/osciloscopio-virtual-codigos-a-voltios'))
        library.open_button.click()
        self.assertEqual(window.current_operation, self.route)
        page = window.pages[self.route]
        panel = page.panel
        panel.calculate()
        self.wait_for_calculation(window)
        key, = panel.view.result_ids
        value = window.project.get(key)
        expected = read_scope(ScopeRequest()).signal
        self.assertEqual(value.domain, 'discrete')
        np.testing.assert_array_equal(value.values, expected.values)
        np.testing.assert_allclose(value.values, [.125, .375, -.125, .15, .1575, .75], atol=1e-15)
        self.assertEqual(value.metadata['instrument_payload_sha256'], expected.metadata['instrument_payload_sha256'])
        self.assertEqual(value.metadata['sample_rate_hz'], 4000.)
        self.assertIn('Simulada', panel.report.toPlainText())
        self.assertIn('volt', panel.preparation.text())

        launcher = page.findChild(PlotLauncher)
        self.assertIsNotNone(launcher)
        self.assertTrue(launcher.isEnabled())
        launcher.open_default()
        self.app.processEvents()
        view = panel.view
        axis = view.figure.axes[0]
        self.assertIn('(V)', axis.get_ylabel())
        self.assertEqual(view.figure.axes[-1].get_xlabel(), 'Tiempo t (s)')
        markers = axis.containers[0].markerline
        np.testing.assert_allclose(markers.get_xdata(), -.00125 + .00025*np.arange(6), atol=1e-17)
        np.testing.assert_array_equal(markers.get_ydata(), expected.values.real)
        self.assertEqual(view.table_view.signals[0].units, 's')
        self.assertTrue(view.canvas._signallab_window.isVisible())
        view.canvas._signallab_window.close()

        dft = ROUTES['basic', 'dft']
        window.send_signal(value, key, dft)
        source = window.pages[dft].dft_study.source
        self.assertEqual(source.loaded_reference_id, key)
        self.assertEqual(source.read().metadata['time_start_s'], -.00125)
        self.assertEqual(source.read().metadata['amplitude_units'], 'V')

    def test_rejected_read_preserves_result_and_physical_mode_needs_explicit_address(self):
        window = self.window()
        window.open_tool(self.route)
        panel = window.pages[self.route].panel
        panel.calculate()
        self.wait_for_calculation(window)
        keys = list(panel.view.result_ids)
        count = len(window.project.headers())

        panel.max_points.setText('2')
        panel.calculate()
        self.wait_for_calculation(window)
        self.assertEqual(panel.view.result_ids, keys)
        self.assertEqual(len(window.project.headers()), count)
        self.assertIn('Revisá los datos', window.statusBar().currentMessage())

        with patch('signallab_pc.instrument_panel.read_scope') as capture:
            panel.source.setCurrentIndex(1)
            self.assertFalse(panel.address.isHidden())
            panel.calculate()
        capture.assert_not_called()
        self.assertEqual(panel.view.result_ids, keys)
