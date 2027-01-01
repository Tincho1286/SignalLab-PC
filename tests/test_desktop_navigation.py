"""Exercise the real document strip, tool explorer and input handoffs."""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget

from signallab_pc.cas_reference import CAS_ROUTE
from signallab_pc.model import Signal
from signallab_pc.tool_catalog import locate
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class DesktopNavigation(DesktopSessionFixture):
    def test_new_session_respects_unsaved_changes_and_recents_reopen_drafts(self):
        from PySide6.QtWidgets import QMessageBox
        from signallab_pc import session
        from signallab_pc.session_desktop import capture

        window = self.window()
        window.show()
        route = ROUTES['basic', 'dft']
        window.open_tool(route)
        window.pages[route].first.expression.setText('cos(pi*n/4)')
        window.command_actions['inspector'].trigger()
        self.question.return_value = QMessageBox.StandardButton.Cancel
        self.assertFalse(window.sessions.new_session())
        self.assertEqual(window.pages[route].first.expression.text(), 'cos(pi*n/4)')
        path = self.path / 'ensayo & análisis.slproj'
        session.save(path, window.project, capture(window))
        self.question.return_value = QMessageBox.StandardButton.Discard
        self.assertTrue(window.sessions.open_path(path))
        window.command_actions['new-session'].trigger()
        self.assertEqual(window.documents.count(), 1)
        self.assertEqual(window.documents.tabData(0), ('browser',))
        self.assertNotIn(route, window.pages)
        self.assertFalse(window.session_has_changes())
        self.app.processEvents()
        menu = window.pages[('browser',)].recent_sessions.menu()
        menu.aboutToShow.emit()
        menu.actions()[0].trigger()
        self.assertEqual(window.pages[route].first.expression.text(), 'cos(pi*n/4)')
        self.assertEqual(window.sessions.recent_paths(), [str(path)])
        menu.actions()[-1].trigger()
        self.assertEqual(window.sessions.recent_paths(), [])
        self.assertTrue(path.exists())
        self.warning.assert_not_called()

    def test_studio_dft_preserves_bins_draft_and_origin_across_layouts(self):
        from signallab_pc.command_palette import TaskSearch, TARGET
        from signallab_pc import appearance

        window = self.window()
        window.show()
        search = TaskSearch(window, 'DFT')
        self.addCleanup(search.deleteLater)
        self.assertEqual(search.list.currentItem().data(TARGET)[:2], ('tool', ('basic', 'dft')))
        window.open_tool_search(('basic', 'dft'))
        page = window.pages[ROUTES['basic', 'dft']]
        page.first.expression.setText('cos(pi*n/4)')
        page.first.origin.setText('0')
        page.first.count.setText('64')
        page.dft_study.observed.setText('64')
        page.dft_study.length.setText('64')
        page.dft_study.length.setFocus()
        self.app.processEvents()
        window.context_help()
        self.assertTrue(window.inspector.isVisible())
        self.assertIn('DFT N', window.inspector.field)
        self.assertTrue(window.inspector.copy_example.isVisible())
        from PySide6.QtWidgets import QApplication
        from unittest.mock import patch
        with patch.object(QApplication, 'clipboard') as clipboard:
            window.inspector.copy_example.click()
            clipboard.return_value.setText.assert_called_once_with(window.inspector.example)
        window.calculate_active()
        self.wait_for_calculation(window)
        values = page.dft_study.analysis.transform.spectrum.values
        expected = np.zeros(64)
        expected[[24, 40]] = 32
        np.testing.assert_allclose(values, expected, atol=1e-12)
        from PySide6.QtWidgets import QFileDialog
        import json
        page.workspace.results.graph_launcher.click()
        page.basic_result.dft_axis.setCurrentIndex(1)
        canvas = page.basic_result.canvas
        canvas.draw()
        probe = canvas._signallab_probe
        magnitude = next(trace for trace in probe.traces if trace.axis.get_ylabel() == 'Módulo')
        probe.focus(magnitude, -8, 'a')
        probe.focus(magnitude, 8, 'b')
        self.assertEqual(probe.a[magnitude.key], (-8, 32))
        self.assertEqual(probe.b[magnitude.key], (8, 32))
        probe.open_inspector()
        inspector = probe.inspector
        inspector.select_trace(magnitude.key)
        inspector.scope.setCurrentIndex(2)
        inspector.find()
        target = self.path / 'extremos.csv'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(target), 'CSV')):
            inspector.save()
        header = json.loads(target.read_text(encoding='utf-8').splitlines()[0][2:])
        self.assertIn('k', header['x_label'])
        self.assertEqual((header['first'], header['last'], header['maximum']), (-8, 8, 32))
        canvas._signallab_window.hide()
        page.basic_result.dft_axis.setCurrentIndex(0)
        record = window.inspector.result_id
        self.assertIn(record, page.basic_result.result_ids)
        count = window.project.active_count()
        page.dft_study.length.setText('256')
        self.assertIn('resultado anterior', window.inspector.result.text())
        window.layout_controller.apply('analysis')
        self.assertFalse(window.inspector.isVisible())
        self.assertTrue(window.workspace_dock.isVisible())
        window.layout_controller.undo()
        self.assertTrue(window.inspector.isVisible())
        appearance.apply(window, 'studio_light', persist=False)
        self.assertEqual(window.project.active_count(), count)
        self.assertEqual(page.dft_study.length.text(), '256')
        self.assertIs(page.dft_study.analysis.transform.spectrum.values, values)
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(page.dft_study.analysis.observed.values.size, 64)
        self.assertEqual(page.dft_study.analysis.transform.spectrum.values.size, 256)
        self.assertIn('192', page.dft_study.spacing.text())
        report = self.path / 'espectro.html'
        window.focus_result(record)
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(report), 'Informe científico (*.html)')):
            window.export_selection_button.click()
            self.wait_for_calculation(window)
        self.assertIn(record, report.read_text(encoding='utf-8'))
        spectrum = window.project.get(record)
        inverse = ROUTES['basic', 'idft']
        window.send_signal(spectrum, record, inverse)
        self.assertEqual(window.pages[inverse].first.reference_id, record)
        window.calculate_active()
        self.wait_for_calculation(window)
        np.testing.assert_allclose(window.pages[inverse].basic_result.result.values,
                                   np.cos(np.pi * np.arange(64) / 4), atol=1e-12)
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QListWidget
        names = []

        def open_selected():
            dialog = self.app.activeModalWidget()
            listing = dialog.findChild(QListWidget)
            names.extend(listing.item(i).text() for i in range(listing.count()))
            dialog.accept()

        QTimer.singleShot(0, open_selected)
        window.command_actions['figures'].trigger()
        self.app.processEvents()
        self.assertEqual(len(set(names)), 2)
        first = page.basic_result.canvas._signallab_window
        second = window.pages[inverse].basic_result.canvas._signallab_window
        self.assertTrue(first.isVisible() and second.isVisible())
        self.assertNotEqual(first.heading.text(), second.heading.text())
        self.assertIn(window.command_actions['figures'], first.alternatives.menu().actions())
        first.close()
        self.assertTrue(second.isVisible())
        second.close()
        self.warning.assert_not_called()

    def test_figure_picker_includes_formula_actions_and_excludes_stale_expressions(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QListWidget

        window = self.window()
        window.show()
        route = ROUTES['dtft_symbolic', 0]
        window.open_tool(route)
        fourier = window.pages[route].panel
        fourier.expression.setText('Impulse(n)')
        fourier.start.setText('0')
        fourier.stop.setText('pi/4')
        fourier.count.setText('9')
        window.calculate_active()
        self.wait_for_calculation(window)
        route = ROUTES['expression_measures', 'global']
        window.open_tool(route)
        measures = window.pages[route].panel
        measures.expression.setText('exp(-abs(t))')
        measures.start.setText('-2')
        measures.stop.setText('2')
        measures.count.setText('11')
        window.calculate_active()
        self.wait_for_calculation(window)
        counts = []

        def select():
            dialog = self.app.activeModalWidget()
            listing = dialog.findChild(QListWidget)
            counts.append(listing.count())
            dialog.accept()

        QTimer.singleShot(0, select)
        window.command_actions['figures'].trigger()
        self.wait_for_calculation(window)
        self.assertEqual(counts, [2])
        np.testing.assert_allclose(fourier.output.result.axis, np.linspace(0, np.pi / 4, 9))
        np.testing.assert_allclose(measures.output.result.axis, np.linspace(-2, 2, 11))
        self.assertTrue(fourier.output.canvas._signallab_window.isVisible())
        self.assertTrue(measures.output.canvas._signallab_window.isVisible())
        self.assertEqual(window.current_operation, route)
        headers = {item['id']: item for item in window.project.headers()}
        for panel, key in ((fourier, ('dtft_symbolic', 0)), (measures, ('expression_measures', 'global'))):
            record = headers[panel.output.result_ids[0]]
            self.assertEqual(record['tool']['route'], list(ROUTES[key]))
        self.info.assert_not_called()
        measures.expression.setText('0')
        QTimer.singleShot(0, select)
        window.command_actions['figures'].trigger()
        self.assertEqual(counts, [2, 1])
        self.assertTrue(fourier.output.canvas._signallab_window.isVisible())
        self.assertFalse(measures.output.canvas._signallab_window.isVisible())
        self.warning.assert_not_called()

    def test_densities_and_navigation_preserve_the_active_document(self):
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QScreen
        from unittest.mock import patch

        self.enterContext(patch.object(QScreen, 'availableGeometry', return_value=QRect(0, 0, 1440, 900)))
        window = self.window()
        window.show()
        window.resize(1366, 768)
        route = ROUTES['basic', 'dft']
        window.open_tool(route)
        field = window.pages[route].first.expression
        field.setText('cos(pi*n/4)')
        length = window.pages[route].dft_study.length
        self.app.processEvents()
        original_height = length.sizeHint().height()
        original_width = window.navigation.width()
        window.compact_controls.trigger()
        window.navigation.compact_action.trigger()
        self.app.processEvents()
        self.assertLess(length.sizeHint().height(), original_height)
        self.assertLess(window.navigation.width(), original_width)
        self.assertTrue(window.settings.value('studio/compact', type=bool))
        self.assertEqual(field.text(), 'cos(pi*n/4)')
        window.compact_controls.trigger()
        window.navigation.compact_action.trigger()
        self.app.processEvents()
        self.assertEqual(length.sizeHint().height(), original_height)
        self.assertEqual(window.navigation.width(), original_width)
        self.assertIs(window.pages[route].first.expression, field)

    def test_split_reuses_documents_and_restores_layout_without_losing_drafts(self):
        from signallab_pc.session_desktop import capture

        window = self.window()
        window.show()
        dft = ROUTES['basic', 'dft']
        window.open_tool(dft)
        first = window.active_route
        window.pages[dft].first.expression.setText('cos(pi*n/4)')
        window.open_cas()
        window.pages[CAS_ROUTE].input.setPlainText('sin(x)')
        original = capture(window)
        window.split.menu.aboutToShow.emit()
        window.split.menu.actions()[0].trigger()
        self.assertEqual(window.split.pinned, first)
        self.assertTrue(window.views[first].isVisible())
        self.assertTrue(window.views[CAS_ROUTE].isVisible())
        self.assertEqual(capture(window), original)
        window.layout_controller.save_custom()
        window.split.activate_button.click()
        self.assertEqual(window.active_route, first)
        self.assertEqual(window.split.pinned, CAS_ROUTE)
        window.split.clear()
        self.assertIs(window.views[first], window.stack.currentWidget())
        window.open_cas()
        window.layout_controller.restore_custom()
        self.assertEqual(window.split.pinned, first)
        self.assertEqual(capture(window), original)
        window.close_document(window._document_index(first))
        self.assertIsNone(window.split.pinned)
        self.assertEqual(window.pages[dft].first.expression.text(), 'cos(pi*n/4)')
        window.open_tool(dft)
        window.split.pin(CAS_ROUTE)
        self.assertTrue(window.sessions.new_session())
        self.assertIsNone(window.split.pinned)
        self.assertNotIn(CAS_ROUTE, window.views)

    def test_session_reopens_the_saved_split_after_the_documents_are_available(self):
        from signallab_pc import session
        from signallab_pc.session_desktop import capture

        window = self.window()
        window.show()
        window.open_tool(ROUTES['basic', 'dft'])
        first = window.active_route
        window.open_cas()
        window.split.pin(first)
        path = self.path / 'dos-documentos.slproj'
        session.save(path, window.project, capture(window))
        window.layout_controller.save()
        window.close()
        reopened = self.window()
        reopened.show()
        self.assertIsNone(reopened.split.pinned)
        self.assertTrue(reopened.sessions.open_path(path))
        self.assertEqual(reopened.split.pinned, first)
        self.assertEqual(reopened.active_route, CAS_ROUTE)
        self.assertTrue(reopened.views[first].isVisible())
        self.assertFalse(reopened.session_has_changes())

    def test_studio_tray_reveals_the_problem_and_restores_the_saved_layout(self):
        window = self.window()
        window.show()
        route = ROUTES['basic', 'dft']
        window.open_tool(route)
        page = window.pages[route]
        page.first.expression.setText('cos(n)')
        page.workspace.show_input_issue('Revisá el número de muestras.', page.first.count)
        window.workspace_dock.show()
        window.tray.setCurrentWidget(window.tray.problems)
        window.open_cas()
        self.app.processEvents()
        problems = window.tray.problems
        self.assertEqual(problems.count(), 1)
        problems.itemActivated.emit(problems.item(0))
        self.assertEqual(window.current_operation, route)
        self.assertTrue(page.first.count.property('inputError'))
        page.workspace.clear_input_issue()
        self.assertIn('Sin problemas', problems.item(0).text())
        page.workspace.show_input_issue('Revisá N.', page.dft_study.length)
        self.assertIn('Revisá N.', problems.item(0).text())
        page.workspace.clear_input_issue()
        window.inspector.show()
        window.layout_controller.save_custom()
        window.reset_layout()
        self.assertTrue(window.inspector.isHidden())
        window.layout_controller.restore_custom()
        self.assertTrue(window.inspector.isVisible())
        self.assertTrue(window.workspace_dock.isVisible())
        window.focus_document()
        self.assertTrue(window.inspector.isHidden())
        window.focus_document()
        self.assertTrue(window.inspector.isVisible())
        self.assertEqual(page.first.expression.text(), 'cos(n)')

    def test_input_drafts_keep_provenance_across_an_inflight_edit(self):
        from signallab_pc.toolbox import LocalInput
        window = self.window()
        field = LocalInput('x[n]')
        self.addCleanup(field.deleteLater)
        field.expression.setText('n')
        original, commit = field.capture_input()
        self.assertIsNone(commit())
        field.bind_project(window)
        key = window.publish({'result':{'result':'n','output_variable':'n'}},operation='Definición')
        field.load_expression('n',key,conditions=('n >= 0',),frequency_condition='w != 0')
        first, commit = field.capture_input()
        self.assertEqual(first.metadata['source_conditions'],['n >= 0'])
        self.assertEqual(first.metadata['source_frequency_condition'],'w != 0')
        field.apply_pasted_signal(Signal([7,8],origin=-1))
        previous = commit()
        self.assertEqual(window.project.dependencies()[previous],(key,))
        self.assertIsNone(field.reference_id)
        np.testing.assert_array_equal(field.read(register=False).values,[7,8])
        self.assertEqual(original.values.size,first.values.size)
        with self.assertRaisesRegex(ValueError,'dominio'):
            field.apply_pasted_signal(Signal([2],step=.1,domain='continuous',units='s'))
        field.samples.clear()
        with self.assertRaisesRegex(ValueError,'muestra'):
            field.read(register=False)
        field.entry_modes.select(0)
        field.expression.setText('')
        with self.assertRaisesRegex(ValueError,'fórmula'):
            field.read(register=False)

    def test_frequency_inputs_reject_distribution_and_incompatible_units(self):
        from signallab_pc.toolbox import LocalInput
        field = LocalInput('X(ω)','frequency')
        self.addCleanup(field.deleteLater)
        field.accepted_units = {'rad/muestra'}
        with self.assertRaisesRegex(ValueError,'unidad'):
            field.set_source(Signal([1,2],domain='frequency',units='Hz'))
        field.expression.setText('Dirac(w)')
        with self.assertRaisesRegex(ValueError,'distribución'):
            field.read(register=False)
        field.expression.setText('exp(-i*w)')
        value = field.read(register=False)
        np.testing.assert_allclose(value.values,np.exp(-1j*value.axis),atol=1e-13)

    def test_multi_signal_result_keeps_its_own_labels_and_formula_actions(self):
        from signallab_pc.toolbox import ResultView
        window = self.window()
        view = ResultView()
        view.setParent(window)
        view.draw_signal()
        a,b = Signal([1,2,3],name='x'),Signal([3,2,1],name='h')
        view.show_result((a,b))
        view.plot_labels = {id(a):'Entrada'}
        view.draw_signal()
        self.assertEqual(a.name,'x')
        self.assertEqual(b.name,'h')
        self.assertEqual([item.get_label() for item in view.figure.axes[0].containers],['Entrada','h'])
        key = window.publish({'result':{'result':'n+1','output_variable':'n'}},operation='Definición')
        view.expression_key = key
        view.prepare_send()
        self.assertEqual([action.text() for action in view.send_menu.actions()],['Fórmula del resultado','x','h'])
        view.prepare_cas()
        self.assertIn('Fórmula del resultado',[action.text() for action in view.cas_menu.actions()])
        view.show_result({'report':'Sin muestras'})
        view.draw_signal()
        self.assertFalse(view.figure.axes)
        view.prepare_send()
        self.assertFalse(view.send_menu.actions())

    def test_catalog_search_opens_the_matching_window_and_transform_settings(self):
        from signallab_pc.tool_search import find_tools
        window = self.window()
        browser = window.pages['browser',]
        browser.home_search.setText('ventana DFT')
        self.assertTrue(browser.hits)
        self.assertTrue(any(hit.field=='Ventana de análisis' for hit in browser.hits))
        browser.home_search.setText('zero padding')
        self.assertEqual(browser.hits[0].key,('basic','dft'))
        self.assertIn('Longitud',browser.hits[0].field)
        browser.open_search_match()
        self.assertEqual(window.current_operation,ROUTES['basic','dft'])
        window.show_home()
        self.assertFalse(browser.hits)
        browser.open_search_match()
        self.assertEqual(window.category,'Inicio')
        hits = find_tools('Laplace unilateral')
        match = next(hit for hit in hits if hit.key==('transform_lab','laplace'))
        window.open_tool_search(match.key,match.settings,match.field)
        self.assertEqual(window.pages[window.current_operation].panel.interpretation.currentIndex(),0)

    def test_keyboard_shortcuts_return_to_the_open_document(self):
        window = self.window()
        window.show()
        keys = window.desktop_keys
        keys.focus_surface(False)
        keys.toggle_output()
        keys.show_help()
        dialog = keys._help_dialog
        self.assertTrue(dialog.isVisible())
        dialog.close()
        keys.show_help()
        self.assertIs(keys._help_dialog,dialog)
        dialog.close()
        window.show_menu('Biblioteca')
        keys.focus_surface(False)
        self.assertTrue(window.pages['menu','Biblioteca'].topic_toggle.isChecked())
        keys.focus_surface(True)
        self.assertFalse(window.pages['menu','Biblioteca'].topic_toggle.isChecked())
        window.open_tool(ROUTES['basic','generate'])
        keys.focus_surface(False)
        keys.focus_surface(True)
        self.assertEqual(window.current_operation,ROUTES['basic','generate'])
        window.close_document(window.documents.currentIndex())
        self.assertEqual(window.category,'Biblioteca')

    def test_channel_controls_export_and_recover_only_selected_data(self):
        from unittest.mock import patch
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QColorDialog, QFileDialog, QInputDialog
        from signallab_pc import session
        from signallab_pc.channel_exchange import EXPORT_FORMATS
        from signallab_pc.filters import Transfer

        window = self.window()
        manager = window.open_channels()
        manager.export()
        manager.export_batch()
        manager.destinations()
        self.assertFalse(manager.menu.actions())
        signal = Signal([1,2,3],domain='continuous',step=.25,units='s')
        key = window.publish(signal,operation='Entrada')
        window.publish(Transfer([1],[1,1],domain='analog'),operation='H(s)')
        digital = window.publish(Transfer([1],[1,-.5]),operation='H(z)')
        self.assertEqual(manager.system.findData(digital),manager.system.count()-1)
        item = manager.table.topLevelItem(0)
        self.assertEqual(item.text(4),'4 Hz')
        manager.toggle(item,2)
        item.setCheckState(0,Qt.CheckState.Checked)
        self.assertEqual(manager.keys(0),[key])
        manager.mode.setCurrentIndex(manager.mode.findData('xy'))
        manager.plot()
        self.assertIn('dos canales',self.warning.call_args.args[2])
        with patch.object(QInputDialog,'getText',return_value=('Canal de entrada',True)):
            manager.rename()
        self.assertEqual(manager.rows[key]['title'],'Canal de entrada')
        with patch.object(QInputDialog,'getText',return_value=('Otro',False)):
            manager.rename()
        self.assertEqual(manager.rows[key]['title'],'Canal de entrada')
        for color in (QColor('#1a7dc4'),QColor()):
            with patch.object(QColorDialog,'getColor',return_value=color):
                manager.color()
        self.assertEqual(manager.rows[key]['color'],'#1a7dc4')
        choice = next(name for name,extension in EXPORT_FORMATS.items() if extension=='.slproj')
        path = self.path/'channel'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),choice)):
            manager.export_batch()
        restored,_ = session.load(path.with_suffix('.slproj'))
        np.testing.assert_array_equal(restored.get(key).values,signal.values)
        self.assertEqual(restored.active_count(),1)
        with patch.object(QFileDialog,'getSaveFileName',return_value=('',choice)):
            manager.export_batch()
            manager.export()
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path.with_suffix('.csv')),choice)):
            manager.export_batch()
        self.assertFalse(path.with_suffix('.csv').exists())
        self.assertIn('extensión',self.warning.call_args.args[2])
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path.with_suffix('.json')),'Señal SignalLab (*.json)')):
            manager.export()
        self.assertTrue(path.with_suffix('.json').is_file())
        from signallab_pc.storage import load_json
        exported = load_json(path.with_suffix('.json'))
        np.testing.assert_array_equal(exported.values,signal.values)
        self.assertEqual(exported.name,'Canal de entrada')
        self.assertEqual(exported.step,.25)
        self.assertIn('Canal exportado',manager.notice.text())
        manager.close()

    def test_view_tools_toggles_the_current_navigation_and_preserves_edits(self):
        window = self.window()
        window.show()
        self.app.processEvents()
        view = next(a.menu() for a in window.menuBar().actions() if a.text() == 'Vista')
        tools, = [action for action in view.actions() if action.text() == 'Herramientas']
        navigation = window.navigation
        self.assertTrue(tools.isChecked())
        self.assertTrue(navigation.isVisible())
        self.assertEqual(window.findChildren(QDockWidget, 'toolsDock'), [])

        route = ROUTES['basic', 'generate']
        window.open_tool(route)
        draft = window.pages[route].first
        draft.expression.setText('sin(pi*n/4)')
        tools.trigger()
        self.assertTrue(navigation.isHidden())
        self.assertFalse(tools.isChecked())
        self.assertEqual(window.current_operation, route)
        window.focus_document()
        window.focus_document()
        self.assertTrue(navigation.isHidden())

        tools.trigger()
        self.assertTrue(navigation.isVisible())
        self.assertTrue(navigation.buttons['signals'][0].isChecked())
        self.assertEqual(draft.expression.text(), 'sin(pi*n/4)')
        navigation.buttons['filters'][0].click()
        self.assertEqual(window.navigation_area, 'filters')
        self.assertTrue(navigation.buttons['filters'][0].isChecked())
        window.open_tool(route)
        self.assertIs(window.pages[route].first, draft)
        self.assertEqual(draft.expression.text(), 'sin(pi*n/4)')

        tools.trigger()
        window.reset_layout()
        self.assertTrue(tools.isChecked())
        self.assertTrue(navigation.isVisible())

    def test_current_catalog_search_recovers_from_a_miss(self):
        window = self.window()
        browser = window.pages['browser',]
        browser.home_search.setText('herramienta inexistente sin coincidencias')
        self.assertTrue(browser.empty.isVisibleTo(browser))
        self.assertFalse(browser.hits)
        browser.open_search_match()
        self.assertEqual(window.category, 'Inicio')
        browser.home_search.setText('DFT')
        browser.open_search_match()
        self.assertEqual(window.current_operation, ROUTES['basic', 'dft'])
        window.open_cas()
        self.assertEqual(window.current_operation, CAS_ROUTE)
        self.assertFalse(any(button.isChecked() for button, _ in window.navigation.buttons.values()))

    def test_document_tabs_restore_the_active_variant_drafts_and_favorites(self):
        window = self.window()
        route = ROUTES['basic','generate']
        window.open_tool(route)
        document = window.active_route
        page = window.pages[route]
        page.first.expression.setText('cos(pi*n/3)')
        window.toggle_favorite(True)
        window.toggle_favorite(True)
        self.assertEqual(window.favorite_tools.count(('basic','generate')),1)
        index = window._document_index(document)
        window.documents.setTabText(index,'Título anterior')
        window.operation_changed(route)
        self.assertEqual(window.documents.tabText(index),locate(route)['title'])
        window.open_tool(CAS_ROUTE)
        window.show_menu('Proyecto')
        for key in (CAS_ROUTE,('menu','Proyecto'),document):
            window.documents.setCurrentIndex(window._document_index(key))
            self.assertEqual(window.documents.tabData(window.documents.currentIndex()),key)
            self.assertIs(window.stack.currentWidget(),window.views[key])
        self.assertEqual(page.first.expression.text(),'cos(pi*n/3)')
        window.open_tool(document)
        self.assertIs(window.pages[window.current_operation],page)
        window.toggle_favorite(False)
        self.assertNotIn(('basic','generate'),window.favorite_tools)
        window.close_document(-1)
        self.assertEqual(window.active_route,document)
        window.close_document(window._document_index(document))
        window.open_tool(route)
        self.assertEqual(window.pages[route].first.expression.text(),'cos(pi*n/3)')
        window.show_menu('Inicio')
        self.assertEqual(window.category,'Inicio')

    def test_focus_and_return_from_results_and_help(self):
        window = self.window()
        window.show()
        self.app.processEvents()
        window.workspace_dock.show()
        self.assertTrue(window.navigation_action.isChecked())
        window.focus_document()
        self.assertTrue(window.navigation.isHidden())
        self.assertFalse(window.navigation_action.isChecked())
        self.assertTrue(window.workspace_dock.isHidden())
        window.focus_document()
        self.assertTrue(window.navigation.isVisible())
        self.assertTrue(window.navigation_action.isChecked())
        self.assertTrue(window.workspace_dock.isVisible())
        window.show_area('sampling')
        origin = window.capture_handoff()
        window.open_tool(ROUTES['basic','generate'])
        window.return_to_handoff(origin)
        self.assertEqual(window.navigation_area,'sampling')
        window.focus_result('absent')
        self.assertIn('ya no está',window.statusBar().currentMessage())
        origin = window.capture_handoff()
        window.open_tool(ROUTES['basic','generate'])
        window.return_to_handoff(origin)
        self.assertEqual(window.category,'Proyecto')
        window.open_tool(ROUTES['basic','generate'])
        origin = window.capture_handoff()
        window.show_interface_help()
        self.assertEqual(window.category,'Biblioteca')
        window.return_to_handoff(origin)
        self.assertEqual(window.current_operation,ROUTES['basic','generate'])

    def test_signal_routes_keep_clock_and_sample_values(self):
        window = self.window()
        source = Signal(np.sin(np.arange(32)*np.pi/4),origin=-1,
                        metadata={'sample_rate_hz':8000,'time_start_s':.5})
        key = window.publish(source,operation='Señal original')
        for name in ('hilbert','stft'):
            route = ROUTES['dsp_extensions',name]
            window.send_signal(source,key,route)
            self.assertEqual(window.current_operation,route)
            panel = window.pages[route].panel
            self.assertEqual(panel.domain.currentIndex(),0)
            data = panel.sources[0].read(register=False)
            np.testing.assert_array_equal(data.values,source.values)
            self.assertEqual(data.metadata['sample_rate_hz'],8000)
            self.assertEqual(data.origin,-1)
        window.focus_result(key)
        origin = window.capture_handoff()
        self.assertEqual(origin.record,key)
        window.open_tool(ROUTES['basic','generate'])
        window.return_to_handoff(origin)
        self.assertEqual(window.category,'Proyecto')
        self.assertEqual(window.capture_handoff().record,key)

    def test_channels_manager_refreshes_visible_results_and_switches_projects(self):
        from signallab_pc.project import Project
        window = self.window()
        manager = window.open_channels()
        self.assertIs(manager.project,window.project)
        window.publish(Signal([1,2]),operation='Señal')
        self.assertIs(window.open_channels(),manager)
        window.project = Project()
        window.refresh_project()
        self.assertFalse(manager.isVisible())
        new_manager = window.open_channels()
        self.assertIsNot(manager,new_manager)
        self.assertIs(new_manager.project,window.project)
        new_manager.close()
