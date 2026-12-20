"""Native channel selections preserve shared history, presentation and clocks."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QFileDialog,QInputDialog

from signallab_pc.channel_exchange import save_selection,read_native
from signallab_pc.channel_selection_dialog import ChannelSelectionDialog
from signallab_pc.data_import import load_signal
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.project_archive import load
from signallab_pc.scientific_storage import save_binary_signal,load_binary_signal
from signallab_pc.storage import save_json
from test_desktop_session import DesktopSessionFixture


def populate(project):
    meta={'sample_rate_hz':48000,'time_start_s':.125,'amplitude_units':'V'}
    values=np.array([1+2j,3,4-1j])
    x=project.add(Signal(values,-2,name='Sensor',metadata=meta))
    y=project.add(Signal(2*values,-2,name='Salida',metadata=meta),parents=(x,))
    z=project.add(Signal(3*values,-2,name='Salida 2',metadata=meta),parents=(x,))
    project.add(Signal([555],name='Registro ajeno'))
    project.set_channel_views({x:{'visible':True},y:{'color':'#123456','selected':True},z:{'selected':True}})
    return x,y,z


class ChannelExchange(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.project=Project()
        self.x,self.y,self.z=populate(self.project)

    def test_shared_history_once_in_each_format_and_remapped_on_incorporation(self):
        p=self.project
        before=p.revision
        for suffix in ('json','slproj','slbin'):
            with self.subTest(suffix=suffix):
                path=self.path/('datos.'+suffix)
                self.assertEqual(save_selection(path,p,[self.y,self.z]),3)
                read=read_native(path)
                self.assertEqual(read.dependencies(),{self.x:(),self.y:(self.x,),self.z:(self.x,)})
                rows=read.channel_headers()
                self.assertEqual([r['view']['selected'] for r in rows],[False,True,True])
                self.assertFalse(rows[0]['view']['visible'])
                self.assertEqual(rows[1]['view']['color'],'#123456')
                target=Project()
                ids=target.incorporate(read)
                for key in (self.y,self.z):
                    self.assertNotEqual(ids[key],key)
                    self.assertEqual(target.dependencies()[ids[key]],(ids[self.x],))
                    value=target.get(ids[key])
                    np.testing.assert_array_equal(value.values,p.get(key).values)
                    self.assertEqual(value.origin,-2)
                    self.assertEqual(value.metadata['sample_rate_hz'],48000)
                    self.assertEqual(value.metadata['time_start_s'],.125)
                self.assertEqual(before,p.revision)
                self.assertTrue(p.dirty)
                self.assertTrue(p.channel_headers()[0]['view']['visible'])

    def test_cancelled_overwrite_and_invalid_selections_are_atomic(self):
        def cancel():
            raise OperationCancelled()
        for suffix in ('json','slproj','slbin'):
            path=self.path/('previo.'+suffix)
            path.write_bytes(b'original')
            with self.assertRaises(OperationCancelled):
                save_selection(path,self.project,[self.y],before_commit=cancel)
            self.assertEqual(path.read_bytes(),b'original')
        h=self.project.add(Transfer([1],[1]))
        self.project.organize(self.z,archived=True)
        for keys in ([],[self.y,self.y],['missing'],[h],[self.z]):
            with self.assertRaises(ValueError):
                save_selection(path,self.project,keys)
        with self.assertRaises(ValueError):
            save_selection(self.path/'datos.npy',self.project,[self.y])
        self.assertEqual(path.read_bytes(),b'original')

    def test_single_files_remain_readable_and_digest_protects_all_channels(self):
        signal=self.project.get(self.x)
        path=self.path/'datos.slbin'
        save_binary_signal(signal,path)
        np.testing.assert_array_equal(read_native(path).values,signal.values)
        save_json(signal,self.path/'datos.json')
        np.testing.assert_array_equal(read_native(self.path/'datos.json').values,signal.values)
        save_selection(path,self.project,[self.y,self.z])
        with self.assertRaises(ValueError):
            load_binary_signal(path)
        with self.assertRaises(ValueError):
            load(path)
        contents=bytearray(path.read_bytes())
        contents[-34]^=1
        path.write_bytes(contents)
        with self.assertRaises(ValueError):
            read_native(path)


class ChannelExchangeDesktop(DesktopSessionFixture):
    def test_picker_imports_only_the_chosen_branch_of_a_binary_selection(self):
        from signallab_pc.project_picker import ProjectPicker
        source=Project()
        x,y,z=populate(source)
        for suffix in ('slbin','slproj'):
            path=self.path/('lote.'+suffix)
            save_selection(path,source,[y,z])
            window=self.window()
            picker=ProjectPicker(window,'signal',domains=['discrete'])
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')), \
                 patch.object(QInputDialog,'getItem',return_value=('',False)) as choose:
                picker.import_button.click()
                self.assertEqual(window.project.active_count(),0)
                labels=choose.call_args.args[3]
                self.assertEqual(len(labels),3)
                choose.return_value=labels[2],True
                picker.import_button.click()
            self.assertEqual(window.project.active_count(),2)
            selected=picker.selected_id
            parent,=window.project.dependencies()[selected]
            np.testing.assert_array_equal(window.project.get(parent).values,source.get(x).values)
            np.testing.assert_array_equal(window.project.get(selected).values,source.get(z).values)
        self.warning.assert_not_called()

    def test_export_import_and_cancel_in_actual_manager(self):
        window=self.window()
        x,y,z=populate(window.project)
        window.refresh_project()
        manager=window.open_channels()
        path=self.path/'marcados.slproj'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path.with_suffix('')),'')):
            self.assertTrue(manager.export_selected.isEnabled())
            manager.export_selected.trigger()
        self.assertTrue(path.exists())
        self.assertIn('2 canales',manager.notice.text())
        manager.close()
        count=window.project.active_count()
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')),patch.object(
                ChannelSelectionDialog,'exec',return_value=0):
            window.import_signal_file()
        self.assertEqual(window.project.active_count(),count)
        def choose(dialog):
            self.assertEqual(dialog.keys(),[y,z])
            self.assertIn('origen necesarios: 1',dialog.summary.text())
            dialog.select(False)
            self.assertFalse(dialog.confirm.isEnabled())
            dialog.select(None)
            self.assertEqual(dialog.keys(),[x,y,z])
            dialog.select(False)
            dialog.select(True)
            self.assertTrue(dialog.confirm.isEnabled())
            return 1
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')),patch.object(
                ChannelSelectionDialog,'exec',choose):
            window.import_signal_file()
        self.assertEqual(window.project.active_count(),count+3)
        with patch.object(ChannelSelectionDialog,'exec',return_value=1):
            chosen=load_signal(window,'discrete',path)
        np.testing.assert_array_equal(chosen.values,window.project.get(y).values)
        with self.assertRaisesRegex(ValueError,'compatibles'):
            load_signal(window,'continuous',path)
        self.warning.assert_not_called()
