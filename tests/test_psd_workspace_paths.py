"""Estimate calibrated spectra and recover from invalid inputs in the desktop."""
import numpy as np

from signallab_pc.model import Signal
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class PSDWorkspace(DesktopSessionFixture):
    def setUp(self):
        super().setUp()
        self.host = self.window()
        route = ROUTES['fourier', 7]
        self.host.open_tool(route)
        self.page = self.host.pages[route]
        self.panel = self.page.panel

    def estimate(self, method):
        self.panel.estimator.setCurrentIndex(self.panel.estimator.findData(method))
        self.host.calculate_active()
        self.wait_for_calculation(self.host)
        self.warning.assert_not_called()
        return self.panel.result

    def test_reject_bad_segment_and_overlap_without_replacing_previous_record(self):
        panel = self.panel
        self.page.context.source.set_source(Signal([1, 0, 1, 0, 1, 0, 1, 0]))
        panel.rate.setText('8')
        panel.window.setCurrentText('Rectangular')
        result = self.estimate('welch')
        self.assertEqual(result.metadata['segment'], 8)
        self.assertEqual(result.metadata['overlap'], 4)
        self.assertEqual(result.step, 1)
        self.assertAlmostEqual(result.values.real.sum(), .5)
        saved = self.page.output.result_ids[:]
        for size, overlap, detail in [('9', '', 'máximo 8'), ('4', '4', 'menor que 4')]:
            panel.segment.setText(size)
            panel.overlap.setText(overlap)
            with self.assertRaisesRegex(ValueError, detail):
                panel.psd()
            self.assertEqual(self.page.output.result_ids, saved)
            self.assertIs(panel.result, result)
        panel.overlap.setText('0')
        updated = self.estimate('welch')
        self.assertEqual(updated.metadata['segments_used'], 2)
        np.testing.assert_allclose(updated.values, [.125, 0, .125, 0], atol=1e-15)

    def test_white_noise_interval_failure_preserves_power_and_clears_old_band(self):
        panel = self.panel
        self.page.context.source.set_source(Signal([1, 0, -1, 0]*2, metadata={'sample_rate_hz': 8}))
        panel.confidence.setCurrentIndex(panel.confidence.findData('real_gaussian_white'))
        panel.segment.setText('4')
        panel.overlap.setText('0')
        panel.window.setCurrentText('Rectangular')
        panel.demean.setChecked(True)
        self.estimate('welch')
        self.assertIsNone(panel.spectral_interval['bounds'][2])
        self.assertTrue(panel.figure.axes[0].collections)
        panel.plot_mode.setCurrentIndex(2)
        self.assertTrue(panel.figure.axes[1].collections)
        panel.window.setCurrentText('Hann')
        result = self.estimate('welch')
        self.assertIsNone(panel.spectral_interval)
        self.assertIn('rectangulares disjuntos', panel.report.toPlainText())
        self.assertIn('resultado principal se conserva', panel.report.toPlainText())
        np.testing.assert_allclose(result.values, np.full(4, 1/16), atol=1e-15)
        self.assertFalse(panel.figure.axes[0].collections)
        self.assertEqual(self.host.project.get(self.page.output.result_ids[0]).metadata['window'], 'hann')

    def test_advanced_methods_recalculate_reference_and_switch_to_irregular_time(self):
        panel = self.panel
        self.page.context.source.set_source(Signal([1, 3, 0, -2, 1, 3, -4, 0]))
        panel.rate.setText('16')
        panel.lag_maximum.setText('0')
        panel.fft_bins.setText('16')
        panel.compare_welch.setChecked(False)
        density = self.estimate('blackman_tukey')
        self.assertIsNone(panel.psd_reference)
        np.testing.assert_allclose(density.values, np.full(16, 5/16), atol=1e-14)
        panel.ar_order.setText('0')
        panel.compare_welch.setChecked(True)
        density = self.estimate('ar')
        self.assertEqual(density.metadata['ar_order'], 0)
        self.assertEqual(panel.psd_reference.metadata['estimator'], 'welch')
        panel.plot_mode.setCurrentIndex(2)
        self.assertTrue(any(line.get_linestyle() == '--' for line in panel.figure.axes[1].lines))
        panel.observation_times.setText('0,1,2,3,4,5,6,7+i')
        panel.estimator.setCurrentIndex(panel.estimator.findData('lomb'))
        with self.assertRaisesRegex(ValueError, 'tiempo real'):
            panel.psd()
        self.assertIs(panel.result, density)
        panel.observation_times.setText('0,1,2,3,4,5,6,7')
        panel.minimum_hz.setText('0.1')
        panel.maximum_hz.setText('0.4')
        panel.frequency_points.setText('7')
        result = self.estimate('lomb')
        self.assertEqual(result.data_kind, 'irregular_periodogram')
        self.assertIsNone(panel.psd_reference)
        self.assertEqual(len(panel.figure.axes), 1)
        self.assertTrue(np.all((result.values.real >= 0) & (result.values.real <= 1)))

    def test_cross_spectra_available_even_when_coherence_or_density_is_undefined(self):
        panel = self.panel
        panel.rate.setText('4')
        panel.segment.setText('4')
        panel.overlap.setText('0')
        panel.window.setCurrentText('Rectangular')
        self.page.context.source.set_source(Signal([1, 0, 0, 0]))
        panel.second_spectrum.set_source(Signal([0, 1, 0, 0]))
        result = self.estimate('cross')
        self.assertIsNone(panel.cross_report['values'])
        self.assertIn('al menos dos bloques', panel.report.toPlainText())
        np.testing.assert_allclose(result.values, np.array([-1, -1j, 1, 1j])/16, atol=1e-15)
        panel.plot_mode.setCurrentIndex(1)
        self.assertEqual(panel.figure.axes[0].get_ylabel(), 'Parte real')
        self.assertEqual(panel.figure.axes[1].get_ylabel(), 'Parte imaginaria')
        self.assertIn('no disponible', panel.figure.axes[2].texts[0].get_text())
        self.page.context.source.set_source(Signal([1e200, 0, 0, 0]*2))
        panel.second_spectrum.set_source(Signal([1e200, 0, 0, 0]*2))
        self.assertIsNone(self.estimate('cross'))
        self.assertEqual(panel.cross_report['values'], [1.]*4)
        self.assertEqual(len(panel.figure.axes), 1)
        self.assertIn('Fuera de rango numérico', panel.report.toPlainText())
        self.assertEqual(self.host.project.get(self.page.output.result_ids[0]), panel.cross_report)
        self.assertFalse(self.page.output.save.isEnabled())
        self.assertFalse(self.page.output.record_tab[0].isTabVisible(self.page.output.record_tab[1]))

    def test_cross_spectrum_with_no_power_has_undefined_coherence(self):
        panel = self.panel
        self.page.context.source.set_source(Signal([0]*8, metadata={'sample_rate_hz': 8}))
        panel.second_spectrum.set_source(Signal([1, 0, 0, 0]*2, metadata={'sample_rate_hz': 8}))
        panel.segment.setText('4')
        panel.overlap.setText('0')
        panel.window.setCurrentText('Rectangular')
        panel.plot_mode.setCurrentIndex(2)
        result = self.estimate('cross')
        np.testing.assert_array_equal(result.values, np.zeros(4))
        self.assertEqual(panel.cross_report['values'], [None]*4)
        self.assertEqual(panel.plot_mode.currentIndex(), 0)
        self.assertFalse(panel.plot_mode.model().item(2).isEnabled())
        self.assertIn('no disponible', panel.figure.axes[-1].texts[0].get_text())
        self.assertTrue(np.isnan(panel.figure.axes[1].lines[0].get_ydata()).all())

    def test_automatic_segment_and_kaiser_beta_keep_calibration_and_units(self):
        panel = self.panel
        self.page.context.source.set_source(Signal([1, 0, 0, 0]*2, metadata={
            'sample_rate_hz': 4, 'amplitude_units': 'V'}))
        panel.window.setCurrentText('Kaiser')
        panel.beta.setText('0')
        panel.segment.clear()
        panel.overlap.clear()
        panel.second_spectrum.set_source(Signal([0, 1, 0, 0]*2, metadata={'sample_rate_hz': 4}))
        value = self.estimate('cross')
        self.assertEqual(value.metadata['segment'], 4)
        self.assertEqual(value.metadata['overlap'], 2)
        self.assertEqual(value.metadata['beta'], 0)
        self.assertEqual(value.metadata['density_units'], 'V·amplitud/Hz')
        self.assertEqual(panel.cross_report['segments_used'], 3)
        np.testing.assert_allclose(value.values, np.array([-1, -1j, 1, 1j])/16, atol=1e-15)
        np.testing.assert_allclose(panel.cross_report['values'], np.ones(4), atol=1e-15)

    def test_switching_off_the_reference_removes_the_old_overlay(self):
        panel = self.panel
        self.page.context.source.set_source(Signal([2, 1, 1, 2], metadata={'sample_rate_hz': 4}))
        panel.compare_welch.setChecked(True)
        panel.lag_maximum.setText('0')
        result = self.estimate('blackman_tukey')
        np.testing.assert_allclose(result.values, np.full(4, 2.5/4))
        self.assertIsNotNone(panel.psd_reference)
        panel.compare_welch.setChecked(False)
        panel.fft_bins.setText('8')
        result = self.estimate('blackman_tukey')
        self.assertIsNone(panel.psd_reference)
        self.assertEqual(result.values.size, 8)
        self.assertFalse(any(line.get_linestyle() == '--' for line in panel.figure.axes[0].lines))
