"""Keyboard, contextual help and editable realization workflows in Qt."""
from pathlib import Path
from unittest.mock import patch

import sympy as sp
from PySide6.QtCore import Qt, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QInputDialog, QMessageBox, QWidget

from signallab_pc.catalog_delegate import TARGET
from signallab_pc.command_palette import TaskSearch, open_search
from signallab_pc.model import Signal
from signallab_pc.realization_editor import RealizationEditor
from signallab_pc.realization_graph import Block, LEFT_INPUT, LOWER_INPUT, RealizationGraph
from signallab_pc.symbolic import S, Z
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class WorkbenchNavigationContracts(DesktopSessionFixture):
    def test_library_empty_filter_and_links_are_bound_to_the_visible_article(self):
        from signallab_pc.theory_panel import TheoryPanel

        opened, examples, studies = [], [], []
        panel = TheoryPanel(opened.append, examples.append, studies.append)
        self.addCleanup(panel.close)
        example = next(row for row in panel.sections if row.get('example') is not None)
        panel.select_article(example['article_id'])
        panel.open_selected()
        self.assertEqual(examples, [example['example']])
        panel.search.setText('zzzzsinningunacoincidenciazzzz')
        self.assertFalse(panel.filtered)
        panel.refresh_theme()
        panel.open_selected()
        self.assertEqual(examples, [example['example']])
        self.assertTrue(panel.open_button.isHidden())
        self.assertTrue(panel.export_button.isHidden())
        panel.follow_reference(QUrl('library:glossary'))
        self.assertEqual(panel.search.text(), 'Glosario')
        panel.open_chapter('missing')
        panel.select_article('missing')
        panel.select_article('missing')
        panel.read_article()
        group = panel.nodes[panel.selected_index()].parent()
        if group is not None:
            panel.select_topic(group)
            panel.activate_topic(group)
        reference = next(row for row in panel.sections if row['route'] and
                         row['route'][1:3] == ('course_tools', 'fft') and row['content_kind']=='tool')
        panel.select_article(reference['article_id'])
        panel.open_selected()
        self.assertEqual(opened, [ROUTES['basic', 'dft']])
        panel.select_tool(ROUTES['systems', 6])
        panel.open_selected()
        self.assertEqual(opened[-1], ROUTES['systems', 6])
        with patch('signallab_pc.theory_panel.QDesktopServices.openUrl') as launch:
            panel.external_references = {'https://example.org/source'}
            panel.follow_reference(QUrl('https://example.org/other'))
            launch.assert_not_called()
            panel.follow_reference(QUrl('https://example.org/source'))
            launch.assert_called_once_with(QUrl('https://example.org/source'))
        self.assertFalse(studies)

    def test_closing_last_tab_and_stale_navigation_keep_browser_available(self):
        from types import SimpleNamespace

        window = self.window()
        window.open_tool(ROUTES['basic', 'generate'])
        while window.documents.count() > 1:
            window.close_document(0)
        window.close_document(0)
        self.assertEqual(window.category, 'Inicio')
        view = window.stack.currentWidget()
        window.activate_document(-1)
        window.reveal_search_field(QWidget(), 'Campo inexistente')
        window.set_calculation_elapsed(None, 1.)
        self.assertFalse(window.present_input_failure(SimpleNamespace(origin=('removed',)), 'Anterior'))
        self.assertIs(window.stack.currentWidget(), view)
        window.show_area('signals')
        window.open_help()
        self.assertIn(('menu', 'Biblioteca'), window.pages)

    def test_pending_work_or_unsaved_flow_blocks_desktop_close(self):
        from unittest.mock import Mock

        window = self.window()
        window.show()
        builder = Mock()
        builder.confirm_replace.return_value = False
        with (patch.object(window, '_workflow_builder', builder, create=True),
              patch.object(window.sessions, 'finish') as finish):
            self.assertFalse(window.close())
            builder.confirm_replace.assert_called_once()
            builder.discard.assert_not_called()
            builder.confirm_replace.return_value = True
            with patch.object(window.updates, 'prepare_close', return_value=False):
                self.assertFalse(window.close())
            controller = Mock(install_pending=True)
            with patch.object(window, 'updates', controller), patch.object(window, '_workers', [object()]):
                self.assertFalse(window.close())
                controller._close_when_idle.assert_called_once()
                controller.launch_install.assert_not_called()
            finish.assert_not_called()
        self.assertTrue(window.isVisible())

    def test_command_palette_dispatches_actions_and_preserves_open_drafts(self):
        from signallab_pc.cas_reference import CAS_ROUTE

        window = self.window()
        window.show()
        route = ROUTES['basic', 'generate']
        window.open_tool(route)
        draft = window.pages[route].first.expression
        draft.setText('cos(pi*n/7)')
        key = window.publish(Signal([1, -2], origin=-4), title='Patrón de prueba')
        window.publish(Signal([0, 1], origin=-4), title='Segundo patrón')
        document = window.documents.tabData(window.documents.currentIndex())

        def choose(query, target):
            def select(dialog):
                item = next(item for i in range(dialog.list.count())
                            if (item := dialog.list.item(i)).data(TARGET) == target)
                dialog.choose(item)
                return dialog.result()

            with patch.object(TaskSearch, 'exec', select):
                open_search(window, query)
            self.app.processEvents()
            self.assertEqual(draft.text(), 'cos(pi*n/7)')

        with patch.object(TaskSearch, 'exec', return_value=QDialog.DialogCode.Rejected):
            open_search(window, 'CAS')
        self.assertEqual(window.current_operation, route)
        choose('patrón de prueba', ('result', key))
        self.assertEqual(window.visible_records[window.project_list.currentRow()]['id'], key)
        choose('cas', ('command', 'cas'))
        self.assertEqual(window.current_operation, CAS_ROUTE)
        choose('resultados', ('command', 'results'))
        self.assertEqual(window.category, 'Proyecto')
        choose('biblioteca', ('command', 'library'))
        self.assertEqual(window.category, 'Biblioteca')
        choose('inicio', ('command', 'home'))
        self.assertEqual(window.category, 'Inicio')
        choose('comparar', ('command', 'compare'))
        self.assertTrue(window._result_comparison.isVisible())
        window._result_comparison.close()
        choose('flujos', ('command', 'workflow-builder'))
        self.assertTrue(window._workflow_builder.isVisible())
        window._workflow_builder.back_button.click()
        choose('', ('document', document))
        self.assertEqual(window.current_operation, route)
        self.assertEqual(len(window.project.headers()), 2)

    def test_section_catalog_updates_across_compact_and_wide_layouts(self):
        from signallab_pc.theory_panel import TheoryPanel

        panel = TheoryPanel()
        self.addCleanup(panel.close)
        self.addCleanup(panel.deleteLater)
        panel.resize(940, 640)
        panel.show()
        self.app.processEvents()
        self.assertFalse(panel.compact)
        panel.select_functions()
        article = panel.selected_article_id
        row = panel.selected_index()
        self.assertIsNotNone(row)
        panel.resize(650, 580)
        self.app.processEvents()
        self.assertTrue(panel.compact)
        panel.topic_toggle.setChecked(True)
        self.assertTrue(panel.index_panel.isVisible())
        panel.activate_topic(panel.nodes[row])
        self.assertTrue(panel.article_panel.isVisible())
        self.assertFalse(panel.index_panel.isVisible())
        panel.hide()
        panel.refresh_theme()
        panel.show()
        self.app.processEvents()
        self.assertEqual(panel.selected_article_id, article)
        panel.select_article(article)
        panel.show_section(None)
        panel.select_topic(None)
        panel.select_index(-1)
        panel.follow_reference(QUrl('library:diagram/999'))
        panel.follow_reference(QUrl('library:copy-formula/999'))
        panel.follow_reference(QUrl('https://example.invalid/'))
        self.assertEqual(panel.selected_article_id, article)
        panel.resize(980, 620)
        self.app.processEvents()
        self.assertTrue(panel.index_panel.isVisible())
        self.assertTrue(panel.article_panel.isVisible())
        panel.follow_reference(QUrl('library:glossary'))
        self.assertEqual(panel.search.text(), 'Glosario')
        self.assertTrue(panel.filtered)

    def test_interpolation_table_fits_initial_rows_and_scrolls_for_more(self):
        window = self.window()
        window.show()
        route = ROUTES['numerical_interpolation', 0]
        window.open_tool(route)
        self.app.processEvents()
        editor = window.pages[route].panel.data
        self.assertTrue(editor.table.isVisible())
        self.assertTrue(editor.table.viewport().rect().contains(editor.table.visualRect(editor.model.index(1, 0))))
        editor.rows.setValue(10)
        self.app.processEvents()
        self.assertGreater(editor.table.verticalScrollBar().maximum(), 0)

    def test_open_document_index_preserves_full_names_and_switches_to_a_draft(self):
        window = self.window()
        window.show()
        first = ROUTES['basic', 'generate']
        window.open_tool(first)
        page = window.pages[first]
        page.first.expression.setText('sin(pi*n/3)')
        for key in (('basic', 'dft'), ('course_tools', 'fir'), ('system_analysis', 0), ('sdr_capture', 0)):
            window.open_tool(ROUTES[key])
        self.app.processEvents()
        window.document_strip.populate()
        labels = [action.text() for action in window.document_strip.index.menu().actions()]
        self.assertEqual(labels, [window.documents.tabToolTip(i) for i in range(window.documents.count())])
        self.assertTrue(window.documents.usesScrollButtons())
        for index in range(window.documents.count()):
            self.assertEqual(window.documents.minimumTabSizeHint(index), window.documents.tabSizeHint(index))
        action = next(action for action in window.document_strip.index.menu().actions()
                      if action.text().startswith('Crear una señal'))
        action.trigger()
        self.assertEqual(window.current_operation, first)
        self.assertIs(window.pages[first], page)
        self.assertEqual(page.first.expression.text(), 'sin(pi*n/3)')

    def test_operation_menus_fit_their_items_after_theme_changes(self):
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QScreen
        from signallab_pc import theme_presets
        from signallab_pc.appearance import apply

        window=self.window()
        previous=theme_presets.CURRENT
        with patch.object(QScreen,'availableGeometry',return_value=QRect(0,0,1440,900)):
            window.resize(1200,750);window.show()
            route=ROUTES['sampling',4]
            window.open_tool(route);self.app.processEvents()
            try:
                combo=next(combo for _,combo,_ in window.variant_strip.selectors if combo.isVisible())
                for theme in ('navy','vanta','light','pink','navy'):
                    with self.subTest(theme=theme):
                        apply(window,theme,persist=False);self.app.processEvents()
                        combo.showPopup();self.app.processEvents()
                        popup=combo.popup
                        self.assertEqual(len(popup.actions()),combo.count())
                        self.assertTrue(all(popup.rect().contains(popup.actionGeometry(action)) for action in popup.actions()))
                        self.assertEqual(sum(action.isChecked() for action in popup.actions()),1)
                        combo.hidePopup()
                combo.showPopup();self.app.processEvents()
                combo.popup.actions()[1].trigger()
                self.assertNotEqual(window.current_operation,route)
            finally:
                apply(window,previous,persist=False)

    def test_workflow_builder_opens_from_the_sidebar_and_keeps_the_same_draft(self):
        window = self.window()
        window.show()
        route = ROUTES['basic', 'dft']
        window.open_tool(route)
        self.app.processEvents()
        button, _ = window.navigation.buttons['workflows']
        self.assertFalse(button.visibleRegion().isEmpty())
        self.assertEqual(button.accessibleName(), 'Constructor de flujos')
        button.click()
        editor = window._workflow_builder
        self.assertTrue(editor.isVisible())
        self.assertEqual(window.current_operation, route)
        editor.title.setText('Borrador de prueba')
        editor.back_button.click()
        self.assertFalse(editor.isVisible())

        window.show_home()
        home = window.pages[('browser',)]
        self.app.processEvents()
        self.assertTrue(home.flow_builder.isVisible())
        home.flow_builder.click()
        self.assertIs(window._workflow_builder, editor)
        self.assertTrue(editor.isVisible())
        self.assertEqual(editor.title.text(), 'Borrador de prueba')
        editor.back_button.click()

    def test_search_reveals_the_second_signal_without_overwriting_its_draft(self):
        window = self.window()
        window.show()
        route = ROUTES['signal_product', 0]
        window.open_tool(route)
        page = window.pages[route]
        panel = page.panel
        panel.second.expression.setText('Step(n+1)-Step(n-2)')
        self.app.processEvents()
        self.assertIsNone(page.findChild(QWidget, 'toolFlow'))
        window.open_tool_search(('signal_product', 0), field='Ventana o segunda señal')
        self.assertEqual(panel.input_tabs[0].currentIndex(), 1)
        self.assertIs(page.focusWidget(), panel.second.expression.field)
        self.assertEqual(panel.second.expression.text(), 'Step(n+1)-Step(n-2)')

    def test_sending_a_record_opens_the_table_and_keeps_editing_actions_with_it(self):
        window = self.window()
        window.resize(780, 560)
        window.show()
        source = Signal([2, -3], origin=-4, name='Registro')
        key = window.publish(source, operation='Entrada de prueba')
        route = ROUTES['signal_editor', 0]
        window.send_signal(source, key, route)
        self.app.processEvents()
        page = window.pages[route]
        editor = page.panel
        self.assertTrue(page.workspace.compact)
        self.assertIs(page.workspace.tabs.currentWidget(), page.workspace.results)
        self.assertTrue(editor.commit_button.isVisible())
        editor.table.item(1, 1).setText('5')
        editor.commit_button.click()
        result = editor.applied
        self.assertEqual(result.values.tolist(), [2, 5])
        self.assertEqual(result.origin, -4)
        self.assertEqual(window.project.get(key).values.tolist(), [2, -3])

    def test_short_dft_keeps_operations_and_input_sections_accessible(self):
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QScreen

        window = self.window()
        window.show()
        route = ROUTES['basic', 'dft']
        with patch.object(QScreen, 'availableGeometry', return_value=QRect(0, 0, 683, 360)):
            window._fit_to_screen()
            window.open_tool(route)
            self.app.processEvents()
            page = window.pages[route]
            selector = window.variant_strip
            self.assertFalse(selector.short_choice.visibleRegion().isEmpty())
            self.assertIsNone(page.findChild(QWidget, 'toolFlow'))
            window.open_tool_search(('basic', 'dft'), field='Longitud de la DFT N (puntos)')
            self.assertIs(page.focusWidget(), page.dft_length)
            selector.prepare_short_menu()
            inverse = next(action for action in selector.short_choice.menu().actions() if action.data() == ('basic', 'idft'))
            inverse.trigger()
            self.assertEqual(window.current_operation, ROUTES['basic', 'idft'])

    def test_workflow_selectors_keep_padding_at_wide_and_compact_widths(self):
        window = self.window()
        window.show()
        window.open_tool(ROUTES['basic', 'dft'])
        selector = window.variant_strip
        for width in (1320, 680):
            with self.subTest(width=width):
                window.resize(width, 680)
                self.app.processEvents()
                tray = selector.tray
                inner = tray.rect().marginsRemoved(selector.flow.contentsMargins())
                groups = ([selector.short_choice] if selector.compact else
                          [group for group, _, _ in selector.selectors if group.isVisible()])
                self.assertTrue(groups)
                self.assertTrue(all(inner.contains(group.geometry()) for group in groups))
                self.assertGreaterEqual(tray.x(), 16)
                self.assertGreaterEqual(selector.width()-tray.geometry().right()-1, 16)

    def test_returning_to_tools_keeps_the_draft_without_preparing_the_workspace_again(self):
        window = self.window()
        window.show()
        dft = ROUTES['basic', 'dft']
        inverse = ROUTES['basic', 'idft']
        other = ROUTES['estimation', 'kalman']
        with patch.object(window, '_configure_readable_layouts', wraps=window._configure_readable_layouts) as prepare:
            window.open_tool(dft)
            page = window.pages[dft]
            page.first.expression.setText('3*n-2')
            window.open_tool(inverse)
            window.open_tool(other)
            self.assertEqual([call.args[0].tool_item for call in prepare.call_args_list], [dft, inverse, other])
            window.open_tool(dft)
            window.show_area('spectra')
            window.open_tool(other)
            window.open_tool(dft)
            self.assertEqual(prepare.call_count, 3)
        self.assertIs(window.pages[dft], page)
        self.assertEqual(page.first.expression.text(), '3*n-2')
        self.assertIs(window.current_calculate.window(), window)

    def choose(self, window, query, target):
        def keyboard_select(dialog):
            expected_row = next(index for index in range(dialog.list.count())
                                if dialog.list.item(index).data(TARGET) == target)
            for _ in range(dialog.list.count()):
                if dialog.list.currentRow() == expected_row:
                    break
                QTest.keyClick(dialog.query, Qt.Key.Key_Down)
            self.assertEqual(dialog.list.currentRow(), expected_row)
            QTest.keyClick(dialog.query, Qt.Key.Key_Return)
            return dialog.result()

        with patch.object(TaskSearch, 'exec', keyboard_select):
            window.focus_tool_search(query)

    def test_command_search_selects_inverse_bilateral_laplace_and_returns_from_help(self):
        window = self.window()
        window.show()
        key = ('transform_lab', 'laplace')
        route = ROUTES[key]
        from PySide6.QtCore import qInstallMessageHandler
        warnings=[]
        def capture(kind,context,message):
            if 'QFormLayout::setRowVisible' in message:
                warnings.append(message)
            if previous is not None:
                previous(kind,context,message)
        previous=qInstallMessageHandler(capture)
        try:
            self.choose(window, 'Laplace inversa bilateral', ('tool', key, (('interpretation', 1), ('mode', 1))))
        finally:
            qInstallMessageHandler(previous)
        self.assertEqual(warnings,[])
        self.assertEqual(window.current_operation, route)
        page = window.pages[route]
        self.assertEqual(page.panel.mode.currentIndex(), 1)
        self.assertEqual(page.panel.interpretation.currentIndex(), 1)
        window.open_help()
        library = window.pages['menu', 'Biblioteca']
        self.assertEqual(library.return_route, route)
        self.assertEqual(library.guide_context.label, 'Inversa · Bilateral')
        self.assertIn('franja de convergencia', library.guide_context.instructions)
        self.assertIn('franja de convergencia', library.text.toPlainText())
        library.return_button.click()
        self.assertEqual(window.current_operation, route)
        self.assertIs(window.pages[route], page)

    def test_favorites_persist_and_search_returns_to_existing_documents_and_results(self):
        window = self.window()
        window.show()
        route = ROUTES['basic', 'dft']
        window.open_tool(route)
        window.favorite_action.click()
        self.assertTrue(window.favorite_action.isChecked())
        self.assertIn(('basic', 'dft'), window.favorite_tools)
        record = window.publish(Signal([3, 42], name='Temperatura nocturna'), operation='Termómetro')
        self.choose(window, 'Temperatura nocturna', ('result', record))
        self.assertEqual(window.visible_records[window.project_list.currentRow()]['id'], record)
        self.choose(window, '', ('tool', ('basic', 'dft')))
        self.assertEqual(window.current_operation, route)
        another = self.window()
        self.assertIn(('basic', 'dft'), another.favorite_tools)
        window.favorite_action.click()
        self.assertFalse(window.favorite_action.isChecked())
        window.show_home()
        document = next(window.documents.tabData(i) for i in range(window.documents.count())
                        if window.documents.tabData(i) and window.documents.tabData(i)[1:2] == ('workspace',))
        self.choose(window, '', ('document', document))
        self.assertEqual(window.current_operation, route)
        dialog = TaskSearch(window, 'zzqv-unmatched')
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.list.count(), 0)
        self.assertIn('No hay coincidencias', dialog.note.text())
        QTest.keyClick(dialog.query, Qt.Key.Key_Return)
        self.assertIsNone(dialog.selection)

    def test_find_dft_length_from_search_and_reveal_existing_field(self):
        from signallab_pc.tool_search import find_tools

        window = self.window()
        window.resize(970, 660)
        window.show()
        window.activateWindow()
        self.app.processEvents()
        for query in ('Longitud DFT', 'Cantidad de muestras DFT', 'NFFT'):
            hit = find_tools(query)[0]
            self.assertEqual(hit.key, ('basic', 'dft'))
            self.assertEqual(hit.field, 'Longitud de la DFT N (puntos)')
            window.open_tool_search(hit.key, hit.settings, hit.field)
            self.app.processEvents()
            page = window.pages[ROUTES[hit.key]]
            self.assertIs(page.focusWidget(), page.dft_length)
            self.assertTrue(page.dft_length.isVisible())
            page.dft_length.setText('64')
        self.assertEqual(page.dft_length.text(), '64')
        hit = find_tools('radio de contorno')[0]
        self.assertEqual(hit.key, ('transform_numeric', 'z'))
        window.open_tool_search(hit.key, hit.settings, hit.field)
        self.app.processEvents()
        page = window.pages[ROUTES[hit.key]]
        self.assertIs(page.focusWidget(), page.panel.radius)
        hit = find_tools('Muestras reservadas al final')[0]
        self.assertEqual(hit.key, ('estimation', 'adaptive'))
        window.open_tool_search(hit.key, hit.settings)
        panel = window.pages[ROUTES[hit.key]].panel
        self.assertFalse(panel.advanced_options.button.isChecked())
        panel.reserve.setText('12')
        window.open_tool_search(hit.key, hit.settings, hit.field)
        self.app.processEvents()
        self.assertTrue(panel.advanced_options.button.isChecked())
        self.assertIs(panel.focusWidget(), panel.reserve)
        self.assertEqual(panel.reserve.text(), '12')

    def test_help_changes_with_input_convention_after_switching_tool_modes(self):
        window = self.window()
        window.show()
        for key, settings, label, phrase in [
            (('transform_lab', 'z'), (('mode', 0), ('direct_input', 1)), 'Secuencia finita', 'cada muestra'),
            (('transform_lab', 'z'), (('mode', 1),), 'Inversa', 'secuencia completa'),
            (('system_analysis', 0), (('domain', 1), ('definition_mode', 0)), 'H(z)', 'z⁻¹'),
            (('system_analysis', 0), (('domain', 0), ('definition_mode', 1)), 'H(s)', 'parámetros'),
            (('system_analysis', 0), (('definition_mode', 3),), 'Diagrama', 'sumadores'),
            (('systems', 9), (('domain', 1), ('stimulus', 1)), 'H(z)', 'muestra unitaria'),
            (('systems', 9), (('domain', 0), ('stimulus', 2)), 'H(s)', 'entrada propia'),
            (('course_tools', 'fir'), (), 'FIR', 'rad/muestra'),
            (('course_tools', 'iir'), (), 'IIR digital', 'rad/muestra'),
            (('course_tools', 'analog'), (), 'IIR analógico', 'rad/s'),
        ]:
            with self.subTest(key=key, settings=settings):
                window.open_tool_search(key, settings)
                route = ROUTES[key]
                self.assertEqual(window.current_operation, route)
                window.open_help()
                library = window.pages['menu', 'Biblioteca']
                self.assertIn(label, library.guide_context.label)
                self.assertIn(phrase, library.guide_context.instructions)
                self.assertEqual(library.return_route, route)
                if key[0]=='course_tools':
                    self.assertIn(phrase, library.text.toPlainText())
                    self.assertIn(library.guide_context.instructions, library.text.toPlainText())

    def test_result_links_preserve_the_filter_surface_and_restore_the_selected_detail_tab(self):
        window = self.window()
        window.show()
        parent = window.publish(Signal([4,7],-1,name='Registro bruto'), operation='Entrada: medición')
        child = window.publish(Signal([8,14],-1,name='Registro calibrado'), operation='Calibración',
                               parents=[parent])
        window.focus_result(child)
        browser = window.pages['menu','Proyecto']
        window.include_inputs.setChecked(False)
        window.result_search.setText('calibrado')
        self.assertEqual([record['id'] for record in window.visible_records], [child])
        browser.detail_tabs.setCurrentIndex(browser.links_index)
        browser.open_link(QUrl(f'result:{browser.link_ids.index(parent)}'))
        self.assertEqual(browser.active_record['id'], parent)
        self.assertEqual(window.result_search.text(), 'calibrado')
        self.assertIn('1 vinculado', window.result_count.text())
        self.assertIn('vínculo', window.project_list.currentItem().toolTip())
        browser.follow_back()
        self.assertEqual(browser.active_record['id'], child)
        self.assertEqual(browser.detail_tabs.currentIndex(),browser.links_index)
        browser.open_link(QUrl('result:999'))
        self.assertEqual(browser.active_record['id'], child)
        window.result_search.setText('inexistente')
        self.assertIsNone(browser.active_record)
        self.assertEqual(window.result_count.text(), '0 resultados')

    def test_shortcuts_keep_the_input_focus_and_reopen_closed_documents_with_their_drafts(self):
        window = self.window()
        window.resize(850,650)
        window.show()
        key = ('basic','generate')
        route = ROUTES[key]
        window.open_tool(route)
        page = window.pages[route]
        source = page.first
        input_field = source.expression.field
        source.expression.setText('3*n-2')
        source.count.setText('5')
        window.desktop_keys.reveal(input_field)
        self.app.processEvents()
        self.assertIs(QWidget.window(input_field),window)
        window.calculate_active()
        self.wait_for_calculation(window)
        shortcuts = window.desktop_keys
        shortcuts.focus_surface(False)
        self.assertIs(self.app.focusWidget(), input_field)
        shortcuts.focus_surface(True)
        self.assertTrue(page.workspace.results.isAncestorOf(self.app.focusWidget()))
        shortcuts.toggle_output()
        self.assertTrue(page.workspace.output_expanded)
        shortcuts.toggle_output()
        self.assertFalse(page.workspace.output_expanded)
        before = window.documents.count()
        shortcuts.close_document()
        self.assertEqual(window.documents.count(), before-1)
        window.open_tool(route)
        self.assertEqual(window.documents.count(), before)
        self.assertIs(window.pages[route], page)
        self.assertEqual(page.first.expression.text(), '3*n-2')


class RealizationEditorContracts(DesktopSessionFixture):
    def test_abort_wire_and_edit_gain_without_creating_unintended_connections(self):
        graph = RealizationGraph('digital', (
            Block(1, 'input', 0, 0), Block(2, 'output', 580, 0),
            Block(3, 'gain', 150, 0, gain='2'),
            Block(4, 'sum', 380, 0, input_signs=(1, 1))), ())
        editor = self.editor(graph)
        view = editor.view
        viewport = view.viewport()
        left = Qt.MouseButton.LeftButton
        start = view.mapFromScene(editor.blocks[1].output.scenePos())
        away = viewport.rect().bottomRight()

        def center(key):
            return view.mapFromScene(editor.blocks[key].sceneBoundingRect().center())

        QTest.mouseDClick(viewport, left, pos=start)
        self.assertIsNotNone(view.cable_preview)
        QTest.keyClick(view, Qt.Key.Key_Escape)
        self.assertIsNone(view.cable_preview)
        QTest.mouseRelease(viewport, left, pos=start)
        QTest.mousePress(viewport, left, pos=start)
        QTest.mouseMove(viewport, away)
        QTest.mouseRelease(viewport, left, pos=away)
        self.assertFalse(editor.wires)
        editor.start_connection(-1)
        QTest.mouseClick(viewport, left, pos=away)
        self.assertIsNone(editor.connection_source)
        for key in (1, 4):
            QTest.mouseClick(viewport, left, pos=center(key))
        self.assertIn('signo', editor.hint.text())
        QTest.keyClick(view, Qt.Key.Key_Escape)
        self.assertIsNone(editor.connection_sign)
        self.assertFalse(editor.wires)
        QTest.mouseClick(viewport, Qt.MouseButton.RightButton, pos=away)
        for answer, expected in ((('7', False), '2'), ((' ', True), '2'), ((' 1/3 ', True), '1/3')):
            with patch.object(QInputDialog, 'getText', return_value=answer):
                QTest.mouseDClick(viewport, left, pos=center(3))
                QTest.mouseRelease(viewport, left, pos=center(3))
            self.assertEqual(editor.blocks[3].block.gain, expected)
        editor.start_connection(1)
        editor.connect_block(editor.blocks[1])
        editor.connect_block(editor.blocks[4])
        self.assertEqual(len(editor.wires), 1)

    def editor(self, graph):
        window = self.window()
        editor = RealizationEditor(graph, window, owner=window)
        editor.show()
        self.app.processEvents()
        self.addCleanup(editor.close)
        return editor

    def drag_wire(self, editor, source, target, index=LEFT_INPUT):
        view = editor.view
        start = view.mapFromScene(editor.blocks[source].output.scenePos())
        finish = view.mapFromScene(editor.blocks[target].inputs[index].scenePos())
        QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(view.viewport(), finish)
        self.assertIsNotNone(view.cable_preview)
        QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=finish)

    def test_dragged_ports_compute_a_feedback_transfer_and_validate_loop_sign(self):
        graph = RealizationGraph('analog',
                                 (Block(1, 'input', 0, 0), Block(2, 'output', 580, 0),
                                  Block(3, 'transfer', 145, 0, formula='1/(s+1)'), Block(4, 'sum', 380, 0)), ())
        editor = self.editor(graph)
        for source, target, index in [(1, 3, LEFT_INPUT), (3, 4, LEFT_INPUT),
                                      (4, 4, LOWER_INPUT), (4, 2, LEFT_INPUT)]:
            self.drag_wire(editor, source, target, index)
        self.assertTrue(editor.connection_state.property('complete'))
        self.assertEqual(sp.cancel(editor.graph().transfer()-1/(2*(1+S))), 0)
        editor.editor_tabs.setCurrentIndex(1)
        self.assertIn('Y(s)', editor.equations_view.toPlainText())
        self.assertFalse(editor.equations_dirty)
        editor.editor_tabs.setCurrentIndex(0)
        def change_lower_sign(dialog):
            dialog.findChildren(QComboBox)[1].setCurrentIndex(0)
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, 'exec', change_lower_sign):
            editor.edit_block(editor.blocks[4])
        self.assertEqual(editor.blocks[4].block.input_signs, (1, 1))
        with self.assertRaisesRegex(ValueError, 'lazo|singular|determina'):
            editor.graph().transfer()
        before = editor.graph()
        self.drag_wire(editor, 1, 3)
        self.assertEqual(editor.graph(), before)

    def test_edit_reset_and_reopen_a_discrete_diagram_without_losing_gain_or_delay(self):
        editor = self.editor(RealizationGraph.empty('digital'))
        with patch.object(QInputDialog, 'getText', return_value=('1/3', True)):
            editor.palette_buttons[1].click()
        editor.memory.click()
        self.assertIn('z⁻¹', editor.memory.text())
        editor.resize(580, 400)
        editor.fit_diagram()
        before = editor.view.transform().m11()
        editor.change_zoom(1.15)
        self.assertGreater(editor.view.transform().m11(), before)
        self.assertFalse(editor.fit_mode)
        editor.fit_diagram()
        for source, target in [(1, 3), (3, 4), (4, 2)]:
            editor.connect_button.click()
            editor.connect_block(editor.blocks[source])
            editor.connect_block(editor.blocks[target])
        graph = editor.graph()
        self.assertEqual(sp.cancel(graph.transfer()-1/(3*Z)), 0)
        path = self.path/'diagrama'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
            editor.save_file()
        stored = path.with_suffix('.json')
        self.assertTrue(stored.exists())
        editor.scene.clearSelection()
        editor.blocks[3].setSelected(True)
        editor.delete_selection()
        self.assertFalse(editor.connection_state.property('complete'))
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(stored), '')):
            self.question.return_value = QMessageBox.StandardButton.No
            editor.open_file()
            self.assertNotIn(3, editor.blocks)
            self.question.return_value = QMessageBox.StandardButton.Yes
            editor.open_file()
        self.assertEqual(editor.graph(), graph)
        invalid = Path(self.path/'invalid.json')
        invalid.write_text('{}', encoding='utf-8')
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(invalid), '')):
            editor.open_file()
        self.warning.assert_called_once()
        self.assertEqual(editor.graph(), graph)
        editor.new_diagram()
        self.assertEqual(editor.graph(), RealizationGraph.empty('digital'))
