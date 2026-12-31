from pathlib import Path

import numpy as np

from signallab_pc.model import Signal
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class MonteCarloWorkbenchTests(DesktopSessionFixture):
    def test_campaign_reopens_resumes_and_exports_the_saved_replicas(self):
        import csv
        import json
        from threading import Event
        from unittest.mock import patch
        from PySide6.QtWidgets import QFileDialog
        from signallab_pc.execution import ExecutionContext
        from signallab_pc.jobs import OperationCancelled
        from signallab_pc.monte_carlo import run_campaign
        from test_monte_carlo import event_campaign

        window = self.window()
        route = ROUTES['statistical_experiment', 'campaign']
        window.open_tool(route)
        panel = window.pages[route].panel
        panel.export()
        panel.resume()
        partial = self.path / 'partial'
        spec = event_campaign()
        stop = Event()
        context = ExecutionContext(cancel=stop, progress=lambda value: stop.set() if value >= 62 else None)
        with self.assertRaises(OperationCancelled):
            run_campaign(spec, partial, context)
        with patch.object(QFileDialog, 'getExistingDirectory', side_effect=['', str(partial)]):
            panel.reopen()
            self.assertIsNone(panel.campaign)
            panel.reopen()
            self.wait_for_calculation(window)
        self.assertEqual(len(panel.campaign.replicas), 4)
        self.assertTrue(panel.resume_button.isEnabled())
        self.assertFalse(window.project.headers())
        panel.resume_button.click()
        self.wait_for_calculation(window)
        self.assertEqual(len(panel.campaign.replicas), 8)
        self.assertFalse(panel.resume_button.isEnabled())
        self.assertTrue(window.project.headers('calculation'))

        path = self.path / 'replicas'
        with patch.object(QFileDialog, 'getSaveFileName', side_effect=[('', ''), (str(path), '')]):
            panel.export_button.click()
            self.assertFalse(path.with_suffix('.csv').exists())
            panel.export_button.click()
            self.wait_for_calculation(window)
        with path.with_suffix('.csv').open(encoding='utf8') as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(len(rows), 9)
        self.assertEqual([int(row[0]) for row in rows[1:]], list(range(1, 9)))
        self.assertEqual([float(row[1]) for row in rows[1:]], [0.] * 8)

        definition = self.path / 'definition.json'
        definition.write_text(json.dumps(spec.document()), encoding='utf8')
        panel.directory.clear()
        with patch.object(QFileDialog, 'getOpenFileName', side_effect=[
                ('', ''), (str(definition), ''), (str(definition), '')]):
            panel.calculate_file()
            panel.calculate_file()
            self.assertFalse(window._workers)
            panel.directory.setText(str(self.path / 'fresh'))
            panel.calculate_file()
            self.wait_for_calculation(window)
        self.assertEqual(panel.campaign.replicas, ((0,),) * 8)
        # Windows may expose the temporary directory through its short 8.3 alias.
        self.assertTrue(panel.campaign.folder.samefile(self.path / 'fresh'))
        self.warning.assert_not_called()

    def test_default_campaign_opens_its_convergence_plot_from_results(self):
        window = self.window()
        window.show()
        route = ROUTES['statistical_experiment','campaign']
        window.open_tool(route)
        page = window.pages[route]
        panel = page.panel
        launcher = page.workspace.results.graph_launcher
        self.assertFalse(launcher.isEnabled())

        window.calculate_active()
        self.assertIs(page.workspace.input_issue.field(), panel.directory)
        self.assertFalse(panel.seed.text())
        self.assertIsNone(panel.campaign)

        panel.directory.setText(str(self.path/'default-campaign'))
        window.calculate_active()
        self.wait_for_calculation(window, timeout_ms=12000)
        self.warning.assert_not_called()
        self.assertEqual(len(panel.campaign.replicas), 128)
        self.assertTrue(launcher.isEnabled())
        launcher.click()
        self.assertTrue(panel.canvas._signallab_window.isVisible())
        line, = panel.figure.axes[0].lines
        self.assertEqual(line.get_xdata()[-1], 128)

    def test_parameter_sweep_displays_same_replica_axis_and_persists_summary(self):
        window = self.window()
        route = ROUTES['statistical_experiment','campaign']
        window.open_tool(route)
        panel = window.pages[route].panel
        panel.directory.setText(str(Path(self.path)/'campaign'))
        panel.replicas.setText('8')
        panel.samples.setText('16')
        panel.seed.setText('3')
        panel.batch.setText('4')
        panel.axis.setCurrentIndex(panel.axis.findData('mean'))
        panel.axis_values.setText('0, 3')
        panel.common.setChecked(True)
        window.calculate_active()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        record = next(row for row in window.project.headers('calculation') if row['title']=='Campaña de Monte Carlo')
        result = window.project.get(record['id'])
        self.assertAlmostEqual(result['differences'][0]['value'],3.)
        self.assertEqual(result['replicas'],8)
        self.assertTrue(panel.export_button.isEnabled())
        self.assertFalse(panel.resume_button.isEnabled())
        first, second = panel.figure.axes[0].lines
        np.testing.assert_array_equal(first.get_xdata(),second.get_xdata())
        np.testing.assert_allclose(second.get_ydata()-first.get_ydata(),3.)

    def test_bootstrap_preserves_project_source_and_renders_distribution(self):
        window = self.window()
        window.show()
        route = ROUTES['statistical_experiment','bootstrap']
        source = Signal([-2,1,2,7,8],origin=-3)
        parent = window.publish(source)
        window.send_signal(source,parent,route)
        page = window.pages[route]
        panel = page.panel
        launcher = page.workspace.results.graph_launcher
        self.assertFalse(launcher.isEnabled())
        panel.seed.setText('5')
        panel.replicas.setText('32')
        panel.block.setText('2')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.warning.assert_not_called()
        result = next(row for row in window.project.headers('calculation') if row['operation']=='Incertidumbre por bootstrap')
        self.assertEqual(result['parents'],[parent])
        self.assertEqual(window.project.get(result['id'])['block_length'],2)
        self.assertIn('Intervalo percentil',panel.report.toPlainText())
        self.assertTrue(panel.tabs.isTabVisible(1))
        self.assertTrue(launcher.isEnabled())
        launcher.click()
        self.assertTrue(panel.canvas._signallab_window.isVisible())
        axes, = panel.figure.axes
        self.assertEqual(axes.get_ylabel(), 'Réplicas')
        self.assertEqual(sum(bar.get_height() for bar in axes.patches), 32)
