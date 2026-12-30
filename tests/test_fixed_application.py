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


class SynchronousWindow:
    def __init__(self):
        self.project = Project()

    def _run_operation(self, label, work, accept):
        accept(work())

    def refresh_project(self):
        pass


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

    def test_precision_output_exports_reference_and_ignores_results_from_a_closed_project(self):
        from PySide6.QtWidgets import QApplication,QFileDialog
        from signallab_pc.precision_panel import PrecisionPanel
        from signallab_pc.filters import Transfer
        from signallab_pc.model import Signal
        from unittest.mock import patch
        import csv
        app=QApplication.instance() or QApplication([])
        window=SynchronousWindow()
        panel=PrecisionPanel(window)
        try:
            with self.assertRaisesRegex(ValueError,'H'):
                panel.set_system(Transfer([1],[1,1],'analog'))
            panel.export_result()
            panel.study.setCurrentIndex(4)
            panel.quantization_input.set_source(Signal([0,.5,-.25],origin=-1))
            panel.quantization_float.setCurrentIndex(panel.quantization_float.findData('float32'))
            panel.calculate_quantization(panel.result_state.snapshot())
            self.assertIn('Referencia de coma flotante',panel.report.toPlainText())
            self.assertEqual(panel.result['metrics']['float_comparison']['overflow_count'],0)
            self.assertEqual(panel.result['metrics']['float_comparison']['mse_exact'],'0')
            pending=[]
            with patch.object(window,'_run_operation',side_effect=lambda label,job,accept:pending.append((job,accept))):
                panel.calculate_quantization(panel.result_state.snapshot())
            job,accept=pending.pop()
            window.project=Project()
            accept(job())
            self.assertFalse(window.project.headers())
            window.publish=window.project.add
            panel.study.setCurrentIndex(1)
            panel.set_system(Transfer([1],[1,-.5]))
            with patch('signallab_pc.precision_panel.show_input_error',side_effect=lambda parent,title,error: self.fail(str(error))):
                panel.calculate()
            with TemporaryDirectory() as folder:
                path=Path(folder)/'coefficients.csv'
                with patch.object(QFileDialog,'getSaveFileName',return_value=('', '')) as save,\
                     patch('PySide6.QtWidgets.QMessageBox.warning',side_effect=lambda *args:self.fail(args[-1])):
                    panel.export_result()
                    self.assertFalse(path.exists())
                    save.return_value=(str(path),'')
                    panel.export_result()
                with path.open(encoding='utf8',newline='') as stream:
                    rows=list(csv.DictReader(stream))
                # a[0] is fixed to unity and is not quantized.
                self.assertEqual({row['coefficient']:float(row['stored']) for row in rows},
                                 {'b[0]':1.,'a[1]':-.5})
        finally:
            panel.deleteLater()
            app.processEvents()

    def test_quantization_profiles_and_rejected_edits_preserve_the_record(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.fixed_quantization import MAX_PROFILES, MAX_VECTOR_WORD_BITS
        from signallab_pc.model import Signal
        from signallab_pc.precision_panel import PrecisionPanel
        from signallab_pc.validation import FieldError

        app = QApplication.instance() or QApplication([])

        window = SynchronousWindow()
        panel = PrecisionPanel(window)
        try:
            panel.study.setCurrentIndex(4)
            panel.quantization_input.set_source(Signal([-.125, .375, .625, 1.125], origin=-3))
            panel.integer_bits.setText('1')
            panel.fractional_bits.setText('2')
            panel.rounding.setCurrentIndex(panel.rounding.findData('nearest_even'))
            sweep = panel.quantization_sweep
            sweep.setCurrentIndex(sweep.findData('overflow'))
            panel.calculate_quantization(panel.result_state.snapshot())
            self.assertEqual(panel._quantization_selection.count(), 2)
            self.assertIn('Comparación de perfiles', panel.report.toPlainText())
            for index, codes in enumerate(([0, 2, 2, 3], [0, 2, 2, -4])):
                panel._quantization_selection.setCurrentIndex(index)
                self.assertEqual(window.project.get(panel.result_id)['codes'], codes)
                self.assertEqual(panel.quantization_results[index].output.origin, -3)
            before = window.project.headers()
            panel.show_quantization(-1)
            self.assertEqual(panel.result['codes'], [0, 2, 2, -4])
            for mode, values, expected in (
                ('width', '3, 4, 4', [(1, 2), (2, 2)]),
                ('fraction', '1, 3', [(1, 1), (1, 3)]),
                ('amplitude', '1/2, 2', [(1, 2), (1, 2)]),
            ):
                sweep.setCurrentIndex(sweep.findData(mode))
                panel.quantization_values.setText(values)
                profiles = panel.quantization_profiles()
                self.assertEqual([(p.encoding.integer_bits, p.encoding.fractional_bits)
                                  for p in profiles], expected)
            self.assertEqual([p.amplitude for p in profiles], [Fraction(1, 2), 2])
            sweep.setCurrentIndex(sweep.findData('rounding'))
            profiles = panel.quantization_profiles()
            self.assertEqual({p.encoding.rounding for p in profiles},
                             {'round', 'truncate', 'floor', 'ceil', 'nearest_even', 'nearest_up'})
            sweep.setCurrentIndex(sweep.findData('width'))
            for value in ('2', '5/2', '-1', str(MAX_VECTOR_WORD_BITS+1),
                          ','.join(str(i+3) for i in range(MAX_PROFILES+1))):
                panel.quantization_values.setText(value)
                with self.assertRaises(FieldError):
                    panel.calculate_quantization(panel.result_state.snapshot())
            panel.integer_bits.setText(str(MAX_VECTOR_WORD_BITS))
            with self.assertRaises(FieldError):
                panel.quantization_profiles()
            self.assertEqual(window.project.headers(), before)
        finally:
            panel.deleteLater()
            app.processEvents()

    def test_coefficient_table_preserves_binary_point_and_full_tooltip(self):
        from PySide6.QtCore import Qt
        from signallab_pc.precision_panel import CoefficientTable

        table = CoefficientTable()
        word = '11' + '1' * 14
        text = '1' * 150
        table.set_rows([{'coefficient': text, 'word': word, 'original': .125}],
                       Encoding('fixed', 2, 14, 'nearest_even'))
        self.assertEqual(table.data(table.index(0, 6)), '11.' + '1' * 14)
        self.assertEqual(table.data(table.index(0, 2)), '0.125')
        self.assertIn('…', table.data(table.index(0, 0)))
        self.assertEqual(table.data(table.index(0, 0), Qt.ItemDataRole.ToolTipRole), text)
        self.assertIsNone(table.data(table.index(0, 0), Qt.ItemDataRole.DecorationRole))
        self.assertIsNone(table.data(table.index(1, 0)))
        table.set_rows([{'word': word}])
        self.assertEqual(table.data(table.index(0, 6)), word)

    def test_precision_panel_preserves_exact_errors_outside_the_plot_range(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.precision_panel import PrecisionPanel
        from signallab_pc.model import Signal

        app = QApplication.instance() or QApplication([])
        panel = PrecisionPanel(SynchronousWindow())
        try:
            panel.study.setCurrentIndex(4)
            panel.quantization_input.set_source(Signal([1e308, -1e308]))
            panel.quantization_amplitude.setText('2')
            panel.calculate_quantization(panel.result_state.snapshot())
            self.assertIsNone(panel.quantization_results[0].error)
            self.assertIn('Error fuera del rango', panel.figure.axes[1].texts[0].get_text())
            self.assertGreater(Fraction(panel.result['metrics']['max_absolute_error_exact']), 10**308)
            self.assertEqual(sum(panel.result['metrics']['distribution']['bin_counts']), 2)
        finally:
            panel.deleteLater()
            app.processEvents()

    def test_sweep_preserves_edited_filter_provenance_and_ignores_stale_delivery(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.precision_panel import PrecisionPanel
        from signallab_pc.filters import Transfer
        from signallab_pc.model import Signal
        from unittest.mock import patch

        app = QApplication.instance() or QApplication([])
        window = SynchronousWindow()
        panel = PrecisionPanel(window)
        try:
            panel.study.setCurrentIndex(2)
            panel.operation_rounding.setCurrentIndex(2)
            source = Transfer([1], [1])
            parent = window.project.add(source)
            panel.set_system(source, parent)
            panel.b.setText('0.5')
            panel.input.set_source(Signal([1, -1, 0]))
            panel.tail.setText('0')
            panel.fixed_filter_controls.cast_sums.setChecked(True)
            panel.fixed_filter_controls.sweep.setText('16, 20')
            pending = []
            with patch.object(window, '_run_operation',
                              side_effect=lambda label, job, accept: pending.append((job, accept))):
                panel.calculate()
            job, accept = pending.pop()
            results = job()
            self.assertEqual(len(results), 2)
            panel.input.set_source(Signal([0, 0, 1]))
            accept(results)
            self.assertIn('Barrido de acumuladores', panel.report.toPlainText())
            self.assertIsNone(panel.input.reference_id)
            self.assertEqual(window.project.get(parent).b[0], 1)
            self.assertEqual(list(results[0].output.values.real), [.5, -.5, 0])
            window.project = Project()
            accept(results)
            self.assertFalse(window.project.headers())
        finally:
            panel.deleteLater()
            app.processEvents()

    def test_desktop_action_uses_same_contract_and_keeps_its_draft(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.precision_panel import PrecisionPanel
        from signallab_pc.model import Signal
        from signallab_pc.session_fields import controls

        app = QApplication.instance() or QApplication([])

        window = SynchronousWindow()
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
