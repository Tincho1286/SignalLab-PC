"""Wavelet handoff, reports, scientific cursors and export in the desktop."""

import json
from unittest.mock import patch

import numpy as np

from signallab_pc.model import Signal
from test_desktop_session import DesktopSessionFixture


class WaveletDesktopTests(DesktopSessionFixture):
    def setUp(self):
        super().setUp()
        from signallab_pc.workspaces import ROUTES

        self.host = self.window()
        self.host.show()
        self.route = ROUTES['experimental_wavelet', 0]
        self.host.open_tool(self.route)
        self.page = self.host.pages[self.route]
        self.panel = self.page.panel
        self.errors = []
        self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error',
                                side_effect=lambda parent, title, error, **kwargs: self.errors.append(str(error))))

    def test_scalogram_frequency_clock_cursor_and_atomic_archive(self):
        from signallab_pc.grid_probe import grid_trace
        from signallab_pc.plot_actions import PlotLauncher

        n = np.arange(512)
        source = Signal(np.exp(2j*np.pi*n/8), -128, metadata={'sample_rate_hz': 1024., 'time_start_s': -.125})
        key = self.host.publish(source, operation='Tono de 128 Hz')
        self.host.send_signal(source, key, self.route)
        panel = self.panel
        panel.low.setText('4')
        panel.high.setText('16')
        panel.count.setText('9')
        panel.calculate()
        self.wait_for_calculation(self.host)
        self.assertEqual(self.errors, [])
        surface = panel.map.surface
        self.assertEqual(surface.coordinates[0], -.125)
        row = int(np.argmax(abs(surface.coefficients[:, 256])))
        self.assertAlmostEqual(surface.frequencies[row], 128.)
        self.assertEqual(surface.edge_samples[row], 64)
        axis = panel.map.axis
        trace = grid_trace(axis, axis.collections[0])
        self.assertEqual(trace.point(.125,128.)[:2], (.125,surface.frequencies[row]))
        self.assertAlmostEqual(trace.point(.125,128.)[2], 20*np.log10(abs(surface.coefficients[row,256])))
        self.assertIn('Escalas con muestras interiores', panel.report.toPlainText())
        launcher = self.page.findChild(PlotLauncher)
        self.assertTrue(launcher.isEnabled())
        launcher.open_default()
        self.app.processEvents()
        self.assertTrue(panel.map.canvas._signallab_window.isVisible())
        panel.map.canvas._signallab_window.close()

        path = self.path/'escalograma.npz'
        with patch('PySide6.QtWidgets.QFileDialog.getSaveFileName', return_value=(str(path), '')):
            panel.export.click()
        self.wait_for_calculation(self.host)
        self.assertEqual(self.errors, [])
        with np.load(path, allow_pickle=False) as exported:
            np.testing.assert_array_equal(exported['coefficients'], surface.coefficients)
            np.testing.assert_array_equal(exported['time'], surface.coordinates)
            self.assertEqual(json.loads(exported['metadata'].item())['source_sha256'], self.host.project.record_digest(key, lambda: None))

    def test_clean_reference_is_preserved_and_result_can_be_reused(self):
        from signallab_pc.workspaces import ROUTES

        panel = self.panel
        panel.operation.setCurrentIndex(panel.operation.findData('denoise'))
        panel.clean.setChecked(True)
        panel.dwt_family.setCurrentIndex(panel.dwt_family.findData('haar'))
        panel.level.setText('1')
        panel.threshold.setText('2')
        clock = {'sample_rate_hz': 8., 'time_start_s': -.5, 'amplitude_units': 'V'}
        clean = np.repeat([1., 3., -2., .5], 2)
        contaminated = clean + np.tile([1., -1.], 4)
        panel.receive(Signal(contaminated, -4, metadata=clock))
        panel.references['discrete'].set_source(Signal(clean, -4, metadata=clock))
        panel.calculate()
        self.wait_for_calculation(self.host)
        self.assertEqual(self.errors, [])
        source, output, reference = panel.view.result_ids
        residue = self.host.project.get(output)
        np.testing.assert_allclose(residue.values, clean, atol=1e-14)
        self.assertEqual(residue.metadata['wavelet_metrics']['reference_errors']['input']['rms'],1.)
        self.assertEqual(self.host.project.headers('signal')[-1]['parents'], [source, reference])
        self.assertIn('RMS de la salida frente a la referencia', panel.report.toPlainText())
        dft = ROUTES['basic', 'dft']
        self.host.send_signal(residue, output, dft)
        reused = self.host.pages[dft].first.read(register=False)
        self.assertEqual((reused.origin, reused.metadata['time_start_s']), (-4, -.5))
        np.testing.assert_array_equal(reused.values, residue.values)
