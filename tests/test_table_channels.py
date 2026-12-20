from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from numpy.testing import assert_array_equal,assert_allclose
from PySide6.QtCore import Qt

from signallab_pc.channels import prepare_batch
from signallab_pc.csv_import_dialog import CsvImportDialog
from signallab_pc.jobs import OperationCancelled,observe
from signallab_pc.project import Project
from signallab_pc.storage import load_csv
from test_desktop_session import DesktopSessionFixture


class TableChannels(TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path=Path(directory.name)/'lab.tsv'
        self.path.write_text('time [ms]\tx\ty\tz\n-2\t1\t2\t3\n\n-1\t2\t4\t6\n0\t3\t6\t9\n1\t4\t8\t12\n',encoding='utf8')
        self.options=dict(delimiter='\t',axis_units='ms',channels=[(1,None,'X','V'),(2,3,'Y','V')])

    def test_shared_clock_complex_and_origin_after_restoration(self):
        p=load_csv(self.path,origin=-4,interval=(1,4),**self.options)
        p=Project.from_document(p.document())
        x,y=[r['id'] for r in p.channel_headers()]
        for key in (x,y):
            v=p.get(key)
            assert_array_equal(v.axis,[-3,-2,-1])
            self.assertEqual(v.metadata['source_interval'],[1,4])
            self.assertAlmostEqual(v.metadata['sample_rate_hz'],1000.)
            self.assertAlmostEqual(v.metadata['time_start_s'],-.001)
            self.assertEqual(v.metadata['amplitude_units'],'V')
        assert_array_equal(p.get(x).values,[2,3,4])
        assert_array_equal(p.get(y).values,[4+6j,6+9j,8+12j])
        self.assertEqual(p.get(y).metadata['imag_column'],4)
        self.assertEqual(p.get(y).metadata['channel_group'],p.get(x).metadata['channel_group'])
        spectra=prepare_batch(p,[x,y],'dft').commit(p)
        restored=prepare_batch(p,spectra,'idft').commit(p)
        assert_allclose(p.get(restored[1]).values,p.get(y).values)
        self.assertAlmostEqual(p.get(restored[1]).metadata['time_start_s'],-.001)

    def test_explicit_clock_and_bounds(self):
        single=load_csv(self.path,delimiter='\t',axis_units='ms',interval=(0,1),rate=1000)
        self.assertEqual(single.metadata['time_start_s'],-.002)
        manual=load_csv(self.path,delimiter='\t',axis_column=None,interval=(2,None),rate=50,origin=-2)
        self.assertEqual((manual.origin,manual.metadata['time_start_s']),(0,.04))
        generated=load_csv(self.path,delimiter='\t',axis_column=None,interval=(2,None),
                           domain='continuous',axis_units='ms',origin=-2,step=.5)
        assert_allclose(generated.axis,[-.001,-.0005])
        for extra in [dict(interval=(0,1)),dict(interval=(0,5)),dict(interval=(-1,None)),
                      dict(rate=900),dict(origin='1.25'),dict(channels=[]),
                      dict(channels=[(0,None,'x','')]),dict(channels=[(1,2,'x',''),(2,None,'z','')])]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                load_csv(self.path,**(self.options|extra))

    def test_absolute_time_fs_matches_every_row_in_original_units(self):
        for units,scale in (('s',1), ('ms',1000), ('us',1000000)):
            with self.subTest(units=units):
                times=[(1_700_000_000.+i/48000)*scale for i in range(257)]
                self.path.write_text(''.join(f'{stamp:.17g},{i}\n' for i,stamp in enumerate(times)))
                params=dict(axis_units=units,skip_rows=0,rate=48000.)
                signal=load_csv(self.path,**params)
                self.assertEqual(signal.metadata['sample_rate_hz'],48000.)
                self.assertEqual(signal.metadata['time_start_s'],1_700_000_000.)
                self.assertEqual(signal.values[-1],256.)
                times[129]+=scale/96000
                self.path.write_text(''.join(f'{stamp:.17g},{i}\n' for i,stamp in enumerate(times)))
                with self.assertRaisesRegex(ValueError,'no coincide'):
                    load_csv(self.path,**params)

    def test_clock_checks_across_chunk_boundary_and_cancellation(self):
        import numpy as np
        from signallab_pc.uniform_axis import uniform_step
        t=np.arange(65540)/48000
        self.assertEqual(uniform_step(t,declared_step=1/48000),1/48000)
        with patch('signallab_pc.jobs.checkpoint',side_effect=[None,OperationCancelled]):
            with self.assertRaises(OperationCancelled):
                uniform_step(t)
        t[65537]=t[65536]
        with self.assertRaisesRegex(ValueError,'creciente'):
            uniform_step(t)

    def test_errors_and_cancel_during_second_channel(self):
        def cancel(fraction):
            if fraction is not None and .975<fraction<1:
                raise OperationCancelled()
        with observe(cancel),self.assertRaises(OperationCancelled):
            load_csv(self.path,**self.options)
        data=self.path.read_text()
        self.path.write_text(data.replace('12','NaN'))
        with self.assertRaisesRegex(ValueError,'Fila CSV 6, columna 4'):
            load_csv(self.path,**self.options)
        p=load_csv(self.path,interval=(0,3),**self.options)
        self.assertEqual(p.active_count(),2)
        self.path.write_text(data.replace('1\t4\t8','1.01\t4\t8'))
        with self.assertRaisesRegex(ValueError,'uniforme'):
            load_csv(self.path,**self.options)


class TableDesktop(DesktopSessionFixture):
    def test_select_named_iq_and_time_from_middle_column(self):
        window=self.window()
        path=self.path/'measure.csv'
        path.write_text('entrada;tiempo (ms);I;Q\n1;0,1;2;3\n2;0,2;4;6\n3;0,3;6;9\n',encoding='utf8')
        def accept(d):
            self.assertEqual(d.axis.value(),2)
            self.assertEqual(d.units.currentData(),'ms')
            self.assertTrue(d.decimal.isChecked())
            self.assertIn('10000 Hz',d.clock.text())
            d.multi.setChecked(True)
            self.assertEqual(d.grid.item(1,0).checkState(),Qt.CheckState.Unchecked)
            d.grid.item(2,1).setText('4')
            d.grid.item(2,2).setText('Salida IQ')
            d.grid.item(3,0).setCheckState(Qt.CheckState.Unchecked)
            d.first.setText('2')
            d.load()
            return d.result()
        with patch('PySide6.QtWidgets.QFileDialog.getOpenFileName',return_value=(str(path),'')), \
             patch.object(CsvImportDialog,'exec',accept):
            window.import_signal_file()
        self.warning.assert_not_called()
        rows=window.project.channel_headers()
        self.assertEqual([row['title'] for row in rows],['entrada','Salida IQ'])
        y=window.project.get(rows[-1]['id'])
        assert_array_equal(y.values,[4+6j,6+9j])
        self.assertAlmostEqual(y.metadata['sample_rate_hz'],10000)

    def test_headerless_and_ambiguous(self):
        window=self.window()
        path=self.path/'data.csv'
        path.write_text('1,2\n3,4\n5,6\n')
        dialog=CsvImportDialog(path,'discrete',window)
        self.assertEqual(dialog.skip.value(),0)
        dialog.load()
        assert_array_equal(dialog.result_signal.values,[1,3,5])
        path.write_text('t,n,x\n0,2,1\n.25,3,4\n')
        dialog=CsvImportDialog(path,'import',window)
        dialog.load()
        self.assertIsNone(dialog.result_signal)
        self.assertIn('columnas de eje',self.warning.call_args.args[-1])
        dialog.axis.setValue(2)
        dialog.real.setValue(3)
        dialog.load()
        assert_array_equal(dialog.result_signal.axis,[2,3])

    def test_stale_preview_and_invalid_time_axis(self):
        path=self.path/'clock.tsv'
        path.write_text('t\tleft\tright\n0\t1\t5\n.1\t2\t4\n.4\t3\t3\n')
        dialog=CsvImportDialog(path,'discrete',self.window(),multiple=True)
        self.assertIn('paso uniforme',dialog.clock.text())
        dialog.multi.setChecked(True)
        dialog.grid.item(2,2).setText('Canal derecho')
        dialog.axis.setValue(0)
        self.assertEqual(dialog.units.currentData(),'n')
        self.assertEqual(dialog.grid.item(2,2).text(),'Canal derecho')
        path.write_text('x\ty\n0\t1\n')
        dialog.load()
        self.assertIsNone(dialog.result_signal)
        self.assertIn('vista previa',self.warning.call_args.args[-1])
