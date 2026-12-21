"""Exercise actual workflow editing and preflight without opening receivers."""
from copy import deepcopy
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QContextMenuEvent, QDragEnterEvent, QDragMoveEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QFileDialog, QInputDialog, QLabel, QLineEdit,
                               QMenu, QMessageBox, QPushButton, QSpinBox, QTreeWidgetItem, QWidget)

from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.sdr_device import DeviceDescriptor, SdrError
from signallab_pc.workflow_application import MAX_DOCUMENT_BYTES, MAX_STEPS
from signallab_pc.workflow_builder import WorkflowBuilder
from signallab_pc.workflow_canvas import OperationTree, OPERATION_MIME
from signallab_pc.workflow_draft import WorkflowDraft, definition_text
from signallab_pc.workflow_fields import FIELDS, Sequence, initial
from signallab_pc.workflow_live_source import RxBlockEditor, default_settings
from signallab_pc.workflow_parameter_editor import _SequenceEditor
from signallab_pc.workspaces import ROUTES


class DraftTransactions(unittest.TestCase):
    def setUp(self):
        self.d = WorkflowDraft()
        self.d.document['title'] = 'Ensayo'

    def add(self, name):
        return self.d.steps[self.d.add_step(name, initial(FIELDS[name]))]['id']

    def test_diagnostics_follow_the_first_unfinished_requirement(self):
        d = self.d
        with self.assertRaisesRegex(ValueError, 'etapa'):
            d.definition()
        target = self.add('signal_sum')
        d.outputs.clear()
        with self.assertRaisesRegex(ValueError, 'salida'):
            d.definition()
        d.outputs.append(target)
        with self.assertRaisesRegex(ValueError, target):
            d.definition()
        x, y = d.add_input(), d.add_input()
        d.steps[0]['inputs'][:] = [x,x]
        with self.assertRaisesRegex(ValueError, 'distintos'):
            d.definition()
        d.connect(y, target, 1)
        self.assertEqual(json.loads(definition_text(d.definition())), d.document)

    def test_invalid_wires_are_atomic_even_after_topological_sort(self):
        d = self.d
        x = d.add_input()
        target, monitor, source = map(self.add, ('signal_sum','scope_time','exp_convert'))
        d.connect(x, source, 0)
        d.connect(source, target, 0)
        d.connect(x, target, 1)
        d.connect(target, monitor, 0)
        self.assertEqual([s['id'] for s in d.steps], [source, target, monitor])
        before = deepcopy(d.document)
        for args, error in [((x, 'lost', 0),'entrada'), ((x,target,-1),'entrada'),
                            ((x,monitor,1),'entrada'), (('lost',source,0),'fuente'),
                            ((monitor,target,1),'visor'), ((x,target,0),'distinta'),
                            ((target,source,0),'ciclo')]:
            with self.subTest(args=args), self.assertRaisesRegex(ValueError,error):
                d.connect(*args)
            self.assertEqual(d.document, before)
        d.outputs.remove(source)
        d.duplicate(0)
        self.assertNotIn(d.steps[1]['id'],d.outputs)
        d.remove_step(0)
        self.assertEqual(d.steps[1]['inputs'], ['',x])

    def test_external_and_stage_budgets_allow_recovery_without_lost_bindings(self):
        d = self.d
        for i in range(MAX_STEPS):
            d.bindings[d.add_input()] = str(i)
            self.add('dft')
        before = deepcopy(d.document)
        for action in (d.add_input, lambda:self.add('dft'), lambda:d.duplicate(0)):
            with self.assertRaisesRegex(ValueError,str(MAX_STEPS)):
                action()
            self.assertEqual(d.document,before)
        d.rename(d.inputs[0],d.inputs[0])
        d.rename(d.inputs[0],'referencia')
        self.assertEqual(d.bindings['referencia'],'0')
        d.remove_input('referencia')
        self.assertNotIn('referencia',d.bindings)
        d.add_input()
        d.remove_step(0)
        d.duplicate(0)
        self.assertEqual(len(set(d.outputs)),MAX_STEPS)

    def test_json_limit_counts_encoded_bytes_after_compaction(self):
        doc = {'title':'á' * ((MAX_DOCUMENT_BYTES-12)//2)}
        source = SimpleNamespace(document=lambda:doc)
        compact = definition_text(source)
        self.assertNotIn('\n', compact)
        self.assertEqual(json.loads(compact),doc)
        doc['title'] += 'é'
        with self.assertRaisesRegex(ValueError, 'KiB'):
            definition_text(source)


class EditorChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.host = QWidget()
        self.host.project = Project()
        self.host._workers = []
        self.editor = WorkflowBuilder(self.host)

    def tearDown(self):
        self.editor.discard()
        self.host.deleteLater()
        self.app.processEvents()

    def test_preflight_and_run_agree_when_receiver_settings_are_incomplete(self):
        e = self.editor
        with patch('signallab_pc.workflow_desktop.open_live_workflow') as opened:
            for kind, message in [('hardware','equipo'), ('record','Fs'), ('sigmf','SigMF'),
                                  ('network','IP')]:
                with self.subTest(kind=kind):
                    if not e.live_source:
                        e.add_live_input(kind)
                    e.set_live_source('entrada_1',kind,refresh=False)
                    e.live_settings['pluto_host']=' '
                    e.tabs.setCurrentWidget(e.live_page)
                    self.assertIsNone(e.validate())
                    self.assertIn(message,e.status.text())
                    e.run_live()
                    self.assertEqual(e.issue_block,'entrada_1')
                    self.assertEqual(e.selection_name(),'entrada_1')
                    self.assertIs(e.tabs.currentWidget(),e.stage_page)
            opened.assert_not_called()
            e.live_settings.update(network_device='remote',remote_host='server.invalid')
            self.assertEqual(e.validate().input,'entrada_1')
            self.assertFalse(e.issue_block)
            e.add_live_input('virtual')
            self.assertEqual(e.draft.inputs,['entrada_1'])
            self.assertEqual(e.live_source,('entrada_1','network'))

    def test_replay_checks_clock_and_missing_records_before_opening_dialog(self):
        e = self.editor
        e.add_live_input('record')
        for key, message in [('missing','proyecto'), (self.host.project.add(Signal([1,2])),'Fs')]:
            e.assign('entrada_1',key)
            self.assertIsNone(e.validate())
            self.assertIn(message,e.status.text())
        key = self.host.project.add(Signal([1,2],metadata={'sample_rate_hz':8000.}))
        e.assign('entrada_1',key)
        self.assertEqual(e.validate().output,'entrada_1')
        with patch('signallab_pc.workflow_desktop.open_live_workflow') as opened:
            e.play_run_record(key)
            self.assertEqual(opened.call_args.kwargs['record'].metadata['sample_rate_hz'],8000.)
            self.host._workers.append(object())
            e.run_live()
            self.assertIn('curso',e.status.text())
            e.play_run_record(key)
            opened.assert_called_once()

    def test_discovery_cannot_switch_to_an_unrelated_receiver(self):
        devices = []
        settings = default_settings()
        a,b = (DeviceDescriptor('soapy',str(i),'USB','rtl') for i in (1,2))
        self.host._run_view_operation = lambda title,lookup,accept:accept(lookup())
        rx = RxBlockEditor(self.host,'hardware',settings,devices)
        self.addCleanup(rx.deleteLater)
        with patch('signallab_pc.workflow_live_source.configured_driver_python',return_value=None), \
             patch('signallab_pc.workflow_live_source.discover_isolated_soapy',
                   side_effect=[(a,), (b,deepcopy(a)), (b,), (), SdrError('usb','USB ocupado')]):
            rx.detect()
            self.assertEqual(settings['device'],a)
            rx.detect()
            self.assertEqual(rx.device.currentIndex(),2)
            self.assertEqual(settings['device'],a)
            rx.detect()
            self.assertIsNone(settings['device'])
            self.assertIn('anterior',rx.notice.text())
            rx.device.setCurrentIndex(1)
            self.assertEqual(settings['device'],b)
            rx.detect()
            self.assertIsNone(settings['device'])
            self.assertIn('No se detectaron',rx.notice.text())
            rx.detect()
            self.assertEqual(rx.notice.text(),'USB ocupado')

    def test_sigmf_picker_and_network_options_persist_when_changing_blocks(self):
        settings = default_settings()
        rx = RxBlockEditor(self.host,'sigmf',settings,[])
        self.addCleanup(rx.deleteLater)
        with patch.object(QFileDialog,'getOpenFileName',side_effect=[('demo.sigmf-meta',''),('','')]):
            rx.widgets['sigmf_path'].click()
            rx.widgets['sigmf_path'].click()
        self.assertEqual(settings['sigmf_path'],'demo.sigmf-meta')
        self.assertIn('demo.sigmf-meta',[item.text() for item in rx.findChildren(QLabel)])
        net = RxBlockEditor(self.host,'network',settings,[])
        self.addCleanup(net.deleteLater)
        net.network.setCurrentIndex(net.network.findData('remote'))
        net.widgets['remote_host'].setText('radio.invalid')
        net.agc.setChecked(True)
        self.assertTrue(net.widgets['agc_mode'].isEnabled())
        self.assertFalse(net.widgets['gain'].isEnabled())
        net.agc.setChecked(False)
        self.assertTrue(net.widgets['gain'].isEnabled())
        self.assertEqual(settings['remote_host'],'radio.invalid')
        self.assertTrue(net.form.isRowVisible(net.widgets['remote_host']))
        self.assertFalse(net.form.isRowVisible(net.widgets['pluto_host']))

    def test_generators_can_be_renamed_and_switched_without_rewiring_the_wrong_path(self):
        e = self.editor
        e.insert_operation('stream_generate')
        first = e.selection_name()
        self.assertEqual(e.live_source,(first,'generator'))
        e.duplicate_stage_at_selection()
        second = e.selection_name()
        e.insert_operation('scope_time')
        sink = e.selection_name()
        e.connect_blocks(second,sink,0)
        self.assertIsNone(e.validate())
        self.assertIn('no recibe',e.status.text())
        e.focus_block(second)
        button = next(b for b in e.stage_detail.widget().findChildren(QPushButton)
                      if b.text()=='Usar como fuente en vivo')
        button.click()
        self.assertEqual(e.validate().input,second)
        with patch.object(QInputDialog,'getText',return_value=('prueba',True)):
            e.rename_stage_at_selection()
        self.assertEqual(e.live_source,('prueba','generator'))
        self.assertEqual(e.draft.steps[-1]['inputs'],['prueba'])
        self.assertEqual(len(e.validate().monitors),1)
        e.remove_selection()
        self.assertIsNone(e.live_source)
        self.assertEqual(e.draft.steps[-1]['inputs'],[''])

    def test_project_switch_and_active_worker_never_publish_or_replace_drafts(self):
        e = self.editor
        e.title.setText('Diseño')
        e.insert_operation('design_fir')
        e.sync_stage()
        before = deepcopy(e.draft.document)
        e._active_job = object()
        try:
            self.assertFalse(e.confirm_replace())
            e.remove_selection()
            e.add_input()
            e.insert_operation('dft')
            e.connect_blocks('lost','design_fir_1',0)
            e.add_project_record('missing')
            e.validate_diagram()
            self.assertEqual(e.draft.document,before)
        finally:
            e._active_job = None
        self.host._workers.append(object())
        e.run()
        self.assertIn('curso',e.status.text())
        self.host._workers.clear()
        self.host.project = Project()
        self.assertIsNone(e.validate())
        self.assertIn('cambió',e.status.text())
        with self.assertRaisesRegex(ValueError,'cambió'):
            e.prepare_live_plan()
        self.host.project = e.project
        with self.assertRaisesRegex(ValueError,'generador'):
            e.prepare_live_plan()
        self.assertEqual(e.draft.document,before)

    def test_cancel_replacement_and_bad_example_do_not_lose_current_diagram(self):
        e = self.editor
        e.open_live_example()
        e.title.setText('Sin guardar')
        with patch.object(QFileDialog,'getOpenFileName',return_value=('','')):
            e.open_file()
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Cancel):
            e.open_example('missing')
            e.open_live_filter_example()
            e.open_live_example()
            e.reject()
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Discard), \
             patch('signallab_pc.workflow_builder.example_definition',side_effect=OSError('No disponible')):
            e.open_example('missing')
            self.assertEqual(e.status.text(),'No disponible')
            self.assertEqual(e.draft.document['title'],'Sin guardar')
            self.assertEqual(e.live_source,('sdr','virtual'))
            self.host._workflow_builder=e
            e.reject()
            self.assertIsNone(self.host._workflow_builder)

    def test_state_input_count_keeps_existing_wires_and_marks_missing_ports(self):
        e = self.editor
        e.title.setText('Varios canales')
        src = e.add_input()
        e.insert_operation('state_simulate')
        stage = e.selection_name()
        e.connect_blocks(src,stage,1)
        def resize(count):
            field = next(w for w in e.stage_detail.widget().findChildren(QSpinBox)
                         if w.accessibleName()=='Cantidad de entradas de la etapa')
            field.setValue(count)
        resize(4)
        self.assertEqual(e.draft.steps[0]['inputs'],['',src,'',''])
        self.assertEqual(len(e.canvas.nodes[stage].inputs),4)
        resize(2)
        self.assertEqual(e.draft.steps[0]['inputs'],['',src])
        e.validate_diagram()
        self.assertTrue(e.canvas.nodes[stage].issue)
        e.focus_live_source()
        self.assertIn('SDR',e.status.text())

    def test_rejected_form_changes_keep_the_original_selection_and_wires(self):
        e = self.editor
        name = e.add_input()
        e.insert_operation('state_simulate')
        stage = e.selection_name()
        size = e.stage_detail.widget().findChild(QSpinBox)
        with patch.object(e,'stage_reader',side_effect=ValueError('Dato inválido')):
            size.setValue(4)
            self.assertEqual(size.value(),2)
            e.select_canvas_block(name)
            self.assertEqual(e.selection_name(),stage)
            e.validate_diagram()
            self.assertEqual(e.issue_block,stage)
            self.assertIn('Dato inválido',e.status.text())
            with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Cancel):
                self.assertFalse(e.confirm_replace())
            e.duplicate_stage_at_selection()
            e.move_stage(1)
            e.add_input()
            e.choose_inlet_record(stage,0)
            self.assertEqual(len(e.draft.steps),1)
            self.assertEqual(e.draft.inputs,[name])

    def test_full_diagram_refuses_new_consumers_without_changing_existing_title(self):
        e = self.editor
        e.title.setText('Original')
        e.sync_stage()
        for _ in range(MAX_STEPS):
            e.draft.add_input()
            e.draft.add_step('dft',initial(FIELDS['dft']))
        before=deepcopy(e.draft.document)
        for action in (e.add_input, lambda:e.insert_operation('dft'),
                       lambda:e.add_operation_record('absent','dft',0,1,initial(FIELDS['dft']))):
            action()
            self.assertIn(str(MAX_STEPS),e.status.text())
            self.assertEqual(e.draft.document,before)

    def test_help_and_result_routes_open_the_requested_record_only(self):
        e = self.editor
        self.host.show_workflow_help = Mock()
        e.show_stage_help()
        self.host.show_workflow_help.assert_called_once_with(from_builder=True)
        self.host.open_tool = Mock()
        self.host.focus_result = Mock()
        e.open_instrument()
        self.host.open_tool.assert_called_once_with(ROUTES['instrument_scope',0])
        key = e.project.add(Signal([1,2],metadata={'sample_rate_hz':48000.}))
        e.open_run_record('lost')
        self.host.focus_result.assert_not_called()
        e.open_run_record(key)
        self.host.focus_result.assert_called_once_with(key)
        route = ROUTES['sdr_capture',0]
        panel = Mock()
        self.host.pages = {route:SimpleNamespace(panel=panel)}
        e.transmit_record('lost')
        panel.open_burst.assert_not_called()
        e.transmit_record(key)
        self.host.open_tool.assert_called_with(route)
        panel.open_burst.assert_called_once_with(key)

    def test_sequence_editor_retains_unsaved_values_and_handles_invalid_navigation(self):
        box = _SequenceEditor(Sequence(1), [2,5], 'Retardos',{},('delays',))
        self.addCleanup(box.deleteLater)
        box.editor.setText('incorrecto')
        box.select(1)
        box.move(1)
        box.add()
        self.assertEqual(box.index,0)
        self.assertEqual(box.combo.count(),2)
        self.assertTrue(box.issue.text())
        box.editor.setText('4')
        box.move(1)
        self.assertEqual(box.value(),[5,4])
        box.add()
        self.assertEqual(box.value(),[5,4,1])
        box.select(0)
        box.remove()
        self.assertEqual(box.value(),[4,1])
        box.remove()
        box.remove()
        box.remove()
        self.assertEqual(box.value(),[])
        box.add()
        self.assertEqual(box.value(),[1])

    def test_catalog_drag_drop_uses_scene_coordinates_and_rejects_unknown_blocks(self):
        tree = OperationTree()
        self.addCleanup(tree.deleteLater)
        item = QTreeWidgetItem(tree,['Transformada'])
        self.assertIn(OPERATION_MIME,tree.mimeTypes())
        self.assertFalse(tree.mimeData([]).hasFormat(OPERATION_MIME))
        item.setData(0,Qt.ItemDataRole.UserRole,'dft')
        data = tree.mimeData([item])
        c = self.editor.canvas
        c.zoom(.75)
        point = QPoint(101,87)
        scene_point = c.mapToScene(point)
        def drop():
            args = (Qt.DropAction.CopyAction,data,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
            for constructor,handler in [(QDragEnterEvent,c.dragEnterEvent),(QDragMoveEvent,c.dragMoveEvent)]:
                event = constructor(QPointF(point),*args)
                handler(event)
                self.assertTrue(event.isAccepted())
            event = QDropEvent(QPointF(point),*args)
            c.dropEvent(event)
            return event.isAccepted()
        self.assertTrue(drop())
        self.assertEqual(self.editor.selection_name(),'dft_1')
        self.assertEqual(c.positions()['dft_1'],scene_point-QPointF(110,25))
        data.setData(OPERATION_MIME,b'unknown')
        self.assertFalse(drop())
        self.assertEqual(len(c.nodes),1)

    def test_cable_drag_cancel_disconnect_and_rearrange(self):
        e = self.editor
        e.add_input()
        e.insert_operation('dft')
        c = e.canvas
        e.show()
        self.app.processEvents()
        c.arrange()
        c.fit_scene()
        def endpoints():
            return (c.mapFromScene(c.nodes['entrada_1'].output.scenePos()),
                    c.mapFromScene(c.nodes['dft_1'].inputs[0].scenePos()))
        def drag(cancel):
            start, stop = endpoints()
            QTest.mousePress(c.viewport(),Qt.MouseButton.LeftButton,pos=start)
            QTest.mouseMove(c.viewport(),(start+stop)/2)
            self.assertIsNotNone(c._rubber_wire)
            QTest.mouseRelease(c.viewport(),Qt.MouseButton.LeftButton,pos=start if cancel else stop)
            self.assertIsNone(c._rubber_wire)
        drag(True)
        self.assertEqual(e.draft.steps[0]['inputs'],[''])
        drag(False)
        self.assertEqual(e.draft.steps[0]['inputs'],['entrada_1'])
        edge = c.edges['dft_1'][0]
        previous = edge.path()
        c.nodes['dft_1'].moveBy(0,60)
        self.assertNotEqual(previous,edge.path())
        c.fit_scene()
        def context(action):
            point = endpoints()[1]
            ev = QContextMenuEvent(QContextMenuEvent.Reason.Mouse,point,c.viewport().mapToGlobal(point))
            class TestMenu(QMenu):
                def exec(menu,*_):
                    selected=menu.actions()[action]
                    self.assertTrue(selected.isEnabled())
                    return selected
            with patch('signallab_pc.workflow_canvas.QMenu',TestMenu):
                c.contextMenuEvent(ev)
        context(1)
        self.assertEqual(e.draft.steps[0]['inputs'],[''])
        self.assertFalse(c.edges.get('dft_1'))
        with patch('signallab_pc.project_picker.ProjectPicker.exec',return_value=0):
            context(0)
        self.assertEqual(e.draft.steps[0]['inputs'],[''])
        c.zoom(100)
        self.assertLessEqual(c.transform().m11(),4.)
        c.zoom(.001)
        self.assertGreaterEqual(c.transform().m11(),.2)
