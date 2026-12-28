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
    def test_discrete_clock_proposal_rejects_ambiguous_axes_and_inconsistent_rates(self):
        from signallab_pc.matlab_channels import clock_from_time

        for axis in ([0], [1j, 2], [0, np.inf]):
            with self.assertRaisesRegex(ValueError, 'eje temporal real'):
                clock_from_time(axis)
        for rate in (True, 0, -1, np.inf):
            with self.assertRaisesRegex(ValueError, 'Fs debe'):
                clock_from_time([0, 1], rate)
        path = self.path/'clocks.m'
        for declaration, diagnostic in (
            ('t=[0,1,2];', 'dimensiones'),
            ('t=0:15; tiempo=0:15;', 'varios ejes'),
            ('Fs=1; dt=2;', 'no coinciden'),
            ('Fs=-1;', 'positivo'),
            ('dt=1e-310;', 'rango numérico'),
            ('t=[0:14,16];', 'uniforme'),
            ('Fs=1; dt=1; Ts=1; sample_rate=1; samplerate=1;', 'varios relojes'),
        ):
            path.write_text('x=[1:16; 17:32]; '+declaration, encoding='utf-8')
            with self.subTest(declaration=declaration):
                proposal = inspect_matlab(path).suggestion
                self.assertIsNone(proposal.rate)
                self.assertIn(diagnostic, proposal.note)
        path.write_text('x=[1:16; 17:32]; Fs=8;', encoding='utf-8')
        proposal = inspect_matlab(path).suggestion
        self.assertTrue(proposal.rows)
        self.assertEqual(proposal.rate, 8)

    def test_mat_import_rejects_invalid_selection_and_stale_clock_then_reopens(self):
        path = self.path/'clock.mat'
        values = np.arange(16.).reshape(8, 2)
        savemat(path, {'x': values, 't': .5 + np.arange(8)/8, 'Fs': 8})
        data = inspect_matlab(path)
        for changes in ({'variable': ''}, {'interval': (-1, 4)}, {'interval': (1, 9)},
                        {'channels': []}, {'channels': [2]}, {'channels': [0, 1]},
                        {'axis': None}, {'domain': 'frequency'}, {'rate': 16}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                read_channels(data, **(dict(variable='x', channels=[0], domain='discrete',
                                           axis='t', time_axis=True) | changes))
        with self.assertRaisesRegex(ValueError, 'señal temporal'):
            read_channels(data, 'x', [0], 'frequency', rate=8)
        signal = read_channels(data, 'x', [1], 'discrete', 't', time_axis=True, interval=(2, 6))
        np.testing.assert_array_equal(signal.values, values[2:6, 1])
        self.assertEqual(signal.metadata['time_start_s'], .75)
        self.assertEqual(signal.metadata['sample_rate_hz'], 8)
        savemat(path, {'x': values[:6], 't': np.arange(6)/4, 'Fs': 4})
        with self.assertRaisesRegex(ValueError, 'cambió'):
            read_channels(data, 'x', [0], 'discrete', 't', time_axis=True)
        updated = read_channels(inspect_matlab(path), 'x', [0], 'discrete', 't', time_axis=True)
        self.assertEqual(updated.metadata['sample_rate_hz'], 4)
        np.testing.assert_array_equal(updated.values, values[:6, 0])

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
