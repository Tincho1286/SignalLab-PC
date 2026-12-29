import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from numpy.testing import assert_allclose

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QThread, QElapsedTimer
from PySide6.QtTest import QTest

from signallab_pc.ui import SignalLabWindow
from signallab_pc.model import Signal


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = SignalLabWindow()

    def tearDown(self):
        self.window._thread_pool.waitForDone()
        self.app.processEvents()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def finish(self):
        timer = QElapsedTimer(); timer.start()
        while self.window._workers and timer.elapsed() < 10000:
            QTest.qWait(10)
        self.assertFalse(self.window._workers, "El worker no devolvió el resultado")

    def test_worker_result_returns_to_gui_thread(self):
        threads = []
        self.window._run_operation("Prueba", lambda: 42,
            lambda value: threads.append((value, QThread.currentThread() == self.app.thread())))
        self.finish()
        self.assertEqual(threads, [(42, True)])

    def test_filter_design_and_impulse_reach_main_signal(self):
        panel = self.window.systems_panel
        panel.design_fir(); self.finish()
        self.assertEqual(len(panel.system.b), 51)
        panel.fields["count"].setText("80")
        panel.excitation("impulse"); self.finish()
        self.assertEqual(self.window.signal.values.size, 80)
        self.assertAlmostEqual(self.window.signal.values[25].real, .2)

    def test_table_edits_preserve_the_other_component_at_full_precision(self):
        from PySide6.QtCore import Qt
        import math
        self.window._set_signal(Signal([complex(math.pi,math.e)]))
        table=self.window.table
        self.assertFalse(table.item(0,3).flags() & Qt.ItemFlag.ItemIsEditable)
        table.item(0,1).setText('4')
        self.assertEqual(self.window.signal.values[0],complex(4,math.e))
        table.item(0,1).setText(repr(math.pi))
        table.item(0,2).setText('-3')
        self.assertEqual(self.window.signal.values[0],complex(math.pi,-3))
        with patch('signallab_pc.ui.QMessageBox.warning') as warning:
            table.item(0,1).setText('nan')
            warning.assert_called_once()
        self.assertEqual(self.window.signal.values[0],complex(math.pi,-3))

    def test_paged_table_edit_targets_absolute_sample(self):
        self.window._set_signal(Signal([0]*4001))
        self.window._change_table_page(1)
        with patch("signallab_pc.ui.QMessageBox.warning") as warning:
            self.window.table.item(3, 1).setText("7")
            self.assertFalse(warning.called)
        self.assertEqual(self.window.signal.values[2003], 7)
        self.assertEqual(self.window.signal.values[3], 0)

    def test_empty_bank_and_missing_input_never_start_a_worker(self):
        window = self.window
        with patch('signallab_pc.ui.QMessageBox.information') as info:
            window._reuse_last()
            self.assertEqual(window.tabs.currentIndex(), 3)
            for operation in (window._show_energy, window._show_dft, window._show_idft,
                              window._show_shift, window._show_scale, window._show_reverse,
                              window._show_even_odd, window._export_csv, window._export_json):
                with self.subTest(operation=operation.__name__):
                    info.reset_mock()
                    operation()
                    info.assert_called_once()
                    self.assertFalse(window._workers)
            window._binary_operation('correlation')
            window._edit_sample()
            window._edit_origin()
        self.assertIsNone(window.signal)
        self.assertFalse(window.signal_bank)

    def test_compatibility_catalog_routes_real_tree_items(self):
        from PySide6.QtCore import Qt

        window = self.window
        def navigate(label):
            items = window.tree.findItems(label, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive)
            self.assertTrue(items, label)
            window._navigation_clicked(items[0], 0)

        navigate('Transformadas')
        self.assertEqual(window.page_title.text(), 'Transformadas')
        self.assertIn('Laplace', window.page_subtitle.text())
        for label, destination in (
            ('Diseñar FIR por ventanas', window.systems_tab),
            ('Conceptos y clasificación', window.theory_tab),
            ('Resolver ecuación en diferencias', window.systems_tab),
            ('Serie de Fourier continua', window.fourier_tab),
            ('Diagramas de Bode H(jw)', window.systems_tab),
            ('Analizar Nyquist y aliasing', window.sampling_tab),
            ('Bilineal: H(s) a H(z)', window.systems_tab),
            ('Z inversa: X(z) a x[n]', window.symbolic_tab),
            ('Volver al inicio', 0),
            ('Abrir carpeta de intercambio', 3),
            ('Crear secuencia x[n]', 0),
        ):
            with self.subTest(label=label):
                navigate(label)
                self.assertEqual(window.tabs.currentIndex(), destination)
        self.assertEqual(window.symbolic_panel.operation.currentIndex(), 3)
        with patch('signallab_pc.ui.QMessageBox.information') as info:
            navigate('Dependencias y distribución')
            self.assertIn('NumPy', info.call_args.args[2])
            navigate('Convolución continua numérica')
            self.assertIn('Convolución continua numérica', info.call_args.args[2])
        with patch('signallab_pc.ui.QInputDialog.getItem', return_value=('', False)):
            navigate('Convolución y correlación')
        self.assertFalse(window._workers)

    def test_window_measures_and_parity_keep_both_components(self):
        window = self.window
        window.expression.setText('n+1')
        window.origin.setText('-1')
        window.count.setText('3')
        window._create_signal()
        self.finish()
        source = window.signal
        assert_allclose(source.values, [0, 1, 2])
        with patch('signallab_pc.ui.QMessageBox.information') as info:
            window._show_energy()
            self.finish()
            self.assertIn('Energía de ventana E = 5', info.call_args.args[2])
            self.assertIs(window.signal, source)
            window._show_even_odd()
            self.finish()
        even = window.signal
        odd = list(window.signal_bank.values())[-1]
        self.assertEqual((even.origin, odd.origin), (-1, -1))
        assert_allclose(even.values, [1, 1, 1])
        assert_allclose(odd.values, [-1, 0, 1])
        assert_allclose(even.values + odd.values, source.values)

    def test_complex_record_edit_transform_and_reuse(self):
        window = self.window
        window.mode_buttons.button(1).click()
        window.values.setText('1,2,3')
        window.origin.setText('-1')
        window._create_signal()
        original = window.signal
        window.edit_idx.setText('1')
        window.edit_value.setText('3-2i')
        window._edit_sample()
        window.edit_origin.setText('-3')
        window._edit_origin()
        self.assertEqual(window.signal.origin, -3)
        assert_allclose(window.signal.values, [1, 3-2j, 3])
        with patch('signallab_pc.ui.QInputDialog.getText', return_value=('1', True)):
            window._show_shift()
            self.finish()
        self.assertEqual(window.signal.origin, -2)
        window._show_reverse()
        self.finish()
        self.assertEqual(window.signal.origin, 0)
        with patch('signallab_pc.ui.QInputDialog.getText', return_value=('2i', True)):
            window._show_scale()
            self.finish()
        assert_allclose(window.signal.values, [6j, 4+6j, 2j])
        with patch('signallab_pc.ui.QInputDialog.getItem', return_value=(original.name, True)):
            window._reuse_last()
        self.assertIs(window.signal, original)
        assert_allclose(original.values, [1, 2, 3])

    def test_dft_padding_uses_record_offsets_and_inverse_starts_at_zero(self):
        window = self.window
        window._set_signal(Signal([1, 2], -3))
        with patch('signallab_pc.ui.QInputDialog.getText', return_value=('4', True)):
            window._show_dft()
            self.finish()
        assert_allclose(window.signal.values, [-1, 1+2j, 3, 1-2j])
        window._show_idft()
        self.finish()
        self.assertEqual(window.signal.origin, 0)
        assert_allclose(window.signal.values, [1, 2, 0, 0], atol=1e-14)

    def test_binary_dialog_models_preserve_their_index_conventions(self):
        window = self.window
        for operation, choices, origin, expected in (
            ('convolution', ['Lineal: soporte completo'], -1, [1, 3, 2]),
            ('convolution', ['Circular: relleno a longitud máxima, eje desde cero'], 0, [3, 3]),
            ('correlation', ['Cruzada lineal', 'Suma'], -2, [1, 3, 2]),
            ('correlation', ['Auto periódica (promedio)', 'Promedio por longitud'], 0, [2.5, 2]),
        ):
            with self.subTest(choices=choices):
                window._set_signal(Signal([1, 2], -1))
                with (patch('signallab_pc.ui.QInputDialog.getItem',
                            side_effect=[(choice, True) for choice in choices]),
                      patch('signallab_pc.ui.QInputDialog.getText',
                            side_effect=[('1,1', True), ('0', True)]) as prompt):
                    window._binary_operation(operation)
                    self.finish()
                self.assertEqual(prompt.call_count, 0 if choices[0].startswith('Auto') else 2)
                self.assertEqual(window.signal.origin, origin)
                assert_allclose(window.signal.values, expected)

    def test_cancel_each_binary_input_preserves_active_record(self):
        window = self.window
        source = Signal([1, 2], -1)
        window._set_signal(source)
        for operation, answers in (
            ('correlation', []), ('correlation', ['Cruzada lineal']),
            ('convolution', []), ('sum', []), ('sum', ['1,1']),
        ):
            with self.subTest(operation=operation, answers=answers):
                responses = [(answer, True) for answer in answers] + [('', False)]
                with (patch('signallab_pc.ui.QInputDialog.getItem', side_effect=responses),
                      patch('signallab_pc.ui.QInputDialog.getText', side_effect=responses)):
                    window._binary_operation(operation)
                self.assertFalse(window._workers)
                self.assertIs(window.signal, source)
        with patch('signallab_pc.ui.QInputDialog.getText', return_value=('', False)):
            window._show_dft()
            window._show_shift()
            window._show_scale()
        self.assertFalse(window._workers)
        self.assertIs(window.signal, source)

    def test_json_and_csv_round_trip_and_empty_bank_recovery(self):
        from signallab_pc.storage import load_csv

        window = self.window
        source = Signal([1+2j, -3j], -2)
        window._set_signal(source)
        with TemporaryDirectory() as directory:
            record = Path(directory) / 'señal.json'
            table = record.with_suffix('.csv')
            with patch('signallab_pc.ui.QFileDialog.getSaveFileName',
                       side_effect=[(str(record), ''), (str(table), ''), ('', ''), ('', '')]):
                window._export_json()
                window._export_csv()
                window._export_csv()
                window._export_json()
            self.assertEqual(window.last_path, record)
            self.assertEqual(window.exchange_path.text(), str(table))
            loaded = load_csv(table)
            self.assertEqual(loaded.origin, -2)
            assert_allclose(loaded.values, source.values)
            window.signal_bank.clear()
            window.signal = None
            window._reuse_last()
            assert_allclose(window.signal.values, source.values)
            window._set_signal(Signal([0]))
            with patch('signallab_pc.ui.QFileDialog.getOpenFileName',
                       side_effect=[('', ''), (str(record), '')]):
                window._import_dialog()
                self.assertEqual(window.signal.values.size, 1)
                window._import_dialog()
            self.assertEqual(window.tabs.currentIndex(), 1)
            self.assertEqual(window.signal.origin, -2)
            assert_allclose(window.signal.values, source.values)


if __name__ == "__main__":
    unittest.main()
