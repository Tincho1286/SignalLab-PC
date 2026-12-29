"""Exercise expanded family selection on the existing identification route."""

from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QFileDialog

from signallab_pc.model import Signal
from signallab_pc.time_series_identification import fit_arma
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class TimeSeriesWorkbenchTests(DesktopSessionFixture):
    def test_model_uses_causal_system_and_preserves_real_state_and_sensitivity(self):
        from signallab_pc.filters import Transfer

        window = self.window()
        route = ROUTES['random_model', 'model']
        window.open_tool(route)
        panel = window.pages[route].panel
        for system in (Transfer([1], [1, 2], 'analog'), Transfer([1], [1], advance=1)):
            with self.assertRaises(ValueError):
                panel.set_system(system)
        system = Transfer([1], [1, -.5], sample_period_s=.01)
        panel.set_system(system, window.publish(system))
        panel.initialization.setCurrentIndex(panel.initialization.findData('manual'))
        panel.initial_state.setText('i')
        with self.assertRaises(ValueError):
            panel.generation_parameters()
        panel.initial_state.setText('1/2')
        panel.sensitivity.setCurrentIndex(panel.sensitivity.findData('noise_std'))
        panel.sensitivity_values.setText('i')
        with self.assertRaises(ValueError):
            panel.sensitivity_parameters()
        panel.sensitivity_values.setText('1, 2')
        panel.count.setText('32')
        panel.lag.setText('4')
        panel.points.setText('65')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertIn('Estado inicial', panel.report.toPlainText())
        self.assertGreater(len(panel.comparison), 1)
        panel.selector.setCurrentIndex(len(panel.signals))
        self.assertEqual(panel.output.result_ids, [panel.records[i] for i in panel.comparison])
        self.assertEqual(panel.model.system.sample_period_s, .01)

    def test_integrated_series_separates_stationary_differences_and_level_forecasts(self):
        window = self.window()
        route = ROUTES['random_model', 'fit']
        source = Signal([1, 4, 6, 10, 12, 15, 19, 24, 28], origin=-4,
                        metadata={'sample_rate_hz': 20})
        window.send_signal(source, window.publish(source), route)
        panel = window.pages[route].panel
        panel.family.setCurrentIndex(panel.family.findData('arima'))
        panel.order.setText('0')
        panel.ma_order.setText('0')
        panel.lag.setText('2')
        panel.horizon.setText('3')
        panel.points.setText('17')
        panel.generate.setChecked(True)
        panel.count.setText('12')
        panel.origin.setText('-3')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertIn('serie diferenciada', panel.report.toPlainText())
        self.assertAlmostEqual(panel.result['fit']['mean_differenced'], 27/8)
        outputs = panel.result['signals']
        forecast = next(s for s in outputs if s.metadata.get('operation') == 'arma_forecast')
        np.testing.assert_allclose(forecast.values, 28 + np.arange(1, 4)*27/8)
        generated = next(s for s in outputs if s.metadata.get('operation') == 'stationary_arma_realization')
        self.assertEqual((generated.origin, len(generated.values)), (-3, 12))
        self.assertEqual(generated.metadata['sample_rate_hz'], 20)
        self.assertEqual(panel.result['system'].sample_period_s, .05)
        self.assertTrue(panel.diagnostic_rows.rows)
        panel.horizon.setText('0')
        panel.generate.setChecked(False)
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertFalse(any(s.metadata.get('operation') in ('arma_forecast', 'stationary_arma_realization')
                             for s in panel.result['signals']))
        with patch.object(QFileDialog, 'getSaveFileName', return_value=('', '')) as choose:
            panel.export('orders')
            choose.assert_called_once()
        self.assertFalse(list(self.path.glob('*.csv')))

    def test_degenerate_series_preserves_prediction_but_rejects_stationary_statistics(self):
        window = self.window()
        route = ROUTES['random_model', 'fit']
        source = Signal([2, 4, 6, 8, 10], origin=4)
        window.send_signal(source, window.publish(source), route)
        panel = window.pages[route].panel
        panel.family.setCurrentIndex(panel.family.findData('arima'))
        panel.order.setText('0')
        panel.ma_order.setText('0')
        panel.horizon.setText('3')
        panel.generate.setChecked(True)
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertTrue(panel.result['fit']['near_exact'])
        self.assertIn('degenerado', panel.report.toPlainText())
        self.assertIn('estadísticas estacionarias fiables', panel.report.toPlainText())
        self.assertFalse(any(s.metadata.get('operation') == 'stationary_arma_realization'
                             for s in panel.result['signals']))
        forecast = next(s for s in panel.result['signals'] if s.metadata.get('operation') == 'arma_forecast')
        np.testing.assert_array_equal(forecast.values, [12, 14, 16])
        panel.mode.setCurrentIndex(1)
        panel.maximum.setText('5')
        before = window.project.headers()
        with self.assertRaisesRegex(ValueError, 'soporte de entrenamiento'):
            panel._calculate_arma()
        self.assertEqual(window.project.headers(), before)
        panel.maximum.setText('0')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertIsNone(panel.comparison['selected'])
        self.assertIsNone(panel.result)
        self.assertFalse(panel.actions.reuse.isEnabled())
        self.assertFalse(panel.diagnostic_rows.rows)

    def test_integrated_fit_exports_model_and_forecast_from_existing_panel(self):
        window = self.window()
        route = ROUTES['random_model','fit']
        source = Signal([0,3,4,7,11,12,14,25],origin=4,metadata={'sample_rate_hz':4,'time_start_s':2})
        parent = window.publish(source, operation='Trayectoria')
        window.send_signal(source,parent,route)
        panel = window.pages[route].panel
        panel.family.setCurrentIndex(panel.family.findData('arima'))
        panel.order.setText('0')
        panel.ma_order.setText('0')
        panel.reserve.setText('1')
        panel.horizon.setText('4')
        window.calculate_active()
        self.wait_for_calculation(window)
        key = panel.view.result_ids[0]
        fit = window.project.get(key)
        expected = fit_arma(source,0,0,differences=1,validation=1)
        self.assertEqual({name:fit[name] for name in expected},expected)
        self.assertEqual(window.project.headers('calculation')[-1]['parents'],[parent])
        forecast = next(record for record in panel.result['signals'] if record.metadata.get('operation')=='arma_forecast')
        np.testing.assert_allclose(forecast.values, 25+np.arange(1,5)*(14/6), atol=2e-12)
        self.assertTrue(panel.actions.reuse.isEnabled())
        self.assertIn('niveles originales',panel.report.toPlainText())

    def test_ma_comparison_keeps_common_support_and_allows_selecting_another_row(self):
        window = self.window()
        route = ROUTES['random_model','fit']
        source = Signal([4,4.5,2,4,2,5,6,3,8,9,7,8,7,4,7,6,8,6,9,7])
        parent = window.publish(source, operation='Datos')
        window.send_signal(source,parent,route)
        panel=window.pages[route].panel
        panel.family.setCurrentIndex(panel.family.findData('ma'))
        panel.mode.setCurrentIndex(1)
        panel.minimum.setText('0')
        panel.maximum.setText('2')
        window.calculate_active()
        # This worker fits three candidates with native optimization under coverage.
        self.wait_for_calculation(window, timeout_ms=12_000)
        self.assertEqual({row['fitted_samples'] for row in panel.comparison['rows']},{18})
        panel.choose_order(1)
        self.wait_for_calculation(window)
        self.assertEqual(panel.result['fit']['q'],1)
        row=window.project.get(panel.view.result_ids[0])
        self.assertEqual(row['hold_back'],2)
