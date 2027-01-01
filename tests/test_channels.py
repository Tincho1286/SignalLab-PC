from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.channels import aligned,prepare_batch,plot_inputs,load_maps,statistics
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.project_archive import load
from test_desktop_session import DesktopSessionFixture


def populate(project):
    t=np.arange(129)/128
    values=np.cos(2*np.pi*8*t)+.2*np.sin(2*np.pi*19*t)
    return [project.add(Signal(gain*values,-7,name=title,metadata={
        'sample_rate_hz':128.,'time_start_s':.75,'amplitude_units':'V',
        'channel_group':'group','channel_id':title,'channel_index':i}))
        for i,(title,gain) in enumerate([('Entrada',1),('Salida',.5)],1)]


class ScientificChannels(TestCase):
    def test_stft_archives_reject_incomplete_blocks_and_wrong_source_axes(self):
        from copy import deepcopy
        from signallab_pc import stft_storage, stft_tools

        project = self.project
        key = project.add(Signal(np.arange(32.), -2))
        settings = dict(length=8, overlap=4, nfft=8, window='kaiser', beta=4.)
        result = stft_tools.analyze(project.get(key), **settings)
        with self.assertRaisesRegex(ValueError, 'Dimensiones'):
            stft_storage.pack(dict(result, values=result['values'][:-1]))
        original = stft_storage.attach(stft_storage.pack(result), key, 'STFT')
        records = project.snapshot()._records
        stft_storage.validate(stft_storage.json_data(original), (key,), records)
        for change in (dict(schema=True), dict(report=None), dict(blocks=None), dict(blocks=[]),
                       dict(blocks=[original['blocks'][0][:-1]]),
                       dict(blocks=[np.full_like(result['values'], np.nan).tobytes()])):
            with self.subTest(change=tuple(change)), self.assertRaises(ValueError):
                stft_storage.validate(original | change, (key,), records)
        for change in (dict(input_length=0), dict(frames=100), dict(input_origin=0),
                       dict(beta=-1), dict(beta='4'), dict(window='hann')):
            broken = deepcopy(original)
            broken['calculated_data']['metadata'].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                stft_storage.validate(broken, (key,), records)
        for parents, sources in (((), records), ((key,), {}), ((key,), {key: dict(kind='system')})):
            with self.assertRaises(ValueError):
                stft_storage.validate(original, parents, sources)
        with self.assertRaises(ValueError):
            stft_storage.restore(project, key)

    def setUp(self):
        self.project=Project()
        self.keys=populate(self.project)

    def test_hilbert_pairs_and_envelopes_keep_clocks_without_mixing_channels(self):
        p=self.project
        t=np.arange(128)*2*np.pi/128
        keys=[p.add(Signal(a*np.cos(k*t),-3,metadata={'sample_rate_hz':128.,'time_start_s':.75,
                                                     'amplitude_units':'V'})) for a,k in [(1,7),(3,11)]]
        for mode in ('analytic','hilbert','envelope'):
            outputs=prepare_batch(p,keys,mode).commit(p)
            for result,(a,k) in zip(outputs,[(1,7),(3,11)],strict=True):
                value=p.get(result)
                expected={'analytic':a*np.exp(1j*k*t),'hilbert':a*np.sin(k*t),'envelope':np.full(128,a)}
                assert_allclose(value.values,expected[mode],atol=3e-14)
                self.assertEqual((value.origin,value.metadata['time_start_s'],value.metadata['sample_rate_hz']),(-3,.75,128.))
        count=p.active_count()
        with self.assertRaisesRegex(ValueError,'entrada real'):
            prepare_batch(p,[keys[0],p.add(Signal([1j,2]))],'analytic')
        self.assertEqual(p.active_count(),count+1)

    def test_batch_rejects_invalid_selections_and_operations_before_publication(self):
        from signallab_pc.channels import validate_view,channel_plan
        p=self.project
        before=p.document()
        for keys in ([],self.keys*2,['missing']):
            with self.subTest(keys=keys),self.assertRaises(ValueError):
                prepare_batch(p,keys,'statistics')
        for operation,options in (('bad',{}),('filter',{}),('filter',{'system':self.keys[0]}),
                                  ('resample',{'ratio':(0,1)}),('scale',{}),('crop',{}),('idft',{})):
            with self.subTest(operation=operation),self.assertRaises(ValueError):
                prepare_batch(p,self.keys,operation,**options)
        with self.assertRaises(ValueError):
            channel_plan([])
        with self.assertRaises(ValueError):
            validate_view({'visible':True},'system')
        self.assertEqual(p.document(),before)

    def test_linked_frequency_channels_require_matching_grids_and_units(self):
        from signallab_pc.operations import dft
        p=self.project
        spectrum=dft(Signal([1,2,3,4]),centered=True)
        a=spectrum.copy_with(name='A',metadata={**spectrum.metadata,'amplitude_units':'V'})
        b=spectrum.copy_with(name='B',metadata={**spectrum.metadata,'amplitude_units':'A'})
        ids=[p.add(a),p.add(b)]
        with self.assertRaisesRegex(ValueError,'unidades'):
            plot_inputs(p,ids,shared_units=True)
        self.assertEqual(len(plot_inputs(p,ids)),2)
        shifted=p.add(dft(Signal([1,2,3,4,5]),centered=True))
        with self.assertRaisesRegex(ValueError,'grillas'):
            plot_inputs(p,[ids[0],shifted])
        self.assertEqual(len(plot_inputs(p,[ids[0],shifted],linked=False)),2)

    def test_channel_stft_retains_independent_continuous_clocks_and_coefficients(self):
        from signallab_pc.stft_storage import restore
        p=self.project
        x=Signal(np.ones(64),.5,.01,'s','A','continuous')
        y=x.copy_with(values=x.values*3,name='B')
        ids=[p.add(x),p.add(y)]
        aligned(x,y)
        batch=prepare_batch(p,ids,'stft',stft_settings={'length':16,'overlap':8,'nfft':16})
        keys=batch.commit(p)
        first,second=[restore(p,key) for key in keys]
        np.testing.assert_allclose(second['values'],3*first['values'],atol=1e-13)
        np.testing.assert_array_equal(first['centers'],second['centers'])
        self.assertEqual(first['metadata']['input_domain'],'continuous')
        self.assertEqual(p.dependencies()[keys[0]],(ids[0],))
        self.assertEqual(p.dependencies()[keys[1]],(ids[1],))
        shifted=p.add(y.copy_with(origin=1))
        with self.assertRaisesRegex(ValueError,'grilla'):
            prepare_batch(p,[ids[0],shifted],'stft')

    def test_batch_statistics_keeps_different_energy_conventions(self):
        p=self.project
        keys=[p.add(Signal([0,1])),p.add(Signal([0,1],0,1,'s',domain='continuous'))]
        result,=prepare_batch(p,keys,'statistics').commit(p)
        restored=Project.from_document(p.document())
        entries=restored.get(result)['calculated_data']['channels']
        self.assertEqual([r['source']['result_id'] for r in entries],keys)
        self.assertEqual(entries[0]['measures']['energy']['value'],1)
        self.assertAlmostEqual(entries[1]['measures']['energy']['value'],1/3)
        self.assertNotEqual(entries[0]['measures']['scope'],entries[1]['measures']['scope'])

    def test_presentation_roundtrip_without_changing_samples_or_provenance(self):
        project=self.project
        a,b=self.keys
        digest=project.record_digest(a,lambda:None)
        with self.assertRaises(ValueError):
            project.set_channel_views({a:{'selected':True},b:{'color':'#xyz'}})
        self.assertFalse(project.channel_headers()[0]['view'])
        project.set_channel_views({a:{'selected':True,'visible':False},b:{'color':'#cc5522'}})
        project.organize(a,title='Entrada calibrada')
        self.assertEqual(project.record_digest(a,lambda:None),digest)
        with TemporaryDirectory() as folder:
            path=Path(folder)/'test.slproj'
            project.save(path)
            for reopened in [load(path)[0],Project.from_document(project.document())]:
                self.assertEqual(reopened.channel_headers(),project.channel_headers())
                self.assertEqual(reopened.record_digest(a,lambda:None),digest)
        bad=project.document()
        bad['records'][0]['channel_view']={'visible':1}
        with self.assertRaises(ValueError):Project.from_document(bad)

    def test_dft_phase_matches_index_sum_and_restores_clock(self):
        batch=prepare_batch(self.project,self.keys,'dft')
        self.assertEqual(self.project.active_count(),2)
        spectra=batch.commit(self.project)
        back=prepare_batch(self.project,spectra,'idft').commit(self.project)
        for original,freq,restored in zip(self.keys,spectra,back):
            source=self.project.get(original)
            transform=self.project.get(freq)
            signal=self.project.get(restored)
            expected=np.exp(-1j*transform.axis[:,None]*source.axis)@source.values
            assert_allclose(transform.values,expected,atol=2e-12)
            assert_allclose(signal.values,source.values,atol=2e-14)
            aligned(source,signal,same_units=True)
            self.assertEqual(self.project.dependencies()[restored],(freq,))

    def test_failed_channel_or_cancel_does_not_publish(self):
        with patch('signallab_pc.channels.checkpoint',side_effect=[None,OperationCancelled()]):
            with self.assertRaises(OperationCancelled):
                prepare_batch(self.project,self.keys,'normalize')
        self.assertEqual(self.project.active_count(),2)
        batch=prepare_batch(self.project,self.keys,'duplicate')
        with patch('signallab_pc.channels.checkpoint',side_effect=OperationCancelled):
            with self.assertRaises(OperationCancelled):batch.commit(self.project)
        self.assertEqual(self.project.active_count(),2)
        later=self.project.add(Signal([1,2],metadata={'sample_rate_hz':127.}))
        with self.assertRaises(ValueError):
            prepare_batch(self.project,[self.keys[0],later],'crop',interval=(-6,1))
        self.assertEqual(self.project.active_count(),3)

    def test_independent_clocks_and_amplitude_units(self):
        first=self.project.get(self.keys[0])
        for changes in ({'sample_rate_hz':127.},{'time_start_s':0.},{'time_start_s':None}):
            other=first.copy_with(metadata={**first.metadata,**changes})
            key=self.project.add(other)
            with self.assertRaises(ValueError):plot_inputs(self.project,[self.keys[0],key])
            self.assertEqual(len(plot_inputs(self.project,[self.keys[0],key],linked=False)),2)
        current=first.copy_with(metadata={**first.metadata,'amplitude_units':'A'})
        aligned(first,current)
        with self.assertRaises(ValueError):aligned(first,current,same_units=True)

    def test_maps_reuse_coefficients_and_match_expected_power_ratio(self):
        keys=prepare_batch(self.project,self.keys,'stft').commit(self.project)
        self.project.organize(self.keys[0],title='Mic A')
        with patch('signallab_pc.stft_tools.fft',side_effect=AssertionError('repeated FFT')):
            left,right=load_maps(self.project,keys)
        self.assertEqual(left[0],'Mic A')
        i=np.unravel_index(left[3].argmax(),left[3].shape)
        self.assertAlmostEqual(left[3][i]-right[3][i],20*np.log10(2))
        self.assertEqual(left[4:6],('s','Hz'))
        self.assertAlmostEqual(left[1][1]-left[1][0],left[-1])

    def test_synchronized_rate_and_independent_denoising(self):
        keys=prepare_batch(self.project,self.keys,'resample',ratio=(3,2)).commit(self.project)
        a,b=map(self.project.get,keys)
        aligned(a,b,same_units=True)
        self.assertEqual(len(a.values),194)
        self.assertEqual(a.metadata['sample_rate_hz'],192)
        self.assertEqual(a.metadata['time_start_s'],.75)
        self.assertEqual(a.metadata['amplitude_units'],'V')
        assert_allclose(a.values,2*b.values)
        denoised=prepare_batch(self.project,self.keys,'wavelet').commit(self.project)
        for output in denoised:
            self.assertEqual(len(self.project.get(output).values),129)
        normalized=prepare_batch(self.project,self.keys,'normalize').commit(self.project)
        for output in normalized:
            self.assertAlmostEqual(max(abs(self.project.get(output).values)),1.)

    def test_filter_boundary_extract_and_statistics(self):
        key=self.project.add(Transfer([.5,.5],[1],'digital',sample_period_s=1/128))
        filtered=prepare_batch(self.project,self.keys,'filter',system=key,block_size=7).commit(self.project)
        for parent,out in zip(self.keys,filtered):
            expected=np.convolve(self.project.get(parent).values,[.5,.5])[:-1]
            assert_allclose(self.project.get(out).values,expected,atol=1e-15)
            self.assertEqual(self.project.dependencies()[out],(parent,key))
        extracted=prepare_batch(self.project,self.keys,'extract').commit(self.project)
        self.assertNotIn('channel_group',self.project.get(extracted[0]).metadata)
        crop=prepare_batch(self.project,self.keys,'crop',interval=(-5,5)).commit(self.project)
        self.assertEqual(self.project.get(crop[0]).metadata['time_start_s'],.75+2/128)
        self.assertEqual(statistics(Signal([3,4]))['energy']['value'],25)
        self.assertAlmostEqual(statistics(Signal([0,1],0,1,'s',domain='continuous'))['energy']['value'],1/3)


class DesktopChannels(DesktopSessionFixture):
    def test_spectrogram_shortcut_selects_the_imported_group_and_opens_linked_maps(self):
        from signallab_pc.workspaces import ROUTES

        window = self.window()
        window.show()
        keys = populate(window.project)
        window.project.add(Signal(np.arange(129), name='Otro registro'))
        route = ROUTES['dsp_extensions', 'stft']
        window.send_signal(window.project.get(keys[0]), keys[0], route)
        panel = window.pages[route].panel
        self.assertIn('Varios canales…', [action.text() for action in panel.explorer.toolbar.actions()])
        panel.fields['length'].setText('32')
        panel.fields['nfft'].setText('64')
        panel.multichannel.click()
        manager = window.channels_dialog
        self.assertEqual(manager.operation.currentData(), 'stft')
        self.assertEqual(manager.keys(0), keys)
        self.assertEqual(manager.settings['nfft'].text(), '64')
        self.assertEqual(window.project.active_count(), 3)
        manager.run_button.click()
        self.assertEqual(window.project.active_count(), 5)
        figure = manager.plots[True].figure
        maps = [axis for axis in figure.axes if axis.images]
        self.assertEqual(len(maps), 2)
        self.assertTrue(maps[0].get_shared_x_axes().joined(*maps))
        manager.close()

    def test_dtmf_example_uses_real_picker_and_commits_only_after_selection(self):
        from signallab_pc.matlab_import_dialog import MatlabImportDialog
        window=self.window()
        original=window.project.add(Signal([42]))
        window.refresh_project()
        manager=window.open_channels()
        def select(dialog):
            self.assertEqual(dialog.variable.currentData(),'x')
            self.assertEqual(dialog.axis.currentData(),'t')
            self.assertEqual(dialog.last.value(),543743)
            self.assertFalse(dialog.orientation.currentData())
            dialog.selection.setCurrentIndex(1)
            dialog.load()
            return dialog.result()
        with patch.object(manager,'warning',side_effect=AssertionError),patch.object(MatlabImportDialog,'exec',select):
            manager.example()
        self.assertEqual(window.project.active_count(),3)
        self.assertEqual(window.project.get(original).values[0],42)
        x,y=[window.project.get(key) for key in manager.rows if key!=original]
        self.assertEqual(len(x.values),543743)
        self.assertAlmostEqual(x.metadata['sample_rate_hz'],48000)
        np.testing.assert_array_equal(y.values,.75*np.roll(x.values,17))
        with patch('signallab_pc.channel_manager.read_with_progress',return_value=None):
            manager.example()
        self.assertEqual(window.project.active_count(),3)

    def test_workspace_batch_view_and_history(self):
        window=self.window()
        window.show()
        keys=populate(window.project)
        window.refresh_project()
        window.workspace_dock.show()
        self.app.processEvents()
        self.assertTrue(window.channel_button.isVisible())
        manager=window.open_channels()
        manager.select('all')
        self.assertEqual(manager.keys(0),keys)
        manager.select('invert')
        self.assertEqual(manager.keys(0),[])
        manager.select('all')
        manager.measure()
        self.assertIn('RMS',manager.info.toPlainText())
        manager.destinations()
        self.assertTrue(manager.menu.actions())
        manager.plot()
        figure=manager.plots[False].figure
        self.assertEqual(len(figure.axes),2)
        figure.axes[0].set_xlim(10,20)
        self.assertEqual(figure.axes[1].get_xlim(),(10,20))
        manager.mode.setCurrentIndex(manager.mode.findData('xy'))
        manager.plot()
        self.assertEqual(len(figure.axes),1)
        self.assertEqual(figure.axes[0].get_xlabel(),'Entrada')
        manager.operation.setCurrentIndex(manager.operation.findData('stft'))
        manager.profile.setCurrentIndex(manager.profile.findData('custom'))
        manager.settings['length'].setText('32')
        manager.settings['nfft'].setText('128')
        manager.preview()
        self.assertIn('128 ×',manager.info.toPlainText())
        self.assertIn('NOLA',manager.info.toPlainText())
        with patch('signallab_pc.channel_manager.load_maps',return_value=None):
            manager.run()
        self.assertEqual(window.project.active_count(),2)
        manager.run()
        self.assertEqual(len(manager.plots[True].figure.axes),4)
        manager.operation.setCurrentIndex(manager.operation.findData('dft'))
        manager.run()
        manager.table.setCurrentItem(manager.table.topLevelItem(2))
        manager.history()
        self.assertIn('Entrada',manager.info.toPlainText())
        self.assertEqual(window.project.active_count(),6)
        manager.close()
        self.assertIsNone(window.channels_dialog)
        reopened=window.open_channels()
        self.assertEqual(reopened.keys(0),keys)
        self.assertEqual(reopened.keys(1),keys)
        reopened.operation.setCurrentIndex(reopened.operation.findData('compare'))
        reopened.reference.setCurrentIndex(reopened.reference.findData(keys[0]))
        reopened.run()
        self.assertIn('H1',reopened.info.toPlainText())
        self.assertIn('Salida frente a 1 · Entrada',reopened.info.toPlainText())
        self.warning.assert_not_called()
