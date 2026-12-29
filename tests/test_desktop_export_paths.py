"""Verify the final destination and the identity of exported records."""
from unittest.mock import Mock,patch

import numpy as np
from PySide6.QtWidgets import QFileDialog,QMessageBox

from signallab_pc import session
from signallab_pc.embedded_desktop import export_from_desktop
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.session_desktop import _BINARY_SESSION,_JSON_SESSION
from signallab_pc.storage import load_json
from signallab_pc.toolbox import ResultView
from test_desktop_session import DesktopSessionFixture


class DesktopExports(DesktopSessionFixture):
    def test_embedded_export_preserves_exact_codes_and_only_writes_confirmed_files(self):
        from PySide6.QtWidgets import QInputDialog
        from signallab_pc.embedded_exchange import CodeVector, EmbeddedBundle, import_embedded
        from signallab_pc.precision import Encoding

        window = self.window()
        fmt = Encoding('fixed', 6, 5)
        first = CodeVector('x', fmt, (-1, 0, 257), 'n')
        second = CodeVector('y', fmt, (5, -12), 'n')
        bundle = EmbeddedBundle((first, second))
        build = Mock(return_value=bundle)
        path = self.path / 'data'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=('', '')):
            export_from_desktop(window, build)
        build.assert_not_called()
        with patch.object(QInputDialog, 'getItem', return_value=('Big-endian', False)):
            export_from_desktop(window, build, path=str(path))
        self.assertFalse(path.with_suffix('.bin').exists())
        with patch.object(QInputDialog, 'getItem', return_value=('Big-endian', True)):
            export_from_desktop(window, build, path=str(path))
            self.wait_for_calculation(window)
        binary = import_embedded(path.with_suffix('.bin'))
        self.assertEqual(binary.byte_order, 'big')
        self.assertEqual(binary.vectors, bundle.vectors)
        self.assertEqual(bundle.byte_order, 'little')
        memory = path.with_suffix('.hex')
        with patch.object(QInputDialog, 'getItem', side_effect=[('', False), ('y', True)]):
            export_from_desktop(window, build, path=str(memory))
            self.assertFalse(memory.exists())
            export_from_desktop(window, build, path=str(memory))
            self.wait_for_calculation(window)
        self.assertEqual(import_embedded(memory).vectors, (second,))
        previous = memory.read_bytes()
        self.question.return_value = QMessageBox.StandardButton.Yes
        with patch.object(QInputDialog, 'getItem', return_value=('x', True)):
            export_from_desktop(window, Mock(side_effect=ValueError('Sin palabras')), path=str(memory))
        self.question.return_value = QMessageBox.StandardButton.Discard
        self.assertEqual(memory.read_bytes(), previous)
        self.assertIn('Sin palabras', self.warning.call_args.args[2])

    def test_result_organization_retries_invalid_edits_and_preserves_record_identity(self):
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLineEdit, QPlainTextEdit

        window = self.window()
        key = window.publish(Signal([1, 2]), operation='Muestras')
        window.focus_result(key)
        panel = window.pages['menu', 'Proyecto']
        original = window.project.document()

        def edit(dialog):
            title, group = dialog.findChildren(QLineEdit)
            tags, description = dialog.findChildren(QPlainTextEdit)
            save = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save)
            title.setText('Medición calibrada')
            group.setText('a' * 81)
            save.click()
            self.assertEqual(window.project.document(), original)
            group.setText('Laboratorio')
            description.setPlainText('Serie A')
            tags.setPlainText('entrada\n\ncalibrada')
            save.click()
            return dialog.result()

        with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Rejected):
            panel.edit_current_record()
            self.assertEqual(window.project.document(), original)
        with patch.object(QDialog, 'exec', edit):
            panel.edit_current_record()
        self.assertEqual(panel.active_record['id'], key)
        self.assertEqual(panel.active_record['title'], 'Medición calibrada')
        metadata = panel.active_record['organization']
        self.assertEqual(metadata['group'], 'Laboratorio')
        self.assertEqual(metadata['description'], 'Serie A')
        self.assertEqual(set(metadata['tags']), {'entrada', 'calibrada'})
        np.testing.assert_array_equal(window.project.get(key).values, [1, 2])

    def choose(self,path,choice):
        return patch.object(QFileDialog,'getSaveFileName',return_value=(str(path),choice))

    def test_session_changed_suffix_requires_confirmation_and_can_reopen(self):
        w=self.window()
        key=w.publish(Signal([1,2j],origin=-5,metadata={'sample_rate_hz':48000.}))
        for extension,choice in [('.slproj',_BINARY_SESSION),('.json',_JSON_SESSION)]:
            target=self.path/('file'+extension)
            target.write_bytes(b'previous')
            typed=self.path/('file.json' if extension=='.slproj' else 'file.slproj')
            w.project.organize(key,title='Current '+extension)
            with self.choose(typed,choice),patch.object(QMessageBox,'question') as ask:
                ask.return_value=QMessageBox.StandardButton.Cancel
                self.assertFalse(w.save_project())
                self.assertEqual(target.read_bytes(),b'previous')
                self.assertIn(str(target),ask.call_args.args[2])
                self.assertEqual(ask.call_args.args[-1],QMessageBox.StandardButton.Cancel)
                self.assertTrue(w.sessions.changed())
                ask.return_value=QMessageBox.StandardButton.Yes
                self.assertTrue(w.save_project())
                self.assertFalse(w.sessions.changed())
            restored,_=session.load(target)
            np.testing.assert_array_equal(restored.get(key).values,[1,2j])
            self.assertEqual(restored.get(key).metadata['sample_rate_hz'],48000.)
            self.assertEqual(restored.headers()[0]['title'],'Current '+extension)
        self.warning.assert_not_called()

    def test_swapping_session_during_picker_does_not_save_another_project(self):
        w=self.window()
        w.publish(Signal([7]))
        original=w.project
        target=self.path/'out.json'
        def swap(*_):
            w.project=Project()
            return str(target),_JSON_SESSION
        try:
            with patch.object(QFileDialog,'getSaveFileName',side_effect=swap):
                self.assertFalse(w.save_project())
                self.assertFalse(target.exists())
                self.assertTrue(original.dirty)
                self.assertIn('cambió',self.warning.call_args.args[2])
        finally:
            w.project=original

    def test_derived_paths_preserve_existing_files_on_cancel(self):
        w=self.window()
        x=Signal([1,2,3])
        w.focus_result(w.publish(x))
        view=ResultView()
        self.addCleanup(view.deleteLater)
        view.result=x
        build=Mock()
        for action,choice,suffix in [
            (view.export,'Tabla CSV (*.csv)','.csv'),
            (w.export_selected,'Informe científico (*.html)','.html'),
            (w.export_selected,'Resultado con dependencias (*.json)','.json'),
            (lambda:w.export_transfer(Transfer([1],[1,-.5])),'Sistema SignalLab (*.json)','.json'),
            (lambda:export_from_desktop(w,build),'Documento de palabras (*.json)','.json')]:
            with self.subTest(choice=choice):
                target=self.path/('out'+suffix)
                target.write_bytes(b'original')
                with self.choose(self.path/'out',choice),patch.object(QMessageBox,'question',
                        return_value=QMessageBox.StandardButton.Cancel) as ask:
                    action()
                    self.assertIn(str(target),ask.call_args.args[2])
                self.assertEqual(target.read_bytes(),b'original')
        build.assert_not_called()
        self.warning.assert_not_called()

    def test_export_uses_original_catalog_snapshot_even_after_rename(self):
        w=self.window()
        x=w.publish(Signal([1,2]))
        y=w.publish(Signal([1j,2j]),parents=[x],title='Anterior')
        w.focus_result(y)
        target=self.path/'result.json'
        def rename(*_):
            w.project.organize(y,title='Posterior')
            return str(target),'Resultado con dependencias (*.json)'
        with patch.object(QFileDialog,'getSaveFileName',side_effect=rename):
            w.export_selected()
        exported,_=session.load(target)
        self.assertEqual(exported.headers()[-1]['title'],'Anterior')
        self.assertEqual(exported.headers()[-1]['parents'],[x])
        self.assertEqual(w.project.headers()[-1]['title'],'Posterior')
        self.assertTrue(w.project.dirty)

    def test_channel_export_keeps_original_channel_if_selection_changes(self):
        w=self.window()
        for k in (1,2):
            w.project.add(Signal([k,k*2],name='Mic '+str(k)))
        w.refresh_project()
        manager=w.open_channels()
        self.addCleanup(manager.close)
        table=manager.table
        table.setCurrentItem(table.topLevelItem(0))
        key=manager.current_key()
        title=manager.rows[key]['title']
        target=self.path/'mic.json'
        def switch(*_):
            table.setCurrentItem(table.topLevelItem(1))
            return str(target),'Señal SignalLab (*.json)'
        with patch.object(QFileDialog,'getSaveFileName',side_effect=switch):
            manager.export()
        self.assertNotEqual(manager.current_key(),key)
        result=load_json(target)
        self.assertEqual(result.name,title)
        np.testing.assert_array_equal(result.values,w.project.get(key).values)
        self.warning.assert_not_called()

    def test_same_name_already_confirmed_by_picker_is_not_prompted_twice(self):
        w=self.window()
        key=w.publish(Signal([1,-2j],-8))
        w.focus_result(key)
        path=self.path/'out.json'
        path.write_bytes(b'previous')
        with self.choose(path,'Señal SignalLab (*.json)'):
            w.export_selected()
        self.question.assert_not_called()
        self.assertEqual(load_json(path).origin,-8)
        np.testing.assert_array_equal(load_json(path).values,[1,-2j])

    def test_system_export_reopens_and_rejects_unrelated_suffix(self):
        import json
        w=self.window()
        system=Transfer([1,-.25],[1,.5])
        w.focus_result(w.publish(system))
        for index,action in enumerate([w.export_selected,lambda:w.export_transfer(system)]):
            path=self.path/('h'+str(index))
            with self.choose(path,'Sistema SignalLab (*.json)'):
                action()
            self.assertEqual(json.loads(path.with_suffix('.json').read_text(encoding='utf-8')),
                             json.loads(json.dumps(system.to_document())))
        self.warning.assert_not_called()
        path=self.path/'wrong.csv'
        path.write_bytes(b'keep')
        with self.choose(path,'Sistema SignalLab (*.json)'):
            w.export_transfer(system)
        self.assertIn('extensión',self.warning.call_args.args[2])
        self.assertEqual(path.read_bytes(),b'keep')
        build=Mock()
        export_from_desktop(w,build,path=str(path),chosen='Encabezado C (*.h)')
        build.assert_not_called()
        self.assertEqual(path.read_bytes(),b'keep')
