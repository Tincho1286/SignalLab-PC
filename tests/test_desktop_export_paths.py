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
