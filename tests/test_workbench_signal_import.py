"""Exercise tabular imports with real files, units and project handoffs."""
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog
from scipy.io import savemat

from signallab_pc.csv_import_dialog import CsvImportDialog
from signallab_pc.matlab_import_dialog import MatlabImportDialog
from signallab_pc.model import Signal
from signallab_pc.numpy_import_dialog import NumpyImportDialog
from signallab_pc.project import Project
from signallab_pc.project_picker import ProjectPicker
from signallab_pc.storage import save_csv, save_json
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class SignalImportContracts(DesktopSessionFixture):
    def test_matlab_absolute_clock_can_be_supplied_from_the_dialog(self):
        path=self.path/'absolute.mat'
        t=1_700_000_000.+np.arange(257)/48000
        savemat(path,dict(t=t,x=np.arange(257)))
        dialog=MatlabImportDialog(path,'discrete',self.window())
        self.assertEqual(dialog.axis.currentData(),'t')
        self.assertFalse(dialog.rate.isHidden())
        dialog.rate.setText('48000')
        with patch('signallab_pc.matlab_import_dialog.QMessageBox.warning',side_effect=AssertionError):
            dialog.load()
        self.assertEqual(dialog.result_signal.metadata['sample_rate_hz'],48000.)
        self.assertEqual(dialog.result_signal.metadata['time_start_s'],t[0])
        np.testing.assert_array_equal(dialog.result_signal.values,np.arange(257))

    def test_seconds_mistaken_for_indices_can_be_retried_without_losing_channel(self):
        path=self.path/'axis.mat'
        savemat(path,dict(t=np.arange(32)/48000,x=np.arange(64).reshape(32,2)))
        dialog=MatlabImportDialog(path,'discrete',self.window())
        dialog.column.setValue(2)
        dialog.axis_kind.setCurrentIndex(0)
        self.assertNotIn('Fs estimada',dialog.summary.text())
        dialog.load()
        self.assertIsNone(dialog.result_signal)
        self.assertIn('Tiempo en segundos',self.warning.call_args.args[-1])
        dialog.axis_kind.setCurrentIndex(1)
        dialog.load()
        self.assertAlmostEqual(dialog.result_signal.metadata['sample_rate_hz'],48000.)
        np.testing.assert_array_equal(dialog.result_signal.values,np.arange(1,64,2))

    def test_matlab_project_accepts_one_selection_for_multiple_channels(self):
        window=self.window()
        path=self.path/'rx.m'
        path.write_text("t = 0:0.125:0.5; x = [t; t+1].';",encoding='utf-8')
        def select(dialog):
            self.assertEqual(dialog.variable.currentData(),'x')
            self.assertEqual(dialog.axis.currentData(),'t')
            self.assertEqual(dialog.axis_kind.currentIndex(),1)
            self.assertEqual(dialog.last.value(),5)
            dialog.selection.setCurrentIndex(1)
            dialog.first.setValue(2)
            dialog.load()
            return dialog.result()
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')),patch.object(MatlabImportDialog,'exec',select):
            window.import_matlab()
        self.warning.assert_not_called()
        self.assertEqual(window.project.active_count(),2)
        for row in window.project.headers():
            sample=window.project.get(row['id'])
            self.assertEqual(sample.metadata['time_start_s'],.125)
            self.assertEqual(sample.metadata['sample_rate_hz'],8.)
            self.assertEqual(len(sample.values),4)

    def test_large_csv_allows_cancellation_and_retry_in_the_same_dialog(self):
        from PySide6.QtCore import QTimer
        from signallab_pc.import_progress import ImportProgress

        path = self.path / 'large.csv'
        path.write_bytes(b'x,y\n' + b'2,-3\n' * 1_000_000)
        window = self.window()
        dialog = CsvImportDialog(path, 'import', window)
        dialog.axis.setValue(0)
        dialog.real.setValue(1)
        dialog.imag.setValue(2)
        dialog.origin.setText('-50')
        ticks = []
        timer = QTimer(dialog)

        def cancel_when_reading():
            progress = dialog.findChild(ImportProgress)
            if progress and progress.progress.value() > 0:
                ticks.append(progress.progress.value())
                timer.stop()
                progress.stop.click()

        timer.timeout.connect(cancel_when_reading)
        timer.start(10)
        dialog.load()
        timer.stop()
        self.assertTrue(ticks)
        self.assertIsNone(dialog.result_signal)
        self.assertEqual(window.project.headers(), [])
        self.assertEqual(dialog.origin.text(), '-50')
        self.assertEqual(dialog.imag.value(), 2)
        dialog.load()
        self.warning.assert_not_called()
        self.assertEqual(dialog.result_signal.origin, -50)
        self.assertEqual(len(dialog.result_signal.values), 1_000_000)
        np.testing.assert_array_equal(dialog.result_signal.values, 2-3j)

    def test_bad_csv_cell_identifies_row_and_column_without_publishing(self):
        window = self.window()
        path = self.path / 'mal.csv'
        path.write_text('n,r,i\n0,1,0\n1,0,mal\n', encoding='utf-8')
        dialog = CsvImportDialog(path, 'import', window)
        dialog.imag.setValue(3)
        dialog.load()
        self.assertIn('Fila CSV 3, columna 3', self.warning.call_args.args[-1])
        self.assertIsNone(dialog.result_signal)
        self.assertEqual(window.project.headers(), [])

    def test_matlab_scalar_clock_proposes_physical_step_and_keeps_manual_override(self):
        path=self.path/'clock.m'
        path.write_text('x=[1,2,3,4]; Fs=48000;',encoding='utf8')
        for kind in ('continuous','import'):
            dialog=MatlabImportDialog(path,kind,self.window())
            if kind=='import':
                dialog.domain.setCurrentIndex(1)
                dialog.step.setText('1/8000')
                dialog.domain.setCurrentIndex(2)
                dialog.domain.setCurrentIndex(1)
            dialog.first.setValue(2)
            dialog.load()
            self.warning.assert_not_called()
            rate=48000 if kind=='continuous' else 8000
            result=dialog.result_signal
            np.testing.assert_allclose(result.axis,np.array([1.,2.,3.])/rate)
            self.assertAlmostEqual(result.metadata['sample_rate_hz'],rate)
            self.assertAlmostEqual(result.metadata['time_start_s'],1/rate)

    def test_generated_discrete_step_is_fixed_and_preserves_physical_drafts(self):
        window = self.window()
        csv_path = self.path / 'registro.tsv'
        csv_path.write_text('amplitud\n4\n5\n6\n', encoding='utf-8')
        mat_path = self.path / 'datos.m'
        mat_path.write_text('x = [4, 5, 6];', encoding='utf-8')
        for kind in ('import', 'discrete'):
            table = CsvImportDialog(csv_path, kind, window)
            table.axis.setValue(0)
            table.real.setValue(1)
            for dialog in (table, MatlabImportDialog(mat_path, kind, window)):
                self.assertEqual(dialog.step.text(), '1')
                self.assertFalse(dialog.step.isEnabled())
                if kind == 'import':
                    dialog.domain.setCurrentIndex(1)
                    dialog.step.setText('0.125')
                    dialog.domain.setCurrentIndex(2)
                    dialog.step.setText('2')
                    dialog.domain.setCurrentIndex(1)
                    self.assertEqual(dialog.step.text(), '0.125')
                    dialog.domain.setCurrentIndex(0)
                dialog.origin.setText('-1')
                dialog.load()
                self.warning.assert_not_called()
                np.testing.assert_array_equal(dialog.result_signal.axis, [-1, 0, 1])
                np.testing.assert_array_equal(dialog.result_signal.values, [4, 5, 6])

    def test_import_dialog_releases_arrays_after_accept_cancel_and_error(self):
        import gc
        import weakref
        from PySide6.QtCore import QCoreApplication, QEvent
        from signallab_pc.data_import import load_signal

        window = self.window()
        path = self.path / 'captura.npy'
        refs = []

        def accept(dialog):
            dialog.load()
            refs.append(weakref.ref(dialog.result_signal.values))
            return dialog.result()

        for count in (1000, 100000, 1000000):
            np.save(path, np.arange(count, dtype=float))
            with patch.object(NumpyImportDialog, 'exec', accept):
                for _ in range(7):
                    signal = load_signal(window, 'import', path)
                    self.assertEqual(signal.values[-1], count - 1)
                    del signal
                    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                    self.assertFalse(window.findChildren(NumpyImportDialog))
        with patch.object(NumpyImportDialog, 'exec', return_value=QDialog.DialogCode.Rejected):
            self.assertIsNone(load_signal(window, 'import', path))
        with patch.object(NumpyImportDialog, 'exec', side_effect=OSError('interrumpido')):
            with self.assertRaisesRegex(OSError, 'interrumpido'):
                load_signal(window, 'import', path)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        gc.collect()
        self.assertFalse(window.findChildren(NumpyImportDialog))
        self.assertTrue(all(ref() is None for ref in refs))

    def test_numpy_picker_requires_an_axis_and_exports_both_interchange_formats(self):
        from signallab_pc.scientific_storage import load_binary_signal

        window = self.window()
        path = self.path / 'laboratorio.npy'
        samples = np.array([2.5, -1j, 0])
        np.save(path, samples, allow_pickle=False)

        def define_axis(dialog):
            self.assertEqual(dialog.domain.currentData(), 'continuous')
            dialog.load()
            self.assertIsNone(dialog.result_signal)
            self.assertEqual(window.project.headers(), [])
            dialog.origin.setText('0.5')
            dialog.step.setText('1/8')
            dialog.load()
            return dialog.result()

        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(path), '')), \
             patch.object(NumpyImportDialog, 'exec', define_axis):
            picker = ProjectPicker(window, 'signal', domains=['continuous'])
            picker.import_button.click()
        self.assertEqual(picker.result(), QDialog.DialogCode.Accepted)
        signal = window.project.get(picker.selected_id)
        np.testing.assert_array_equal(signal.axis, [.5, .625, .75])
        np.testing.assert_array_equal(signal.values, samples)
        window.show_menu('Proyecto')
        window.project_list.setCurrentRow(0)
        target = self.path / 'salida'
        for selected in ('Muestras NumPy sin eje, fórmula ni metadatos (*.npy)', 'Señal binaria SignalLab (*.slbin)'):
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(target), selected)) as dialog:
                window.export_selected()
            self.assertIn(selected, dialog.call_args.args[-1])
        np.testing.assert_array_equal(np.load(target.with_suffix('.npy'), allow_pickle=False), samples)
        binary = load_binary_signal(target.with_suffix('.slbin'))
        np.testing.assert_array_equal(binary.axis, signal.axis)
        self.assertEqual(binary.units, 's')

        archive = target.with_suffix('.slbin')
        bad = self.path / 'incompleta.slbin'
        bad.write_bytes(archive.read_bytes()[:-1])
        previous = window.project.headers()
        menu = next(action.menu() for action in window.menuBar().actions() if action.text() == 'Archivo')
        import_signal = next(action for action in menu.actions() if action.text() == 'Importar señal…')
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(bad), '')):
            import_signal.trigger()
        self.assertEqual(window.project.headers(), previous)
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(archive), '')):
            import_signal.trigger()
        reopened = window.project.get(window.project.headers()[-1]['id'])
        self.assertEqual(len(window.project.headers()), 2)
        np.testing.assert_array_equal(reopened.values, samples)
        np.testing.assert_array_equal(reopened.axis, signal.axis)

    def test_matlab_menu_cancellation_and_retry_publish_only_the_accepted_channel(self):
        window = self.window()
        path = self.path/'sesion.m'
        path.write_text('t = 0:0.25:0.5; A = [t; 1 + 2*t].\';\n',encoding='utf-8')
        with patch.object(QFileDialog,'getOpenFileName',return_value=('','')):
            window.import_matlab()
        self.assertEqual(window.project.headers(),[])
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')), \
             patch.object(MatlabImportDialog,'exec',return_value=QDialog.DialogCode.Rejected):
            window.import_matlab()
        self.assertEqual(window.project.headers(),[])

        def select(dialog):
            dialog.domain.setCurrentIndex(dialog.domain.findData('continuous'))
            dialog.variable.setCurrentIndex(dialog.variable.findData('A'))
            dialog.axis.setCurrentIndex(dialog.axis.findData('t'))
            dialog.column.setValue(2)
            dialog.load()
            return dialog.result()

        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')), \
             patch.object(MatlabImportDialog,'exec',select):
            window.import_matlab()
        record, = window.project.headers()
        result = window.project.get(record['id'])
        np.testing.assert_array_equal(result.axis,[0,0.25,0.5])
        np.testing.assert_array_equal(result.values,[1,1.5,2])
        self.assertIn('disponible para reutilizar',window.statusBar().currentMessage())

    def test_external_file_and_project_result_keep_independent_drafts_and_survive_clear(self):
        window = self.window()
        route = ROUTES['basic','generate']
        window.open_tool(route)
        field = window.pages[route].first
        project_value = Signal([8,12],origin=3,name='Resultado guardado')
        project_key = window.publish(project_value,operation='Otra herramienta')
        field.set_source(project_value,project_key)
        path = self.path/'entrada.json'
        save_json(Signal([1,2j],origin=-2,name='Datos del laboratorio'),path)
        field.entry_modes.select(2)
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')):
            field.open_file()
        self.assertEqual(field.loaded.origin,-2)
        field.entry_modes.select(3)
        self.assertEqual(field.loaded_reference_id,project_key)
        field.entry_modes.select(2)
        self.assertEqual(field.loaded.name,'Datos del laboratorio')
        field.clear_source()
        self.assertIsNone(field.loaded)
        self.assertIsNone(field.loaded_reference_id)
        field.entry_modes.select(3)
        self.assertEqual(field.loaded_reference_id,project_key)
        window.calculate_active()
        self.wait_for_calculation(window)
        self.assertEqual(window.project.headers()[-1]['parents'],[project_key])

    def test_csv_table_uses_coordinates_instead_of_unused_grid_fields(self):
        path = self.path/'laboratorio.csv'
        path.write_text('t;real;imag\n0,1;2,0;-1,0\n0,3;4,0;0,5\n0,5;6,0;2,0\n',encoding='utf-8')
        dialog = CsvImportDialog(path,'continuous',self.window())
        self.assertEqual(dialog.delimiter.currentData(),';')
        self.assertFalse(dialog.domain.isEnabled())
        dialog.units.setCurrentIndex(dialog.units.findData('ms'))
        dialog.decimal.setChecked(True)
        dialog.imag.setValue(3)
        dialog.origin.clear()
        dialog.step.clear()
        dialog.load()
        self.warning.assert_not_called()
        signal = dialog.result_signal
        np.testing.assert_allclose(signal.axis, [0.0001,0.0003,0.0005],rtol=1e-14)
        np.testing.assert_array_equal(signal.values,[2-1j,4+0.5j,6+2j])
        self.assertEqual((signal.units,signal.metadata['source_axis_units']),('s','ms'))

    def test_single_row_with_explicit_axis_requires_only_a_step_in_continuous_domain(self):
        path = self.path/'detector.tsv'
        path.write_text('W\tA\n3\t12\n',encoding='utf-8')
        dialog = CsvImportDialog(path,'import',self.window())
        dialog.domain.setCurrentIndex(dialog.domain.findData('frequency'))
        dialog.units.setCurrentIndex(dialog.units.findData('rad/muestra'))
        dialog.origin.setText('origin unused')
        dialog.step.setText('0')
        dialog.load()
        self.assertIsNone(dialog.result_signal)
        self.assertIn('paso debe ser positivo',self.warning.call_args.args[-1])
        dialog.step.setText('0.25')
        dialog.load()
        self.assertEqual(dialog.result(),QDialog.DialogCode.Accepted)
        self.assertEqual((dialog.result_signal.origin,dialog.result_signal.step,dialog.result_signal.units),
                         (3,0.25,'rad/muestra'))

    def test_matlab_channel_retries_a_bad_axis_without_losing_the_selected_column(self):
        path = self.path/'receptor.mat'
        samples = np.array([[1,2+3j],[5,7-1j],[9,11]])
        savemat(path,{'channels':samples,'bad_axis':[0,1.5,2],'n':[-2,-1,0]},do_compression=True)
        dialog = MatlabImportDialog(path,'discrete',self.window())
        dialog.variable.setCurrentIndex(dialog.variable.findData('channels'))
        dialog.column.setValue(2)
        dialog.axis.setCurrentIndex(dialog.axis.findData('bad_axis'))
        dialog.load()
        self.assertIsNone(dialog.result_signal)
        self.assertIn('consecutivos',self.warning.call_args.args[-1])
        dialog.axis.setCurrentIndex(dialog.axis.findData('n'))
        dialog.origin.clear()
        dialog.step.clear()
        dialog.load()
        self.assertEqual(dialog.result(),QDialog.DialogCode.Accepted)
        np.testing.assert_array_equal(dialog.result_signal.axis,[-2,-1,0])
        np.testing.assert_array_equal(dialog.result_signal.values,samples[:,1])
        self.assertEqual(dialog.result_signal.metadata['column'],2)
        self.assertEqual(dialog.result_signal.metadata['axis_variable'],'n')

    def test_picker_imports_own_csv_and_filters_without_changing_its_domain(self):
        window = self.window()
        path = self.path/'medición.csv'
        expected = Signal([2-3j,0],origin=0.5,step=0.125,units='s',domain='continuous',name='Medición RC')
        save_csv(expected,path)
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')):
            incompatible = ProjectPicker(window,'signal',domains=['discrete'])
            incompatible.import_button.click()
            self.assertIsNone(incompatible.selected_id)
            self.assertEqual(window.project.headers(),[])
            self.assertIn('no contiene datos compatibles',self.warning.call_args.args[-1])
            picker = ProjectPicker(window,'signal',domains=['continuous'])
            picker.import_button.click()
        self.assertEqual(picker.result(),QDialog.DialogCode.Accepted)
        selected = window.project.get(picker.selected_id)
        np.testing.assert_array_equal(selected.values,expected.values)
        np.testing.assert_array_equal(selected.axis,expected.axis)
        record = window.project.headers()[0]
        self.assertIn(path.name,record['operation'])
        picker = ProjectPicker(window,'signal',domains=['continuous'])
        picker.search.setText('medicion rc')
        self.assertEqual(picker.selected_id,record['id'])
        picker.search.setText('aliasing')
        self.assertFalse(picker.use.isEnabled())
        self.assertIsNone(picker.selected_id)

    def test_picker_cancellation_in_a_multirecord_archive_does_not_publish_ancestors(self):
        window = self.window()
        source = Project()
        root = source.add(Signal([1],name='Origen'),operation='Medir')
        source.add(Signal([3],name='Amplificada'),operation='Ganancia',parents=[root])
        path = self.path/'comparacion.json'
        source.save(path)
        picker = ProjectPicker(window,'signal',domains=['discrete'])
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')), \
             patch.object(QInputDialog,'getItem',return_value=('',False)) as confirm:
            picker.import_button.click()
            self.assertEqual(window.project.headers(),[])
            self.assertIsNone(picker.selected_id)
            labels = confirm.call_args.args[3]
            self.assertEqual(len(labels),2)
            confirm.return_value = (labels[1],True)
            picker.import_button.click()
        headers = window.project.headers()
        self.assertEqual(headers[-1]['id'],picker.selected_id)
        self.assertEqual(headers[-1]['parents'],[headers[0]['id']])
        self.assertTrue(headers[-1]['operation'].endswith('Ganancia'))
