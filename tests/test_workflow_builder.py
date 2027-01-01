import cmath
from copy import deepcopy
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import numpy as np

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLabel, QLineEdit, QPushButton, QWidget
from PySide6.QtCore import QRect

from signallab_pc import session
from signallab_pc.input_files import read_json
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.workflow_application import MAX_DOCUMENT_BYTES, WorkflowDefinition, _ARITY, _parameters, workflow_definition
from signallab_pc.workflow_builder import WorkflowBuilder, _OperationPicker
from signallab_pc.workflow_examples import RF_STUDY, definition as example_definition, sections
from signallab_pc.workflow_draft import definition_text
from signallab_pc.workflow_fields import FIELDS, initial, parameter_help_keys, parameter_names
from signallab_pc.workflow_operation_catalog import CATALOG, GUIDE_ROUTES
from signallab_pc.workflow_parameter_editor import parameter_editor
from signallab_pc.library_catalog import sections as library_sections
from signallab_pc.workspaces import ROUTES


class WorkflowBuilderTests(unittest.TestCase):
    def test_builder_recovers_unreadable_settings_without_losing_links_or_the_edited_draft(self):
        from PySide6.QtWidgets import QPushButton

        self.inputs()
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Recuperación')
        editor.add_input()
        editor.assign('entrada_1', self.record)
        editor.insert_operation('dft')
        editor.connect_blocks('entrada_1', 'dft_1', 0)
        stage = editor.draft.steps[0]
        settings = deepcopy(stage['parameters'])
        with patch('signallab_pc.workflow_builder.parameter_editor', side_effect=ValueError('Campo inválido')):
            editor.mount_stage(0)
        self.assertIn('Campo inválido', editor.status.text())
        reset = next(button for button in editor.stage_detail.findChildren(QPushButton)
                     if button.text() == 'Restablecer parámetros')
        reset.click()
        self.assertEqual(stage['parameters'], settings)
        self.assertEqual(stage['inputs'], ['entrada_1'])
        self.assertEqual(editor.draft.bindings['entrada_1'], self.record)
        editor.focus_block('ausente')
        editor.choose_inlet_record('ausente', 0)
        editor.connect_blocks('entrada_1', 'ausente', 0)
        with patch.object(editor.draft, 'duplicate', side_effect=ValueError('Límite alcanzado')):
            editor.duplicate_stage_at_selection()
        self.assertIn('Límite alcanzado', editor.status.text())
        self.assertEqual(len(editor.draft.steps), 1)
        editor.draft.bindings['entrada_1'] = 'missing'
        self.assertEqual(editor.source_description('entrada_1'), 'Registro ausente')
        editor.draft.bindings['entrada_1'] = self.record
        self.assertIsNotNone(editor.validate())

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def inputs(self):
        def record(values, name, domain='discrete'):
            return self.project.add(Signal(values, -3, name=name, domain=domain, metadata=self.metadata))

        self.metadata = {'sample_rate_hz': 32., 'amplitude_units': 'V', 'time_start_s': .25}
        self.signal = [2 + 1j, -3j, 4, -1, 2j]
        self.record = record(self.signal, 'Muestras')
        self.continuous = record([1, 2], 'Continuo', 'continuous')

    def setUp(self):
        self.project = Project()
        self.host = QWidget()
        self.host.project = self.project
        self.host._workers = []
        self.editor = None

    def tearDown(self):
        if self.editor is not None:
            self.editor.discard()
        self.host.deleteLater()
        self.app.processEvents()

    def test_irregular_record_is_inspectable_but_cannot_drive_a_live_output(self):
        from PySide6.QtWidgets import QMenu, QVBoxLayout
        from signallab_pc.workflow_desktop import add_workflow_actions
        self.inputs()
        self.editor = WorkflowBuilder(self.host)
        irregular = self.project.add(Signal([1,2,3],metadata={'sample_rate_hz':16.,
            'irregular_time_grid':True,'observation_times_s':[0.,.07,.12]}))
        for key, playable in [(irregular,False),(self.record,True),(self.continuous,False)]:
            row = QWidget(self.host)
            self.editor.add_result_row(QVBoxLayout(row),key,'Registro')
            labels = [button.text() for button in row.findChildren(QPushButton)]
            self.assertIn('Abrir resultado',labels)
            self.assertEqual('Reproducir en vivo' in labels,playable)
            self.assertEqual(any('Transmitir resultado' in label for label in labels),playable)
            menu = QMenu(self.host)
            group, = add_workflow_actions(menu,self.host,key)
            actions = [action.text() for action in group.menu().actions()]
            self.assertIn('Añadir como entrada',actions)
            self.assertEqual('Reproducir en vivo' in actions,playable)
        before = deepcopy(self.editor.draft.document)
        self.editor.add_project_record(irregular,replay=True)
        self.assertEqual(self.editor.draft.document,before)
        self.assertIn('uniforme',self.editor.status.text())
        self.editor.play_run_record(irregular)
        self.assertIn('uniforme',self.editor.status.text())

    def test_constructor_stays_inside_normal_and_small_monitor_work_areas(self):
        self.editor = WorkflowBuilder(self.host)
        self.editor.show()
        self.app.processEvents()
        scroll = self.editor.layout().itemAt(0).widget()
        for area in (QRect(0, 0, 1366, 720), QRect(-620, 0, 620, 350)):
            with self.subTest(area=area.getRect()):
                self.editor.resize(1280,820)
                self.editor.move(875,360)
                with patch.object(self.editor,'screen',return_value=SimpleNamespace(availableGeometry=lambda:area)):
                    self.editor._fit_to_screen()
                self.assertTrue(area.contains(self.editor.frameGeometry()), self.editor.frameGeometry())
                self.editor.insert_operation('exp_filter')
                self.editor.validate_diagram()
                self.app.processEvents()
                for value in (0, scroll.verticalScrollBar().maximum()):
                    scroll.verticalScrollBar().setValue(value)
                    for control in (self.editor.status, self.editor.jump_issue, self.editor.execute):
                        position = control.mapTo(self.editor, control.rect().center())
                        self.assertTrue(self.editor.rect().contains(position))
                        self.assertFalse(scroll.geometry().contains(position))

    def test_minimized_constructor_is_restored_with_its_draft(self):
        from PySide6.QtCore import Qt
        from signallab_pc.workflow_desktop import open_workflow_builder

        self.editor = open_workflow_builder(self.host)
        self.assertTrue(self.editor.windowFlags() & Qt.WindowType.WindowMinimizeButtonHint)
        self.assertTrue(self.editor.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint)
        self.editor.title.setText('Borrador de prueba')
        self.editor.add_input()
        self.editor.showMaximized()
        self.app.processEvents()
        self.assertTrue(self.editor.isMaximized())
        self.editor.showMinimized()
        self.app.processEvents()
        self.assertTrue(self.editor.isMinimized())
        self.assertIs(open_workflow_builder(self.host),self.editor)
        self.assertFalse(self.editor.isMinimized())
        self.assertTrue(self.editor.isMaximized())
        self.assertEqual(self.editor.title.text(),'Borrador de prueba')
        self.assertEqual(self.editor.selection_name(),'entrada_1')

    def test_both_remove_controls_delete_inputs_and_steps_from_the_diagram(self):
        self.inputs()
        for kind in ('input','step'):
            for location in ('toolbar','inspector'):
                with self.subTest(kind=kind,location=location):
                    editor = self.editor = WorkflowBuilder(self.host)
                    editor.add_project_record(self.record,replay=True)
                    editor.insert_operation('dft')
                    editor.connect_blocks('entrada_1','dft_1',0)
                    editor.insert_operation('idft')
                    editor.connect_blocks('dft_1','idft_1',0)
                    selected,caption,dependent = (('entrada_1','Quitar entrada','dft_1') if kind=='input'
                                                  else ('dft_1','Quitar bloque','idft_1'))
                    editor.canvas.scene().clearSelection()
                    editor.canvas.nodes[selected].setSelected(True)
                    self.assertEqual(editor.selection_name(),selected)
                    self.assertTrue(editor.remove.isEnabled())
                    inspector = editor.stage_detail.widget()
                    secondary = next(button for button in inspector.findChildren(QPushButton) if button.text()==caption)
                    (editor.remove if location=='toolbar' else secondary).click()
                    self.assertNotIn(selected,editor.canvas.nodes)
                    self.assertEqual(editor.draft.steps[editor.stage_index_for(dependent)]['inputs'],[''])
                    if kind == 'input':
                        self.assertNotIn(selected,editor.draft.bindings)
                        self.assertIsNone(editor.live_source)
                    else:
                        self.assertNotIn(selected,editor.draft.outputs)
                    editor.discard()
                    self.editor = None

    def test_catalog_controls_cover_every_operation_and_preserve_existing_documents(self):
        from signallab_pc.workflow_help import settings_help

        self.assertEqual(CATALOG.keys(), _ARITY.keys())
        self.assertEqual(FIELDS.keys(), _ARITY.keys())
        self.assertEqual(GUIDE_ROUTES.keys(), _ARITY.keys())
        guide_routes = {article['route'] for article in library_sections() if article['route'] is not None}
        self.assertTrue(all(ROUTES[key] in guide_routes for key in GUIDE_ROUTES.values() if key is not None))
        for operation, spec in FIELDS.items():
            sources = tuple(f'in_{index}' for index in range(min(_ARITY[operation])))
            with self.subTest(operation=operation):
                guidance = settings_help()[operation]
                labels = {}
                for path, label in parameter_names(spec):
                    key = next((key for key in parameter_help_keys(path) if key in guidance), None)
                    self.assertIsNotNone(key, (operation, path))
                    labels[key] = label
                self.assertEqual(labels, {key: label for key,(label,_) in guidance.items()})
                expected = _parameters(operation, sources, initial(spec))
                widget, read = parameter_editor(spec, expected, guidance=guidance)
                self.assertEqual(_parameters(operation, sources, read()), expected)
                widget.deleteLater()
        left = Path(__file__).resolve().parents[1] / 'docs' / 'engineering' / 'phase_09' / 'examples'
        studies = [example_definition(example['study']) for example in sections()]
        studies.extend(WorkflowDefinition(read_json(left / (name + '.json')))
                       for name in ('dft-roundtrip', 'filter-analysis', 'embedded-filter', 'state-feedback'))
        for study in studies:
            for step in study.steps:
                with self.subTest(study=study.title, stage=step.label):
                    widget, read = parameter_editor(FIELDS[step.operation], step.options,
                                                    guidance=settings_help()[step.operation])
                    self.assertEqual(read(), step.options)
                    widget.deleteLater()

    def test_live_generator_help_follows_the_waveform_without_changing_settings(self):
        from signallab_pc.workflow_help import settings_help

        spec = FIELDS['stream_generate']
        widget, read = parameter_editor(spec, initial(spec), guidance=settings_help()['stream_generate'])
        self.addCleanup(widget.deleteLater)
        mode = next(combo for combo in widget.findChildren(QComboBox) if combo.property('workflowHelpKey') == 'kind')
        tone = next(control for control in widget.findChildren(QLineEdit)
                    if control.property('workflowHelpKey') == 'kind=tone.amplitude')
        self.assertIn('Pico', tone.toolTip())
        mode.setCurrentIndex(mode.findData('noise'))
        noise = next(control for control in widget.findChildren(QLineEdit)
                     if control.property('workflowHelpKey') == 'kind=noise.amplitude')
        self.assertIn('Valor eficaz', noise.toolTip())
        self.assertEqual(read()['kind'], 'noise')
        self.assertEqual(read()['amplitude'], 1.)

    def test_live_setup_releases_dialog_and_figures_after_failure_and_retry(self):
        from PySide6.QtCore import QCoreApplication,QEvent
        from PySide6.QtWidgets import QDialog
        from shiboken6 import isValid
        from signallab_pc.sdr_panel import SdrPanel
        from signallab_pc.workflow_desktop import open_live_workflow
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_live_filter_example()
        plan=editor.prepare_live_plan()
        draft=deepcopy(editor.draft.document)
        baseline=len(editor.findChildren(QDialog))
        retired=[]
        def remember(panel):
            retired.extend([panel.parentWidget(),panel,panel.sdr_view,panel.sdr_view.canvas,
                            panel.sdr_view.representation])
        def fail(panel,kind,settings):
            remember(panel)
            raise ValueError('Ajuste inválido')
        def close_after_start(panel):
            remember(panel)
            panel.parentWidget().reject()
        def drain():
            QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
            self.app.processEvents()
            self.assertEqual(len(editor.findChildren(QDialog)),baseline)
            self.assertFalse(any(isValid(widget) for widget in retired))
        with patch('signallab_pc.workflow_live_source.apply_rx_settings',fail), \
             patch.object(SdrPanel,'calculate') as start:
            for _ in range(3):
                open_live_workflow(editor,plan)
                self.assertIn('Ajuste inválido',editor.status.text())
                drain()
            start.assert_not_called()
        with patch.object(SdrPanel,'calculate',close_after_start):
            open_live_workflow(editor,plan)
            drain()
        self.assertEqual(len(retired),20)
        self.assertEqual(editor.draft.document,draft)
        self.assertFalse(self.host._workers)
        self.assertFalse(self.project.headers())

    def test_live_view_closed_before_first_event_does_not_start_a_worker(self):
        from PySide6.QtCore import QCoreApplication,QEvent
        from PySide6.QtWidgets import QDialog
        from signallab_pc.sdr_panel import SdrPanel
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_live_example()
        with patch.object(QDialog,'exec',return_value=QDialog.DialogCode.Rejected), \
             patch.object(SdrPanel,'calculate') as start:
            editor.run_live()
            self.app.processEvents()
            QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
            start.assert_not_called()
        self.assertFalse(self.host._workers)

    def test_replay_explains_the_required_record_before_enabling_execution(self):
        from PySide6.QtWidgets import QDialogButtonBox
        from signallab_pc.workflow_desktop import _choose_inputs

        definition = WorkflowDefinition({
            'schema': 1, 'title': 'Espectro', 'inputs': ['x'],
            'steps': [dict(id='spectrum', operation='dft', inputs=['x'], parameters={})],
            'outputs': ['spectrum'],
        })

        def inspect_dialog(dialog):
            warning = dialog.findChild(QLabel, 'workflowFieldIssue')
            self.assertIn(CATALOG['dft'].input_name(0), warning.text())
            self.assertIn('Guardá un resultado', warning.text())
            buttons = dialog.findChild(QDialogButtonBox)
            self.assertFalse(buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled())
            return 0

        with patch('PySide6.QtWidgets.QDialog.exec', new=inspect_dialog):
            self.assertIsNone(_choose_inputs(self.host, definition, {}))

    def test_warnings_identify_each_port_and_clear_after_reconnection(self):
        from signallab_pc.filters import Transfer
        from signallab_pc.numeric_input import field_label
        from signallab_pc.theme_tokens import COLORS

        self.inputs()
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Filtro y espectro')
        editor.insert_operation('exp_filter')
        editor.insert_operation('dft')
        self.assertIsNone(editor.validate())
        self.assertTrue(editor.status.property('workflowIssue'))
        self.assertIn('2 avisos', editor.issue_count.text())
        self.assertIn('Registro con Fs', editor.status.text())
        self.assertIn('Sistema digital causal', editor.status.text())
        self.assertIn('Arrastrá', editor.status.text())
        for name in ('exp_filter_1', 'dft_1', 'exp_filter_1'):
            editor.jump_issue.click()
            self.assertEqual(editor.selection_name(), name)
            self.assertIn(name, editor.status.text())
            block = editor.canvas.nodes[name]
            self.assertTrue(block.warning.isVisible())
            self.assertEqual(block.pen().color().name(), COLORS['amber'])
            self.assertTrue(all(port.brush().color().name() == COLORS['amber'] for port in block.inputs))
            inlets = [control for control in editor.stage_detail.findChildren(QComboBox)
                      if str(control.property('workflowRowKey')).startswith('inlet:')]
            self.assertEqual(len(inlets), len(block.inputs))
            for control in inlets:
                label = field_label(control)
                self.assertTrue(control.property('inputError'))
                self.assertTrue(label.property('inputError'))
        editor.add_input()
        editor.assign('entrada_1', self.record)
        editor.add_input()
        editor.connect_blocks('entrada_1', 'exp_filter_1', 0)
        editor.connect_blocks('entrada_2', 'exp_filter_1', 1)
        editor.connect_blocks('exp_filter_1', 'dft_1', 0)
        editor.validate_diagram()
        self.assertEqual(editor.issue_block, 'entrada_2')
        self.assertIn('Sistema digital causal', editor.status.text())
        editor.assign('entrada_2', self.project.add(Transfer([.5, .5], [1], sample_period_s=1/32)))
        self.assertIsNotNone(editor.validate())
        self.assertFalse(editor.status.property('workflowIssue'))
        self.assertTrue(editor.issue_count.isHidden())
        self.assertTrue(editor.jump_issue.isHidden())
        self.assertFalse(any(node.warning.isVisible() for node in editor.canvas.nodes.values()))
        self.assertEqual(editor.canvas.nodes['exp_filter_1'].inputs[0].pen().color().name(), COLORS['green'])

    def test_disconnected_receiver_never_silently_bypasses_the_mix(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_live_example()
        editor.connect_blocks('', 'mezcla', 0)
        editor.validate_diagram()
        self.assertEqual(editor.issue_block,'mezcla')
        self.assertTrue(editor.canvas.nodes['mezcla'].issue)
        self.assertIn('falta conectar',editor.live_path.text())
        self.assertEqual(editor.live_output.currentText(),'mezcla')
        with patch('signallab_pc.workflow_desktop.open_live_workflow') as opened:
            editor.run_live()
            opened.assert_not_called()
            editor.jump_issue.click()
            self.assertIs(editor.tabs.currentWidget(),editor.stage_page)
            self.assertEqual(editor.selection_name(),'mezcla')
            editor.connect_blocks('sdr','mezcla',0)
            editor.validate_diagram()
            self.assertFalse(editor.issue_block)
            self.assertFalse(editor.canvas.nodes['mezcla'].issue)
            editor.run_live()
            self.assertEqual(opened.call_args.args[1].output,'mezcla')
        editor.remove_selection()
        editor.validate_diagram()
        direct=editor.prepare_live_plan()
        self.assertEqual((direct.input,direct.output),('sdr','sdr'))
        self.assertFalse(direct.stages)

    def test_monitor_routes_validate_upstream_and_ignore_unrelated_drafts(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_live_filter_example()
        editor.insert_operation('signal_sum')
        editor.validate_diagram()
        self.assertFalse(editor.issue_block)
        for block,port,source in [('filtrado',0,'tono'),('filtrado',1,'h'),
                                  ('tiempo_salida',0,'filtrado')]:
            with self.subTest(block=block,port=port):
                editor.connect_blocks('',block,port)
                editor.validate_diagram()
                self.assertEqual(editor.issue_block,block)
                self.assertIn(block,editor.status.text())
                with self.assertRaisesRegex(ValueError,'falta conectar'):
                    editor.prepare_live_plan()
                editor.connect_blocks(source,block,port)
                editor.validate_diagram()
                self.assertFalse(editor.issue_block)
                self.assertEqual(len(editor.prepare_live_plan().monitors),3)
        self.assertFalse(self.project.headers())

    def test_live_frequency_monitor_accepts_the_dft_and_preserves_its_plan(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_live_example()
        editor.insert_operation('dft')
        dft = editor.selection_name()
        editor.connect_blocks('mezcla',dft,0)
        editor.insert_operation('scope_frequency')
        monitor = editor.selection_name()
        editor.connect_blocks(dft,monitor,0)
        editor.validate_diagram()
        self.assertFalse(editor.issue_block,editor.status.text())
        plan=editor.prepare_live_plan()
        self.assertEqual(plan.output,monitor)
        self.assertEqual(plan.monitors[0].source,'mezcla')
        self.assertEqual(plan.monitors[0].view,'dft')

    def test_disconnect_on_selected_branch_does_not_switch_to_healthy_sibling(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_live_example()
        editor.focus_block('mezcla')
        editor.duplicate_stage_at_selection()
        sibling=editor.selection_name()
        editor.refresh_live_inputs()
        self.assertEqual(editor.live_output.currentText(),sibling)
        editor.live_output.setCurrentText('mezcla')
        editor.connect_blocks('','mezcla',0)
        editor.validate_diagram()
        self.assertEqual(editor.issue_block,'mezcla')
        self.assertEqual(editor.live_output.currentText(),'mezcla')
        editor.remove_selection()
        self.assertEqual(editor.prepare_live_plan().output,sibling)
        self.assertFalse(editor.issue_block)

    def test_missing_filter_assignment_targets_the_inlet_and_recovers(self):
        from signallab_pc.filters import Transfer
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_live_filter_example()
        inlet = editor.add_input()
        editor.connect_blocks(inlet,'filtrado',1)
        editor.validate_diagram()
        self.assertEqual(editor.issue_block,inlet)
        self.assertIn('Asigná',editor.status.text())
        key=self.project.add(Transfer([.25,.5,.25],[1],sample_period_s=1/48000))
        editor.assign(inlet,key)
        editor.validate_diagram()
        self.assertFalse(editor.issue_block)
        self.assertEqual(len(editor.prepare_live_plan().monitors),3)

    def test_live_sdr_example_opens_a_stream_plan_without_a_project_record(self):
        self.editor = WorkflowBuilder(self.host)
        self.editor.open_live_example()
        self.assertIs(self.editor.tabs.currentWidget(),self.editor.live_page)
        self.assertEqual(self.editor.live_path.text(),'SDR virtual · ruido I/Q (sdr) → mezcla → Monitor')
        with patch('signallab_pc.workflow_desktop.open_live_workflow') as opened:
            self.editor.execute.click()
        opened.assert_called_once()
        _, plan = opened.call_args.args
        self.assertEqual((plan.input,plan.output),('sdr','mezcla'))
        self.assertEqual(plan.stages[0][-1].rate_plan.down,2)
        self.assertFalse(self.project.headers())

    def test_renaming_live_input_preserves_source_binding_and_connections_until_removal(self):
        self.editor=editor=WorkflowBuilder(self.host)
        editor.open_live_example()
        editor.select_canvas_block('sdr')
        editor.set_live_source('sdr','network',refresh=False)
        before=editor.canvas.positions()['sdr']
        with patch('signallab_pc.workflow_builder.QInputDialog.getText',return_value=('',False)):
            editor._edit_input('sdr')
        self.assertEqual(editor.live_source,('sdr','network'))
        with patch('signallab_pc.workflow_builder.QInputDialog.getText',return_value=('antena',True)):
            editor._edit_input('sdr')
        self.assertEqual(editor.live_source,('antena','network'))
        self.assertEqual(editor.selection_name(),'antena')
        self.assertEqual(editor.canvas.positions()['antena'],before)
        self.assertIn('antena',editor.draft.inputs)
        self.assertNotIn('sdr',editor.draft.inputs)
        self.assertTrue(any('antena' in row['inputs'] for row in editor.draft.steps))
        editor._edit_input('antena',remove=True)
        self.assertIsNone(editor.live_source)
        self.assertNotIn('antena',editor.canvas.nodes)
        self.assertTrue(any('' in row['inputs'] for row in editor.draft.steps))
        self.assertEqual(editor.execute.text(),'Ejecutar flujo')
        self.assertFalse(self.project.headers())

    def test_invalid_output_or_removed_binding_cannot_leave_a_stale_live_source(self):
        self.inputs()
        self.editor=editor=WorkflowBuilder(self.host)
        editor.add_project_record(self.record,replay=True)
        editor.insert_operation('dft')
        editor.connect_blocks('entrada_1','dft_1',0)
        editor.set_live_source('entrada_1','record',refresh=False)
        self.assertEqual(editor.draft.bindings['entrada_1'],self.record)
        editor.assign('entrada_1',None)
        self.assertNotIn('entrada_1',editor.draft.bindings)
        editor.set_live_source('entrada_1',None,refresh=False)
        self.assertIsNone(editor.live_source)
        self.assertEqual(editor.execute.text(),'Ejecutar flujo')
        editor.set_output('entrada_1',True)
        self.assertNotIn('entrada_1',editor.draft.outputs)
        editor.set_output('dft_1',False)
        self.assertEqual(editor.draft.outputs,[])
        editor.set_output('dft_1',True)
        self.assertEqual(editor.draft.outputs,['dft_1'])
        self.assertEqual(editor.draft.steps[0]['inputs'],['entrada_1'])
        self.assertEqual(self.project.active_count(),2)

    def test_sdr_is_assigned_from_an_input_and_used_by_the_selected_output(self):
        self.editor = WorkflowBuilder(self.host)
        self.editor.open_live_example()
        self.editor.tabs.setCurrentWidget(self.editor.inputs_page)
        source = next(widget for widget in self.editor.inputs_page.findChildren(QComboBox)
                      if widget.accessibleName()=='Fuente para sdr')
        source.setCurrentIndex(source.findData('network'))
        self.app.processEvents()
        self.editor.tabs.setCurrentWidget(self.editor.live_page)
        self.assertEqual(self.editor.live_source,('sdr','network'))
        self.assertEqual(self.editor.live_path.text(),'SDR por red (sdr) → mezcla → Monitor')
        with patch('signallab_pc.workflow_desktop.open_live_workflow') as opened:
            self.editor.execute.click()
        self.assertEqual(opened.call_args.args[1].input,'sdr')
        self.assertFalse(self.project.headers())

    def test_connector_hover_and_rx_fields_live_in_the_input_block(self):
        from PySide6.QtCore import Qt
        from signallab_pc.workflow_live_source import RxBlockEditor
        self.editor=WorkflowBuilder(self.host)
        self.editor.open_live_example()
        self.editor.tabs.setCurrentWidget(self.editor.stage_page)
        self.editor.select_canvas_block('sdr')
        port=self.editor.canvas.nodes['sdr'].output
        self.assertEqual(port.cursor().shape(),Qt.CursorShape.CrossCursor)
        settings=self.editor.stage_detail.widget().findChild(RxBlockEditor)
        self.assertIsNotNone(settings)
        settings.widgets['rate'].setText('96000')
        self.editor.insert_operation('dft')
        name=self.editor.selection_name()
        self.editor.connect_blocks('mezcla',name,0)
        self.editor.select_canvas_block('sdr')
        self.assertEqual(self.editor.live_settings['rate'],'96000')
        with patch('signallab_pc.workflow_desktop.open_live_workflow') as opened:
            self.editor.run_live()
        self.assertEqual(opened.call_args.args[1].analysis.operation,'dft')
        self.assertEqual(opened.call_args.args[1].output,name)

    def test_clocked_result_enters_the_same_diagram_as_a_playback_source(self):
        self.inputs()
        self.editor=WorkflowBuilder(self.host)
        self.editor.add_project_record(self.record,replay=True)
        self.assertEqual(self.editor.live_source,('entrada_1','record'))
        self.assertEqual(self.editor.draft.bindings['entrada_1'],self.record)
        self.editor.insert_operation('exp_convert')
        stage=self.editor.selection_name()
        self.editor.connect_blocks('entrada_1',stage,0)
        with patch('signallab_pc.workflow_desktop.open_live_workflow') as opened:
            self.editor.run_live()
        self.assertEqual(opened.call_args.args[1].output,stage)

    def test_studio_undo_restores_broken_links_and_deletions_without_reexecuting(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.show()
        editor.title.setText('Señal y espectro')
        editor.insert_operation('exp_generate')
        editor.insert_operation('dft')
        editor.connect_blocks('exp_generate_1', 'dft_1', 0)
        original = editor.draft.definition().document()
        editor.connect_blocks('', 'dft_1', 0)
        self.assertEqual(editor.draft.steps[1]['inputs'], [''])
        editor.undo_diagram()
        self.assertEqual(editor.draft.definition().document(), original)
        editor.redo_diagram()
        self.assertEqual(editor.draft.steps[1]['inputs'], [''])
        editor.undo_diagram()
        editor.remove.click()
        self.assertEqual(len(editor.draft.steps), 1)
        editor.undo_diagram()
        self.assertEqual(editor.draft.definition().document(), original)
        self.assertFalse(self.project.headers())
        editor.connect_blocks('', 'dft_1', 0)
        self.assertFalse(editor.history.redo)

    def test_studio_layout_and_copied_branches_preserve_the_original_connections(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.show()
        editor.insert_operation('exp_generate')
        editor.insert_operation('dft')
        editor.connect_blocks('exp_generate_1', 'dft_1', 0)
        editor.insert_operation('idft')
        editor.connect_blocks('dft_1', 'idft_1', 0)
        canvas = editor.canvas
        canvas.toggle_grid(False)
        canvas.toggle_overview(True)
        self.app.processEvents()
        self.assertFalse(canvas.grid_enabled)
        self.assertTrue(canvas.overview_enabled)
        original = deepcopy(editor.draft.document)
        initial = canvas.positions()
        for node in canvas.nodes.values():
            node.setSelected(True)
            self.assertEqual(node.heading.toPlainText(), node.title)
            self.assertEqual(len(node.labels), len(node.inputs)+2)
        canvas.arrange()
        arranged = canvas.positions()
        self.assertEqual(len({p.x() for p in arranged.values()}), 3)
        canvas.undo_layout()
        self.assertEqual(canvas.positions(), initial)
        canvas.redo_layout()
        self.assertEqual(canvas.positions(), arranged)
        self.assertEqual(editor.draft.document, original)
        editor.copy_steps()
        editor.paste_steps()
        self.assertEqual(editor.draft.steps[:3], original['steps'])
        self.assertEqual(editor.draft.steps[4]['inputs'], ['exp_generate_2'])
        self.assertEqual(editor.draft.steps[5]['inputs'], ['dft_2'])
        self.assertEqual(len(canvas.scene().selectedItems()), 3)

    def test_canvas_ports_reorder_dependencies_and_reject_a_cycle_atomically(self):
        from PySide6.QtCore import QPointF

        self.inputs()
        self.editor=WorkflowBuilder(self.host)
        self.editor.title.setText('Dos salidas de Fourier')
        self.editor.add_input()
        self.editor.assign('entrada_1',self.record)
        self.editor.insert_operation('idft',QPointF(720,90))
        self.editor.insert_operation('dft',QPointF(420,90))
        canvas=self.editor.canvas
        canvas.connectPorts.emit('entrada_1','dft_1',0)
        canvas.connectPorts.emit('dft_1','idft_1',0)
        self.assertEqual([step['id'] for step in self.editor.draft.steps],['dft_1','idft_1'])
        self.assertEqual(canvas.nodes['idft_1'].pos(),QPointF(610,65))
        saved=deepcopy(self.editor.draft.document)
        canvas.connectPorts.emit('idft_1','dft_1',0)
        self.assertEqual(self.editor.draft.document,saved)
        self.assertIn('ciclo',self.editor.status.text())
        canvas.removeConnection.emit('idft_1',0)
        self.assertEqual(self.editor.draft.steps[-1]['inputs'],[''])
        self.assertIn('entrada_1',canvas.nodes)

    def test_filter_from_the_project_wires_to_the_selected_live_branch(self):
        from signallab_pc.filters import Transfer

        key = self.project.add(Transfer([.25,.5,.25],[1],sample_period_s=1/24000))
        self.editor = WorkflowBuilder(self.host)
        self.editor.open_live_example()
        self.editor.focus_block('mezcla')
        before = self.project.document()
        self.editor.add_operation_record(key, 'exp_filter', 1, 2, initial(FIELDS['exp_filter']))
        stage = self.editor.draft.steps[-1]
        self.assertEqual(stage['operation'],'exp_filter')
        self.assertEqual(stage['inputs'][0],'mezcla')
        self.assertEqual(self.editor.draft.bindings[stage['inputs'][1]],key)
        self.assertEqual(self.editor.live_output.currentText(),stage['id'])
        self.assertEqual(self.editor.prepare_live_plan().output,stage['id'])
        self.assertEqual(self.project.document(),before)

    def test_block_inlet_loads_only_compatible_project_results_and_can_replace_them(self):
        from PySide6.QtWidgets import QDialog
        from signallab_pc.filters import Transfer
        from signallab_pc.project_picker import ProjectPicker

        self.inputs()
        matching = self.project.add(Transfer([.5,.5],[1],sample_period_s=1/32))
        incompatible_clock = self.project.add(Transfer([1],[1],sample_period_s=1/64))
        self.project.add(Transfer([1],[1,1],domain='analog'))
        self.editor = WorkflowBuilder(self.host)
        self.editor.add_project_record(self.record)
        self.editor.insert_operation('exp_filter')

        def without_clock(dialog):
            self.assertEqual({item['id'] for item in dialog.records}, {matching, incompatible_clock})
            return QDialog.DialogCode.Rejected

        with patch.object(ProjectPicker, 'exec', without_clock):
            self.choose('Sistema digital causal', 'project:choose')
        self.editor.connect_blocks('entrada_1','exp_filter_1',0)

        def select(dialog):
            self.assertEqual({item['id'] for item in dialog.records}, {matching})
            dialog.selected_id = matching
            return QDialog.DialogCode.Accepted

        with patch.object(ProjectPicker, 'exec', select):
            self.choose('Sistema digital causal', 'project:choose')
        row = self.editor.draft.steps[0]
        period_input = row['inputs'][1]
        self.assertEqual(self.editor.draft.bindings[period_input],matching)
        before = self.editor.draft.document.copy(), self.editor.draft.bindings.copy()
        self.editor.bind_inlet_record(incompatible_clock, 'exp_filter_1', 1)
        self.assertEqual((self.editor.draft.document, self.editor.draft.bindings), before)
        self.assertTrue(self.editor.canvas.nodes['exp_filter_1'].issue)
        self.assertEqual(len(self.editor.draft.inputs),2)

        unity = self.project.add(Transfer([1],[1],sample_period_s=1/32))
        self.editor.bind_inlet_record(unity, 'exp_filter_1', 1)
        self.assertEqual(self.editor.draft.steps[0]['inputs'][1],period_input)
        self.assertEqual(self.editor.draft.bindings[period_input],unity)
        self.assertEqual(len(self.editor.draft.inputs),2)

    def test_result_menu_leaves_a_pending_inlet_when_the_existing_signal_has_another_clock(self):
        from signallab_pc.filters import Transfer

        self.inputs()
        key = self.project.add(Transfer([.5, .5], [1], sample_period_s=1/64))
        self.editor = WorkflowBuilder(self.host)
        self.editor.add_project_record(self.record)
        self.editor.add_operation_record(key, 'exp_filter', 1, 2, initial(FIELDS['exp_filter']))

        stage, = self.editor.draft.steps
        signal, system = stage['inputs']
        self.assertIn(signal, self.editor.draft.inputs)
        self.assertNotIn(signal, self.editor.draft.bindings)
        self.assertEqual(self.editor.draft.bindings[system], key)
        matching = self.project.add(Signal([1, 2, 3], metadata={'sample_rate_hz': 64.}))
        self.editor.bind_inlet_record(matching, stage['id'], 0)
        self.assertEqual(self.editor.draft.bindings[signal], matching)

    def test_result_menu_creates_an_inverse_dft_bound_to_the_saved_spectrum(self):
        from PySide6.QtWidgets import QMenu
        from signallab_pc.operations import dft
        from signallab_pc.workflow_desktop import add_workflow_actions

        self.inputs()
        key = self.project.add(dft(self.project.get(self.record), centered=True))
        self.editor = WorkflowBuilder(self.host)
        menu = QMenu(self.host)
        flows, = add_workflow_actions(menu, self.host, key)
        fourier = next(entry.menu() for entry in flows.menu().actions() if entry.text() == 'Fourier')
        self.assertEqual([entry.text() for entry in fourier.actions()], ['DFT inversa'])
        with patch('signallab_pc.workflow_desktop.open_workflow_builder', return_value=self.editor):
            fourier.actions()[0].trigger()
        row = self.editor.draft.steps[0]
        self.assertEqual(row['operation'],'idft')
        self.assertEqual(self.editor.draft.bindings[row['inputs'][0]],key)
        from signallab_pc.workflow_application import run_workflow
        self.assertTrue(self.editor.try_sync())
        receipt = run_workflow(self.project, self.editor.draft.definition(), self.editor.draft.bindings)
        recovered = self.project.get(receipt.outputs[row['id']])
        np.testing.assert_allclose(recovered.values, self.signal, atol=1e-13)
        self.assertEqual(recovered.origin, -3)

    def test_drag_and_inspector_reject_a_spectral_output_in_a_temporal_port(self):
        self.inputs()
        self.editor = WorkflowBuilder(self.host)
        self.editor.title.setText('Puertos compatibles')
        self.editor.add_project_record(self.record)
        self.editor.insert_operation('dft')
        self.editor.connect_blocks('entrada_1','dft_1',0)
        self.editor.insert_operation('measure')
        before = deepcopy(self.editor.draft.document)
        self.editor.connect_blocks('dft_1','measure_1',0)
        self.assertIn('otro tipo de dato',self.editor.status.text())
        self.assertEqual(self.editor.draft.document,before)
        self.assertTrue(self.editor.canvas.nodes['measure_1'].issue)
        picker = self.choose('Señal temporal','dft_1')
        self.assertEqual(picker.currentData(),'')
        self.assertEqual(self.editor.draft.document,before)
        self.assertIn('otro tipo de dato',self.editor.canvas.nodes['measure_1'].toolTip())
        self.editor.focus_block('dft_1')
        self.editor.jump_issue.click()
        self.assertEqual(self.editor.selection_name(),'measure_1')

    def test_block_search_combines_aliases_and_execution_mode(self):
        from PySide6.QtTest import QSignalSpy

        self.editor = WorkflowBuilder(self.host)
        for browser in (self.editor.block_browser,_OperationPicker(self.editor).browser):
            events = QSignalSpy(browser.activated)
            browser.mode.setCurrentIndex(browser.mode.findData('stream'))
            browser.search.setText('Welch poténcia')
            self.assertEqual([key for key,node,_ in browser.entries if not node.isHidden()],['psd'])
            browser.search.returnPressed.emit()
            self.assertEqual(events.at(0),['psd'])
            browser.mode.setCurrentIndex(browser.mode.findData('resource'))
            self.assertEqual(browser.selected_key,None)
            self.assertFalse(browser.empty.isHidden())

    def click(self, title):
        button = next(button for button in self.editor.findChildren(QPushButton)
                      if button.text() == title and button.isVisibleTo(self.editor))
        button.click()

    def add_step(self, operation):
        def select(picker):
            for index in range(picker.tree.topLevelItemCount()):
                group = picker.tree.topLevelItem(index)
                for row in range(group.childCount()):
                    node = group.child(row)
                    picker.tree.setCurrentItem(node)
                    if picker.operation == operation:
                        picker.add.click()
                        return picker.result()
            self.fail(f'Falta {operation} en el selector')

        with patch.object(_OperationPicker, 'exec', select):
            self.click('Añadir operación…')

    def choose(self, label, value, *, container=None):
        widget = container or self.editor.stage_detail
        field = next(item for item in widget.findChildren(QComboBox)
                     if item.accessibleName() == label)
        index = field.findData(value)
        self.assertGreaterEqual(index, 0)
        field.setCurrentIndex(index)
        return field

    def build_roundtrip(self):
        self.editor.title.setText('DFT y reconstrucción')
        self.add_step('dft')
        self.editor.tabs.setCurrentWidget(self.editor.inputs_page)
        self.click('Añadir entrada externa')
        self.editor.tabs.setCurrentWidget(self.editor.stage_page)
        self.choose('Secuencia temporal discreta', 'entrada_1')
        self.editor.tabs.setCurrentWidget(self.editor.inputs_page)
        combo = self.choose('Registro para entrada_1', self.record, container=self.editor.inputs_scroll)
        self.assertEqual(combo.findData(self.continuous), -1)
        self.editor.tabs.setCurrentWidget(self.editor.stage_page)
        self.add_step('idft')
        self.choose('Espectro DFT con bins registrados', 'dft_1')
        self.add_step('compare')
        self.choose('Primer resultado', 'entrada_1')
        self.choose('Segundo resultado', 'idft_1')
        self.choose('Alinear registros', 'physical')

    def test_visual_editor_validation_reordering_and_json_roundtrip(self):
        self.inputs()
        self.editor = WorkflowBuilder(self.host)
        self.build_roundtrip()
        before = self.project.document()
        definition, bindings = self.editor.validate()
        self.assertEqual(bindings, {'entrada_1': self.record})
        self.assertEqual(self.project.document(), before)
        self.editor.bind_inlet_record(self.record, 'absent', 0)
        self.editor._edit_input('absent', remove=True)
        self.assertEqual(self.editor.validate()[1], bindings)
        bins, inverse, comparison = self.editor.draft.steps
        self.assertIsNone(self.editor.unsupported_live_step([bins, inverse]))
        self.assertEqual(self.editor.unsupported_live_step([bins, comparison]), bins)
        self.click('Subir')
        self.assertIn('quedaría antes', self.editor.status.text())
        self.assertEqual(self.editor.draft.steps[2]['id'], 'compare_1')
        self.click('Duplicar')
        self.assertEqual(self.editor.draft.steps[3]['id'], 'compare_2')
        self.click('Quitar')
        with patch('signallab_pc.workflow_builder.QInputDialog.getText', return_value=('diferencia', True)):
            self.click('Renombrar…')
        self.assertEqual(self.editor.draft.outputs, ['dft_1', 'idft_1', 'diferencia'])
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'flujo.json'
            with patch('signallab_pc.workflow_builder.QFileDialog.getSaveFileName', return_value=(str(path), '')):
                self.click('Guardar JSON…')
            exported = WorkflowDefinition(read_json(path))
            self.assertEqual(exported.document(), self.editor.draft.definition().document())
            self.assertEqual(exported.steps[-1].options, definition.steps[-1].options)
            with patch('signallab_pc.workflow_builder.QFileDialog.getOpenFileName', return_value=(str(path), '')):
                self.click('Abrir JSON…')
            self.assertEqual(self.editor.draft.definition().document(), exported.document())
            self.assertIsNone(self.editor.validate())
            self.assertIn('Asigná un registro', self.editor.status.text())

    def test_reference_rename_preserves_the_network_and_removal_invalidates_the_plan(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_example(RF_STUDY)
        before = self.project.document()
        _, inputs = editor.validate()
        original = inputs['network']
        editor.select_canvas_block('network')
        with patch('signallab_pc.workflow_builder.QInputDialog.getText', return_value=('red', True)):
            editor._edit_input('network')
        editor.tabs.setCurrentWidget(editor.inputs_page)
        combo = self.choose('Registro para red', original, container=editor.inputs_scroll)
        self.assertIn('Touchstone', combo.currentText())
        definition, inputs = editor.validate()
        self.assertEqual(inputs, {'red': original})
        self.assertEqual(definition.inputs, ('red',))
        editor._edit_input('red', remove=True)
        self.assertIsNone(editor.reference_network)
        self.assertIsNone(editor.validate())
        self.assertEqual(self.project.document(), before)

    def test_filter_reuses_the_selected_input_and_never_rebinds_an_incompatible_clock(self):
        from signallab_pc.filters import Transfer

        self.inputs()
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Filtrado de registro')
        source = editor.add_input()
        editor.select_canvas_block(source)
        key = self.project.add(Transfer([.5, .5], [1], sample_period_s=1/32))
        params = initial(FIELDS['exp_filter'])
        editor.add_operation_record(key, 'exp_filter', 1, 2, params)
        self.assertEqual(editor.draft.steps[0]['inputs'][0], source)
        editor.assign(source, self.record)
        editor.select_canvas_block(source)
        editor.add_operation_record(key, 'exp_filter', 1, 2, params)
        self.assertEqual(editor.draft.steps[1]['inputs'][0], source)
        editor.validate_diagram()
        self.assertFalse(editor.issue_block, editor.status.text())
        editor.set_live_source(source, 'record')
        editor.set_live_source(editor.draft.steps[0]['inputs'][1], None)
        self.assertEqual(editor.live_source, (source, 'record'))
        editor.select_canvas_block(source)
        editor.set_live_source(source, None)
        editor.assign(source, self.continuous)
        editor.tabs.setCurrentWidget(editor.inputs_page)
        combo = self.choose('Registro para '+source, self.continuous, container=editor.inputs_scroll)
        self.assertIn('fuera de las opciones', combo.currentText())
        self.assertIsNone(editor.validate())
        editor.assign(source, self.record)
        self.assertIsNotNone(editor.validate())

    def test_live_replay_reports_unbound_filter_and_recovers_without_publishing(self):
        from signallab_pc.filters import Transfer

        self.inputs()
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Reproducción')
        editor.insert_operation('exp_generate')
        self.click('Reproducir el registro del generador')
        self.assertEqual(editor.live_source, ('exp_generate_1', 'generator'))
        editor.remove_selection()
        self.assertIsNone(editor.live_source)
        source = editor.add_input()
        editor.assign(source, self.record)
        editor.set_live_source(source, 'record')
        editor.insert_operation('exp_filter')
        editor.connect_blocks(source, 'exp_filter_1', 0)
        auxiliary = editor.add_input()
        editor.connect_blocks(auxiliary, 'exp_filter_1', 1)
        editor.validate_diagram()
        self.assertEqual(editor.issue_block, auxiliary)
        self.assertIn('Asigná un registro', editor.status.text())
        key = self.project.add(Transfer([.5, .5], [1], sample_period_s=1/32))
        before = self.project.headers()
        editor.assign(auxiliary, key)
        editor.validate_diagram()
        self.assertFalse(editor.issue_block, editor.status.text())
        self.assertEqual(editor.prepare_live_plan().output, 'exp_filter_1')
        self.assertEqual(self.project.headers(), before)

    def test_cancelled_stage_selection_and_output_edits_leave_the_draft_consistent(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Diseño')
        with patch('signallab_pc.workflow_builder._OperationPicker.exec', return_value=0):
            editor.add_stage()
        self.assertFalse(editor.draft.steps)
        editor.insert_operation('design_fir')
        editor.set_output('design_fir_1', False)
        self.assertFalse(editor.draft.outputs)
        editor.set_output('design_fir_1', True)
        editor.set_output('eliminado', True)
        self.assertEqual(editor.draft.outputs, ['design_fir_1'])
        with patch('signallab_pc.workflow_builder.QInputDialog.getText', return_value=('', False)):
            editor.rename_stage_at_selection()
        self.assertEqual(editor.selection_name(), 'design_fir_1')
        field = next(item for item in editor.stage_detail.findChildren(QLineEdit)
                     if item.accessibleName() == 'Longitud FIR (coeficientes)')
        field.setText('pi')
        editor.add_input()
        editor.add_stage()
        editor.bind_inlet_record('inexistente', 'design_fir_1', 0)
        editor.choose_inlet_record('design_fir_1', 0)
        editor.add_operation_record('inexistente', 'dft', 0, 1, initial(FIELDS['dft']))
        self.assertFalse(editor.draft.inputs)
        self.assertEqual(len(editor.draft.steps), 1)
        self.assertIn('Etapa design_fir_1', editor.status.text())
        field.setText('17')
        definition, _ = editor.validate()
        self.assertEqual(definition.steps[0].options['taps'], 17)
        editor.remove_selection()
        editor.remove_selection()
        self.assertFalse(editor.draft.steps)

    def test_reference_preflight_validates_without_publishing_the_bundled_network(self):
        self.editor = WorkflowBuilder(self.host)
        self.editor.open_example(RF_STUDY)
        before = self.project.document()
        definition, bindings = self.editor.validate()
        self.assertEqual(len(definition.steps), 5)
        self.assertEqual(bindings.keys(), {'network'})
        self.assertEqual(self.project.document(), before)

    def test_large_state_vector_uses_native_limit_and_reopens_as_schema_one(self):
        from signallab_pc.matrix_editor import MatrixEditor
        from signallab_pc.state_simulation import MAX_INITIAL_VALUES

        document = {'schema': 1, 'title': 'Modelo con condiciones iniciales', 'inputs': ['model', 'source'],
                    'steps': [{'id': 'run', 'operation': 'state_simulate', 'inputs': ['model', 'source'],
                               'parameters': {'schema': 1, 'operation': 'simulate', 'interpolation': 'hold',
                                              'separate': False,
                                              'initial': [[.123456789, 0.]] * MAX_INITIAL_VALUES}}],
                    'outputs': ['run']}
        definition = WorkflowDefinition(document)
        self.assertGreater(len(json.dumps(definition.document(), indent=2)), MAX_DOCUMENT_BYTES)
        serialized = definition_text(definition)
        self.assertLessEqual(len(serialized.encode('utf-8')), MAX_DOCUMENT_BYTES)
        self.assertEqual(WorkflowDefinition(json.loads(serialized)).document(), definition.document())
        widget, read = parameter_editor(FIELDS['state_simulate'], definition.steps[0].options)
        self.addCleanup(widget.deleteLater)
        matrix = widget.findChild(MatrixEditor)
        self.assertEqual(matrix.rows.maximum(), MAX_INITIAL_VALUES)
        self.assertEqual(read(), definition.steps[0].options)

    def test_real_workbench_commits_one_atomic_run_with_clock_and_replay(self):
        from signallab_pc.workbench import WorkbenchWindow
        from signallab_pc.workflow_desktop import open_workflow_builder

        self.inputs()
        window = WorkbenchWindow(recovery_directory=self.enterContext(TemporaryDirectory()))
        window.project = self.project
        self.addCleanup(window.deleteLater)
        open_workflow_builder(window)
        self.editor = window._workflow_builder
        self.build_roundtrip()
        self.click('Ejecutar flujo')
        self.wait_for_workbench(window)
        record = self.project.headers()[-1]
        definition, bindings = workflow_definition(self.project, record['id'])
        self.assertEqual(bindings, {'entrada_1': self.record})
        receipt = self.project.get(record['id'])
        self.assertTrue(self.editor.calculation_status.isVisible())
        self.assertIn('Tiempo de cálculo', self.editor.calculation_status.text())
        self.assertGreater(self.editor._run_elapsed, 0)
        self.assertIn('resultados', self.editor.result_count.text())
        self.editor.set_live_source('entrada_1', 'record')
        self.assertTrue(self.editor.calculation_status.isHidden())
        self.editor.set_live_source('entrada_1', None)
        self.assertTrue(self.editor.calculation_status.isVisible())
        provenance = receipt['calculated_data']['records']
        spectrum = self.project.get(provenance['dft_1']['result_id'])
        expected = [sum(value * cmath.exp(-2j * math.pi * k * n / 5) for n, value in enumerate(self.signal, -3))
                    for k in range(-2, 3)]
        np.testing.assert_allclose(spectrum.values, expected, atol=2e-14)
        restored = self.project.get(provenance['idft_1']['result_id'])
        np.testing.assert_allclose(restored.values, self.signal, atol=2e-14)
        self.assertEqual(restored.origin, -3)
        self.assertEqual({key: restored.metadata[key] for key in self.metadata}, self.metadata)
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'proyecto.slproj'
            session.save(path, self.project, session.empty_workspace())
            reopened, _ = session.load(path)
        self.assertEqual(workflow_definition(reopened, record['id'])[0].document(), definition.document())
        open_workflow_builder(window)
        self.assertIs(window._workflow_builder, self.editor)
        self.editor.stages.setCurrentRow(0)
        self.editor.show_stage_help()
        library = window.pages['menu', 'Biblioteca']
        self.assertEqual(library.selected_article_id, 'workflow-block:dft')
        self.assertIn('library:article/tool:basic:dft', library.text.toHtml())

    def wait_for_workbench(self, window):
        end = time.monotonic() + 20
        while (window._workers or self.editor._active_job is not None) and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.006)
        self.assertFalse(window._workers)
        self.assertIsNone(self.editor._active_job)

    def test_workbench_runs_and_reopens_five_cross_domain_studies(self):
        from signallab_pc.filters import Transfer
        from signallab_pc.workbench import WorkbenchWindow
        from signallab_pc.workflow_desktop import open_workflow_builder

        window = WorkbenchWindow(recovery_directory=self.enterContext(TemporaryDirectory()))
        self.addCleanup(window.deleteLater)
        examples = Path(__file__).resolve().parents[1] / 'docs/engineering/phase_09/examples'

        def start(path=None, study=None, sources=None):
            window.project = Project()
            bindings = {label: window.project.add(source) for label, source in (sources or {}).items()}
            open_workflow_builder(window)
            self.editor = window._workflow_builder
            if path is not None:
                with patch('signallab_pc.workflow_builder.QFileDialog.getOpenFileName',
                           return_value=(str(examples / (path + '.json')), '')):
                    self.click('Abrir JSON…')
            else:
                self.editor.open_example(study)
            if bindings:
                self.editor.tabs.setCurrentWidget(self.editor.inputs_page)
                for label, key in bindings.items():
                    self.choose('Registro para ' + label, key, container=self.editor.inputs_scroll)
                self.editor.tabs.setCurrentWidget(self.editor.stage_page)
            return window.project

        def execute(project):
            before = project.document()
            definition, _ = self.editor.validate()
            self.assertEqual(project.document(), before)
            with patch('signallab_pc.runtime_diagnostics.report_error') as errors:
                self.click('Ejecutar flujo')
                self.wait_for_workbench(window)
            self.assertFalse(errors.called, str(errors.call_args))
            identifier = project.headers()[-1]['id']
            opened, _ = workflow_definition(project, identifier)
            self.assertEqual(opened.document(), definition.document())
            records = project.get(identifier)['calculated_data']['records']
            self.editor.discard()
            open_workflow_builder(window, identifier)
            self.editor = window._workflow_builder
            self.assertEqual(self.editor.draft.definition().document(), definition.document())
            labels = [label.text() for label in self.editor.run_page.findChildren(QLabel)]
            self.assertIn('Salidas principales', labels)
            self.assertTrue(any(text.startswith(definition.outputs[0] + ' · ') for text in labels))
            self.editor.discard()
            self.editor = None
            return {label: project.get(records[label]['result_id']) for label in opened.outputs}

        samples = np.array([1, 2, -1, 3])
        project = start(path='filter-analysis', sources={
            'original': Signal(samples, -1, metadata={'sample_rate_hz': 32., 'time_start_s': .25}),
        })
        filtered = execute(project)['filtered']
        side = math.sin(math.pi / 3) / math.pi
        np.testing.assert_allclose(filtered.values, np.convolve(samples, [side, 1/3, side]), atol=1e-14)

        project = start(study=RF_STUDY)
        self.add_step('communications_signal')
        self.choose('Experimento digital', 'digital')
        self.choose('Registro para recuperar', 'awgn')
        self.add_step('dft')
        self.choose('Secuencia temporal discreta', 'communications_signal_1')
        rf_and_fourier = execute(project)
        iq = rf_and_fourier['communications_signal_1']
        self.assertEqual(iq.metadata['sample_rate_hz'], 16000)
        spectrum = rf_and_fourier['dft_1']
        self.assertEqual(len(spectrum.values), 1097)
        self.assertAlmostEqual(abs(spectrum.values[548] - iq.values.sum()), 0., places=12)

        project = start(path='embedded-filter', sources={
            'original': Signal(samples, 0, metadata={'sample_rate_hz': 2., 'time_start_s': .5}),
        })
        digital = execute(project)['digital']
        np.testing.assert_allclose(digital.b, [1/5, 1/5], atol=1e-15)
        np.testing.assert_allclose(digital.a, [1, -3/5], atol=1e-15)

        project = start(path='state-feedback', sources={
            'plant': Transfer([1], [1, 1], domain='analog', roc={'mode': 'right'}),
            'command': Signal(np.ones(9), .5, .25, 's', domain='continuous'),
        })
        closed = execute(project)['closed_output']
        np.testing.assert_allclose(closed.values, (1 - np.exp(-np.arange(9)/2))/2, atol=2e-14)

        project = start(study='statistical-filter-study')
        statistical = execute(project)
        self.assertEqual(len(statistical['observations'].values), 512)
        self.assertEqual(len(statistical['filtered'].values), 510)
        filtered_values = statistical['filtered'].values.real
        self.assertAlmostEqual(statistical['uncertainty']['estimate'], float(np.var(filtered_values, ddof=1)),
                               delta=2e-14)

    def test_real_cancel_discards_staged_dft_and_leaves_the_draft_editable(self):
        from signallab_pc.workbench import WorkbenchWindow
        from signallab_pc.workflow_application import _run_step
        from signallab_pc.workflow_desktop import open_workflow_builder

        self.inputs()
        window = WorkbenchWindow(recovery_directory=self.enterContext(TemporaryDirectory()))
        window.project = self.project
        self.addCleanup(window.deleteLater)
        open_workflow_builder(window)
        self.editor = window._workflow_builder
        self.build_roundtrip()
        # Deliver completion before start() returns. A release or cancel
        # listener connected after starting would miss that result entirely.
        with patch.object(window, '_thread_pool', SimpleNamespace(start=lambda worker: worker.run())):
            self.click('Ejecutar flujo')
        self.wait_for_workbench(window)
        previous = self.editor._receipt_key
        self.assertIsNotNone(previous)
        before = self.project.document()
        started = Event()
        continue_step = Event()

        def pause_after_first_step(project, step, keys, context):
            if step.operation == 'idft':
                started.set()
                if not continue_step.wait(30):
                    raise TimeoutError('La prueba no liberó el cálculo.')
            return _run_step(project, step, keys, context)

        with patch('signallab_pc.workflow_application._run_step', side_effect=pause_after_first_step):
            self.assertTrue(self.editor.execute.isEnabled())
            self.click('Ejecutar flujo')
            try:
                job = self.editor._active_job
                self.assertIsNotNone(job, self.editor.status.text())
                deadline = time.monotonic() + 20
                while not started.is_set() and window._workers and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(.006)
                self.assertTrue(started.is_set(), self.editor.status.text())
                window.cancel_button.click()
                self.assertTrue(job.cancel_event.is_set())
            finally:
                continue_step.set()
            self.wait_for_workbench(window)
        self.assertEqual(self.project.document(), before)
        self.assertEqual(self.editor._receipt_key,previous)
        self.assertIsNotNone(self.editor.last_stage_record(self.editor.draft.steps[0]))
        open_workflow_builder(window)
        self.assertIs(window._workflow_builder, self.editor)
        self.assertIsNotNone(self.editor.validate())

    def finite_editor(self):
        from signallab_pc.workbench import WorkbenchWindow
        from signallab_pc.workflow_desktop import open_workflow_builder
        self.inputs()
        window = WorkbenchWindow(recovery_directory=self.enterContext(TemporaryDirectory()))
        window.project = self.project
        self.addCleanup(window.deleteLater)
        self.editor = open_workflow_builder(window)
        self.build_roundtrip()
        return window

    def test_queued_delivery_rejects_project_change_and_stale_actions(self):
        window = self.finite_editor()
        before = self.project.document()
        replacement = Project()
        queued = []
        with patch.object(window,'_thread_pool',SimpleNamespace(start=queued.append)):
            self.editor.run()
            self.assertFalse(self.editor.execute.isEnabled())
            queued.pop().run()
            window.project = replacement
            self.wait_for_workbench(window)
        self.assertEqual(before,self.project.document())
        self.assertEqual(replacement.headers(),[])
        self.assertIsNone(self.editor._receipt_key)
        self.assertIn('descartó',self.editor.status.text())
        self.assertIn('descartó',window.statusBar().currentMessage())
        with patch.object(window,'focus_result') as focus, patch.object(window,'open_tool') as open_tool, \
             patch('signallab_pc.workflow_desktop.open_live_workflow') as replay:
            self.editor.open_run_record(self.record)
            self.editor.transmit_record(self.record)
            self.editor.play_run_record(self.record)
            focus.assert_not_called()
            open_tool.assert_not_called()
            replay.assert_not_called()
        self.assertIn('proyecto activo cambió',self.editor.status.text())
        window.project = self.project
        self.editor.open_run_record('missing')
        self.assertIn('ya no está',self.editor.status.text())

    def test_local_stop_between_calculation_and_delivery_prevents_commit(self):
        window = self.finite_editor()
        before = self.project.document()
        queued = []
        with patch.object(window,'_thread_pool',SimpleNamespace(start=queued.append)):
            self.editor.run()
            queued.pop().run()
            self.editor.stop_execution.click()
            self.assertFalse(self.editor.stop_execution.isEnabled())
            self.assertIn('Cancelación solicitada',self.editor.status.text())
            self.wait_for_workbench(window)
        self.assertEqual(before,self.project.document())
        self.assertTrue(self.editor.execute.isEnabled())
        self.assertIn('cancelada',self.editor.status.text())
        self.assertIsNone(self.editor._receipt_key)

    def test_all_failure_paths_unlock_the_editor_and_allow_a_retry(self):
        window = self.finite_editor()
        self.editor.validation_timer.start(60000)
        before = self.project.document()
        def refuse(worker):
            raise RuntimeError('Sin recursos para iniciar')
        synchronous = SimpleNamespace(start=lambda worker:worker.run())
        with patch('signallab_pc.runtime_diagnostics.report_error') as report:
            with patch.object(window,'_thread_pool',SimpleNamespace(start=refuse)):
                self.editor.run()
                self.wait_for_workbench(window)
                self.assertIn('Sin recursos',self.editor.status.text())
                self.assertFalse(self.editor.validation_timer.isActive())
                self.assertFalse(window.cancel_button.isEnabled())
            with patch.object(window,'_thread_pool',synchronous):
                with patch('signallab_pc.workflow_application._run_step',side_effect=ValueError('dato incompatible')):
                    self.editor.run()
                    self.wait_for_workbench(window)
                self.assertEqual(self.editor.selection_name(),'dft_1')
                self.assertIs(self.editor.tabs.currentWidget(),self.editor.stage_page)
                self.assertIn('dato incompatible',self.editor.status.text())
                with patch.object(self.project,'publish_prepared',side_effect=ValueError('La entrada cambió')):
                    self.editor.run()
                    self.wait_for_workbench(window)
                self.assertIn('La entrada cambió',self.editor.status.text())
                self.assertTrue(self.editor.execute.isEnabled())
                self.assertEqual(self.project.document(),before)
                self.assertEqual(report.call_count,3)
                self.editor.validation_timer.start(60000)
                self.editor.run()
                self.wait_for_workbench(window)
        self.assertIsNotNone(self.editor._receipt_key)
        self.assertIn('Ejecución completa',self.editor.status.text())
        self.assertFalse(self.editor.validation_timer.isActive())
        self.editor.refresh_canvas()
        self.assertTrue(self.editor.validation_timer.isActive())

    def test_missing_receipt_does_not_destroy_the_current_editor(self):
        from signallab_pc.workflow_desktop import open_workflow_builder
        from PySide6.QtWidgets import QMessageBox
        window = self.finite_editor()
        self.editor.sync_stage()
        before = deepcopy(self.editor.draft.document)
        self.assertEqual(before['steps'][-1]['parameters']['alignment'],'physical')
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Discard), \
             patch.object(QMessageBox,'warning') as warning:
            open_workflow_builder(window,'missing')
        warning.assert_called_once()
        self.assertIs(window._workflow_builder,self.editor)
        self.assertEqual(self.editor.draft.document,before)
        self.assertIsNotNone(self.editor.validate())

    def test_inlet_rejects_incompatible_and_incomplete_edits_without_losing_wire(self):
        self.inputs()
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Dos entradas')
        editor.add_input()
        editor.assign('entrada_1', self.record)
        editor.add_input()
        editor.assign('entrada_2', self.continuous)
        editor.insert_operation('dft')
        editor.connect_blocks('entrada_1', 'dft_1', 0)
        row = editor.draft.steps[0]
        control = next(box for box in editor.stage_detail.findChildren(QComboBox)
                       if box.findData('entrada_1') >= 0)
        # A previously compatible record can change while the selector is open.
        if control.findData('entrada_2') < 0:
            control.addItem('Continuo', 'entrada_2')
        control.setCurrentIndex(control.findData('entrada_2'))
        self.assertIn('otro tipo', editor.status.text())
        self.assertEqual(control.currentData(), 'entrada_1')
        self.assertEqual(row['inputs'], ['entrada_1'])
        with patch.object(editor, 'try_sync', return_value=False):
            control.setCurrentIndex(control.findData('entrada_2'))
        self.assertEqual(control.currentData(), 'entrada_1')
        self.assertEqual(row['inputs'], ['entrada_1'])
        editor.select_stage(-1)
        self.assertEqual(editor.stage_index, -1)

    def test_block_errors_are_local_and_stale_results_stay_readable(self):
        self.inputs()
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Análisis')
        editor.add_input()
        editor.assign('entrada_1', self.record)
        editor.insert_operation('dft')
        editor.connect_blocks('entrada_1', 'dft_1', 0)
        with patch('signallab_pc.workflow_builder.preflight_bound_workflow',
                   side_effect=ValueError('Etapa dft_1. Frecuencia incompatible')):
            editor.validate_diagram()
        self.assertEqual(editor.issue_block, 'dft_1')
        self.assertIn('Frecuencia incompatible', editor.status.text())
        with patch('signallab_pc.workflow_builder.record_filter', side_effect=ValueError('Puerto inválido')):
            editor.choose_inlet_record('dft_1', 0)
        self.assertEqual(editor.status.text(), 'Puerto inválido')
        editor._run_data = {
            'definition': deepcopy(editor.draft.document),
            'calculated_data': {'records': {'dft_1': {'result_id': 'ausente'}}},
        }
        editor.render_run_results()
        labels = [label.text() for label in editor.run_page.widget().findChildren(QLabel)]
        self.assertIn('Resultado fuera de la sesión', labels)
        self.assertEqual(editor.last_stage_record(editor.draft.steps[0]), 'ausente')
        self.assertIsNone(editor.last_stage_record(dict(id='dft_1', operation='measure')))

    def test_live_path_requires_a_complete_record_for_offline_operations(self):
        self.inputs()
        self.editor = editor = WorkflowBuilder(self.host)
        editor.add_input()
        editor.assign('entrada_1', self.record)
        editor.set_live_source('entrada_1', 'record')
        editor.insert_operation('signal_convolution')
        editor.connect_blocks('entrada_1', 'signal_convolution_1', 0)
        editor.add_input()
        editor.assign('entrada_2', self.record)
        editor.connect_blocks('entrada_2', 'signal_convolution_1', 1)
        editor.refresh_live_inputs()
        editor.live_output.setCurrentText('signal_convolution_1')
        editor.show_live_path()
        self.assertIn('registro completo', editor.live_path.text())
        self.assertIsNone(editor.check_live_route())
        self.assertEqual(editor.issue_block, 'signal_convolution_1')
        editor.live_output.clear()
        editor.show_live_path()
        self.assertIn('Agregá un generador', editor.live_path.text())

    def test_invalid_field_preserves_editor_and_names_stage(self):
        self.editor = WorkflowBuilder(self.host)
        self.editor.title.setText('FIR')
        self.add_step('design_fir')
        field = next(item for item in self.editor.stage_detail.findChildren(QLineEdit)
                     if item.accessibleName() == 'Longitud FIR (coeficientes)')
        field.setText('pi')
        self.assertIsNone(self.editor.validate())
        self.assertIn('Etapa design_fir_1', self.editor.status.text())
        self.assertEqual(field.text(), 'pi')
        label = field.parentWidget().layout().labelForField(field)
        self.assertTrue(field.property('inputError'))
        self.assertTrue(label.property('inputError'))
        field.setText('0')
        self.assertIsNone(self.editor.validate())
        self.assertIn('Longitud FIR', self.editor.status.text())
        self.assertIn('Valor ingresado «0»', self.editor.status.text())
        self.assertTrue(label.property('inputError'))
        field.setText('2^6+1')
        self.assertFalse(label.property('inputError'))
        definition, _ = self.editor.validate()
        self.assertEqual(definition.steps[0].options['taps'], 65)

    def test_fir_cutoff_marks_only_the_rejected_row_and_keeps_the_expression(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Filtro')
        editor.insert_operation('design_fir')
        fields = editor.stage_detail.findChildren(QLineEdit)
        field = next(item for item in fields if item.property('workflowRowKey') == 'f1_rad')
        field.setText('pi')
        editor.validate_diagram()
        self.assertIn('Valor ingresado «pi»', editor.status.text())
        self.assertIn('π/4', editor.status.text())
        self.assertEqual([item for item in fields if item.property('inputError')], [field])
        editor.jump_issue.click()
        self.assertEqual(field.selectedText(), 'pi')
        field.setText('pi/4')
        self.assertIsNotNone(editor.validate())
        self.assertFalse(field.property('inputError'))
        self.assertFalse(editor.status.property('workflowIssue'))

    def test_fir_overlap_warning_identifies_the_mode_and_compares_both_lengths(self):
        self.inputs()
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Convolución')
        editor.add_project_record(self.record)
        editor.insert_operation('design_fir')
        editor.insert_operation('apply_fir')
        editor.connect_blocks('entrada_1', 'apply_fir_1', 0)
        editor.connect_blocks('design_fir_1', 'apply_fir_1', 1)
        mode = next(item for item in editor.stage_detail.findChildren(QComboBox)
                    if item.property('workflowRowKey') == 'mode')
        mode.setCurrentIndex(mode.findData('valid'))
        self.assertIsNone(editor.validate())
        self.assertIn('5 muestras y 63 coeficientes', editor.status.text())
        self.assertIn('Longitud de entrada', editor.status.text())
        self.assertTrue(mode.property('inputError'))
        mode.setCurrentIndex(mode.findData('same'))
        self.assertIsNotNone(editor.validate())
        self.assertFalse(mode.property('inputError'))

    def test_missing_title_and_optional_period_point_to_their_own_editors(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.insert_operation('design_fir')
        editor.title.clear()
        self.assertIsNone(editor.validate())
        self.assertIn('Nombre del flujo', editor.status.text())
        self.assertTrue(editor.title.property('inputError'))
        editor.jump_issue.click()
        editor.title.setText('Filtro')
        self.assertFalse(editor.title.property('inputError'))
        field = next(item for item in editor.stage_detail.findChildren(QLineEdit)
                     if item.property('workflowRowKey') == 'sample_period_s')
        field.parentWidget().findChild(QCheckBox).setChecked(True)
        field.setText('0')
        self.assertIsNone(editor.validate())
        self.assertIn('Período de muestreo', editor.status.text())
        self.assertTrue(field.property('inputError'))
        self.assertTrue(field.parentWidget().parentWidget().property('inputError'))
        field.setText('0,001')
        self.assertIsNotNone(editor.validate())
        self.assertFalse(field.parentWidget().parentWidget().property('inputError'))
        editor.set_output('design_fir_1', False)
        self.assertIsNone(editor.validate())
        self.assertIn('Salidas', editor.status.text())
        editor.jump_issue.click()
        self.assertEqual(editor.tabs.currentWidget(), editor.output_page)
        output = editor.output_page.widget().findChild(QCheckBox)
        self.assertTrue(output.property('inputError'))
        output.click()
        self.assertIsNotNone(editor.validate())
        self.assertFalse(output.property('inputError'))

    def test_sigmf_warning_marks_the_file_picker_and_clears_when_the_file_is_selected(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.add_live_input('sigmf')
        QApplication.processEvents()
        self.assertIsNone(editor.validate())
        editor.jump_issue.click()
        button = next(item for item in editor.stage_detail.findChildren(QPushButton)
                      if item.property('workflowRowKey') == 'sigmf_path')
        self.assertTrue(button.property('inputError'))
        self.assertIn('.sigmf-meta', editor.status.text())
        with patch('signallab_pc.workflow_live_source.QFileDialog.getOpenFileName',
                   return_value=('test.sigmf-meta', '')):
            button.click()
        self.assertFalse(button.property('inputError'))
        editor.validate_diagram()
        self.assertFalse(editor.status.property('workflowIssue'))

    def test_live_filter_warning_opens_advanced_options_at_the_invalid_block_size(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_live_filter_example()
        editor.select_canvas_block('filtrado')
        field = next(item for item in editor.stage_detail.findChildren(QLineEdit)
                     if item.property('workflowRowKey') == 'block_size')
        field.setText('0')
        self.assertIsNone(editor.validate())
        self.assertIn('Muestras por bloque', editor.status.text())
        self.assertTrue(field.property('inputError'))
        editor.jump_issue.click()
        self.assertTrue(field.isVisibleTo(editor))
        field.setText('8192')
        self.assertIsNotNone(editor.validate())
        self.assertFalse(field.property('inputError'))

    def test_invalid_parameter_does_not_insert_a_source_or_change_the_selected_stage(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Filtro en edición')
        editor.insert_operation('design_fir')
        editor.insert_operation('measure')
        editor.select_canvas_block('design_fir_1')
        field = next(item for item in editor.stage_detail.widget().findChildren(QLineEdit)
                     if item.accessibleName() == 'Longitud FIR (coeficientes)')
        field.setText('pi')
        before = deepcopy(editor.draft.document)
        editor.add_input()
        editor.add_live_input('virtual')
        editor.duplicate_stage_at_selection()
        editor.select_canvas_block('measure_1')
        editor.tabs.setCurrentWidget(editor.output_page)
        self.assertEqual(editor.draft.document, before)
        self.assertIsNone(editor.live_source)
        self.assertEqual(editor.selection_name(), 'design_fir_1')
        self.assertEqual(editor.stages.currentRow(), 0)
        self.assertIs(editor.tabs.currentWidget(), editor.stage_page)
        self.assertEqual(field.text(), 'pi')
        field.setText('2^6+1')
        editor.add_input()
        self.assertEqual(editor.draft.inputs, ['entrada_1'])
        self.assertEqual(editor.draft.steps[0]['parameters']['taps'], 65)

    def test_output_selection_in_both_tabs_stays_consistent_through_duplicate_and_rename(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Dos filtros')
        editor.insert_operation('design_fir')
        primary = next(box for box in editor.stage_detail.widget().findChildren(QCheckBox)
                       if 'salidas principales' in box.text())
        editor.tabs.setCurrentWidget(editor.output_page)
        check = editor.output_page.widget().findChild(QCheckBox)
        self.assertTrue(check.isChecked())
        check.click()
        self.assertFalse(primary.isChecked())
        editor.tabs.setCurrentWidget(editor.stage_page)
        primary.click()
        self.assertTrue(check.isChecked())
        editor.duplicate_stage_at_selection()
        self.assertEqual(editor.draft.outputs, ['design_fir_1','design_fir_2'])
        with patch('signallab_pc.workflow_builder.QInputDialog.getText',return_value=('alternativo',True)):
            editor.rename_stage_at_selection()
        editor.tabs.setCurrentWidget(editor.output_page)
        boxes = editor.output_page.widget().findChildren(QCheckBox)
        self.assertEqual([box.text().split(' · ')[0] for box in boxes], ['design_fir_1','alternativo'])
        boxes[0].click()
        self.assertEqual(editor.draft.definition().document()['outputs'], ['alternativo'])
        editor.tabs.setCurrentWidget(editor.stage_page)
        editor.move_stage(-1)
        self.assertEqual(editor.draft.steps[0]['id'],'alternativo')
        self.assertEqual(editor.draft.outputs,['alternativo'])

    def test_renaming_a_moved_input_keeps_wires_position_binding_and_live_selection(self):
        from PySide6.QtCore import QPointF
        self.inputs()
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Señal y referencia')
        editor.add_input()
        editor.assign('entrada_1',self.record)
        editor.insert_operation('dft')
        editor.connect_blocks('entrada_1','dft_1',0)
        editor.select_canvas_block('entrada_1')
        editor.set_live_source('entrada_1','record',refresh=False)
        point = QPointF(90,345)
        editor.canvas.nodes['entrada_1'].setPos(point)
        for answer in [('cancelado',False),('dft_1',True),('entrada con espacios',True)]:
            with patch('signallab_pc.workflow_builder.QInputDialog.getText',return_value=answer):
                editor._edit_input('entrada_1')
            self.assertEqual(editor.draft.inputs,['entrada_1'])
            self.assertEqual(editor.canvas.positions()['entrada_1'],point)
        with patch('signallab_pc.workflow_builder.QInputDialog.getText',return_value=('muestras',True)):
            editor._edit_input('entrada_1')
        self.assertEqual(editor.canvas.positions()['muestras'],point)
        self.assertEqual(editor.draft.bindings,{'muestras':self.record})
        self.assertEqual(editor.draft.steps[0]['inputs'],['muestras'])
        self.assertEqual(editor.live_source,('muestras','record'))
        self.assertEqual(editor.selected_input,'muestras')
        editor.remove_selection()
        self.assertIsNone(editor.live_source)
        self.assertEqual(editor.draft.steps[0]['inputs'],[''])
        self.assertEqual(editor.draft.bindings,{})
        self.assertNotIn('muestras',editor.canvas.nodes)

    def test_live_setup_is_local_and_removing_a_source_forgets_its_settings(self):
        from PySide6.QtWidgets import QMessageBox
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_live_example()
        editor.live_settings['rate'] = '96000'
        editor.live_settings['remote_host'] = 'example.invalid'
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Cancel) as question:
            self.assertFalse(editor.confirm_replace())
            question.assert_called_once()
            self.assertIn('fuente en vivo',question.call_args.args[2])
        with TemporaryDirectory() as directory:
            path = Path(directory)/'definicion.json'
            with patch('signallab_pc.workflow_builder.QFileDialog.getSaveFileName',return_value=(str(path),'')):
                editor.save_file()
            saved = path.read_text(encoding='utf-8')
            self.assertNotIn('example.invalid',saved)
            self.assertNotIn('96000',saved)
            self.assertEqual(WorkflowDefinition(json.loads(saved)).document(),editor.draft.definition().document())
        editor._edit_input('sdr',remove=True)
        self.assertIsNone(editor.live_source)
        self.assertEqual(editor.live_settings['remote_host'],'')
        self.assertEqual(editor.live_settings['rate'],'48000')

    def test_explicit_monitor_follows_rename_instead_of_switching_to_last_output(self):
        self.editor = editor = WorkflowBuilder(self.host)
        editor.open_live_example()
        editor.tabs.setCurrentWidget(editor.stage_page)
        editor.select_canvas_block('mezcla')
        editor.duplicate_stage_at_selection()
        editor.refresh_live_inputs()
        editor.live_output.setCurrentText('mezcla')
        editor.select_live_output()
        editor.select_canvas_block('mezcla')
        with patch('signallab_pc.workflow_builder.QInputDialog.getText',return_value=('banda',True)):
            editor.rename_stage_at_selection()
        editor.refresh_live_inputs()
        self.assertEqual(editor.live_output.currentText(),'banda')
        self.assertIn('banda',editor.live_path.text())

    def test_failed_open_cancelled_save_and_failed_write_leave_the_draft_recoverable(self):
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        self.editor = editor = WorkflowBuilder(self.host)
        editor.title.setText('Filtro de prueba')
        editor.insert_operation('design_fir')
        editor.sync_stage()
        before = deepcopy(editor.draft.document)
        saved = deepcopy(editor.saved_document)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'document.json'
            path.write_text('{',encoding='utf-8')
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')), \
                 patch.object(QMessageBox,'question') as prompt:
                editor.open_file()
                prompt.assert_not_called()
            self.assertEqual(editor.draft.document,before)
            self.assertEqual(editor.saved_document,saved)
            with patch.object(QFileDialog,'getSaveFileName',return_value=('','')):
                editor.save_file()
            self.assertEqual(editor.saved_document,saved)
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),'')):
                with patch('signallab_pc.workflow_builder.write_text',side_effect=OSError('Sin espacio')):
                    editor.save_file()
                self.assertEqual(editor.status.text(),'Sin espacio')
                self.assertEqual(path.read_bytes(),b'{')
                self.assertEqual(editor.saved_document,saved)
                editor.save_file()
            self.assertEqual(editor.saved_document,before)
            self.assertEqual(WorkflowDefinition(read_json(path)).document(),editor.draft.definition().document())
            editor.title.setText('Otro nombre')
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')), \
                 patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Cancel):
                editor.open_file()
            self.assertEqual(editor.title.text(),'Otro nombre')
            self.assertEqual(editor.draft.document['title'],'Otro nombre')
            self.assertEqual(editor.saved_document,before)
