"""Independent sums, reconstruction coverage, result reuse and library navigation."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import csv,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from numpy.testing import assert_allclose
from signallab_pc.model import Signal
from signallab_pc import stft_tools as st


class StftMath(unittest.TestCase):
    def test_batched_edges_and_extreme_frames_match_direct_sums(self):
        samples=np.zeros(511*8+1,complex)
        samples[4:12]=1e280*(1+2j)
        samples[12:20]=1e-280*(2-1j)
        samples[-1]=5j
        data=st.analyze(Signal(samples),8,0,9,'boxcar',boundary='centered')
        self.assertEqual(data['values'].shape,(9,513))
        for index in (0,1,2,511,512):
            segment=np.pad(samples,(4,12))[8*index:8*index+8]
            factor=np.max(abs(segment)) or 1.
            expected=[sum((segment/factor)*np.exp(-1j*w*np.arange(8)))/8 for w in data['frequency']]
            assert_allclose(data['values'][:,index]/factor,expected,atol=2e-14)

    def test_cancellation_stops_before_second_fft_batch(self):
        with patch.object(st,'checkpoint',side_effect=[None,InterruptedError]),patch.object(st,'fft',wraps=st.fft) as fft:
            with self.assertRaises(InterruptedError):
                st.analyze(Signal(np.ones(20000)),32,16,128,'hann')
            self.assertEqual(fft.call_count,1)

    def test_frame_spectrum_matches_direct_sum_with_shifted_complex_input(self):
        source=Signal(np.arange(15)+1j*np.arange(15)[::-1],-3)
        result=st.analyze(source,7,4,11,'hamming',boundary='centered')
        for index in (0,2,result['metadata']['frames']-1):
            product=st.frame_signals(result,index)[2];f=result['frequency']
            expected=np.array([sum(v*np.exp(-1j*w*n) for n,v in zip(product.axis,product.values)) for w in f])/sum(result['weights'])
            assert_allclose(st.spectrum(result,index,phase='global').values,expected,atol=1e-13)

    def test_bilateral_density_integrates_window_weighted_power_and_changes_units(self):
        source=Signal([1,2,1j,3,-1,2,4,2j],-2,metadata={'sample_rate_hz':20.,'time_start_s':3.})
        result=st.analyze(source,5,3,13,'hann',boundary='centered');index=2;chunk=st.frame_signals(result,index)[0].values
        expected=sum(abs(chunk*result['weights'])**2)/sum(result['weights']**2)
        digital=st.density_spectrum(result,index);physical=st.density_spectrum(result,index,True)
        self.assertAlmostEqual(float(sum(digital.values.real)*digital.step),expected,places=12)
        assert_allclose(physical.values,digital.values/20);self.assertAlmostEqual(physical.step,20*digital.step)
        f,t,fu,tu,_=st.axes(result,True);self.assertEqual((fu,tu),('rad/s','s'));self.assertAlmostEqual(t[0],3+(-2+2)/20)
        self.assertEqual(digital.metadata['operation'],'spectral_density')

    def test_inverse_recovers_real_and_complex_records_for_all_windows(self):
        source=Signal(np.exp(.4j*np.arange(37))+np.arange(37)/10,-11,metadata={'sample_rate_hz':32.,'time_start_s':.5})
        for window in ('hann','hamming','blackman','boxcar','bartlett','kaiser'):
            with self.subTest(window=window):
                result=st.analyze(source,9,5,15,window,boundary='centered');inverse=st.synthesize(result)
                assert_allclose(inverse.values,source.values,atol=4e-14);self.assertEqual(inverse.origin,source.origin);self.assertEqual(inverse.metadata['time_start_s'],.5)

    def test_inverse_uses_coefficients_not_cached_source_and_rejects_lost_samples(self):
        source=Signal(np.arange(17)+1.,0);result=st.analyze(source,8,4,12,'hann',boundary='centered')
        result['values']*=2;assert_allclose(st.synthesize(result).values,2*source.values,atol=1e-13)
        lost=st.analyze(source,8,4,12,'hann')
        with self.assertRaisesRegex(ValueError,'información suficiente'):st.synthesize(lost)
        holes=st.analyze(source,8,0,12,'hann',boundary='centered')
        with self.assertRaisesRegex(ValueError,'información suficiente'):st.synthesize(holes)
        rectangular=st.analyze(source,8,0,12,'boxcar');assert_allclose(st.synthesize(rectangular).values,source.values,atol=1e-13)

    def test_continuous_frame_padding_clock_and_physical_phase(self):
        source=Signal([1,3,2,4,1,2],.25,.1,'s','x','continuous')
        result=st.analyze(source,4,2,8,'hamming',boundary='centered');parts=st.frame_signals(result,0)
        assert_allclose(parts[0].values,[0,0,1,3]);self.assertAlmostEqual(parts[0].origin,.05)
        assert_allclose(st.synthesize(result).values,source.values,atol=1e-13)
        spectrum=st.spectrum(result,0,phase='global');expected=np.array([sum(v*np.exp(-1j*w*t) for t,v in zip(parts[2].axis,parts[2].values)) for w in spectrum.axis])/sum(result['weights'])
        assert_allclose(spectrum.values,expected,atol=1e-13)

    def test_large_and_zero_levels_have_safe_log_scales(self):
        large=st.analyze(Signal(np.full(8,1e200)),4,2,8,'boxcar',boundary='centered')
        with self.assertRaisesRegex(ValueError,'escala lineal'):st.map_values(large,'density')
        values,_,_=st.map_values(large,'density_db');self.assertTrue(np.all(np.isfinite(values)))
        zero=st.analyze(Signal(np.zeros(8)),4,2,8,'hann',boundary='centered');values,_,_=st.map_values(zero)
        assert_allclose(values,-100);assert_allclose(st.density_spectrum(zero,1).values,0)
        with self.assertRaisesRegex(ValueError,'Fs registrada'):st.axes(zero,True)
        with self.assertRaises(ValueError):st.analyze(Signal([1,2,3]),2.5,1,4,'hann')

    def test_digital_global_phase_reduces_large_integer_origin_exactly(self):
        origin=2**53+5;source=Signal(np.arange(16)+1.,origin);result=st.analyze(source,8,4,8,'hamming')
        self.assertEqual(st.frame_signals(result,0)[0].origin,origin)
        local=st.spectrum(result,0);expected=local.values*np.exp(-1j*result['frequency']*(origin%8))
        assert_allclose(st.spectrum(result,0,phase='global').values,expected,atol=2e-13)


class Blocks(unittest.TestCase):
    def test_ola_and_ols_inspection_agree_with_direct_circular_and_linear_sums(self):
        from signallab_pc.dsp_extensions import block_convolution
        from signallab_pc.block_inspection import capture,inspect
        x=Signal(np.arange(17)+1j*np.arange(17)[::-1],-4);h=Signal(np.array([1,2,-1,3,.5,-2,1,1j]),-2)
        expected=np.convolve(x.values,h.values)
        for method in ('ola','ols'):
            result=block_convolution(x,h,6,method);assert_allclose(result.values,expected,atol=1e-12);trace=capture(x,h,result)
            for index in (0,result.metadata['blocks']-1):
                data=inspect(trace,index);chunk,raw,valid,final=data['signals'];size=data['fft_size']
                circular=[sum(v*h.values[(k-j)%size] for j,v in enumerate(chunk.values) if (k-j)%size<len(h.values)) for k in range(size)]
                assert_allclose(raw.values,np.asarray(circular)[:len(raw.values)],atol=1e-12)
                if method=='ols':assert_allclose(valid.values,final.values,atol=1e-12);self.assertEqual(data['discard'],7)
                else:self.assertEqual(data['discard'],0);assert_allclose(valid.values,np.convolve(chunk.values,h.values),atol=1e-12)
                self.assertEqual(valid.origin,result.origin+index*6)


class RealPanels(unittest.TestCase):
    def test_matlab_time_vector_reaches_automatic_stft_on_either_channel(self):
        from scipy.io import savemat
        from signallab_pc.matlab_import_dialog import MatlabImportDialog
        from signallab_pc.dsp_extensions_panel import DspExtensionsPanel
        from signallab_pc.stft_storage import restore
        host=self.host()
        panel=DspExtensionsPanel(host,'stft')
        self.widgets.append(panel)
        t=.25+np.arange(8192)/48000
        x=np.column_stack([np.sin(2*np.pi*f*t) for f in (750,1500)])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'two_channels.mat'
            savemat(path,{'x':x,'t':t})
            for channel,f in enumerate((750,1500),1):
                dialog=MatlabImportDialog(path,'discrete')
                self.widgets.append(dialog)
                dialog.column.setValue(channel)
                dialog.axis.setCurrentIndex(0)
                dialog.axis.setCurrentIndex(dialog.axis.findData('t'))
                self.assertEqual(dialog.axis_kind.currentText(),'Tiempo en segundos')
                dialog.load()
                self.assertFalse(self.warnings)
                sample=dialog.result_signal
                np.testing.assert_array_equal(sample.values,x[:,channel-1])
                self.assertEqual(sample.origin,0)
                panel.receive(sample)
                panel.refresh_stft_plan()
                self.assertIn('48000 Hz',panel.preview.text())
                panel.calculate()
                self.assertFalse(self.warnings)
                view=panel.explorer
                self.assertTrue(view.hz)
                self.assertEqual(view.axis.get_ylabel(),'f (Hz)')
                self.assertIn('(s)',view.axis.get_xlabel())
                self.assertIn('Frecuencia de muestreo (Hz)',view.report.toPlainText())
                self.assertAlmostEqual(view._centers[0],.25-.5/48000)
                spec=restore(host.project,view.parents[-1])
                self.assertAlmostEqual(spec['metadata']['input_clock']['sample_rate_hz'],48000.)
                view.sides.setCurrentIndex(1)
                image=view.axis.images[0]
                freq=image._signallab_cell_centers[1]
                self.assertAlmostEqual(freq[image._signallab_scientific_grid[:,3].argmax()],f)
        panel.receive(Signal(x[:,0]))
        panel.calculate()
        self.assertFalse(panel.explorer.clock.isEnabled())
        self.assertIn('rad/muestra',panel.explorer.axis.get_ylabel())
        self.assertIn('Falta Fs',panel.explorer.report.toPlainText())
        self.assertFalse(self.warnings)

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.widgets=[];self.warnings=[];self.warning=patch('PySide6.QtWidgets.QMessageBox.warning',side_effect=lambda *args:self.warnings.append(str(args[2])));self.warning.start()
    def tearDown(self):
        self.warning.stop()
        for widget in self.widgets:widget.close();widget.deleteLater()
        self.app.processEvents()
    def host(self):
        from test_workflow_contracts import Host
        host=Host();self.widgets.append(host.bar);return host

    def test_stft_panel_selects_frames_scales_and_reconstructs_without_retyping(self):
        from signallab_pc.dsp_extensions_panel import DspExtensionsPanel
        host=self.host();panel=DspExtensionsPanel(host,'stft');self.widgets.append(panel)
        panel.sources[0].set_source(Signal(np.arange(15)+1.,-2,metadata={'sample_rate_hz':20.,'time_start_s':1.}),None)
        for name,text in [('length','6'),('overlap','3'),('nfft','11')]:panel.fields[name].setText(text)
        panel.calculate();view=panel.explorer;self.assertFalse(self.warnings);self.assertIsNotNone(view.data)
        snapshot=view.data['values'].copy();view.clock.setCurrentIndex(1);view.scale.setCurrentIndex(2)
        view.pick_frame(SimpleNamespace(inaxes=view.axis,button=1,xdata=view._centers[2]));self.assertEqual(view.frame.value(),3)
        view.part.setCurrentIndex(3);assert_allclose(view.frame_view.result.values,st.frame_signals(view.data,2)[2].values)
        view.part.setCurrentIndex(4);self.assertEqual(view.frame_view.result.metadata['operation'],'spectral_density')
        view.inverse();assert_allclose(view.inverse_view.result.values,np.arange(15)+1,atol=1e-12);assert_allclose(view.data['values'],snapshot)
        self.assertTrue(view.inverse_view.result_ids[0]);self.assertFalse(self.warnings)
        view.range.setText('unused in linear scale');view.redraw();self.assertFalse(self.warnings)
        extreme=st.analyze(Signal(np.full(15,1e200)),6,3,11,'hann',boundary='centered');view.set_data(extreme,[])
        self.assertIsNone(view.axis);self.assertIsNone(view.inverse_view.result);self.assertIsNone(view.frame_view.result);self.assertTrue(self.warnings)
        view.range.setText('100');view.scale.setCurrentIndex(0);view.part.setCurrentIndex(0);self.assertIsNotNone(view.axis);self.assertIsNotNone(view.frame_view.result)

    def test_dtmf_preview_is_passive_and_applies_clock_and_real_sides_once(self):
        from signallab_pc.dsp_extensions_panel import DspExtensionsPanel
        from signallab_pc.stft_view import stft_view_data
        panel=DspExtensionsPanel(self.host(),'stft');self.widgets.append(panel)
        t=np.arange(8192)/48000
        tone=Signal(np.cos(2*np.pi*697*t),metadata={'sample_rate_hz':48000.})
        panel.receive(tone)
        panel.profile.setCurrentIndex(panel.profile.findData('dtmf'))
        with patch.object(panel.sources[0],'read',side_effect=AssertionError('preview evaluated samples')):
            panel.refresh_stft_plan()
        self.assertIn('4096 × 19',panel.preview.text())
        self.assertIsNone(panel.result)
        with patch('signallab_pc.stft_view.stft_view_data',wraps=stft_view_data) as display:
            panel.calculate()
            self.assertEqual(display.call_count,1)
        view=panel.explorer
        self.assertTrue(view.hz)
        self.assertEqual(view.range.text(),'60')
        self.assertEqual(view.sides.currentData(),'one-sided')
        self.assertEqual(view.axis.images[0]._signallab_scientific_grid.shape,(2049,19))
        low, high = view.axis.get_ylim()
        self.assertLess(low,697.)
        self.assertGreater(high,697.)
        self.assertLess(high,2000.)
        from signallab_pc.plot_scale import set_vertical_range
        set_vertical_range(view.axis, 'full')
        self.assertGreater(view.axis.get_ylim()[1],23999.)
        set_vertical_range(view.axis, 'auto')
        self.assertEqual(view.axis.get_ylim(),(low, high))
        set_vertical_range(view.axis, 'manual', (600., 800.))
        view.clock.setCurrentIndex(1)
        assert_allclose(view.axis.get_ylim(), np.array([600.,800.])*2*np.pi)
        view.clock.setCurrentIndex(0)
        assert_allclose(view.axis.get_ylim(), np.array([600.,800.])*2*np.pi/48000)
        view.clock.setCurrentIndex(2)
        self.assertEqual(view.axis.get_ylim(), (600.,800.))
        set_vertical_range(view.axis, 'auto')
        panel.receive(Signal(np.exp(2j*np.pi*697*t),metadata=tone.metadata))
        panel.calculate()
        self.assertEqual(view.sides.currentData(),'centered')
        self.assertLess(view.axis.get_ylim()[0],697.)
        self.assertGreater(view.axis.get_ylim()[1],697.)
        set_vertical_range(view.axis, 'full')
        self.assertLess(view.axis.get_ylim()[0],0.)
        self.assertFalse(self.warnings)

    def test_stft_panel_uses_the_record_and_explicit_advanced_overrides(self):
        from signallab_pc.dsp_extensions_panel import DspExtensionsPanel

        panel=DspExtensionsPanel(self.host(),'stft');self.widgets.append(panel)
        source=Signal([1,2,3,4,5,6,7],-3)
        panel.sources[0].set_source(source,None)
        self.assertEqual(panel.fields['length'].text(),'')
        panel.calculate()
        expected=st.analyze(source,7,3,128,'hann',boundary='centered')
        assert_allclose(panel.result['values'],expected['values'])

        panel.fields['length'].setText('4')
        panel.fields['nfft'].setText('2^3')
        panel.calculate()
        expected=st.analyze(source,4,2,8,'hann',boundary='centered')
        assert_allclose(panel.result['values'],expected['values'])
        self.assertEqual(panel.fields['overlap'].text(),'')
        self.assertFalse(self.warnings)

    def test_range_preserves_zoom_and_does_not_compute_or_publish_again(self):
        from signallab_pc.stft_view import StftExplorer
        view=StftExplorer(self.host());self.widgets.append(view)
        data=st.analyze(Signal(np.arange(80)),16,8,16,'hann',boundary='centered')
        view.set_data(data,[],restoring=True)
        view.axis.set_xlim(10,20)
        with patch('signallab_pc.stft_view.stft_view_data') as compute, patch.object(view.owner,'publish') as publish:
            view.range.setText('64')
            view.range.editingFinished.emit()
            compute.assert_not_called()
            publish.assert_not_called()
        self.assertEqual(view.axis.get_xlim(),(10,20))
        self.assertEqual(view.axis.images[0].get_clim(),(-64.,0.))
        self.assertFalse(self.warnings)

    def test_stft_map_calibration_folds_only_conjugate_bins_and_keeps_synthesis(self):
        from signallab_pc.grid_probe import grid_trace
        from signallab_pc.stft_view import StftExplorer

        view=StftExplorer(self.host());self.widgets.append(view)
        n=np.arange(32);tone=2*np.cos(2*np.pi*n/8)
        source=Signal(tone,-8,metadata={'sample_rate_hz':64.,'time_start_s':-.125,'amplitude_units':'V'})
        data=st.analyze(source,16,8,16,'boxcar',boundary='centered')
        view.set_data(data,[]);view.clock.setCurrentIndex(2);view.sides.setCurrentIndex(1)
        view.scale.setCurrentIndex(view.scale.findData('density'))
        axis=view.axis
        trace=grid_trace(axis,axis.images[0]);frequencies=np.arange(9)*4.
        assert_allclose(trace.centers[1],frequencies)
        center=trace.centers[0][1]
        direct=np.array([sum(tone[k]*np.exp(-2j*np.pi*j*k/16) for k in range(16)) for j in range(9)])
        expected=abs(direct)**2/(64*16);expected[1:-1]*=2
        assert_allclose(trace.values[:,1],expected,atol=1e-14)
        self.assertEqual(trace.point(center,8.)[:2],(center,8.))
        self.assertAlmostEqual(trace.point(center,8.)[2],.5)
        self.assertIn('NOLA',view.report.toPlainText())
        self.assertIn('Separación de bins (Hz)',view.report.toPlainText())
        view.frame.setValue(2)
        self.assertEqual(view.frame_view.result.units,'Hz')
        view.part.setCurrentIndex(4)
        self.assertEqual(view.frame_view.result.metadata['density_units'],'V² / Hz')
        self.assertAlmostEqual(float(np.sum(view.frame_view.result.values.real)*view.frame_view.result.step),2.)
        view.scale.setCurrentIndex(view.scale.findData('power'))
        trace=grid_trace(view.axis,view.axis.images[0])
        self.assertAlmostEqual(float(trace.values[:,1].sum()),2.)
        view.inverse()
        assert_allclose(view.inverse_view.result.values,tone,atol=1e-13)
        self.assertEqual(view.inverse_view.result.metadata['amplitude_units'],'V')
        complex_source=source.copy_with(values=np.exp(2j*np.pi*n/8))
        view.set_data(st.analyze(complex_source,16,8,16,'boxcar',boundary='centered'),[])
        self.assertFalse(view.sides.isEnabled())
        self.assertEqual(view.sides.currentData(),'centered')
        self.assertFalse(self.warnings)

    def test_csv_preserves_selected_physical_axes_and_phase(self):
        from signallab_pc.stft_view import StftExplorer
        host=self.host();view=StftExplorer(host);self.widgets.append(view)
        source=Signal([1,2,3,4,5,6],-1,metadata={'sample_rate_hz':10.,'time_start_s':.2});view.set_data(st.analyze(source,4,2,7,'hamming',boundary='centered'),[]);view.clock.setCurrentIndex(1)
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'stft.csv'
            with patch('PySide6.QtWidgets.QFileDialog.getSaveFileName',return_value=(str(path),'CSV')):view.export_matrix()
            with path.open(encoding='utf-8') as stream:
                metadata=json.loads(stream.readline()[2:]);rows=list(csv.DictReader(stream))
            self.assertEqual(metadata['export_phase'],'global');self.assertEqual(metadata['export_frequency_units'],'rad/s')
            expected=st.spectrum(view.data,0,physical=True,phase='global');self.assertEqual(len(rows),7*view.data['metadata']['frames'])
            assert_allclose([complex(float(row['real']),float(row['imaginaria'])) for row in rows[:7]],expected.values)

    def test_block_panel_inspector_exposes_valid_contribution_and_tail(self):
        from signallab_pc.dsp_extensions_panel import DspExtensionsPanel
        host=self.host();panel=DspExtensionsPanel(host,'blocks');self.widgets.append(panel)
        panel.sources[0].set_source(Signal([1,2,3,4,5],-2),None);panel.kernel.set_source(Signal([1,-1,2],-1),None);panel.fields['length'].setText('2');panel.method.setCurrentIndex(1);panel.calculate()
        panel.view.views.setCurrentIndex(panel.inspector_index);self.assertIsNotNone(panel.inspector.data)
        panel.inspector.index.setValue(panel.result.metadata['blocks']);panel.inspector.part.setCurrentIndex(2)
        assert_allclose(panel.inspector.view.result.values,panel.inspector.data['signals'][3].values,atol=1e-13);self.assertFalse(self.warnings)

    def test_library_uses_short_titles_keeps_routes_and_searches_old_names(self):
        from signallab_pc.theory_panel import TheoryPanel
        from signallab_pc.workspaces import ROUTES
        panel=TheoryPanel(lambda _:None);self.widgets.append(panel)
        from signallab_pc.desktop_help import FIGURES_ID,LIMITS_ID
        self.assertTrue({FIGURES_ID,LIMITS_ID}.issubset(s['article_id'] for s in panel.sections))
        self.assertTrue(all(len(s['title'])<=38 for s in panel.sections))
        from signallab_pc.library_titles import TOPICS
        subjects = [panel.items.topLevelItem(index).text(0).split('  ')[0]
                    for index in range(panel.items.topLevelItemCount())]
        self.assertCountEqual(subjects, TOPICS)
        topics={s['original_title']:s['topic'] for s in panel.sections if s['content_kind']=='concept'}
        self.assertEqual(topics['Detección y estimación: dos preguntas distintas'],'Señales aleatorias');self.assertEqual(topics['Realizaciones, estacionariedad y ergodicidad'],'Señales aleatorias')
        self.assertEqual(topics['FIR, IIR y especificaciones de diseño'],'Filtros');self.assertEqual(topics['Energía, potencia y valor eficaz'],'Señales')
        panel.kind.setCurrentIndex(2);self.assertTrue(all(s['content_kind']=='tool' for s in panel.filtered))
        panel.select_tool(ROUTES['dsp_extensions','stft']);self.assertEqual(panel.selected_route,ROUTES['dsp_extensions','stft']);self.assertEqual(panel.items.currentItem().text(0),'STFT y espectrograma')
        panel.search.setText('notación científica');panel.kind.setCurrentIndex(0);self.assertTrue(panel.filtered)
        self.assertIn('Coeficientes y constantes',[s['title'] for s in panel.filtered])
        panel.follow_reference(__import__('PySide6.QtCore',fromlist=['QUrl']).QUrl('library:article/tool:course_tools:fir'));self.assertEqual(panel.selected_route,ROUTES['course_tools','fir'])
        panel.select_article('reference:Interfaz de trabajo');self.assertIsNone(panel.selected_route);self.assertIn('Abrir gráfico',panel.text.toPlainText());self.assertIn('Alt+1',panel.text.toPlainText());self.assertEqual(panel.items.currentItem().parent().text(0).split('  ')[0],'Primeros pasos')

    def test_block_navigation_reenables_after_the_real_pool_worker_finishes(self):
        from PySide6.QtCore import QThreadPool
        from PySide6.QtTest import QTest
        from signallab_pc.ui import _OperationWorker
        from signallab_pc.dsp_extensions import block_convolution
        from signallab_pc.block_inspection import capture
        from signallab_pc.block_inspection_view import BlockInspector
        host=self.host();pool=QThreadPool();host.pool=pool
        def run(label,function,accept,*,on_start):
            worker=_OperationWorker(function);host._workers.append(worker)
            def finish(current,result):host._workers.remove(current);accept(result)
            worker.signals.finished.connect(finish);worker.signals.failed.connect(lambda *args:self.fail(str(args)))
            on_start(worker)
            pool.start(worker)
        host._run_operation=run;view=BlockInspector(host);self.widgets.append(view)
        x=Signal([1,2,3,4,5]);h=Signal([1,-1,2]);result=block_convolution(x,h,2,'ols')
        view.set_trace(capture(x,h,result),[]);self.assertFalse(view.index.isEnabled())
        for _ in range(500):
            self.app.processEvents()
            if not host._workers and view.index.isEnabled():break
            QTest.qWait(10)
        pool.waitForDone(3000);self.app.processEvents();self.assertFalse(host._workers);self.assertTrue(view.index.isEnabled());self.assertTrue(view.next.isEnabled());self.assertIsNotNone(view.data)


if __name__=='__main__':unittest.main()
