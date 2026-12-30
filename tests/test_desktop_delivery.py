"""Exercise the interval between computation and queued GUI delivery."""
from unittest.mock import patch

import numpy as np

from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.signal_editor_panel import SignalEditorPanel
from test_desktop_session import DesktopSessionFixture


class DesktopDelivery(DesktopSessionFixture):
    def test_empty_editor_and_invalid_domain_never_publish(self):
        window = self.window()
        editor = SignalEditorPanel(window)
        self.addCleanup(editor.deleteLater)
        editor.render()
        editor.change_page(1)
        editor.edit_cell(None)
        editor.paste()
        editor.extract_dialog()
        editor.edit_record()
        self.assertIsNone(editor.apply_axis())
        with self.assertRaisesRegex(ValueError, 'Abrí una señal'):
            editor.staged_signal()
        spectrum = Signal([1, 2], 0., .5, 'Hz', domain='frequency')
        self.assertIsNone(editor.receive(spectrum))
        self.warning.assert_called_once()
        self.assertIsNone(editor.current)
        self.assertFalse(window.project.headers())

    def test_continuous_editor_rejects_wrong_grid_and_rebuilds_clock_once(self):
        window = self.window()
        editor = SignalEditorPanel(window)
        self.addCleanup(editor.deleteLater)
        original = Signal([0, 1, 2, 3], 0., .25, 's', domain='continuous')
        editor.receive(original)
        editor.edit_cell(editor.table.item(1, 0))
        for other in (Signal([1, 2]), original.copy_with(values=[8, 9], step=-.25),
                      original.copy_with(values=[8, 9], step=.5),
                      Signal([8, 9], 0., .25, 'ms', domain='continuous')):
            with self.assertRaisesRegex(ValueError, 'pegado'):
                editor.paste_values(other)
            np.testing.assert_array_equal(editor.current.values, original.values)
            self.assertFalse(editor.pending)
        with self.assertRaisesRegex(ValueError, 'coincidir'):
            editor.paste_values(original.copy_with(values=[8, 9], origin=.125))
        np.testing.assert_array_equal(editor.current.values, original.values)
        self.assertFalse(editor.pending)
        for invalid in ('0', '1e-310'):
            editor.step.setText(invalid)
            editor.render()
            with self.assertRaises(ValueError):
                editor.apply_axis()
            self.assertFalse(window.project.headers())
        editor.origin.setText('1')
        editor.step.setText('-.125')
        edited = editor.apply_axis()
        self.assertEqual(edited.metadata['sample_rate_hz'], 8.)
        self.assertEqual(edited.metadata['time_start_s'], 1.)
        np.testing.assert_allclose(edited.axis, [1., .875, .75, .625])
        self.assertIs(editor.commit(show=True), edited)
        self.assertEqual(len(window.project.headers()), 1)
        np.testing.assert_allclose(original.axis, [0., .25, .5, .75])

    def test_editor_recovers_from_invalid_cells_and_keeps_the_clocked_draft(self):
        from signallab_pc.experimental_edit_dialog import EditRecordDialog
        from signallab_pc.sample_paste_dialog import PasteSignalDialog

        window = self.window()
        editor = SignalEditorPanel(window)
        self.addCleanup(editor.deleteLater)
        source = Signal([1, 2, 3], -1, metadata={'sample_rate_hz': 8, 'time_start_s': .5})
        editor.receive(source)
        editor.table.item(0, 1).setText('bad')
        self.assertEqual(editor.current.values[0], 1)
        self.assertFalse(editor.pending)
        editor.table.setCurrentCell(1, 1)

        def paste(dialog):
            dialog.text.setPlainText('5, 6')
            dialog.apply()
            return dialog.result()

        with patch.object(PasteSignalDialog, 'exec', paste):
            editor.paste()
        np.testing.assert_array_equal(editor.current.values, [1, 5, 6])
        self.assertTrue(editor.pending)
        with patch.object(EditRecordDialog, 'exec', return_value=0):
            editor.edit_record()
        self.assertTrue(editor.pending)
        editor.history.stack.undo()
        np.testing.assert_array_equal(editor.current.values, source.values)
        editor.history.stack.redo()
        editor.origin.setText('bad')
        for action in (editor._commit_clicked, editor.paste, editor.extract_dialog, editor.edit_record):
            with self.subTest(action=action.__name__):
                self.warning.reset_mock()
                action()
                self.warning.assert_called_once()
                self.assertFalse(window.project.headers())
                np.testing.assert_array_equal(editor.current.values, [1, 5, 6])

    def test_extract_dialog_orders_selected_endpoints_on_either_axis(self):
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLineEdit, QTableWidgetSelectionRange

        window = self.window()
        editor = SignalEditorPanel(window)
        self.addCleanup(editor.deleteLater)
        for source, bounds in ((Signal([1, 2, 3, 4], -2), [-1, 0]),
                               (Signal([1, 2, 3, 4], 1., -.25, 's', domain='continuous'), [.5, .75])):
            editor.receive(source)
            editor.table.setRangeSelected(QTableWidgetSelectionRange(1, 1, 2, 1), True)
            def extract(dialog):
                self.assertEqual([float(field.text()) for field in dialog.findChildren(QLineEdit)], bounds)
                dialog.findChild(QDialogButtonBox).accepted.emit()
                return dialog.result()
            with patch.object(QDialog, 'exec', extract):
                editor.extract_dialog()
            result = window.project.get(editor.segment_output.result_ids[0])
            np.testing.assert_equal(result.values, [2, 3])
            self.assertEqual(result.step, source.step)
            self.assertEqual(result.origin, source.axis[1])

    def test_cancel_median_and_reuse_unchanged_parent(self):
        window = self.window()
        editor = SignalEditorPanel(window)
        self.addCleanup(editor.deleteLater)
        editor.receive(Signal([3, 1, 2, 4, 7], -1))
        parent = editor.commit()
        with patch('signallab_pc.signal_editor_panel.QInputDialog.getInt',
                   side_effect=[(3, False), (3, True)]):
            editor.median_dialog()
            self.assertFalse(window._workers)
            editor.median_dialog()
            self.wait_for_calculation(window)
        self.assertIs(editor.applied, parent)
        self.assertEqual(window.project.headers()[-1]['parents'], [editor.parent_id])

    def pending(self,window):
        # Keep the Qt event loop idle until the worker has enqueued its result.
        self.assertTrue(window._thread_pool.waitForDone(10000))
        self.assertEqual(len(window._workers),1)
        return window._workers[0]

    def test_switching_projects_rejects_stale_results_views_and_errors(self):
        window=self.window()
        delivered=[]
        def fail():
            raise ValueError('Entrada de otro proyecto')
        with patch('signallab_pc.runtime_diagnostics.report_error') as report:
            for launch in (window._run_operation,window._run_view_operation):
                for work in (lambda:Signal([42]),fail):
                    previous=window.project
                    launch('Anterior',work,delivered.append)
                    worker=self.pending(window)
                    window.project=Project()
                    self.wait_for_calculation(window)
                    self.assertIn('proyecto cambió',worker.delivery_error)
                    self.assertFalse(previous.headers())
                    self.assertFalse(window.project.headers())
                    self.assertFalse(window.cancel_button.isEnabled())
            report.assert_not_called()
        self.assertEqual(delivered,[])
        window._run_operation('Actual',lambda:Signal([19]),delivered.append)
        self.wait_for_calculation(window)
        self.assertEqual(len(delivered),1)
        self.assertEqual(len(window.project.headers()),1)

    def test_cancelled_delivery_does_not_trigger_automatic_publication(self):
        window=self.window()
        def discard(_):
            raise OperationCancelled('Entrada renovada')
        window._run_operation('Cancelación',lambda:Signal([12]),discard)
        worker=self.pending(window)
        self.wait_for_calculation(window)
        self.assertEqual(worker.delivery_error,'Entrada renovada')
        self.assertFalse(window.project.headers())
        self.assertIsNone(window._result_journal)

    def test_project_replaced_inside_callback_never_collects_into_its_successor(self):
        window=self.window()
        for failed in (True,False):
            original=window.project
            def replace(_):
                window.project=Project()
                if failed:
                    raise ValueError('No se pudo presentar el informe')
            with patch('signallab_pc.runtime_diagnostics.report_error') as report:
                window._run_operation('Entrega',lambda:Signal([7]),replace)
                worker=self.pending(window)
                self.wait_for_calculation(window)
                self.assertEqual(report.call_count,int(failed))
            self.assertTrue(worker.delivery_error)
            self.assertFalse(original.headers())
            self.assertFalse(window.project.headers())
            self.assertIsNone(window._result_journal)

    def test_close_is_refused_while_queued_and_cancel_discards_pending_result(self):
        window=self.window()
        delivered=[]
        window._run_operation('Primer cálculo',lambda:Signal([1]),delivered.append)
        worker=self.pending(window)
        self.assertFalse(window.close())
        self.assertIsNone(window._run_operation('Segundo cálculo',lambda:2,delivered.append))
        window._cancel_operations()
        self.wait_for_calculation(window)
        self.assertTrue(worker.cancel_event.is_set())
        self.assertFalse(window.project.headers())
        self.assertFalse(delivered)

    def test_median_tracks_the_table_revision_and_registers_a_single_output(self):
        window=self.window()
        panel=SignalEditorPanel(window)
        panel.setParent(window)
        panel.receive(Signal([3,1,2,4,7],-1))
        with patch('signallab_pc.signal_editor_panel.QInputDialog.getInt',return_value=(3,True)):
            for change in (lambda:panel.table.item(2,1).setText('8'),
                           lambda:panel.name.setText('Nueva señal'),panel.history.stack.undo):
                panel.median_dialog()
                worker=self.pending(window)
                change()
                self.wait_for_calculation(window)
                self.assertIn('Cambió la entrada',worker.delivery_error)
                self.assertFalse(window.project.headers())
            panel.median_dialog()
            self.wait_for_calculation(window)
        source,output=window.project.headers()
        self.assertEqual(output['parents'],[source['id']])
        self.assertEqual(output['operation'],'median_filter')
        np.testing.assert_array_equal(window.project.get(source['id']).values,[3,1,8,4,7])
        np.testing.assert_array_equal(window.project.get(output['id']).values,[3,3,4,7,7])
        self.assertTrue(panel.pending)
