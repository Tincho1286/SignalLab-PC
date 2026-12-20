import tempfile
from pathlib import Path
from threading import Event
from unittest import TestCase
from unittest.mock import patch
import wave

import numpy as np
from numpy.testing import assert_array_equal
from scipy.io import wavfile

from signallab_pc import sample_file
from signallab_pc.channels import prepare_batch
from signallab_pc.cli_session import load_signal_file
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.numpy_import_dialog import NumpyImportDialog
from signallab_pc.sample_file import inspect_samples,read_samples
from test_desktop_session import DesktopSessionFixture


class SampleFiles(TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.npy=Path(directory.name)/'capture.npy'
        self.wav=self.npy.with_suffix('.wav')

    def test_stereo_signed_pcm24_little_endian_and_shared_clock(self):
        values=np.array([[-8388608,8388607],[0,-1],[-123,456],[50000,-50000],[1,0]])
        with wave.open(str(self.wav),'wb') as stream:
            stream.setparams((2,3,48000,0,'NONE',''))
            stream.writeframes(b''.join(int(x).to_bytes(3,'little',signed=True) for x in values.flat))
        src=inspect_samples(self.wav)
        self.assertEqual(src.dimensions(),(5,2))
        with self.assertRaisesRegex(ValueError,'Elegí un canal'):
            load_signal_file(self.wav,ExecutionContext())
        p=read_samples(src,channels=[1,0],project=True)
        keys=[r['id'] for r in p.channel_headers()]
        signals=[p.get(k) for k in keys]
        self.assertEqual(signals[0].metadata['channel_group'],signals[1].metadata['channel_group'])
        for index,signal in zip([1,0],signals):
            assert_array_equal(signal.values,values[:,index])
            self.assertEqual(signal.metadata['channel_index'],index+1)
            self.assertEqual(signal.metadata['sample_rate_hz'],48000)
        result=prepare_batch(p,keys,'dft').commit(p)
        np.testing.assert_allclose(p.get(result[0]).values,np.fft.fftshift(np.fft.fft(values[:,1])))
        part=read_samples(src,channels=[0],interval=(2,5),origin=-1)
        self.assertEqual(part.origin,1)
        self.assertEqual(part.metadata['time_start_s'],2/48000)
        assert_array_equal(part.values,values[2:,0])

    def test_audio_amplitude_and_time_with_independent_writer(self):
        for dtype in ('uint8','int16','int32','float32','float64'):
            samples=np.array([0,128,255] if dtype=='uint8' else [-2,0,1],dtype=dtype)
            wavfile.write(self.wav,8000,samples)
            expected=samples.astype(float)-(128 if dtype=='uint8' else 0)
            assert_array_equal(load_signal_file(self.wav,ExecutionContext()).values,expected)
            src=inspect_samples(self.wav)
            continuous=read_samples(src,domain='continuous',interval=(1,3))
            assert_array_equal(continuous.values,expected[1:])
            self.assertEqual(continuous.origin,1/8000)
            self.assertEqual(continuous.step,1/8000)
            for kw in [dict(domain='frequency'),dict(rate=44100),dict(rows=True)]:
                with self.assertRaises(ValueError):
                    read_samples(src,**kw)

    def test_orientation_order_endianness_and_partial_read(self):
        values=np.arange(60).reshape(20,3)*(1+2j)
        for rows in (True,False):
            for order in ('C','F'):
                np.save(self.npy,np.array(values.T if rows else values,dtype='>c16',order=order))
                src=inspect_samples(self.npy)
                with self.assertRaisesRegex(ValueError,'filas'):
                    read_samples(src)
                p=read_samples(src,rows=rows,channels=[2,0],interval=(5,9),rate=10,project=True)
                for index,record in zip((2,0),p.channel_headers(),strict=True):
                    signal=p.get(record['id'])
                    assert_array_equal(signal.values,values[5:9,index])
                    self.assertEqual(signal.metadata['time_start_s'],.5)
                    self.assertEqual(signal.metadata['source_interval'],[5,9])
        for shape in [(60,),(1,60),(60,1)]:
            np.save(self.npy,values.reshape(shape))
            assert_array_equal(read_samples(inspect_samples(self.npy)).values,values.ravel())

    def test_wide_matrix_reads_only_the_requested_channels(self):
        values=np.arange(200000,dtype=np.float64).reshape(2,100000)
        np.save(self.npy,values)
        src=inspect_samples(self.npy)
        with patch('signallab_pc.sample_file._bytes',wraps=sample_file._bytes) as reads:
            result=read_samples(src,rows=False,channels=[99999])
        assert_array_equal(result.values,[99999,199999])
        self.assertEqual(sum(call.args[1] for call in reads.call_args_list),16)

    def test_invalid_budgets_cancellation_and_stale_layout(self):
        np.save(self.npy,np.ones((300000,2)))
        src=inspect_samples(self.npy)
        with self.assertRaises(MemoryError):
            read_samples(src,ExecutionContext(max_work_bytes=512),rows=False,project=True)
        event=Event()
        ctx=ExecutionContext(cancel=event,progress=lambda n:event.set() if n>=30 else None)
        with self.assertRaises(OperationCancelled):
            read_samples(src,ctx,rows=False,project=True)
        np.save(self.npy,np.zeros((2,4)))
        with self.assertRaisesRegex(ValueError,'cambió'):
            read_samples(src,rows=False,project=True)
        for samples in [np.array([np.inf]),np.array([2**53+1],dtype='u8'),np.array([{}]),np.zeros((2,2,2))]:
            np.save(self.npy,samples)
            with self.assertRaises(ValueError):
                read_samples(inspect_samples(self.npy))
        wavfile.write(self.wav,8000,np.array([1,2],dtype='i2'))
        raw=self.wav.read_bytes()
        for blob in (raw[:-1],raw[:32]+b'\0\0'+raw[34:],raw[:20]+b'\xff\xff'+raw[22:]):
            self.wav.write_bytes(blob)
            with self.assertRaises(ValueError):
                inspect_samples(self.wav)


class SampleDialog(DesktopSessionFixture):
    def test_preview_and_import_multiple_from_workspace(self):
        window=self.window()
        path=self.path/'headphones.wav'
        values=np.arange(36,dtype=np.int16).reshape(12,3)
        wavfile.write(path,48000,values)
        def select(dialog):
            dialog.channels.setText('3,1')
            dialog.first.setText('3')
            dialog.last.setText('9')
            dialog.preview()
            self.assertIn('Canal 3 | Canal 1',dialog.excerpt.toPlainText())
            self.assertFalse(window.project.headers())
            dialog.load()
            return dialog.result()
        with patch('PySide6.QtWidgets.QFileDialog.getOpenFileName',return_value=(str(path),'')), \
             patch.object(NumpyImportDialog,'exec',select):
            window.import_signal_file()
        self.warning.assert_not_called()
        for row,ch in zip(window.project.channel_headers(),[2,0],strict=True):
            assert_array_equal(window.project.get(row['id']).values,values[2:9,ch])

    def test_matrix_orientation_required_and_local_picker_single_channel(self):
        path=self.path/'capture.npy'
        np.save(path,np.arange(20).reshape(2,10))
        dialog=NumpyImportDialog(path,'discrete')
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.orientation.currentIndex(),-1)
        dialog.orientation.setCurrentIndex(1)
        dialog.channels.setText('1,2')
        with self.assertRaises(ValueError):
            dialog.selection()
        dialog.channels.setText('2')
        dialog.rate.setText('1e3')
        dialog.load()
        assert_array_equal(dialog.result_signal.values,np.arange(10,20))
        self.assertEqual(dialog.result_signal.metadata['sample_rate_hz'],1000)
