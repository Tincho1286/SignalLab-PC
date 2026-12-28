import unittest

import numpy as np
from scipy.signal import lfilter, upfirdn

from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
from signallab_pc.filters import Transfer
from signallab_pc.live_workflow import compile_live_workflow
from signallab_pc.project import Project
from signallab_pc.workflow_application import WorkflowDefinition


class LiveWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        self.system = self.project.add(Transfer([.25,.5],[1,-.3]))
        self.document = dict(schema=1,title='SDR en vivo',inputs=['sdr','h'],outputs=['conversion'],steps=[
            dict(id='filtro',operation='exp_filter',inputs=['sdr','h'],parameters={}),
            dict(id='conversion',operation='exp_convert',inputs=['filtro'],parameters={'offset_hz':64,'down':3})])

    def plan(self):
        return compile_live_workflow(self.project,WorkflowDefinition(self.document),{'h':self.system},'sdr','conversion')

    def test_generated_taper_resources_in_live_workflow_leave_the_project_unchanged(self):
        from signallab_pc.workflow_examples import definition

        before = self.project.document()
        plan = compile_live_workflow(self.project,definition('repeated-window-spectrum'),{},'nivel','espectro')
        context = ExperimentalContext(ExperimentalClock(8000.),representation='real')
        first, state = plan.process(SampleBlock(np.ones(3),0,context))
        second, _ = plan.process(SampleBlock(np.ones(5),3,context),state)
        self.assertEqual(first.context.representation,'real')
        np.testing.assert_allclose(np.r_[first.values,second.values],[0,.5,1,.5,0,.5,1,.5],atol=1e-14)
        self.assertEqual(self.project.document(),before)

    def test_project_window_in_live_flow_preserves_indices_and_checks_physical_rate(self):
        from signallab_pc.model import Signal

        data = dict(schema=1,title='Ventana guardada',inputs=['sdr','w'],outputs=['y'],steps=[
            dict(id='y',operation='signal_taper',inputs=['sdr','w'],parameters={})])
        key = self.project.add(Signal([1,.5j], -1, metadata={'sample_rate_hz':8.,'time_start_s':.875}))
        plan = compile_live_workflow(self.project,WorkflowDefinition(data),{'w':key},'sdr','y')
        context = ExperimentalContext(ExperimentalClock(8.,0,1.), representation='real', amplitude_units='V')
        first, state = plan.process(SampleBlock([1,2,3],-2,context))
        output, _ = plan.process(SampleBlock([4,5],5,context,'gap',4),state)
        np.testing.assert_allclose(first.values,[0,2,1.5j])
        np.testing.assert_array_equal(output.values,[0,0])
        self.assertEqual((output.first_index, output.discontinuity, output.lost_before),(5,'gap',4))
        self.assertEqual((first.context.amplitude_units, first.context.representation),('V','iq'))
        bad = ExperimentalContext(ExperimentalClock(32.))
        with self.assertRaisesRegex(ValueError,'distintas tasas'):
            plan.process(SampleBlock([1],0,bad))

    def test_blocks_match_independent_filter_mixer_and_decimation_and_restart(self):
        plan = self.plan()
        initial = self.project.headers()
        context = ExperimentalContext(ExperimentalClock(768), center_hz=433e6)
        samples = (.3+.1j)*np.exp(2j*np.pi*np.arange(257)/12)
        split = (0,11,12,82,len(samples))
        outputs = []
        state = None
        for start,stop in zip(split[:-1],split[1:]):
            block,state = plan.process(SampleBlock(samples[start:stop],start,context),state)
            if block is not None:
                outputs.append(block)
        self.assertEqual(outputs[0].context.clock.sample_rate_hz,256)
        self.assertEqual(outputs[0].context.center_hz,433e6+64)
        taps = plan.stages[-1][-1].rate_plan.taps
        mixed = lfilter([.25,.5],[1,-.3],samples)*np.exp(-2j*np.pi*np.arange(len(samples))/12)
        expected = upfirdn(taps,mixed,down=3)[:(len(samples)+2)//3]
        np.testing.assert_allclose(np.concatenate([row.values for row in outputs]),expected,atol=2e-14)
        restarted,_ = plan.process(SampleBlock(samples,512,context,'restart',0),state)
        self.assertEqual(restarted.discontinuity,'restart')
        np.testing.assert_allclose(restarted.values,expected,atol=2e-14)
        self.assertEqual(self.project.headers(),initial)

    def test_windowed_frequency_response_runs_on_live_samples_with_the_original_clock(self):
        from signallab_pc.model import Signal
        from signallab_pc.windowing import window_frequency_response

        points = 2048
        dw = 2*np.pi/points
        omega = -np.pi+dw/2+dw*np.arange(points)
        sampled = (np.abs(omega)<np.pi/2).astype(float)
        response = Signal(sampled,omega[0],dw,'rad/muestra','Pasabajos ideal','frequency',
                          metadata={'operation':'frequency_filter'})
        result = window_frequency_response(response,'hann',length=31,start=-15)
        n = np.arange(-15,16)
        kernel = (np.exp(1j*n[:,None]*omega[None,:]) @ sampled)/points
        taps = kernel*np.hanning(31)
        self.assertEqual(result.delay,15)
        self.assertEqual(result.system.advance,0)
        self.assertEqual(result.original.origin,-15)
        self.assertAlmostEqual(result.original.values[15].real,.5)
        np.testing.assert_allclose(result.system.b,taps,atol=1e-14)
        with self.assertRaisesRegex(ValueError,'frecuencias independientes'):
            window_frequency_response(response,length=points+1,start=0)

        key = self.project.add(result.system)
        doc = WorkflowDefinition(dict(schema=1,title='FIR de H en vivo',inputs=['sdr','h'],outputs=['y'],steps=[
            dict(id='y',operation='exp_filter',inputs=['sdr','h'],parameters={})]))
        plan = compile_live_workflow(self.project,doc,{'h':key},'sdr','y')
        x = np.exp(.2j*np.arange(73)) + np.exp(2.4j*np.arange(73))
        context = ExperimentalContext(ExperimentalClock(2500.,-4,.2),center_hz=100e6)
        pieces, state = [], None
        for i,j in ((0,5),(5,34),(34,73)):
            y,state = plan.process(SampleBlock(x[i:j],i-4,context),state)
            self.assertEqual(y.first_index,i-4)
            self.assertEqual(y.context.clock,context.clock)
            pieces.append(y.values)
        np.testing.assert_allclose(np.concatenate(pieces),np.convolve(x,taps)[:len(x)],atol=2e-14)

    def test_rc_workflow_example_matches_the_two_tap_recurrence_and_dft(self):
        from signallab_pc.workflow_application import run_workflow
        from signallab_pc.workflow_examples import definition

        example = definition('rc-filter-spectrum')
        result = run_workflow(self.project,example,{})
        n = np.arange(64)
        original = .5*np.exp(2j*np.pi*n/8)
        expected = (original+np.r_[0j,original[:-1]])/2
        output = self.project.get(result.outputs['y'])
        spectrum = self.project.get(result.outputs['spectrum'])
        self.assertEqual(output.metadata['sample_rate_hz'],1000.)
        self.assertEqual(output.origin,0)
        np.testing.assert_allclose(output.values,expected,atol=3e-14)
        np.testing.assert_allclose(spectrum.values,np.fft.fftshift(np.fft.fft(expected)),atol=3e-13)

    def test_live_windows_reject_incompatible_analyses_and_recover_exact_origin(self):
        document = dict(schema=1, title='Ventanas de IQ', inputs=['sdr'], outputs=['spectrum'],
                        steps=[dict(id='spectrum', operation='psd', inputs=['sdr'],
                                    parameters={'sidedness': 'one-sided'})])
        def compile_plan():
            return compile_live_workflow(self.project, WorkflowDefinition(document), {}, 'sdr',
                                         document['outputs'][0])

        with self.assertRaisesRegex(ValueError, 'bilateral'):
            compile_plan()
        spectrum = document['steps'][0]
        spectrum.update(operation='dft', parameters={'length': 7, 'centered': True,
                                                     'phase_reference': 'sample_indices'})
        document['steps'].append(dict(id='out', operation='idft', inputs=['spectrum'],
                                      parameters={'restore_origin': False}))
        document['outputs'] = ['out']
        with self.assertRaisesRegex(ValueError, 'restaurar los índices'):
            compile_plan()
        document['steps'][1]['parameters']['restore_origin'] = True
        plan = compile_plan()
        context = ExperimentalContext(ExperimentalClock(96000))
        values = np.arange(14) + 1j * np.arange(14, 0, -1)
        first, state = plan.process(SampleBlock(values[:4], -11, context))
        self.assertIsNone(first)
        result, _ = plan.process(SampleBlock(values[4:], -7, context), state)
        self.assertEqual(result.first_index, -11)
        self.assertEqual(result.context.clock.sample_rate_hz, 96000)
        np.testing.assert_allclose(result.values, values, atol=1e-13)
        document['steps'][1].update(operation='scope_time', parameters={})
        with self.assertRaisesRegex(ValueError, 'muestras temporales'):
            compile_plan()
        document['steps'][1].update(operation='scope_frequency')
        self.assertEqual(compile_plan().monitors[0].source, 'sdr')
        self.assertFalse(self.project.headers('signal'))

    def test_live_fir_requires_a_causal_same_length_filter_and_an_independent_resource(self):
        step = self.document['steps'][0]
        step.update(operation='apply_fir', parameters={'mode': 'full'})
        self.document.update(steps=[step], outputs=['filtro'])
        definition = WorkflowDefinition(self.document)
        before = self.project.headers()
        with self.assertRaisesRegex(ValueError, 'Asigná un sistema'):
            compile_live_workflow(self.project, definition, {}, 'sdr', 'filtro')
        with self.assertRaisesRegex(ValueError, 'FIR causal'):
            compile_live_workflow(self.project, definition, {'h': self.system}, 'sdr', 'filtro')
        step['parameters']['mode'] = 'same'
        with self.assertRaisesRegex(ValueError, 'FIR causal'):
            compile_live_workflow(self.project, WorkflowDefinition(self.document),
                                  {'h': self.system}, 'sdr', 'filtro')
        self.assertEqual(self.project.headers(), before)
        key = self.project.add(Transfer([.25, .5, .25], [1]))
        plan = compile_live_workflow(self.project, WorkflowDefinition(self.document), {'h': key}, 'sdr', 'filtro')
        context = ExperimentalContext(ExperimentalClock(32000))
        first, state = plan.process(SampleBlock([1, 0], 0, context))
        second, _ = plan.process(SampleBlock([0, 0], 2, context), state)
        np.testing.assert_allclose(np.r_[first.values, second.values], [.25, .5, .25, 0])
        self.assertEqual(second.first_index, 2)

    def test_rejects_finite_tail_and_non_streaming_operations(self):
        self.document['steps'][-1]['parameters']['flush'] = True
        with self.assertRaisesRegex(ValueError,'vaciado'):
            self.plan()
        self.document['steps'][-1].update(operation='bootstrap_uncertainty',parameters={'seed':1,'block_length':2})
        with self.assertRaisesRegex(ValueError,'registro completo'):
            self.plan()

    def test_live_fft_uses_frame_parameters_preserves_origin_and_exact_unscaled_bins(self):
        from signallab_pc.execution import ExecutionContext
        from signallab_pc.sdr_acquisition import DisplayMailbox, DisplayOptions, _LiveAnalyzer
        from signallab_pc.experimental_stream_analysis import StreamingSpectrumPlan
        context=ExperimentalContext(ExperimentalClock(768),center_hz=433e6)
        samples=np.exp(2j*np.pi*np.arange(25)/5)*.35
        for centered in (False,True):
            for reference in ('record_offset','sample_indices'):
                doc=dict(schema=1,title='FFT en vivo',inputs=['sdr'],outputs=['fft'],steps=[dict(id='fft',operation='dft',inputs=['sdr'],parameters={'length':5,'centered':centered,'phase_reference':reference})])
                plan=compile_live_workflow(self.project,WorkflowDefinition(doc),{},'sdr','fft')
                self.assertEqual(plan.analysis.spectrum.nfft,5)
                box=DisplayMailbox();analyzer=_LiveAnalyzer(DisplayOptions(StreamingSpectrumPlan(32,0,32),processor=plan),box,ExecutionContext())
                for begin,end in ((0,2),(2,11),(11,25)):
                    analyzer.analyze(SampleBlock(samples[begin:end],-7+begin,context))
                analyzer.publish(final=True);frame=box.take().dft_frame
                self.assertEqual(frame.first_index,13)
                k=frame.bins;n=np.arange(13,18) if reference=='sample_indices' else np.arange(5)
                expected=np.exp(-2j*np.pi*k[:,None]*n[None,:]/5)@samples[-5:]
                np.testing.assert_allclose(frame.coefficients,expected,atol=2e-14)
                self.assertFalse(frame.coefficients.flags.writeable)

    def test_live_welch_honors_window_mean_removal_and_clock(self):
        from scipy.signal import periodogram
        from signallab_pc.execution import ExecutionContext
        from signallab_pc.sdr_acquisition import DisplayMailbox,DisplayOptions,_LiveAnalyzer
        from signallab_pc.experimental_stream_analysis import StreamingSpectrumPlan
        doc=dict(schema=1,title='PSD en vivo',inputs=['sdr'],outputs=['psd'],steps=[dict(id='psd',operation='psd',inputs=['sdr'],parameters={'method':'periodogram','segment':16,'window':'boxcar','remove_mean':True,'rate':256})])
        plan=compile_live_workflow(self.project,WorkflowDefinition(doc),{},'sdr','psd')
        context=ExperimentalContext(ExperimentalClock(256))
        x=3+np.exp(2j*np.pi*np.arange(32)/8)
        mailbox=DisplayMailbox();analyzer=_LiveAnalyzer(DisplayOptions(StreamingSpectrumPlan(32,0,32),processor=plan),mailbox,ExecutionContext())
        analyzer.analyze(SampleBlock(x,0,context));analyzer.publish(final=True)
        f,y=periodogram(x[-16:],fs=256,detrend='constant',return_onesided=False)
        frame=mailbox.take();np.testing.assert_allclose(frame.mean_psd,np.fft.fftshift(y),atol=1e-15)
        self.assertEqual(frame.measurements['average_windows'],1)
        with self.assertRaisesRegex(ValueError,'Fs'):
            analyzer.analyze(SampleBlock(x,0,ExperimentalContext(ExperimentalClock(512),index_basis='observed'),'restart',None))

    def test_live_measurements_keep_segment_totals_and_a_bounded_recent_window(self):
        from signallab_pc.execution import ExecutionContext
        from signallab_pc.experimental_stream_analysis import StreamingSpectrumPlan
        from signallab_pc.sdr_acquisition import DisplayMailbox, DisplayOptions, _LiveAnalyzer

        doc = dict(schema=1, title='Medir en vivo', inputs=['sdr'], outputs=['out'], steps=[
            dict(id='out', operation='exp_measure', inputs=['sdr'],
                 parameters={'maximum_peaks':2, 'zero_component':'real'})])
        plan = compile_live_workflow(self.project, WorkflowDefinition(doc), {}, 'sdr', 'out')
        context = ExperimentalContext(ExperimentalClock(40))
        box = DisplayMailbox()
        analyzer = _LiveAnalyzer(DisplayOptions(StreamingSpectrumPlan(4,0,4), processor=plan,
                                                temporal_samples=4), box, ExecutionContext())
        analyzer.analyze(SampleBlock([-3,-1,1],-3,context))
        analyzer.analyze(SampleBlock([3,5],0,context))
        analyzer.publish(final=True)
        measurements = box.take().measurements
        self.assertEqual(measurements['samples'],5)
        self.assertEqual(float(measurements['energy']),45.)
        recent = measurements['window_measurements']
        self.assertEqual((recent['sample_count'],recent['first_index']),(4,-2))
        self.assertAlmostEqual(recent['record_energy']['value'],36.)
        self.assertAlmostEqual(recent['average_power']['value'],9.)
        self.assertIn('zero_crossings',recent)

        analyzer.analyze(SampleBlock([2,-2],5,context,'restart',3))
        analyzer.publish(final=True)
        resumed = box.take().measurements
        self.assertEqual(resumed['samples'],2)
        self.assertEqual(float(resumed['energy']),8.)
        self.assertEqual(resumed['window_measurements']['first_index'],5)

    def test_live_distribution_reports_only_complete_estimates_for_the_recent_samples(self):
        from signallab_pc.execution import ExecutionContext
        from signallab_pc.experimental_stream_analysis import StreamingSpectrumPlan
        from signallab_pc.sdr_acquisition import DisplayMailbox, DisplayOptions, _LiveAnalyzer

        doc = dict(schema=1, title='Ajustar en vivo', inputs=['sdr'], outputs=['out'], steps=[
            dict(id='out', operation='stat_fit', inputs=['sdr'], parameters={'family':'normal'})])
        plan = compile_live_workflow(self.project, WorkflowDefinition(doc), {}, 'sdr', 'out')
        context = ExperimentalContext(ExperimentalClock(40))
        box = DisplayMailbox()
        analyzer = _LiveAnalyzer(DisplayOptions(StreamingSpectrumPlan(4,0,4), processor=plan,
                                                temporal_samples=4), box, ExecutionContext())
        analyzer.analyze(SampleBlock([-3],-3,context))
        analyzer.publish(final=True)
        self.assertNotIn('window_fit',box.take().measurements)
        analyzer.analyze(SampleBlock([-1,1,3,5],-2,context))
        analyzer.publish(final=True)
        fitted = box.take().measurements['window_fit']
        self.assertEqual(fitted['sample_counts'],[4])
        law = fitted['estimated_distribution']['parameters']
        self.assertAlmostEqual(law['mean'],2.)
        self.assertAlmostEqual(law['std'],np.sqrt(5.))
        analyzer.analyze(SampleBlock([4,4],5,context,'restart',3))
        analyzer.publish(final=True)
        degenerate = box.take().measurements
        self.assertNotIn('window_fit',degenerate)
        self.assertIn('window_fit_issue',degenerate)

    def test_inline_analog_prototype_discretization_uses_the_live_clock(self):
        from scipy.signal import bilinear
        doc=dict(schema=1,title='RC bilineal',inputs=['sdr'],outputs=['filtro'],steps=[
            dict(id='rc',operation='design_rc',inputs=[],parameters={'kind':'lowpass','resistance_ohm':1000,'capacitance_f':1e-6}),
            dict(id='bilinear',operation='discretize_bilinear',inputs=['rc'],parameters={'period_s':.001}),
            dict(id='filtro',operation='exp_filter',inputs=['sdr','bilinear'],parameters={})])
        plan=compile_live_workflow(self.project,WorkflowDefinition(doc),{},'sdr','filtro')
        samples=np.arange(12,dtype=float)+1j;ctx=ExperimentalContext(ExperimentalClock(1000))
        output,_=plan.process(SampleBlock(samples,0,ctx));b,a=bilinear([1],[.001,1],fs=1000)
        np.testing.assert_allclose(output.values,lfilter(b,a,samples),atol=1e-13)

    def test_frame_round_trip_and_interval_stream_across_unequal_blocks(self):
        doc=dict(schema=1,title='Ida y vuelta',inputs=['sdr'],outputs=['intervalo'],steps=[
            dict(id='dft',operation='dft',inputs=['sdr'],parameters={'length':5}),
            dict(id='idft',operation='idft',inputs=['dft'],parameters={}),
            dict(id='intervalo',operation='exp_interval',inputs=['idft'],parameters={'first_sample':3,'stop_sample':18})])
        plan=compile_live_workflow(self.project,WorkflowDefinition(doc),{},'sdr','intervalo')
        x=np.arange(23)+1j*np.arange(23)[::-1];context=ExperimentalContext(ExperimentalClock(256.))
        state=None;outputs=[]
        for start,end in ((0,2),(2,6),(6,13),(13,23)):
            result,state=plan.process(SampleBlock(x[start:end],-3+start,context),state)
            if result is not None:outputs.append(result)
        self.assertEqual(outputs[0].first_index,0)
        np.testing.assert_allclose(np.concatenate([block.values for block in outputs]),x[3:18],atol=1e-13)

    def test_live_state_model_is_prepared_privately_and_matches_reference(self):
        doc=dict(schema=1,title='Modelo de estados',inputs=['sdr','h'],outputs=['y'],steps=[
            dict(id='modelo',operation='state_from_transfer',inputs=['h'],parameters={'period_s':.001}),
            dict(id='simular',operation='state_simulate',inputs=['modelo','sdr'],parameters={'schema':1,'operation':'simulate','initial':[],'interpolation':'hold','separate':False}),
            dict(id='y',operation='state_trajectory',inputs=['simular'],parameters={'component':0,'family':'outputs','channel':1})])
        original=self.project.headers()
        plan=compile_live_workflow(self.project,WorkflowDefinition(doc),{'h':self.system},'sdr','y')
        self.assertEqual(self.project.headers(),original)
        x=np.arange(13)+2j;context=ExperimentalContext(ExperimentalClock(1000.))
        a,state=plan.process(SampleBlock(x[:3],0,context));b,_=plan.process(SampleBlock(x[3:],3,context),state)
        np.testing.assert_allclose(np.r_[a.values,b.values],lfilter([.25,.5],[1,-.3],x),atol=1e-13)

    def test_live_window_normalization_is_partition_independent(self):
        doc=dict(schema=1,title='Normalizar',inputs=['sdr'],outputs=['norma'],steps=[
            dict(id='norma',operation='exp_normalize',inputs=['sdr'],parameters={'mode':'power','target':2.})])
        plan=compile_live_workflow(self.project,WorkflowDefinition(doc),{},'sdr','norma')
        x=np.r_[np.ones(4096),2*np.ones(4096)].astype(complex);context=ExperimentalContext(ExperimentalClock(1000.))
        a,state=plan.process(SampleBlock(x[:3012],0,context))
        self.assertIsNone(a)
        result,_=plan.process(SampleBlock(x[3012:],3012,context),state)
        self.assertEqual(result.context.amplitude_units,'1')
        np.testing.assert_allclose(result.values,np.sqrt(2.))

    def test_fixed_point_live_output_uses_the_same_casts_across_blocks(self):
        from signallab_pc.fixed_filter import FixedFilterRequest,execute_filter
        from signallab_pc.model import Signal
        from signallab_pc.workflow_fields import FIELDS,initial
        options=initial(FIELDS['fixed_realize'])
        doc=dict(schema=1,title='IQ en vivo',inputs=['sdr','h'],outputs=['punto_fijo'],steps=[
            dict(id='realizacion',operation='fixed_realize',inputs=['sdr','h'],parameters=options),
            dict(id='punto_fijo',operation='fixed_signal',inputs=['realizacion'],parameters={'role':'output'})])
        plan=compile_live_workflow(self.project,WorkflowDefinition(doc),{'h':self.system},'sdr','punto_fijo')
        values=.3*np.sin(np.arange(19))+.63j*np.cos(np.arange(19))
        context=ExperimentalContext(ExperimentalClock(8000.))
        a,state=plan.process(SampleBlock(values[:4],0,context))
        b,_=plan.process(SampleBlock(values[4:],4,context),state)
        request=FixedFilterRequest.from_document(options)
        expected=[execute_filter(self.project.get(self.system),Signal(component,0),request).output.values.real
                  for component in (values.real,values.imag)]
        np.testing.assert_array_equal(np.r_[a.values,b.values],expected[0]+1j*expected[1])

    def test_wavelet_and_stft_reconstruction_keep_the_original_samples_per_window(self):
        values=np.exp(.23j*np.arange(4096))
        context=ExperimentalContext(ExperimentalClock(8000.))
        for operation,params in (('exp_wavelet',{'wavelet':'db2','level':2}),
                                 ('exp_stft',{'mode':'reconstruct','window_length':64,'overlap':32})):
            with self.subTest(operation=operation):
                doc=dict(schema=1,title='Reconstrucción',inputs=['sdr'],outputs=['out'],steps=[
                    dict(id='out',operation=operation,inputs=['sdr'],parameters=params)])
                plan=compile_live_workflow(self.project,WorkflowDefinition(doc),{},'sdr','out')
                result,state=plan.process(SampleBlock(values[:2049],0,context))
                self.assertIsNone(result)
                result,_=plan.process(SampleBlock(values[2049:],2049,context),state)
                np.testing.assert_allclose(result.values,values,atol=1e-12)

    def test_live_compare_joins_raw_and_filtered_branches_from_the_same_generator(self):
        from signallab_pc.experimental_generation import generate_blocks
        doc=dict(schema=1,title='Comparar filtrado',inputs=['h'],outputs=['delta'],steps=[
            dict(id='tono',operation='exp_generate',inputs=[],parameters={'kind':'tone','sample_rate_hz':1024,'samples':30,'frequency_hz':128,'first_index':-8}),
            dict(id='filtro',operation='exp_filter',inputs=['tono','h'],parameters={}),
            dict(id='delta',operation='compare',inputs=['tono','filtro'],parameters={'alignment':'physical'})])
        plan=compile_live_workflow(self.project,WorkflowDefinition(doc),{'h':self.system},'tono','delta')
        self.assertEqual(plan.generator.samples,30)
        originals=[];differences=[];state=None
        for block in generate_blocks(plan.generator,7):
            difference,state=plan.process(block,state)
            originals.append(block.values);differences.append(difference.values)
            self.assertEqual(difference.first_index,block.first_index)
        x=np.concatenate(originals)
        np.testing.assert_allclose(np.concatenate(differences),x-lfilter([.25,.5],[1,-.3],x),atol=1e-14)

    def test_live_compare_rejects_branches_with_different_effective_rates(self):
        doc=dict(schema=1,title='Relojes distintos',inputs=['sdr'],outputs=['delta'],steps=[
            dict(id='lento',operation='exp_convert',inputs=['sdr'],parameters={'down':2}),
            dict(id='delta',operation='compare',inputs=['sdr','lento'],parameters={})])
        with self.assertRaisesRegex(ValueError,'misma Fs'):
            compile_live_workflow(self.project,WorkflowDefinition(doc),{},'sdr','delta')

    def test_gain_sum_and_product_process_aligned_chunks_and_preserve_known_gaps(self):
        from signallab_pc.workflow_examples import definition

        plan = compile_live_workflow(self.project,definition('tone-branch-mixing'),{},'tono','espectro')
        self.assertEqual(plan.generator.sample_rate_hz,8000.)
        context = ExperimentalContext(ExperimentalClock(8000.),representation='real',center_hz=100e6,
                                      amplitude_units='V',calibrated_watts_per_unit2=.02)
        samples = np.array([1.,2.,-2.,3.,4.,2.,-1.,2.])
        state = None
        outputs = []
        for start, stop, mark, loss in ((0,3,'continuous',0),(3,5,'continuous',0),(5,8,'gap',2)):
            output,state = plan.process(SampleBlock(samples[start:stop],start+(2 if loss else 0),
                                                    context,mark,loss),state)
            outputs.append(output)
        np.testing.assert_allclose(np.concatenate([block.values for block in outputs]),3*samples**2)
        self.assertEqual([block.first_index for block in outputs],[0,3,7])
        self.assertEqual((outputs[-1].discontinuity,outputs[-1].lost_before),('gap',2))
        self.assertEqual(outputs[-1].context.clock,context.clock)
        self.assertEqual(outputs[-1].context.amplitude_units,'V·V')
        self.assertIsNone(outputs[-1].context.center_hz)
        self.assertIsNone(outputs[-1].context.calibrated_watts_per_unit2)

    def test_live_product_trims_unmatched_indices_and_accepts_complex_gain(self):
        doc = dict(schema=1,title='Multiplicar tramos',inputs=['sdr'],outputs=['p'],steps=[
            dict(id='gain',operation='signal_gain',inputs=['sdr'],parameters={'factor':[0,2]}),
            dict(id='later',operation='exp_interval',inputs=['sdr'],parameters={'first_sample':3}),
            dict(id='p',operation='signal_product',inputs=['gain','later'],parameters={}),
        ])
        plan = compile_live_workflow(self.project,WorkflowDefinition(doc),{},'sdr','p')
        ctx = ExperimentalContext(ExperimentalClock(8000),representation='real')
        first,state = plan.process(SampleBlock([1,2],0,ctx))
        self.assertIsNone(first)
        result,_ = plan.process(SampleBlock([3,4,5,6],2,ctx),state)
        self.assertEqual(result.first_index,3)
        self.assertEqual(result.context.representation,'iq')
        np.testing.assert_allclose(result.values,2j*np.array([4,5,6])**2)
