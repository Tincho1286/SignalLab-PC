"""Scientific results exercised through the production workbench."""
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QInputDialog, QMenu, QPushButton

from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class WorkbenchResultContracts(DesktopSessionFixture):
    def test_project_selection_opens_a_pair_and_filters_unlinked_records(self):
        window = self.window()
        window.show()
        a = window.publish(Signal([1, 2, 3], name='Entrada'))
        b = window.publish(Signal([2, 4, 6], name='Salida'), parents=[a])
        other = window.publish(Signal([1, 0, 1], name='Independiente'))
        window.show_menu('Proyecto')
        browser = window.result_browser
        listing = window.project_list
        for index, record in enumerate(window.visible_records):
            listing.item(index).setSelected(record['id'] in (a, b))
        browser.compare_selection()
        dialog = window._result_comparison
        self.assertEqual({dialog.a.currentData(), dialog.b.currentData()}, {a, b})
        self.assertTrue(dialog.calculate_button.isEnabled())
        dialog.close()
        window.result_kind.setCurrentIndex(window.result_kind.findData('unlinked'))
        self.assertEqual([record['id'] for record in window.visible_records], [other])
        window.workspace_dock.show()
        self.app.processEvents()
        group = window.workspace_tree.topLevelItem(0)
        self.assertEqual(group.childCount(), 3)
        self.assertEqual(window.project.active_count(), 3)

    def test_catalog_reuse_respects_clock_and_sigmf_reference_validity(self):
        from signallab_pc.state_space import StateModel

        window = self.window()
        window.show()
        for period in (None, .125):
            model = StateModel([[.5]], [[1]], [[1]], [[0]], dt=period)
            key = window.publish(model)
            window.focus_result(key)
            window.prepare_selected_reuse()
            choices = [action.text().lower() for action in window.reuse_actions]
            self.assertEqual(any('kalman' in label for label in choices), period is not None, choices)
            self.assertEqual(any('discretiz' in label for label in choices), period is None)
        reference = dict(format='sigmf', path_hint='registro.sigmf-meta', samples=4,
                         sample_rate_hz=8000., dataset_sha512='a'*128,
                         metadata_sha256='b'*64, hash_declared=True)
        for valid in (False, True):
            key = window.publish(dict(reference, samples=4 if valid else 0))
            window.focus_result(key)
            window.prepare_selected_reuse()
            choices = [action for action in window.reuse_actions if 'Recepción SDR' in action.text()]
            self.assertEqual(len(choices), int(valid))
            if valid:
                with patch.object(window, 'send_sigmf_reference') as open_reference:
                    choices[0].trigger()
                    open_reference.assert_called_once_with(key)

    def test_catalog_actions_open_saved_items_and_follow_their_original_tool(self):
        from PySide6.QtCore import QPoint
        from signallab_pc.results_browser import record_description, record_timestamp

        window = self.window()
        window.show()
        route = ROUTES['basic', 'generate']
        source = Signal([1, 2], 1., 1e-6, 's', domain='continuous')
        key = window.project.add(source, title='Registro', tool={'route': list(route)})
        result = window.project.add({'report': 'Medidas'}, parents=[key])
        window.focus_result(key)
        self.app.processEvents()
        browser = window.result_browser
        listing = window.project_list
        listing.refresh_icons()
        item = listing.currentItem()
        class TestMenu(QMenu):
            def exec(self, position):
                opened.append([action.text() for action in self.actions()])

        opened = []
        with patch('signallab_pc.results_browser.QMenu', TestMenu):
            browser.result_context_menu(listing.visualItemRect(item).center())
            with patch.object(listing, 'itemAt', return_value=None):
                browser.result_context_menu(QPoint(0, 0))
        self.assertEqual(opened, [[action.text() for action in
                                   (browser.rename_action, browser.edit_action, browser.archive_action)]])
        browser.open_detail()
        self.assertIsNotNone(browser.signal_plot)
        self.assertEqual(browser.signal_plot.signal.units, 's')
        browser.reveal_values()
        with patch('signallab_pc.cas_transfer.send_to_cas') as send:
            browser.send_cas()
            send.assert_called_once_with(window, key)
        with patch.object(window, 'open_tool') as open_tool:
            browser.open_tool()
            open_tool.assert_called_once_with(route)
        browser.set_links([key, 'missing'], [])
        self.assertEqual(browser.link_ids, [key])
        record = window.project._records[key]
        _, axis = record_description(record, window.project.describe(key), compact=True)
        self.assertIn('1.0…1.000001 s', axis)
        self.assertEqual(record_timestamp({'created': None}), '')
        info = {'data_kind': 'sigmf_recording', 'count': 123, 'sample_rate_hz': 8}
        self.assertEqual(record_description({'kind': 'calculation'}, info),
                         ('Referencia SigMF', '123 muestras · Fs 8 Hz'))
        window.focus_result(result)
        with patch.object(window, 'open_selected_signal') as open_report:
            browser.open_detail()
            open_report.assert_called_once()
        browser.trail.append(('missing', browser.values_index))
        browser.follow_back()
        self.assertEqual(browser.active_record['id'], result)
        invalid = {**record, 'tool': {'route': ['Old route', 'basic', []]}}
        browser.set_record(invalid)
        self.assertIsNone(browser.tool_route)
        self.assertTrue(browser.origin_tool.isHidden())
        self.assertEqual(len(window.project.headers()), 2)

    def test_catalog_links_restore_the_previous_report_and_discard_invalid_navigation(self):
        from PySide6.QtCore import QUrl
        window=self.window()
        source=window.publish(Signal([2,3,4],-1),title='Original')
        result=window.publish({'report':'Resultado'},title='Medida',parents=[source])
        window.focus_result(result)
        browser=window.result_browser
        tab=browser.detail_tabs.currentIndex()
        self.assertFalse(browser.focus_record('missing'))
        browser.follow_record(result)
        browser.follow_back()
        for link in ('result:99','result:abc','file:0'):
            browser.open_link(QUrl(link))
        self.assertEqual(browser.active_record['id'],result)
        self.assertEqual(browser.trail,[])
        self.assertIsNone(browser.prepare_signal_plot())
        browser.open_link(QUrl('result:0'))
        self.assertEqual(browser.active_record['id'],source)
        self.assertEqual(browser.trail,[(result,tab)])
        canvas=browser.prepare_signal_plot()
        self.assertIs(canvas,browser.prepare_signal_plot())
        np.testing.assert_array_equal(browser.signal_plot.signal.values,[2,3,4])
        browser.follow_back()
        self.assertEqual(browser.active_record['id'],result)
        self.assertEqual(browser.detail_tabs.currentIndex(),tab)
        self.assertIsNone(browser.signal_plot.signal)
        self.assertFalse(browser.trail)
        self.assertEqual(window.project.dependencies()[result],(source,))

    def test_empty_catalog_actions_do_not_create_records_or_change_the_active_tool(self):
        from PySide6.QtCore import QPoint
        window=self.window()
        window.show_menu('Proyecto')
        browser=window.result_browser
        before=window.project.document()
        browser.result_context_menu(QPoint(0,0))
        browser.rename_current_record()
        browser.edit_current_record()
        browser.archive_current_record()
        browser.show_current_detail()
        browser.open_tool()
        browser.open_detail()
        browser.send_cas()
        self.assertIsNone(browser.active_record)
        self.assertEqual(window.category,'Proyecto')
        self.assertEqual(window.project.document(),before)

    def test_cross_domain_pair_handoff_changes_domain_only_after_acceptance(self):
        window = self.window()
        source = Signal([2, 3, 4], -1, name='Registro')
        key = window.publish(source, operation='Registro')
        for identity in (('basic', 'sum'), ('signal_product', 0)):
            with self.subTest(operation=identity):
                route = ROUTES[identity]
                window.open_tool(route)
                panel = window.pages[route].panel
                panel.domain.setCurrentIndex(1)
                panel.input_tabs[1].setCurrentIndex(1)
                panel.second.expression.setText('cos(3*t)')
                window.focus_result(key)
                with patch.object(QInputDialog, 'getItem', return_value=('', False)):
                    window.send_signal(source, key, route)
                self.assertEqual(panel.domain.currentIndex(), 1)
                self.assertEqual(panel.input_tabs[1].currentIndex(), 1)
                self.assertEqual(panel.second.expression.text(), 'cos(3*t)')
                self.assertIsNone(panel.inputs[0][1].reference_id)
                with patch.object(QInputDialog, 'getItem', side_effect=lambda *a: (a[3][1], True)):
                    window.send_signal(source, key, route)
                self.assertEqual(panel.domain.currentIndex(), 0)
                self.assertEqual(panel.input_tabs[0].currentIndex(), 1)
                self.assertEqual(panel.second.reference_id, key)
                self.assertEqual(panel.inputs[1][1].expression.text(), 'cos(3*t)')

    def test_unregistered_continuous_pair_is_saved_only_on_acceptance(self):
        window = self.window()
        route = ROUTES['basic', 'sum']
        window.open_tool(route)
        panel = window.pages[route].panel
        x = Signal([1, 3, 5], -.25, .25, 's', 'x', 'continuous')
        y = Signal([4, 6, 8], -.25, .25, 's', 'y', 'continuous')
        before = window.project.headers('signal')
        with patch.object(QInputDialog, 'getItem', return_value=('', False)):
            window.send_signal(x, None, route)
        self.assertEqual(window.project.headers('signal'), before)
        self.assertEqual(panel.domain.currentIndex(), 0)
        for index, value in enumerate((x, y)):
            with patch.object(QInputDialog, 'getItem', side_effect=lambda *a: (a[3][index], True)):
                window.send_signal(value, None, route)
            self.assertEqual(panel.domain.currentIndex(), 1)
            self.assertEqual(panel.input_tabs[1].currentIndex(), index)
        inputs = window.project.headers('signal')[len(before):]
        self.assertEqual(len(inputs), 2)
        window.calculate_active()
        self.wait_for_calculation(window)
        np.testing.assert_array_equal(panel.result.values, [5, 9, 13])
        self.assertEqual((panel.result.origin, panel.result.step), (-.25, .25))
        self.assertEqual(window.project.headers('signal')[-1]['parents'], [r['id'] for r in inputs])

    def test_hidden_catalog_defers_publication_refresh_until_opened(self):
        window = self.window()
        window.show()
        window.show_menu('Proyecto')
        browser = window.result_browser
        route = ROUTES['basic', 'dft']
        window.open_tool(route)
        field = window.pages[route].first
        field.entry_modes.select(3)
        with patch.object(browser, 'refresh', wraps=browser.refresh) as refresh:
            key = window.publish(Signal([2, 5], -1), title='Registro nuevo')
            refresh.assert_not_called()
            self.assertGreater(field.recent.findData(key), 0)
            self.assertEqual(window.project_status.text(), '1 resultado')
            self.assertEqual(window.workspace_tree.topLevelItemCount(), 0)
            window.focus_result(key)
            refresh.assert_called_once()
            self.assertEqual(browser.active_record['id'], key)
            window.focus_result(key)
            refresh.assert_called_once()
        window.workspace_dock.show()
        self.app.processEvents()
        self.assertEqual(window.workspace_tree.topLevelItemCount(), 1)
        window.workspace_dock.hide()

    def test_result_catalog_incorporates_and_resumes_a_verified_campaign(self):
        from PySide6.QtWidgets import QFileDialog
        from signallab_pc.monte_carlo import CAMPAIGN_MANIFEST
        from test_project_campaign import event_spec, interrupt_campaign

        window=self.window()
        folder=self.path/'study'
        interrupt_campaign(self,event_spec(),folder)
        manifest=folder/CAMPAIGN_MANIFEST
        results=next(menu.menu() for menu in window.menuBar().actions() if menu.text()=='Resultados')
        open_action=next(action for action in results.actions() if action.text()=='Incorporar campaña…')
        with (patch.object(QFileDialog,'getOpenFileName',return_value=(str(manifest),'')),
              patch.object(window,'_run_view_operation',side_effect=lambda _label,work,accept:accept(work()))):
            open_action.trigger()
            key=window.result_browser.active_record['id']
            self.assertIn('Campaña interrumpida',window.project_details.toPlainText())
            window.prepare_selected_reuse()
            resume,=window.reuse_actions
            self.assertEqual(resume.text(),'Reanudar campaña…')
            resume.trigger()
        result=window.result_browser.active_record['id']
        self.assertNotEqual(result,key)
        self.assertIn('Se completaron todas las réplicas',window.project_details.toPlainText())
        self.assertEqual(window.project.dependencies()[result],(key,))

    def test_saved_result_uses_existing_export_action_for_scientific_report(self):
        from PySide6.QtWidgets import QFileDialog

        window=self.window()
        key=window.project.add(Signal([1,2j],-1))
        window.focus_result(key)
        path=self.path/'scientific-result'
        with (patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),'Informe científico (*.html)')),
              patch.object(window,'_run_view_operation',side_effect=lambda _label,work,accept:accept(work()))):
            window.export_selection_button.click()
        markup=path.with_suffix('.html').read_text(encoding='utf-8')
        self.assertIn('data:image/png;base64,',markup)
        self.assertIn(key,markup)

    def test_catalog_search_and_archive_preserve_links_and_active_inputs(self):
        from signallab_pc.project_picker import ProjectPicker

        window=self.window()
        source=window.project.add(Signal([2,-3,4],-1),title='Registro')
        window.project.organize(source,group='Ensayo',tags=['Adquisición'])
        linked=window.project.add({'calculated_data':{'record':source},'report':'Derivación'},title='Informe')
        route=ROUTES['basic','dft']
        window.open_tool(route)
        input_field=window.pages[route].first
        input_field.set_source(window.project.get(source),source,view=3)
        window.focus_result(source)
        browser=window.result_browser
        window.result_search.setText('adquisicion')
        self.assertEqual([row['id'] for row in window.visible_records],[source])
        browser.update_organization_actions()
        browser.archive_action.trigger()
        self.assertEqual(window.visible_records,[])
        self.assertEqual(input_field.recent.currentData(),source)
        picker=ProjectPicker(window,'signal')
        self.assertEqual(picker.records,[])
        picker.deleteLater()
        window.result_search.clear()
        self.assertEqual([row['id'] for row in window.visible_records],[linked])
        self.assertEqual(browser.link_ids,[source])
        browser.follow_record(source)
        self.assertEqual(browser.active_record['id'],source)
        browser.update_organization_actions()
        self.assertEqual(browser.archive_action.text(),'Restaurar al catálogo')
        browser.archive_action.trigger()
        self.assertEqual({row['id'] for row in window.visible_records},{source,linked})
        self.assertEqual(browser.group_filter.findText('Ensayo'),2)

    def test_direct_rename_preserves_ids_bindings_and_the_current_search(self):
        from PySide6.QtWidgets import QInputDialog
        from signallab_pc import session
        from signallab_pc.session_desktop import capture

        window = self.window()
        window.show()
        source = window.project.add(Signal([1,2j],-3),title='Entrada original')
        linked = window.project.add(Signal([3]),title='Salida',parents=[source])
        route=ROUTES['basic','dft']
        window.open_tool(route)
        field=window.pages[route].first
        field.set_source(window.project.get(source),source,view=3)
        window.focus_result(source)
        browser=window.result_browser
        window.result_search.setText('Entrada original')
        self.assertTrue(browser.rename_button.isEnabled())
        self.assertEqual(browser.rename_action.shortcut().toString(),'F2')
        with patch.object(QInputDialog,'getText',return_value=('Mi señal medida',True)):
            browser.rename_button.click()
        self.assertEqual(browser.active_record['id'],source)
        self.assertEqual(browser.selected_title.text(),'Mi señal medida')
        self.assertEqual(field.recent.currentData(),source)
        self.assertIn('Mi señal medida',field.recent.currentText())
        self.assertEqual(window.project.dependencies()[linked],(source,))
        np.testing.assert_array_equal(window.project.get(source).values,[1,2j])
        with patch.object(QInputDialog,'getText',return_value=('',False)):
            browser.rename_action.trigger()
        self.assertEqual(browser.active_record['title'],'Mi señal medida')
        with patch.object(QInputDialog,'getText',return_value=('',True)):
            browser.rename_action.trigger()
        self.warning.assert_called()
        path=self.path/'renamed.slproj'
        session.save(path,window.project,capture(window))
        restored,_=session.load(path)
        title=next(row['title'] for row in restored.headers() if row['id']==source)
        self.assertEqual(title,'Mi señal medida')
        window.result_search.clear()
        self.assertIn(source,[row['id'] for row in window.visible_records])

    def test_project_workflow_opens_receipt_and_replays_from_result_actions(self):
        import json
        from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog
        from test_project_workflows import roundtrip

        window=self.window()
        source=window.project.add(Signal([2,-3,4],-1,metadata={'sample_rate_hz':8,'time_start_s':.25}))
        system=window.project.add(Transfer([1],[1]))
        file=self.path/'workflow.json'
        file.write_text(json.dumps(roundtrip()),encoding='utf-8')
        previous=[]

        def choose(dialog):
            select,=dialog.findChildren(QComboBox)
            self.assertEqual(select.findData(system),-1)
            previous.append(select.currentData())
            select.setCurrentIndex(select.findData(source))
            return QDialog.DialogCode.Accepted

        results=next(menu.menu() for menu in window.menuBar().actions() if menu.text()=='Resultados')
        run=next(action for action in results.actions() if action.text()=='Ejecutar flujo…')
        with (patch.object(QFileDialog,'getOpenFileName',return_value=(str(file),'')),
              patch.object(QDialog,'exec',choose)):
            run.trigger()
            self.wait_for_calculation(window)
            first=window.result_browser.active_record['id']
            self.assertIn('Etapas ejecutadas',window.project_details.toPlainText())
            self.assertTrue(window.reuse_selection.isEnabled())
            window.prepare_selected_reuse()
            repeat,edit=window.reuse_actions
            self.assertEqual((repeat.text(),edit.text()),('Repetir flujo…','Editar flujo…'))
            repeat.trigger()
            self.wait_for_calculation(window)
        second=window.result_browser.active_record['id']
        self.assertNotEqual(first,second)
        self.assertEqual(previous,[None,source])
        data=window.project.get(second)
        comparison=data['calculated_data']['records']['error']['result_id']
        self.assertLess(window.project.get(comparison)['metrics']['absolute_max'],1e-12)
        copied=window.project.add(data,title='Informe de flujo copiado')
        window.refresh_project()
        window.result_browser.focus_record(copied)
        window.prepare_selected_reuse()
        self.assertTrue({'Repetir flujo…','Editar flujo…'}.isdisjoint(
            action.text() for action in window.reuse_actions
        ))

    def test_rf_workflow_binds_a_verified_network_and_shows_the_calibration(self):
        from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog
        from signallab_pc.communications_storage import load_experiment
        from test_project_link_workflow import EXAMPLES, rf_input

        window=self.window()
        unrelated=window.project.add(Signal([1]))
        network=rf_input(window.project)

        def choose(dialog):
            select,=dialog.findChildren(QComboBox)
            self.assertGreaterEqual(select.findData(network),1)
            self.assertEqual(select.findData(unrelated),-1)
            select.setCurrentIndex(select.findData(network))
            return QDialog.DialogCode.Accepted

        menu=next(action.menu() for action in window.menuBar().actions() if action.text()=='Resultados')
        action=next(item for item in menu.actions() if item.text()=='Ejecutar flujo…')
        path=EXAMPLES/'rf-digital-link.json'
        with (patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')),
              patch.object(QDialog,'exec',choose)):
            action.trigger()
            self.wait_for_calculation(window)
        root=window.result_browser.active_record['id']
        outputs=window.project.get(root)['calculated_data']['records']
        link=load_experiment(window.project,outputs['digital']['result_id'])
        window.focus_result(link.records['rf_calibration'])
        summary=window.project_details.toPlainText()
        self.assertIn('Eb/N₀ (dB)',summary)
        self.assertIn('2000',summary)
        self.assertEqual(window.project.dependencies()[outputs['unmatched']['result_id']],(network,))
        self.assertEqual(window.project.dependencies()[outputs['budget']['result_id']],(outputs['combined']['result_id'],))

    def test_embedded_workflow_exports_from_the_saved_result_actions(self):
        from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog
        from signallab_pc.embedded_exchange import import_embedded
        from test_project_embedded_workflow import DEFINITION, embedded_input

        window=self.window()
        source=embedded_input(window.project)
        wrong=window.project.add(Signal([1,2],domain='frequency'))

        def choose(dialog):
            select,=dialog.findChildren(QComboBox)
            self.assertEqual(select.findData(wrong),-1)
            select.setCurrentIndex(select.findData(source))
            return QDialog.DialogCode.Accepted

        menu=next(item.menu() for item in window.menuBar().actions() if item.text()=='Resultados')
        run=next(action for action in menu.actions() if action.text()=='Ejecutar flujo…')
        with (patch.object(QFileDialog,'getOpenFileName',return_value=(str(DEFINITION),'')),
              patch.object(QDialog,'exec',choose)):
            run.trigger()
            self.wait_for_calculation(window)
        stored=window.project.get(window.result_browser.active_record['id'])
        key=stored['calculated_data']['records']['codes']['result_id']
        window.focus_result(key)
        self.assertIn('Error total respecto del original',window.project_details.toPlainText())
        formats=[]

        def save_dialog(_owner,_title,_name,choices):
            formats.extend(choices.split(';;'))
            return str(self.path/'vectors'),'Tabla de palabras (*.csv)'

        with patch.object(QFileDialog,'getSaveFileName',side_effect=save_dialog):
            window.export_selection_button.click()
            self.wait_for_calculation(window)
        self.assertIn('Binario SignalLab (*.bin)',formats)
        data=import_embedded(self.path/'vectors.csv')
        self.assertEqual(data.select('output').vectors[0].codes,(2,2,1,1,1,1))
        self.assertEqual(data.metadata['clock']['time_start_s'],.25)

    def test_state_feedback_workflow_matches_python_and_headless_cli(self):
        import json
        import subprocess
        import sys
        from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog
        from signallab_pc import session
        from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, workflow_definition
        from test_project_state_workflow import EXAMPLE, example, science_receipt, state_inputs

        window=self.window()
        bindings=state_inputs(window.project)
        source,assigned,output=(self.path/name for name in ('base.slproj','inputs.json','cli.slproj'))
        session.save(source,window.project,session.empty_workspace())
        assigned.write_text(json.dumps(bindings),encoding='utf-8')

        def choose(dialog):
            selects={combo.accessibleName().removeprefix('Entrada '):combo for combo in dialog.findChildren(QComboBox)}
            self.assertEqual(set(selects),set(bindings))
            for label,select in selects.items():
                self.assertGreaterEqual(select.findData(bindings[label]),1)
                other=next(key for name,key in bindings.items() if name!=label)
                self.assertEqual(select.findData(other),-1)
                select.setCurrentIndex(select.findData(bindings[label]))
            return QDialog.DialogCode.Accepted

        menu=next(item.menu() for item in window.menuBar().actions() if item.text()=='Resultados')
        run=next(action for action in menu.actions() if action.text()=='Ejecutar flujo…')
        with (patch.object(QFileDialog,'getOpenFileName',return_value=(str(EXAMPLE),'')),
              patch.object(QDialog,'exec',choose)):
            run.trigger()
            self.wait_for_calculation(window)
        root=window.result_browser.active_record['id']
        desktop_definition,actual_bindings=workflow_definition(window.project,root)
        self.assertEqual(actual_bindings,bindings)
        self.assertEqual(desktop_definition.document(),WorkflowDefinition(example()).document())
        records=window.project.get(root)['calculated_data']['records']
        desktop={label:records[label]['result_id'] for label in desktop_definition.outputs}
        window.focus_result(desktop['sensitivity'])
        self.assertIn('Sensibilidad en el actuador',window.project_details.toPlainText())
        python_project,_=session.load(source)
        python=run_workflow(python_project,desktop_definition,bindings)
        prefix=("import sys; from signallab_pc.__main__ import main; status=main(sys.argv[1:]); "
                "assert not any(m.startswith(('PySide6','PyQt')) for m in sys.modules); raise SystemExit(status)")
        process=subprocess.run([sys.executable,'-X','utf8','-c',prefix,'project','workflow',
                                '--session',str(source),'--definition',str(EXAMPLE),'--bindings',str(assigned),
                                '--output',str(output)],capture_output=True,text=True,encoding='utf-8',timeout=35)
        self.assertEqual(process.returncode,0,process.stderr)
        cli_project,_=session.load(output)
        cli=json.loads(process.stdout)
        _,cli_bindings=workflow_definition(cli_project,cli['result_id'])
        self.assertEqual(cli_bindings,bindings)
        comparable=lambda project,outputs:json.dumps(science_receipt(project,outputs),sort_keys=True)
        self.assertEqual(comparable(window.project,desktop),comparable(python_project,python.outputs))
        self.assertEqual(comparable(window.project,desktop),comparable(cli_project,cli['outputs']))

    def test_fourier_workflow_reuses_named_iq_record_from_a_saved_experiment(self):
        from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog
        from signallab_pc.communications_storage import load_experiment
        from signallab_pc.workflow_application import WorkflowDefinition, run_workflow
        from test_project_link_workflow import EXAMPLES, example, rf_input

        window=self.window()
        network=rf_input(window.project)
        linked=run_workflow(window.project,WorkflowDefinition(example('rf-digital-link.json')),{'network':network})
        experiment=linked.outputs['digital']

        def choose(dialog):
            select,=dialog.findChildren(QComboBox)
            self.assertEqual(select.findData(network),-1)
            self.assertGreaterEqual(select.findData(experiment),1)
            select.setCurrentIndex(select.findData(experiment))
            return QDialog.DialogCode.Accepted

        menu=next(item.menu() for item in window.menuBar().actions() if item.text()=='Resultados')
        run=next(action for action in menu.actions() if action.text()=='Ejecutar flujo…')
        with (patch.object(QFileDialog,'getOpenFileName',return_value=(str(EXAMPLES/'link-fourier.json'),'')),
              patch.object(QDialog,'exec',choose)):
            run.trigger()
            self.wait_for_calculation(window)
        root=window.result_browser.active_record['id']
        records=window.project.get(root)['calculated_data']['records']
        self.assertEqual(records['iq']['result_id'],load_experiment(window.project,experiment).records['awgn'])
        comparison=window.project.get(records['check']['result_id'])
        self.assertEqual(comparison['metrics']['count'],1097)
        self.assertLess(comparison['metrics']['absolute_max'],2e-14)

    def test_statistical_workflow_reports_model_and_observed_uncertainty_in_results(self):
        from PySide6.QtWidgets import QFileDialog
        from test_project_statistics_workflow import EXAMPLE

        window=self.window()
        menu=next(item.menu() for item in window.menuBar().actions() if item.text()=='Resultados')
        run=next(action for action in menu.actions() if action.text()=='Ejecutar flujo…')
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(EXAMPLE),'')):
            run.trigger()
            self.wait_for_calculation(window)
        result=window.project.get(window.result_browser.active_record['id'])
        records=result['calculated_data']['records']
        simulated=records['simulated']['result_id']
        window.focus_result(simulated)
        report=window.project_details.toPlainText()
        self.assertIn('Marginal del proceso filtrado',report)
        self.assertIn('condicional al ajuste',report)
        window.prepare_selected_reuse()
        self.assertNotIn('Reanudar campaña…',[action.text() for action in window.reuse_actions])
        window.focus_result(records['uncertainty']['result_id'])
        report=window.project_details.toPlainText()
        self.assertIn('Longitud de bloque',report)
        self.assertIn('V²',report)

    def test_transform_documents_offer_their_own_numeric_inverse_and_context_help(self):
        from signallab_pc.tool_catalog import locate

        window=self.window()
        window.show()
        self.assertIn('numerical',window.navigation.buttons)
        self.assertEqual(locate(ROUTES['numerical_ode',0])['area'],'numerical')
        for variable,domain in (('laplace','analog'),('z','digital')):
            with self.subTest(variable=variable):
                direct,numeric=ROUTES['transform_lab',variable],ROUTES['transform_numeric',variable]
                window.open_tool(direct)
                document=window.active_route
                window.open_tool(numeric)
                self.assertEqual(window.active_route,document)
                panel=window.pages[numeric].panel
                self.assertIs(window.pages[numeric].workspace,panel.workspace)
                self.assertIs(panel.canvas._signallab_plot_action_scope,panel.workspace.results.graph_launcher)
                self.assertEqual((panel.domain.currentData(),panel.operation.currentData()),(domain,'inverse'))
                self.assertFalse(panel.real.isVisible())
                self.assertTrue(panel.start.isVisible())
                window.show_tool_help(numeric)
                library=window.pages['menu','Biblioteca']
                self.assertEqual(library.guide_context.operation.key,'transform-invert')
                self.assertIn('Qué cargar en cada campo',library.text.toPlainText())
                self.assertIn('help-diagram-0',library.text.toHtml())

    def test_multirate_editors_preserve_units_and_validate_sources_and_clocks(self):
        from signallab_pc.multirate_panel import CascadeSourceDialog, StageModelDialog
        from signallab_pc.state_space import StateModel

        window = self.window()
        route = ROUTES['multirate_cascade', 0]
        window.open_tool(route)
        panel = window.pages[route].panel
        first, second = panel.rows[:2]
        panel.draw()
        panel.send_to_cas()
        first.describe_clock(None)
        with self.assertRaisesRegex(ValueError, 'requiere'):
            panel.load_example_form({})
        panel.define_source()
        self.assertFalse(panel.sources)
        model = StateModel([[.5]], [[1]], [[1]], [[0]], .1)
        key = window.project.add(model)
        with patch.object(window, 'choose_record', return_value=key):
            first.choose()
        self.assertEqual(first.key, key)
        with patch.object(StageModelDialog, 'exec', return_value=0):
            first.define()
        self.assertEqual(first.key, key)
        with patch.object(StageModelDialog, 'exec', side_effect=ValueError('matriz inválida')):
            first.define()
        self.assertEqual(first.key, key)
        first.input_units.setText('V')
        first.output_units.setText('A')
        first.initial.setText('4')

        def edit(dialog):
            dialog.matrices['A'].setText('bad')
            dialog.confirm()
            self.assertIsNone(dialog.result_model)
            dialog.matrices['A'].setText('.25')
            dialog.confirm()
            return dialog.result()

        with patch.object(StageModelDialog, 'exec', edit):
            first.define()
        self.assertIsNone(first.key)
        self.assertEqual(first.model.A[0, 0], .25)
        self.assertEqual([first.input_units.text(), first.output_units.text(), first.initial.text()],
                         ['V', 'A', '4'])
        second.set_model(StateModel([[0]], [[1]], [[1]], [[0]], np.sqrt(2)), None)
        second.describe_clock(first.model)
        self.assertIn('relación', second.clock_hint.text())
        with self.assertRaisesRegex(ValueError, 'relación'):
            second.bridge(first.model)
        second.set_model(model, key)
        panel.pop_stage()
        panel.calculate()
        self.assertFalse(panel.sources)

        def enter_samples(dialog):
            dialog.source.samples.setText('bad')
            dialog.confirm()
            self.assertIsNone(dialog.result_signal)
            dialog.source.samples.setText('1, 2, 3')
            dialog.confirm()
            return dialog.result()

        with patch.object(CascadeSourceDialog, 'exec', enter_samples):
            panel.define_source()
        source, identifier = panel.sources[0]
        self.assertIsNone(identifier)
        self.assertEqual(source.metadata['sample_rate_hz'], 10)
        self.assertEqual(source.metadata['amplitude_units'], 'V')
        key = window.project.add(source)
        with patch.object(window, 'choose_record', return_value=key):
            panel.choose_source()
        self.assertEqual(panel.sources[0][1], key)
        with patch.object(window, 'choose_record', return_value=key):
            panel.choose_run()
        self.assertEqual(panel.sources[0][1], key)

    def test_multirate_stage_limits_and_clock_checks_preserve_the_current_draft(self):
        from signallab_pc.multirate_panel import MAX_STAGES
        from signallab_pc.state_space import StateModel
        window=self.window()
        route=ROUTES['multirate_cascade',0]
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.pop_stage()
        self.assertEqual(len(panel.rows),2)
        with self.assertRaisesRegex(ValueError,'discreto'):
            panel.set_model(StateModel([[0]],[[1]],[[1]],[[0]]))
        first=StateModel([[0]],[[1]],[[1]],[[0]],.1)
        second=StateModel([[0]],[[1]],[[1]],[[0]],.15)
        panel.set_model(first)
        panel.set_model(second)
        self.assertEqual(str(panel.rows[1].clock_ratio(first)),'2/3')
        panel.rows[1].describe_clock(first)
        self.assertIn('2/3',panel.rows[1].clock_hint.text())
        with self.assertRaisesRegex(ValueError,'relación'):
            panel.rows[1].clock_ratio(StateModel([[0]],[[1]],[[1]],[[0]],np.sqrt(2)))
        for _ in range(MAX_STAGES):
            panel.append_stage()
        self.assertEqual(len(panel.rows),MAX_STAGES)
        self.assertFalse(panel.add_stage.isEnabled())
        panel.pop_stage()
        self.assertEqual(len(panel.rows),MAX_STAGES-1)
        self.assertTrue(panel.add_stage.isEnabled())
        before=panel.text()
        with patch.object(window,'choose_record',return_value=None):
            panel.choose_run()
        with self.assertRaisesRegex(ValueError,'informe'):
            panel.load_run(window.publish(Signal([1,2])))
        self.assertEqual(panel.text(),before)

    def test_multirate_figure_has_a_launcher_in_the_shared_result_bar(self):
        from signallab_pc.plot_actions import PlotLauncher
        from signallab_pc.state_space import StateModel

        window=self.window()
        window.show()
        route=ROUTES['multirate_cascade',0]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        surface=page.workspace.results
        sections=page.workspace.input_sections
        self.assertIsNone(sections.open_named_section('Señal de entrada'))
        for name in ('Primera etapa','Segunda etapa'):
            model=StateModel([[0]],[[1]],[[1]],[[0]],.1,name)
            panel.set_model(model,window.project.add(model))
        self.app.processEvents()
        self.assertIsNotNone(sections.open_named_section('Señal de entrada'))
        signal=Signal([1,2,3],metadata={'sample_rate_hz':10})
        panel.set_source(0,signal,window.project.add(signal))
        with patch.object(window,'_run_operation',side_effect=lambda _label,work,accept:accept(work())):
            panel.calculate()
        signal, key = panel.plot_choices.currentData()
        with patch('signallab_pc.cas_transfer.send_to_cas') as send:
            panel.send_to_cas()
            send.assert_called_once_with(window, key, value=signal)
        self.app.processEvents()
        launcher=surface.findChild(PlotLauncher)
        self.assertIs(launcher,surface.graph_launcher)
        self.assertTrue(launcher.isEnabled() and launcher.isVisible())
        with patch.object(launcher,'open_entry') as opened:
            launcher.open_default()
            self.assertIs(opened.call_args.args[0][0](),panel.canvas)
        report = next(window.project.get(row['id']) for row in window.project.headers('calculation')
                      if window.project.get(row['id']).get('kind') == 'multirate-cascade')
        before = panel.text()
        report['calculated_data']['models'] = []
        with self.assertRaisesRegex(ValueError, 'no coinciden'):
            panel.load_run(window.project.add(report))
        self.assertEqual(panel.text(), before)
        with self.assertRaisesRegex(ValueError, 'compatibles'):
            panel.load_example_form({'models': [], 'sources': [], 'plan': report['request']})
        self.assertEqual(panel.text(), before)

    def test_control_report_opens_its_current_figure_and_locus_hover_keeps_endpoints_clear(self):
        from types import SimpleNamespace
        from signallab_pc.probe_data import collect,PlanePointer

        window=self.window()
        window.show()
        route=ROUTES['system_analysis',0]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        with patch.object(window,'_run_operation',side_effect=lambda _label,work,accept:accept(work())):
            panel.calculate()
            panel.result_tabs.setCurrentIndex(panel.loop_study_index)
            control=panel.loop_study
            control.calculate()
        launcher=page.workspace.results.graph_launcher
        with patch.object(launcher,'open_entry') as opened:
            launcher.open_default()
            self.assertIs(opened.call_args.args[0][0](),control.canvas)
        axis=control.canvas.figure.axes[0]
        self.assertIsInstance(collect(control.canvas.figure)[0],PlanePointer)
        control.canvas.draw()
        probe=control.canvas._signallab_probe
        probe.enabled=True
        probe.read_position(axis,-0.37,0.42)
        self.assertEqual(probe.live[probe.live_key],(-0.37,0.42))
        probe.paint()
        marker = probe.markers[probe.live_key][0]
        self.assertTrue(marker.get_visible())
        self.assertEqual((marker.line.get_xdata()[0],marker.line.get_ydata()[0]),(-0.37,0.42))
        self.assertEqual(marker.line.get_markerfacecolor(),'none')
        vertical = probe.guides[axis][0]
        horizontal = probe.horizontal_guides[axis][0]
        self.assertTrue(vertical.get_visible() and horizontal.get_visible())
        self.assertEqual(tuple(vertical.line.get_xdata()),(-0.37,-0.37))
        self.assertEqual(tuple(horizontal.line.get_ydata()),(0.42,0.42))
        final = next(line for line in axis.lines if line.get_label() == 'K final')
        position = (final.get_xdata()[0], final.get_ydata()[0])
        probe.read_position(axis, *position)
        probe.paint()
        self.assertEqual(probe.live[probe.live_key][:2], position)
        self.assertEqual(marker.line.get_markerfacecolor(), 'none')
        self.assertGreater(marker.line.get_markersize(), final.get_markersize())
        probe.leave_axis(SimpleNamespace(inaxes=axis))
        self.assertEqual(probe.live,{})
        self.assertFalse(any(artist.get_visible() for artist in probe.artists))
        endpoints={line.get_label():line.get_marker() for line in axis.lines}
        self.assertEqual((endpoints['K inicial'],endpoints['K final']),('x','o'))

    def test_different_cursor_readings_open_the_corresponding_rows_without_losing_alignment(self):
        window=self.window()
        window.show()
        route=ROUTES['basic','generate']
        window.open_tool(route)
        view=window.pages[route].basic_result
        signal=Signal([1,2,8,4,9j],-2,name='Serie de medición')
        view.show_result(signal)
        view.table_view.set_signals([signal])
        table=view.table_view
        table.select_cell(2,1)
        table.show_in_figure()
        probe=view.canvas._signallab_probe
        trace=next(trace for trace in probe.traces if trace.sample_source and trace.sample_source[1]=='real')
        probe.focus(trace,-1,'a')
        probe.focus(trace,2,'b')
        rows=probe.available_value_rows(table)
        self.assertEqual({row[2] for row in rows}, {1,2,4})
        probe.copy_values()
        copied=self.app.clipboard().text().splitlines()
        self.assertGreaterEqual(len(copied),2)
        self.assertIn('A',copied[0])
        self.assertIn('B',copied[0])
        class DismissedMenu(QMenu):
            def exec(self, position):
                return None

        class CursorBMenu(QMenu):
            def exec(self, position):
                return next(item for item in self.actions() if item.text().startswith('Cursor B'))

        with patch('signallab_pc.plot_probe.QMenu',DismissedMenu):
            probe.open_values()
        self.assertEqual(table.table.currentIndex().row(),2)
        with patch('signallab_pc.plot_probe.QMenu',CursorBMenu):
            probe.open_values()
        self.assertEqual(table.table.currentIndex().row(),4)
        self.assertEqual(table.model.coordinate(4),2)
        self.assertEqual(probe.a[trace.key],(-1,2))
        self.assertEqual(probe.b[trace.key],(2,0))

    def test_library_dft_and_idft_preserve_phase_origin_and_input_navigation(self):
        window=self.window()
        window.show()
        source=Signal([2-1j,3j,-.5],-4,name='Medición',metadata={'sample_rate_hz':64})
        key=window.publish(source,operation='Registro instrumentado')
        window.focus_result(key)
        window.prepare_selected_reuse()
        next(action for action in window.reuse_actions if action.text().endswith('Transformada directa')).trigger()
        page=window.pages[ROUTES['basic','dft']]
        self.assertEqual(page.first.reference_id,key)
        self.assertIsNotNone(page.workspace.handoff)
        window.calculate_active()
        self.wait_for_calculation(window)
        record=window.project.headers('signal')[-1]
        self.assertEqual(record['parents'],[key])
        spectrum=window.project.get(record['id'])
        expected=[sum(x*np.exp(-1j*w*n) for n,x in zip(range(-4,-1),source.values))
                  for w in spectrum.axis]
        np.testing.assert_allclose(spectrum.values,expected,atol=1e-13)
        back=next(b for b in page.workspace.handoff.findChildren(QPushButton) if 'origen' in b.text())
        back.click()
        self.assertEqual(window.visible_records[window.project_list.currentRow()]['id'],key)
        window.focus_result(record['id'])
        window.prepare_selected_reuse()
        next(action for action in window.reuse_actions
             if action.text() == 'DFT inversa').trigger()
        inverse=window.pages[ROUTES['basic','idft']]
        self.assertEqual(inverse.first.reference_id,record['id'])
        window.calculate_active()
        self.wait_for_calculation(window)
        reconstructed=window.project.headers('signal')[-1]
        recovered=window.project.get(reconstructed['id'])
        self.assertEqual(reconstructed['parents'],[record['id']])
        self.assertEqual(recovered.origin,source.origin)
        self.assertEqual(recovered.metadata['sample_rate_hz'],64)
        np.testing.assert_allclose(recovered.values,source.values,atol=1e-13)

    def test_declining_two_input_handoff_preserves_library_selection_and_drafts(self):
        window=self.window()
        source=Signal([2+1j,5,7],-2,name='Registro')
        other=Signal([3,4],-1,name='Ventana')
        key=window.publish(source,operation='Registro')
        other_key=window.publish(other,operation='Ventana')
        route=ROUTES['signal_product',0]
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.second.set_source(other,other_key)
        window.focus_result(key)
        with patch.object(QInputDialog,'getItem',return_value=('',False)) as chooser:
            window.send_signal(source,key,route)
        self.assertTrue(chooser.called)
        self.assertEqual(window.visible_records[window.project_list.currentRow()]['id'],key)
        self.assertEqual(panel.second.reference_id,other_key)
        with patch.object(QInputDialog,'getItem',side_effect=lambda *args:(args[3][0],True)):
            window.send_signal(source,key,route)
        self.assertEqual(panel.first.reference_id,key)
        self.assertEqual(panel.second.reference_id,other_key)
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(panel.result.origin,-2)
        np.testing.assert_array_equal(panel.result.values,[0,15,28])
        parents=window.project.headers('signal')[-1]['parents']
        self.assertEqual(parents,[key,other_key])

    def test_two_system_handoff_retains_provenance_and_returns_the_cascade(self):
        window=self.window()
        r=ROUTES['interconnection',0]
        systems=[Transfer([1],[1,-.5],sample_period_s=.01),Transfer([3,1],[1],sample_period_s=.01)]
        keys=[window.publish(h,operation='Sistema ingresado') for h in systems]
        for index,h in enumerate(systems):
            window.focus_result(keys[index])
            with patch.object(QInputDialog,'getItem',side_effect=lambda *args:(args[3][index],True)):
                window.send_system(h,keys[index],r)
        page=window.pages[r]
        self.assertEqual(page.panel.parents,keys)
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertIsNotNone(page.panel.result)
        result=page.panel.result
        assert result is not None
        self.assertEqual(result.sample_period_s,.01)
        q=np.exp(-1j*np.array([0,.1,2.5,np.pi]))
        np.testing.assert_allclose(result.response([0,.1,2.5,np.pi]),(3+q)/(1-.5*q),atol=1e-14)

    def test_finite_z_fir_window_and_sample_editor_read_the_same_source(self):
        window=self.window()
        source=Signal([2+1j,3,4],-1,name='Entrada')
        key=window.publish(source,operation='Entrada inicial')
        for route in (ROUTES['transform_lab','z'],ROUTES['fir_window',0],ROUTES['signal_editor',0]):
            window.focus_result(key)
            window.send_signal(source,key,route)
            page=window.pages[route]
            self.assertEqual(window.current_operation,route)
            if route[1]=='transform_lab':
                field=page.panel.source
            elif route[1]=='fir_window':
                field=page.panel.h
            else:
                self.assertEqual(page.panel.parent_id,key)
                np.testing.assert_array_equal(page.panel.current.values,source.values)
                continue
            self.assertEqual(field.reference_id,key)
            self.assertEqual(field.read().origin,-1)
            np.testing.assert_array_equal(field.read().values,source.values)
        self.assertEqual(len(window.project.headers()),1)

    def test_frequency_filter_handoff_designs_a_causal_fir_and_wires_a_flow_block(self):
        window = self.window()
        ideal_route, fir_route = ROUTES['frequency_filter',0], ROUTES['fir_window',0]
        window.open_tool(ideal_route)
        ideal = window.pages[ideal_route].panel
        omega = -np.pi+2*np.pi*np.arange(256)/256
        value = Signal((np.abs(omega)<np.pi/2).astype(float),omega[0],2*np.pi/256,'rad/muestra',
                       'Pasabajos ideal','frequency',metadata={'operation':'frequency_filter'})
        key = window.publish(value,operation='Respuesta en frecuencia')
        ideal.receive_response(value,key)
        ideal.calculate()
        self.wait_for_calculation(window)
        self.assertFalse(ideal.fir_button.isHidden())
        ideal.fir_button.click()
        self.assertEqual(window.current_operation,fir_route)
        fir = window.pages[fir_route].panel
        self.assertEqual(fir.definition.currentData(),'frequency')
        self.assertEqual(fir.frequency_source.reference_id,ideal.result_keys[0])
        fir.length.setText('11')
        fir.calculate()
        self.wait_for_calculation(window)
        self.assertEqual((len(fir.system.b),fir.system.advance),(11,0))
        self.assertEqual(fir.result.delay,5)
        self.assertIn('De H(ω) al FIR',fir.report.toPlainText())
        fir.actions.prepare_reuse()
        action = next(item for item in fir.actions.reuse_menu.actions() if item.text()=='Aplicar en Flujos…')
        action.trigger()
        builder = window._workflow_builder
        self.addCleanup(builder.discard)
        step, = builder.draft.steps
        source, system = step['inputs']
        self.assertEqual(step['operation'],'exp_filter')
        self.assertIn(source,builder.draft.inputs)
        self.assertEqual(builder.draft.bindings[system],fir.actions.key)
        self.assertEqual(window.project.describe(fir.actions.key)['numerator_count'],11)

    def test_answer_reuse_in_cas_keeps_the_original_expression_id(self):
        from signallab_pc.cas_panel import CAS_ROUTE
        window=self.window()
        key=window.publish({'request':{'operation':'z_expression','expression':'n'},
                            'result':{'result':'z**2+1','evaluated':True,'output_variable':'z'}},
                           title='Expresión para reutilizar')
        window.focus_result(key)
        window.prepare_selected_reuse()
        action=next(a for a in window.reuse_actions if 'CAS' in a.text())
        action.trigger()
        # This handoff starts an instrumented, fresh Python CAS worker.
        self.wait_for_calculation(window, timeout_ms=12_000)
        self.assertEqual(window.current_operation,CAS_ROUTE)
        panel=window.pages[CAS_ROUTE]
        self.assertEqual(panel.entries[-1]['status'],'done')
        self.assertIn('z',panel.entries[-1]['answer']['expression'])
        self.assertEqual(window.project.headers()[-1]['parents'],[key])

    def test_marked_table_sample_can_navigate_to_figure_and_back(self):
        window=self.window()
        window.show()
        route=ROUTES['basic','generate']
        window.open_tool(route)
        page=window.pages[route]
        signal=Signal(np.arange(12)+1j*np.arange(12)*2,-5,name='Registro')
        key=window.publish(signal,operation='Muestras')
        view=page.basic_result
        view.show_result(signal)
        view.result_ids=[key]
        table=view.table_view
        table.set_signals((signal,))
        table.select_cell(8,2)
        table.update_plot_button()
        self.assertTrue(table.locate_plot.isEnabled())
        table.show_in_figure()
        canvas=view.canvas
        probe=canvas._signallab_probe
        self.assertTrue(probe.sample_points)
        self.assertEqual(probe.sample[2],8)
        self.assertEqual(probe.available_value_rows(table)[0][2],8)
        probe.open_values()
        self.assertEqual(table.model.offset+table.table.currentIndex().row(),8)
        self.assertIn('Desde el gráfico',table.coordinate_note.text())
        self.assertFalse(canvas._signallab_window.isVisible())

    def test_saved_record_views_preserve_typed_data_without_recalculation(self):
        from signallab_pc.state_space import StateModel
        window=self.window()
        values=[Signal([3,4j],-1,name='xs'),Transfer([1],[1,-.3],name='Filtro'),
                StateModel([[-2]],[[1]],[[3]],[[0]],name='Modelo'),
                {'report':'Magnitud física: 2 rad/s'}]
        ids=[window.publish(value, title=f'Registro {i}',operation='Evaluación original')
             for i,value in enumerate(values)]
        for key in ids:
            window.focus_result(key)
            window.open_selected_signal()
            self.assertEqual(window.stack.currentWidget(),window.pages[('saved_signal_view',key)])
            self.assertIn('conservado',window.stack.currentWidget().layout().itemAt(0).widget().text().lower())
            self.assertEqual(len(window.project.headers()),len(ids))
