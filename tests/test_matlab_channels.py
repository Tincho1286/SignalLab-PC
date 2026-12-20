from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.io import savemat

from signallab_pc import project_archive
from signallab_pc.jobs import OperationCancelled
from signallab_pc.matlab_channels import inspect_matlab, read_channels, sample_preview, suggest
from signallab_pc.project import Project


class MatlabChannels(TestCase):
    def test_preview_is_bounded_and_checks_file_revision_before_reuse(self):
        from signallab_pc.matlab_process import _preview_names
        self.assertFalse(_preview_names({'x':(5_000_000,2)}))
        self.assertFalse(_preview_names({'x':(5,1),'y':(5,1)}))
        path=self.path/'rx.mat'
        savemat(path,{'x':np.arange(13.),'Fs':48000})
        data=inspect_matlab(path)
        with patch('signallab_pc.matlab_process.read_mat',side_effect=AssertionError('second native read')):
            self.assertFalse(data.load('x').flags.writeable)
            self.assertEqual(data.suggestion.rate,48000)
            savemat(path,{'x':np.arange(14.)})
            with self.assertRaisesRegex(ValueError,'cambió'):
                data.load('x')

    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)

    def test_dtmf_shape_both_channels_physical_clock_and_project_roundtrip(self):
        t=np.arange(543743)/48000
        x=np.column_stack((np.sin(2*np.pi*697*t),np.cos(2*np.pi*1209*t)))
        path=self.path/'synthetic_dtmf.mat'
        savemat(path,{'t':t,'x':x},do_compression=True)
        data=inspect_matlab(path)
        info=data.suggestion
        self.assertEqual((info.variable,info.time,info.rows),('x','t',False))
        self.assertAlmostEqual(info.rate,48000)
        self.assertEqual(info.start,0)
        self.assertEqual(data.entries,{'x':(543743,2),'t':(1,543743)})
        with patch.object(data,'load',wraps=data.load) as reader:
            imported=read_channels(data,'x',None,'discrete','t',time_axis=True,project=True,amplitude_units='V')
            reader.assert_called_once_with('x')
        project=Project()
        project.incorporate(imported)
        self.assertEqual(project.revision,1)
        target=self.path/'both.slproj'
        project.save(target)
        opened,_=project_archive.load(target)
        signals=sorted([opened.get(h['id']) for h in opened.headers()],key=lambda s:s.metadata['channel_index'])
        self.assertEqual(len(signals),2)
        self.assertEqual(len({s.metadata['channel_group'] for s in signals}),1)
        self.assertEqual(len({s.metadata['channel_id'] for s in signals}),2)
        for i,s in enumerate(signals):
            np.testing.assert_array_equal(s.values,x[:,i])
            self.assertEqual(s.metadata['amplitude_units'],'V')
            self.assertEqual(s.metadata['time_start_s'],0.)
            self.assertAlmostEqual(s.metadata['sample_rate_hz'],48000)
            self.assertEqual(s.step,1)
            self.assertEqual(s.origin,0)

    def test_transposed_complex_source_interval_and_cancellation(self):
        path=self.path/'test.m'
        path.write_text('time = 1:0.25:2; signal = [1, 2, 3, 4, 5; 6, 7, 8, 9, 10]*i;',encoding='utf-8')
        data=inspect_matlab(path)
        self.assertTrue(data.suggestion.rows)
        self.assertEqual(data.suggestion.rate,4.)
        sample=read_channels(data,'signal',[1],'continuous','time',rows=True,time_axis=True,interval=(1,4))
        np.testing.assert_array_equal(sample.values,[7j,8j,9j])
        np.testing.assert_array_equal(sample.axis,[1.25,1.5,1.75])
        self.assertEqual(sample.metadata['row'],2)
        self.assertEqual(sample.metadata['sample_rate_hz'],4.)
        self.assertEqual(sample.metadata['time_start_s'],1.25)
        with self.assertRaisesRegex(ValueError,'no coincide'):
            read_channels(data,'signal',[1],'continuous','time',rows=True,time_axis=True,rate=8)
        with self.assertRaisesRegex(ValueError,'no coincide'):
            read_channels(data,'signal',[1],'continuous',rows=True,step=.5,rate=4)
        manual=read_channels(data,'signal',[1],'continuous',rows=True,rate=4)
        np.testing.assert_array_equal(manual.axis,np.arange(5)/4)
        self.assertNotIn('column',sample.metadata)
        self.assertIn('7j',sample_preview(data,'signal',True,1,2))
        sequence=read_channels(data,'signal',[0],'discrete','time',origin=-10,rows=True,time_axis=True,interval=(1,4))
        self.assertEqual(sequence.origin,-9)
        self.assertEqual(sequence.metadata['time_start_s'],1.25)
        with patch('signallab_pc.matlab_channels.checkpoint',side_effect=[None,OperationCancelled]):
            with self.assertRaises(OperationCancelled):
                read_channels(data,'signal',None,'discrete',rows=True,project=True)

    def test_absolute_timestamps_do_not_override_an_exact_clock(self):
        path=self.path/'epoch.mat'
        t=1_700_000_000.+np.arange(257)/48000
        x=np.column_stack((np.arange(257),-np.arange(257)))
        for clock in ({'Fs':48000.}, {'dt':1/48000}, {}):
            with self.subTest(clock=clock):
                savemat(path,dict(t=t,x=x,**clock))
                data=inspect_matlab(path)
                if clock:
                    self.assertEqual(data.suggestion.rate,48000.)
                    self.assertEqual(data.suggestion.time,'t')
                sample=read_channels(data,'x',[1],'discrete','t',time_axis=True,
                                     rate=None if clock else 48000.,interval=(3,240))
                self.assertEqual(sample.metadata['sample_rate_hz'],48000.)
                self.assertEqual(sample.metadata['time_start_s'],t[3])
                np.testing.assert_array_equal(sample.values,x[3:240,1])
                with self.assertRaisesRegex(ValueError,'no coincide'):
                    read_channels(data,'x',[1],'discrete','t',time_axis=True,rate=47990.)

    def test_ambiguous_axes_invalid_times_and_conflicting_rates(self):
        path=self.path/'test.m'
        path.write_text('x = [1,2,3]; t = [0,0.5,1]; Fs=3;',encoding='utf-8')
        data=inspect_matlab(path)
        self.assertIn('no coinciden',data.suggestion.note)
        self.assertIsNone(data.suggestion.rate)
        data.entries['y']=(1,3)
        self.assertIsNone(suggest(data).variable)
        data.script['t']=np.array([0.,.5,1.2])
        with self.assertRaisesRegex(ValueError,'uniforme'):
            read_channels(data,'x',[0],'discrete','t',time_axis=True)
        with self.assertRaisesRegex(ValueError,'otro vector'):
            read_channels(data,'x',[0],'discrete','x')
        with self.assertRaisesRegex(ValueError,'repitas'):
            read_channels(data,'x',[0,0],'discrete',project=True)
