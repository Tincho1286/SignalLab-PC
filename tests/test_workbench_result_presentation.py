"""Calculations open the current report without taking away graph navigation."""

from unittest.mock import patch

from PySide6.QtWidgets import QTabWidget, QVBoxLayout, QWidget

from signallab_pc.report_view import ReportView, report_panel
from signallab_pc.result_presentation import show_primary_report
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class ReportPresentationContracts(DesktopSessionFixture):
    def test_lti_recalculation_reopens_summary_from_each_auxiliary_result(self):
        window = self.window()
        window.show()
        route = ROUTES['system_analysis', 0]
        window.open_tool(route)
        page = window.pages[route]
        panel = page.panel
        panel.b.setText('1')
        panel.a.setText('1, 1, 1')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(panel.result_tabs.tabText(panel.result_tabs.currentIndex()), 'Resumen')
        for tab in (panel.measurements_index,panel.loop_study_index):
            self.assertTrue(panel.result_tabs.isTabVisible(tab))
            panel.result_tabs.setCurrentIndex(tab)
            self.assertEqual(panel.result_tabs.currentIndex(), tab)
            window.calculate_active()
            self.wait_for_calculation(window)
            self.assertEqual(panel.result_tabs.tabText(panel.result_tabs.currentIndex()), 'Resumen')
        self.assertIn('Tiempo de cálculo', window.calculation_status.text())

    def test_calculation_duration_follows_active_tool_in_the_status_bar(self):
        window = self.window()
        window.show()
        first = ROUTES['basic', 'dft']
        second = ROUTES['frequency_filter', 0]
        window.open_tool(first)
        page = window.pages[first]
        page.first.mode.setCurrentIndex(1)
        page.first.samples.setText('1, 2, 1')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.app.processEvents()
        label = window.calculation_status
        count = window.project_status
        measured = label.text()
        self.assertIn('Tiempo de cálculo', measured)
        self.assertIs(label.parentWidget(), window.statusBar())
        self.assertLess(label.geometry().right(), count.geometry().left())
        self.assertTrue(label.isVisible())
        self.assertGreater(page._last_calculation_elapsed, 0)
        window.open_tool(second)
        self.assertTrue(label.isHidden())
        window.open_tool(first)
        self.assertEqual(label.text(), measured)
        window._run_view_operation('Consultando…', lambda: 1, lambda _: None)
        self.wait_for_calculation(window)
        self.assertEqual(label.text(), measured)
        window.show_home()
        self.assertTrue(label.isHidden())
        window.open_cas()
        self.assertTrue(label.isHidden())
        window.pages[window.current_operation].evaluate_source('2+2')
        self.wait_for_calculation(window)
        self.assertTrue(label.isVisible())
        self.assertGreater(window.pages[window.current_operation]._last_calculation_elapsed, 0)

    def test_ideal_response_editor_uses_its_full_column_at_both_workspace_sizes(self):
        from PySide6.QtWidgets import QFormLayout
        window = self.window()
        route = ROUTES['frequency_filter', 0]
        window.show()
        window.open_tool(route)
        source = window.pages[route].panel.h
        form = source.layout()
        label = form.labelForField(source.expression)
        self.assertEqual(form.rowWrapPolicy(), QFormLayout.RowWrapPolicy.WrapAllRows)
        for width, height in ((1366,768),(680,540)):
            window.resize(width,height)
            for _ in range(3):
                self.app.processEvents()
            for mode in (0,1):
                source.expression.mode.setCurrentIndex(mode)
                self.app.processEvents()
                self.assertLess(label.geometry().bottom(), source.expression.geometry().top())
                self.assertLessEqual(abs(label.geometry().left()-source.expression.geometry().left()), 2)
                self.assertGreaterEqual(source.expression.width(), source.contentsRect().width()-form.contentsMargins().left()-form.contentsMargins().right()-6)
                self.assertEqual(window.pages[route].workspace.inputs.content.horizontalScrollBar().maximum(), 0)

    def test_recalculation_from_values_returns_to_the_dft_report(self):
        window = self.window()
        window.show()
        route = ROUTES['basic', 'dft']
        window.open_tool(route)
        page = window.pages[route]
        page.first.mode.setCurrentIndex(1)
        page.first.samples.setText('1, 2, 1')
        window.calculate_active()
        self.wait_for_calculation(window)
        view = page.basic_result
        self.assertEqual(view.views.tabText(view.views.currentIndex()), 'Informe')
        self.assertEqual(next(iter(view.views.result_selector.buttons.values())).text(), 'Informe')
        view.views.setCurrentIndex(view.table_index)
        page.first.samples.setText('2, 3, 1')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(view.views.tabText(view.views.currentIndex()), 'Informe')
        self.assertIn(view.canvas, [entry[0]() for entry in page.workspace.results.graph_launcher.available()])
        view.views.setCurrentIndex(0)
        window._run_view_operation('Consultando…', lambda: 42, lambda _: None)
        self.wait_for_calculation(window)
        self.assertEqual(view.views.currentIndex(), 0)

    def test_random_realizations_show_report_instead_of_record_tab(self):
        window = self.window()
        window.show()
        route = ROUTES['random', 'generate']
        window.open_tool(route)
        panel = window.pages[route].panel
        panel.count.setText('16')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(panel.tabs.currentIndex(), panel.tabs.indexOf(panel.report.parentWidget()))
        self.assertEqual(panel.tabs.tabText(panel.tabs.currentIndex()), 'Informe')
        self.assertTrue(panel.report.toPlainText().strip())

    def test_state_frequency_opens_report_even_when_callback_selects_graph(self):
        window = self.window()
        window.show()
        route = ROUTES['state_space', 'frequency']
        window.open_tool(route)
        panel = window.pages[route].panel
        panel.count.setText('16')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(panel.result_tabs.tabText(panel.result_tabs.currentIndex()), 'Informe')
        self.assertTrue(panel.report.toPlainText().strip())
        self.assertIn(panel.canvas, [entry[0]() for entry in window.pages[route].workspace.results.graph_launcher.available()])

    def test_explicit_plot_of_algebraic_result_keeps_the_plot_selected(self):
        errors = self.enterContext(patch('signallab_pc.runtime_diagnostics.report_error'))
        window = self.window()
        window.show()
        route = ROUTES['dtft_symbolic', 0]
        window.open_tool(route)
        panel = window.pages[route].panel
        panel.expression.setText('Impulse(n)')
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertFalse(errors.called, errors.call_args)
        self.assertEqual(panel.tabs.tabText(panel.tabs.currentIndex()), 'Expresión y condiciones')
        self.assertTrue(panel.sample_button.isEnabled())
        panel.sample_button.click()
        self.wait_for_calculation(window)
        self.assertFalse(errors.called, errors.call_args)
        self.assertEqual(panel.tabs.tabText(panel.tabs.currentIndex()), 'Registro numérico')
        self.assertEqual(panel.output.views.tabText(panel.output.views.currentIndex()), 'Gráfico')
        self.assertTrue(panel.output.canvas._signallab_window.isVisible())
        panel.output.canvas._signallab_window.hide()

    def test_nested_reports_ignore_hidden_and_supplementary_views(self):
        surface = QWidget()
        self.addCleanup(surface.deleteLater)
        layout = QVBoxLayout(surface)
        outer = QTabWidget()
        layout.addWidget(outer)
        old = ReportView()
        outer.addTab(report_panel(old), 'Definición y resultados')
        nested = QTabWidget()
        outer.addTab(nested, 'Lazo de control')
        nested.addTab(QWidget(), 'Gráfico')
        report = ReportView()
        nested.addTab(report_panel(report), 'Informe')
        hidden = ReportView()
        nested.addTab(report_panel(hidden), 'Informe')
        nested.setTabVisible(2, False)
        details = ReportView()
        nested.addTab(report_panel(details), 'Desarrollo')
        surface.show()
        self.assertIs(show_primary_report(surface, [hidden, details, report]), report)
        self.assertEqual(outer.currentWidget(), nested)
        self.assertEqual(nested.currentIndex(), 1)
        nested.setCurrentIndex(0)
        self.assertIsNone(show_primary_report(surface, [hidden, details]))
        self.assertEqual(nested.currentIndex(), 0)
