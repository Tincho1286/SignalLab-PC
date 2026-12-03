"""Successful and rejected captures through the ordinary desktop entry point."""

from unittest.mock import patch

import numpy as np

from test_desktop_session import DesktopSessionFixture


class SdrDesktopTests(DesktopSessionFixture):
    def setUp(self):
        from signallab_pc.workspaces import ROUTES

        super().setUp()
        self.errors = []
        self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error',
                                side_effect=lambda parent, title, error, **kwargs: self.errors.append(str(error))))
        self.host = self.window()
        self.host.show()
        self.route = ROUTES['sdr_capture', 0]
        self.host.open_tool(self.route)
        self.page = self.host.pages[self.route]
        self.panel = self.page.panel

    def wait_for_completion(self):
        from PySide6.QtTest import QTest

        self.wait_for_calculation(self.host, timeout_ms=10000)
        if self.panel._job is not None:
            QTest.qWait(self.panel.timer.interval()+20)
        self.assertIsNone(self.panel._job)
        self.assertEqual(self.errors, [])

    def test_loopback_dialog_defaults_to_virtual_and_rejects_physical_confirmation(self):
        from PySide6.QtWidgets import QMessageBox
        from signallab_pc.experimental_generation import GeneratorPlan,generate_signal
        from signallab_pc.sdr_burst_dialog import SdrBurstDialog
        from signallab_pc.sdr_device import DeviceDescriptor
        source=generate_signal(GeneratorPlan('tone',48000.,16,center_hz=433e6,frequency_hz=6000.,amplitude=.5))
        key=self.host.project.add(source,operation='Test')
        dialog=SdrBurstDialog(self.host,DeviceDescriptor('soapy','stand-in','Stand-in','plutosdr'))
        try:
            dialog.set_source(key,source)
            self.assertIsNone(dialog.mode.currentData())
            dialog.mode.setCurrentIndex(1);dialog.gain.setText('0')
            with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.No) as confirm:
                dialog.confirm()
            confirm.assert_called_once()
            self.assertIsNone(dialog.draft)
            dialog.mode.setCurrentIndex(0)
            dialog.confirm()
            self.assertIsNotNone(dialog.draft)
            self.panel.start_burst(dialog.draft)
            self.wait_for_completion()
            self.assertEqual(self.panel.segments.count(),1)
            record=self.host.project.get(self.panel.segments.currentData())
            np.testing.assert_array_equal(record.values,source.values)
            self.assertIn('Comprobante',self.panel.report.toPlainText())
            self.assertTrue(self.panel.tx_button.isEnabled())
        finally:
            dialog.deleteLater()

    def test_virtual_record_and_figure_from_the_standard_results_header(self):
        from signallab_pc.grid_probe import grid_trace
        from signallab_pc.plot_actions import PlotLauncher

        panel = self.panel
        panel.replay_speed.setCurrentIndex(1)
        panel.center.setText('430e6')
        panel.samples.setText('2048')
        panel.calculate()
        self.wait_for_completion()
        self.assertEqual(panel.segments.count(), 1)
        record_id = panel.segments.currentData()
        record = self.host.project.get(record_id)
        np.testing.assert_allclose(record.values, .5*np.exp(2j*np.pi*np.arange(2048)/8), atol=1e-12)
        self.assertEqual(record.metadata['sample_rate_hz'], 48000)
        self.assertIn('Potencia digital media', panel.report.toPlainText())
        self.assertEqual(panel.record.result_ids, [record_id])

        view = panel.sdr_view
        canvas = view.canvas
        launcher = self.page.findChild(PlotLauncher)
        self.assertIsNotNone(launcher)
        self.assertTrue(launcher.isEnabled())
        launcher.open_default()
        self.app.processEvents()
        self.assertTrue(canvas._signallab_window.isVisible())
        for mode in range(view.mode.count()):
            view.mode.setCurrentIndex(mode)
            canvas.draw()
            self.assertTrue(view.axes.has_data(), view.mode.currentText())
        view.mode.setCurrentIndex(view.mode.findData('waterfall'))
        view.frequency.setCurrentIndex(view.frequency.findData('absolute'))
        view.range_db.setText('5')
        view.reset_layout()
        trace = grid_trace(view.axes, view.axes.images[0])
        top = float(np.max(view.frame.waterfall))
        self.assertTrue(np.isfinite(top) and top > 0)
        row, column = np.unravel_index(np.argmin(view.frame.waterfall), view.frame.waterfall.shape)
        frequency = 430e6 + view.frame.frequencies_hz[column]
        point = trace.point(frequency, trace.centers[1][row])
        self.assertEqual(point[:2], (frequency, trace.centers[1][row]))
        self.assertLess(point[2], 10*np.log10(top)-5)
        canvas._signallab_window.close()

    def test_recording_reference_is_reused_and_revalidated_before_loading_an_interval(self):
        from signallab_pc.sigmf_storage import open_sigmf

        path = self.path/'recepcion.sigmf'
        panel = self.panel
        panel.replay_speed.setCurrentIndex(1)
        panel.destination.setCurrentIndex(1)
        panel.samples.setText('256')
        with patch('PySide6.QtWidgets.QFileDialog.getSaveFileName', return_value=(str(path), '')):
            panel.archive_button.click()
        panel.calculate()
        self.wait_for_completion()
        recording = open_sigmf(path)
        self.assertEqual(panel._result.reference, recording.reference())
        with patch('PySide6.QtWidgets.QInputDialog.getText', return_value=('8:12', True)):
            panel.load_archive.click()
        self.wait_for_completion()
        record_id = panel.segments.currentData()
        record = self.host.project.get(record_id)
        header = next(item for item in self.host.project.headers() if item['id'] == record_id)
        self.assertEqual(header['parents'], [panel._reference_id])
        self.assertEqual(record.origin, 8)
        np.testing.assert_allclose(record.values, .5*np.exp(2j*np.pi*np.arange(8,12)/8), atol=1e-7)

        with path.open('r+b') as stream:
            stream.seek(recording.data_position)
            sample = stream.read(1)
            stream.seek(recording.data_position)
            stream.write(bytes([sample[0]^1]))
        with patch('PySide6.QtWidgets.QInputDialog.getText', return_value=('8:12', True)):
            panel.load_archive.click()
        self.wait_for_completion()
        self.assertEqual(panel.segments.count(), 1)
        self.assertIn('Revisá los datos', self.host.statusBar().currentMessage())
