"""Exercise the interval between computation and queued GUI delivery."""
from unittest.mock import patch

import numpy as np

from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.signal_editor_panel import SignalEditorPanel
from test_desktop_session import DesktopSessionFixture


class DesktopDelivery(DesktopSessionFixture):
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
