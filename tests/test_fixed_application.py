"""Exercise the actual routes from Python, the headless command, and Qt."""

from contextlib import contextmanager
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from signallab_pc import session
from signallab_pc.execution import ExecutionContext
from signallab_pc.fixed_application import FixedRequest, run_fixed, store_fixed
from signallab_pc.fixed_point import FixedWord
from signallab_pc.jobs import OperationCancelled
from signallab_pc.precision import Encoding
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError


class FixedApplicationTests(unittest.TestCase):
    def test_headless_cli_persists_same_exact_receipt_as_python(self):
        base = Encoding('fixed', 3, 1)
        word = FixedWord(base, 7)
        state = FixedWord(Encoding('fixed', 5, 2), 1)
        request = FixedRequest('mac', base, (word, word, state))
        expected = run_fixed(request).document()
        self.assertEqual(expected['accumulator']['code'], '50')
        self.assertEqual(expected['output']['pattern'], '0x7')
        self.assertFalse(expected['intermediate_overflows'])
        self.assertTrue(expected['final_overflow'])
        guard_qt = '''
import sys
from signallab_pc.__main__ import main
status = main(sys.argv[1:])
assert not any(name.startswith(("PySide6", "PyQt6")) for name in sys.modules)
raise SystemExit(status)
'''
        with TemporaryDirectory() as folder:
            source = Path(folder, 'request.json')
            output = Path(folder, 'result.slproj')
            source.write_text(json.dumps(request.document()), encoding='utf-8')
            result = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', guard_qt, 'fixed',
                                     '--request', str(source), '--output', str(output)],
                                    capture_output=True, text=True, encoding='utf-8', timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            project, _ = session.load(output)
            receipt = json.loads(result.stdout)
            self.assertEqual(receipt['request_sha256'], expected['request_sha256'])
            self.assertEqual(project.get(receipt['result_id']), expected)

    def test_rejected_budget_and_cancel_at_the_commit_leave_project_untouched(self):
        request = FixedRequest('convert', Encoding('fixed', 2, 3), value=Fraction(3, 16))
        self.assertEqual(FixedRequest.from_document(request.document()), request)
        with self.assertRaises(ResourceLimitError):
            run_fixed(request, context=ExecutionContext(max_work_bytes=100))
        cancel = Event()

        class CancelAtCommitProject(Project):
            @contextmanager
            def stage_records(self, *, before_commit):
                with super().stage_records(before_commit=before_commit) as staged:
                    yield staged
                    cancel.set()

        project = CancelAtCommitProject()
        before = project.document()
        with self.assertRaises(OperationCancelled):
            store_fixed(project, run_fixed(request), context=ExecutionContext(cancel=cancel))
        self.assertEqual(project.document(), before)
        self.assertFalse(project.dirty)
        key = store_fixed(project, run_fixed(request))
        self.assertEqual(project.get(key)['output']['code'], '2')

    def test_desktop_action_uses_same_contract_and_keeps_its_draft(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.precision_panel import PrecisionPanel
        from signallab_pc.model import Signal
        from signallab_pc.session_fields import controls

        app = QApplication.instance() or QApplication([])

        class Window:
            project = Project()

            def _run_operation(self, label, work, accept):
                accept(work())

            def refresh_project(self):
                pass

        window = Window()
        panel = PrecisionPanel(window)
        try:
            panel.study.setCurrentIndex(3)
            fields = panel.exact_controls.fields
            fields['output_fraction'].setText('3')
            fields['a_value'].setText('3/16')
            panel.calculate_exact(panel.result_state.snapshot())
            self.assertEqual(window.project.get(panel.result_id), run_fixed(panel.exact_controls.request()).document())
            self.assertEqual(panel.result['output']['value'], '1/4')
            self.assertIn('1/4', panel.report.toPlainText())
            self.assertIn('fields.fixed_a_value', controls(panel))
            panel.study.setCurrentIndex(4)
            panel.quantization_input.set_source(Signal([.375, .625], origin=-2))
            panel.integer_bits.setText('1')
            panel.fractional_bits.setText('2')
            panel.rounding.setCurrentIndex(panel.rounding.findData('nearest_even'))
            panel.calculate_quantization(panel.result_state.snapshot())
            self.assertEqual(window.project.get(panel.result_id)['codes'], [2, 2])
            self.assertTrue(panel.canvas._signallab_has_plot_result)
            panel.study.setCurrentIndex(2)
            panel.operation_rounding.setCurrentIndex(2)
            panel.input.set_source(Signal([0],origin=4))
            panel.b.setText('1')
            panel.a.setText('1, 0.75')
            panel.fixed_filter_controls.structure.setCurrentIndex(panel.fixed_filter_controls.structure.findData('direct_ii'))
            panel.initial.setText('1/4')
            panel.tail.setText('8')
            panel.calculate()
            recorded=window.project.get(panel.result_id)
            self.assertEqual(recorded['cycle']['period'],2)
            self.assertIn('Ciclo confirmado',panel.report.toPlainText())
        finally:
            panel.deleteLater()
            app.processEvents()
