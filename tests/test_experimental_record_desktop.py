"""Clocked edits and calibrated readings through the ordinary desktop tools."""

import numpy as np

from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
from signallab_pc.model import Signal
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class ExperimentalRecordDesktopTests(DesktopSessionFixture):
    def test_clocked_edit_options_and_fractional_delay_report(self):
        from signallab_pc.experimental_edit_dialog import EditRecordDialog

        route = ROUTES['signal_editor', 0]
        host, editor = self.tool(route)
        context = ExperimentalContext(ExperimentalClock(16., 0, .5, 'hardware'),
                                      representation='real', amplitude_units='V')
        source = SampleBlock(np.arange(128.), 0, context).to_signal('Entrada')
        host.send_signal(source, host.publish(source, operation='Entrada'), route)
        dialog = EditRecordDialog(editor, editor.current.copy_with())
        self.addCleanup(dialog.deleteLater)
        dialog.repetitions.setText('3')
        self.assertEqual(dialog.options('repeat'), {'repetitions': 3})
        dialog.amplitude.setText('2')
        dialog.phase.setText('pi/2')
        self.assertEqual(dialog.options('gain'), {'amplitude': 2., 'phase_rad': np.pi/2})
        dialog.target.setText('3/4')
        self.assertEqual(dialog.options('normalize')['target'], .75)
        dialog.operation.setCurrentIndex(dialog.operation.findData('delay'))
        dialog.delay.setText('3/2')
        dialog.half_length.setText('2')
        before = host.project.headers()
        dialog.submit()
        self.assertFalse(dialog.issue.isHidden())
        self.assertEqual(host.project.headers(), before)
        dialog.half_length.setText('16')
        dialog.submit()
        self.wait_for_calculation(host)
        key, = editor.output.result_ids
        result = host.project.get(key)
        self.assertEqual(result.metadata['experimental_edit']['delay_samples'], 1.5)
        np.testing.assert_array_equal(editor.current.values, source.values)

    def tool(self, route):
        host = self.window()
        host.show()
        host.open_tool(route)
        return host, host.pages[route].panel

    def test_concatenation_is_atomic_and_reusable_with_verified_inputs(self):
        from signallab_pc.experimental_edit_dialog import EditRecordDialog

        route = ROUTES['signal_editor',0]
        host, editor = self.tool(route)
        context = ExperimentalContext(ExperimentalClock(16.,-4,.5,'hardware'), representation='real', amplitude_units='V')
        first = SampleBlock([1,2],-4,context).to_signal('Tramo A')
        adjacent = SampleBlock([3,4],-2,context).to_signal('Tramo B')
        wrong = adjacent.copy_with(origin=0,metadata=context.signal_metadata(0))
        first_id = host.publish(first,operation='Entrada de prueba')
        second_id = host.publish(adjacent,operation='Entrada de prueba')
        host.send_signal(first,first_id,route)
        self.assertTrue(editor.record_operations.isEnabled())
        dialog = EditRecordDialog(editor,editor.current.copy_with())
        self.addCleanup(dialog.deleteLater)
        dialog.other.set_source(wrong)
        before = host.project.headers()
        dialog.submit()
        self.wait_for_calculation(host)
        self.assertIn('segmentos contiguos',host.pages[route].workspace.input_issue.message.text())
        self.assertEqual(host.project.headers(),before)

        dialog.other.set_source(adjacent,second_id)
        dialog.submit()
        self.wait_for_calculation(host)
        output_id, = editor.output.result_ids
        output = host.project.get(output_id)
        np.testing.assert_array_equal(output.values,[1,2,3,4])
        np.testing.assert_array_equal(editor.current.values,[1,2])
        self.assertEqual(host.project.headers('signal')[-1]['parents'],[first_id,second_id])
        self.assertEqual(output.metadata['time_start_s'],.5)
        dft = ROUTES['basic','dft']
        host.send_signal(output,output_id,dft)
        input_signal = host.pages[dft].first.read(register=False)
        self.assertEqual(input_signal.metadata['amplitude_units'],'V')
        self.assertEqual(input_signal.origin,-4)

    def test_relabeling_keeps_physical_time_and_measurement_uses_the_selected_interval(self):
        host, editor = self.tool(ROUTES['signal_editor',0])
        clock = ExperimentalClock(4.,-4,2.,'recorded')
        context = ExperimentalContext(clock, representation='real', amplitude_units='V', calibrated_watts_per_unit2=2.)
        source = SampleBlock([9,0,2,0,9],-4,context).to_signal()
        editor.receive(source,host.publish(source))
        editor.origin.setText('10')
        edited = editor.commit()
        block = SampleBlock.from_signal(edited)
        self.assertEqual(block.context.clock.time_at(10),2.)
        self.assertEqual(block.context.clock.time_at(11),2.25)
        route = ROUTES['basic','measures']
        host.send_signal(edited,editor.parent_id,route)
        panel = host.pages[route].panel
        panel.low.setText('11');panel.high.setText('13')
        panel.calculate()
        self.wait_for_calculation(host)
        report = panel.result['experimental_measurements']
        self.assertEqual(report['peaks'][0]['index'],12)
        self.assertAlmostEqual(report['average_power_watts']['value'],8/3)
        self.assertAlmostEqual(report['papr'],3.)
        self.assertIn('Potencia media calibrada (W)',panel.report.toPlainText())
