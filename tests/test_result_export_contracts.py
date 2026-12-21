"""Exercise the real conflict dialog and reopen the resulting signal files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from signallab_pc.data_import import signal_export_path
from signallab_pc.model import Signal
from signallab_pc.storage import load_json
from signallab_pc.toolbox import ResultView
from test_desktop_session import DesktopSessionFixture


class ResultExportContracts(DesktopSessionFixture):
    def test_format_mismatch_preserves_the_destination_in_results_and_project(self):
        window = self.window()
        source = Signal([1, 2j], origin=-3, metadata={'sample_rate_hz': 1200})
        window.publish(source, operation='Entrada')
        window.show_menu('Proyecto')
        window.project_list.setCurrentRow(0)
        view = ResultView()
        self.addCleanup(view.deleteLater)
        view.result = source
        with TemporaryDirectory() as folder:
            target = Path(folder) / 'datos.npy'
            target.write_bytes(b'original')
            for action, choice in [(view.export, 'Señal SignalLab (*.json)'),
                                   (window.export_selected, 'Resultado con dependencias (*.json)'),
                                   (window.export_selected, 'Tabla CSV (*.csv)')]:
                with self.subTest(choice=choice), patch.object(QFileDialog, 'getSaveFileName',
                        return_value=(str(target), choice)), patch.object(QMessageBox, 'warning') as warning:
                    action()
                    self.assertIn('extensión', warning.call_args.args[2])
                    self.assertEqual(target.read_bytes(), b'original')
                    self.assertEqual(list(target.parent.iterdir()), [target])
            self.assertEqual(signal_export_path('señal.JSON','Señal SignalLab (*.json)'), Path('señal.JSON'))

    def test_real_batch_conflict_dialog_preserves_pairs_and_metadata(self):
        view = ResultView()
        self.addCleanup(view.deleteLater)
        view.operation = 'parity'
        view.result = (Signal([2, 0, 2], -1, metadata={'sample_rate_hz': 8000}),
                       Signal([-1j, 0, 1j], -1, metadata={'sample_rate_hz': 8000}))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            original = root / 'x_par.json'
            original.write_bytes(b'original')
            for choice in ('cancel', 'rename', 'replace'):
                observed = []

                def choose():
                    dialog = QApplication.activeModalWidget()
                    if not isinstance(dialog, QMessageBox):
                        if dialog is not None:
                            dialog.reject()
                        return
                    observed.append((dialog.text(), dialog.defaultButton().text()))
                    if choice == 'cancel':
                        dialog.reject()
                        return
                    role = (QMessageBox.ButtonRole.AcceptRole if choice == 'rename'
                            else QMessageBox.ButtonRole.DestructiveRole)
                    button = next((b for b in dialog.buttons() if dialog.buttonRole(b) == role), None)
                    if button is None:
                        dialog.reject()
                    else:
                        button.click()

                with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(root / 'x'), 'Señal SignalLab (*.json)')):
                    QTimer.singleShot(0, choose)
                    view.export()
                self.assertEqual(len(observed), 1)
                self.assertIn(original.name, observed[0][0])
                self.assertEqual(observed[0][1], 'Renombrar todo el lote')
                if choice != 'replace':
                    self.assertEqual(original.read_bytes(), b'original')
                if choice == 'cancel':
                    self.assertEqual(list(root.iterdir()), [original])
                    continue
                stem = 'x (1)' if choice == 'rename' else 'x'
                for label, expected in zip(('par', 'impar'), view.result):
                    saved = load_json(root / f'{stem}_{label}.json')
                    np.testing.assert_array_equal(saved.values, expected.values)
                    np.testing.assert_array_equal(saved.axis, [-1, 0, 1])
                    self.assertEqual(saved.metadata['sample_rate_hz'], 8000)
            self.assertEqual(len(list(root.iterdir())), 4)
