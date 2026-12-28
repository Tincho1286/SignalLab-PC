"""Check the live compiler with port mismatches and independent spectral oracles."""
import unittest

import numpy as np

from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
from signallab_pc.experimental_stream_analysis import process_spectrum
from signallab_pc.filters import Transfer
from signallab_pc.live_workflow import compile_live_workflow
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.workflow_application import WorkflowDefinition
from signallab_pc.workflow_fields import initial, FIELDS


def step(label,operation,sources,/,**params):
    return dict(id=label,operation=operation,inputs=sources,parameters=params)


class LiveBoundaries(unittest.TestCase):
    def test_live_pair_uses_only_shared_indices_and_recovers_after_a_gap(self):
        from dataclasses import replace
        from signallab_pc.live_processors import LivePair
        from signallab_pc.experimental_signal import MAX_BLOCK_SAMPLES
        ctx=ExperimentalContext(ExperimentalClock(100,anchor_time_s=0),representation='real',
                                amplitude_units='V',calibrated_watts_per_unit2=2)
        other=replace(ctx,calibrated_watts_per_unit2=3)
        add=LivePair('signal_sum')
        left=SampleBlock([1,2,3],0,ctx)
        right=SampleBlock([10,20,30],4,other)
        empty,state=add.process((left,right))
        self.assertIsNone(empty)
        self.assertIsNone(state[0][0])
        self.assertEqual(state[0][1].first_index,4)
        output,state=add.process((SampleBlock([5,6],4,ctx,'restart',0),None),state)
        np.testing.assert_equal(output.values,[15,26])
        self.assertIsNone(output.context.calibrated_watts_per_unit2)
        self.assertEqual(output.discontinuity,'restart')
        output,_=add.process((SampleBlock([7,8],6,ctx),None),state)
        np.testing.assert_equal(output.values,[37])
        self.assertEqual(output.first_index,6)
        self.assertEqual(output.discontinuity,'continuous')
        _,full=add.process((SampleBlock(np.zeros(MAX_BLOCK_SAMPLES),0,ctx),None))
        with self.assertRaisesRegex(ValueError,'demasiadas'):
            add.process((SampleBlock([1],MAX_BLOCK_SAMPLES,ctx),None),full)
        self.assertEqual(len(full[0][0].values),MAX_BLOCK_SAMPLES)

    def test_live_pair_validates_physical_alignment_units_and_center(self):
        from dataclasses import replace
        from signallab_pc.live_processors import LivePair
        ctx=ExperimentalContext(ExperimentalClock(100),amplitude_units='V')
        a=SampleBlock([1,2],0,ctx)
        for changes,reason in (({'clock':ExperimentalClock(101)},'Fs'),({'center_hz':50},'centro'),
                ({'amplitude_units':'A'},'unidades')):
            b=SampleBlock([3,4],0,replace(ctx,**changes))
            with self.subTest(reason=reason),self.assertRaisesRegex(ValueError,reason):
                LivePair('signal_sum').process((a,b))
        b=SampleBlock([3,4],0,replace(ctx,amplitude_units='A'))
        product,_=LivePair('signal_product').process((a,b))
        np.testing.assert_equal(product.values,[3,8])
        self.assertEqual(product.context.amplitude_units,'V·A')
        diff,_=LivePair('compare').process((a,a))
        np.testing.assert_equal(diff.values,[0,0])
        with self.assertRaisesRegex(ValueError,'alineación física'):
            LivePair('compare','physical').process((a,a))
        for origin in (0,.01):
            timed=SampleBlock([1,2],0,replace(ctx,clock=ExperimentalClock(100,anchor_time_s=origin)))
            reference=SampleBlock([2,3],0,replace(ctx,clock=ExperimentalClock(100,anchor_time_s=0)))
            if origin:
                with self.assertRaisesRegex(ValueError,'alineación física'):
                    LivePair('signal_sum').process((timed,reference))
            else:
                result,_=LivePair('compare','physical').process((timed,reference))
                np.testing.assert_equal(result.values,[-1,-1])

    def test_live_fixed_reference_and_validation_of_temporal_inputs(self):
        from dataclasses import replace
        from signallab_pc.fixed_filter import FixedFilterRequest
        from signallab_pc.live_processors import StreamingFixedFilter,LiveTaper,LiveInterval
        request=FixedFilterRequest.from_document(initial(FIELDS['fixed_realize']))
        ctx=ExperimentalContext(ExperimentalClock(100),representation='real')
        values=SampleBlock([.5,0,0,0],0,ctx)
        system=Transfer([1],[1,-.5],sample_period_s=.01)
        processor=StreamingFixedFilter(system,request,'reference')
        output,_=processor.process(values)
        np.testing.assert_equal(output.values,[.5,.25,.125,.0625])
        with self.assertRaisesRegex(ValueError,'período'):
            processor.process(SampleBlock([1],0,replace(ctx,clock=ExperimentalClock(99))))
        with self.assertRaisesRegex(ValueError,'límite'):
            processor.process(SampleBlock(np.zeros(processor.limit+1),0,ctx))
        for change in ({'tail':1},{'trace_states':True}):
            with self.assertRaisesRegex(ValueError,'traza'):
                StreamingFixedFilter(system,replace(request,**change))
        with self.assertRaisesRegex(ValueError,'reales'):
            StreamingFixedFilter(Transfer([1j],[1]),request)
        with self.assertRaisesRegex(ValueError,'adimensionales'):
            LiveTaper(Signal([1,1],metadata={'amplitude_units':'V'}),False)
        cut,_=LiveInterval(1,3).process(values)
        self.assertEqual((cut.first_index,cut.discontinuity),(1,'restart'))
        np.testing.assert_equal(cut.values,[0,0])

    def test_live_silence_and_pending_frames_have_bounded_output(self):
        from signallab_pc.live_processors import WindowedLiveTransform
        from signallab_pc.experimental_signal import MAX_BLOCK_SAMPLES
        ctx=ExperimentalContext(ExperimentalClock(8000))
        normalizer=WindowedLiveTransform('exp_normalize',{'mode':'power','target':2.},3)
        out,state=normalizer.process(SampleBlock([0,0],0,ctx))
        self.assertIsNone(out)
        out,state=normalizer.process(SampleBlock([0,1,1,1],2,ctx),state)
        np.testing.assert_allclose(out.values,[0,0,0,*([np.sqrt(2)]*3)])
        self.assertEqual(out.context.amplitude_units,'1')
        _,pending=normalizer.process(SampleBlock([1,2],0,ctx))
        with self.assertRaisesRegex(ValueError,'máximo'):
            normalizer.process(SampleBlock(np.zeros(MAX_BLOCK_SAMPLES),2,ctx),pending)
        self.assertEqual(pending.next_index,2)

    def setUp(self):
        self.project=Project()
        self.h=self.project.add(Transfer([1],[1,-.5]))
        self.x=self.project.add(Signal([1,2,3,4]))

    def compile(self,*rows,inputs=('x',),bindings=None,source='x',output=None,monitors=()):
        definition=WorkflowDefinition(dict(schema=1,title='Banco',inputs=list(inputs),
                                           steps=list(rows),outputs=[rows[-1]['id']]))
        before=self.project.document()
        try:
            return compile_live_workflow(self.project,definition,bindings or {},source,
                                         output or rows[-1]['id'],monitors=monitors)
        finally:
            self.assertEqual(self.project.document(),before)

    def test_unknown_sources_outputs_and_repeated_monitors(self):
        row=step('f','dft',['x'],length=32)
        for bad in ('none','f'):
            with self.assertRaisesRegex(ValueError,'generador'):
                self.compile(row,source=bad)
        with self.assertRaisesRegex(ValueError,'salida'):
            self.compile(row,output='none')
        scope=step('vista','scope_frequency',['f'],length=32)
        for names in [('vista','vista'),('f',),('none',)]:
            with self.assertRaisesRegex(ValueError,'visores'):
                self.compile(row,scope,monitors=names)
        for view in ('scope_time','scope_iq'):
            with self.assertRaisesRegex(ValueError,'temporales'):
                self.compile(row,step('vista',view,['f']))
        with self.assertRaisesRegex(ValueError,'bilateral'):
            self.compile(step('p','psd',['x'],sidedness='one-sided',segment=32,rate=64,method='periodogram'))

    def test_stft_frame_and_density_match_explicit_fourier_sum(self):
        # 64 Hz, sixteen samples, 32 bins, with a frame crossing a chunk boundary.
        samples = .25 + .75*np.exp(2j*np.pi*np.arange(24)*3/16)
        context=ExperimentalContext(ExperimentalClock(64.))
        for mode,view in [('frame','fft'),('density','waterfall')]:
            row=step('f','exp_stft',['x'],mode=mode,window_length=16,overlap=8,nfft=32,window='boxcar')
            plan=self.compile(row)
            self.assertEqual(plan.analysis.view,view)
            with self.assertRaisesRegex(ValueError,'DFT'):
                plan.analysis.dft_coefficients([],0)
            spectrum=plan.analysis.spectrum
            empty,state=process_spectrum(spectrum,SampleBlock(samples[:7],0,context))
            self.assertEqual(empty.frame_starts,())
            frames,_=process_spectrum(spectrum,SampleBlock(samples[7:],7,context),state)
            self.assertEqual(frames.frame_starts,(0,8))
            np.testing.assert_array_equal(frames.frequencies_hz,np.arange(-32,32,2))
            matrix=np.exp(-2j*np.pi*np.outer(np.arange(-16,16),np.arange(16))/32)
            for i,start in enumerate((0,8)):
                spectrum_sum=matrix@samples[start:start+16]
                np.testing.assert_allclose(frames.coefficients[i],spectrum_sum/16,atol=1e-14)
                np.testing.assert_allclose(frames.densities[i],abs(spectrum_sum)**2/(64*16),atol=1e-14)
            monitor=self.compile(row,step('vista','scope_frequency',['f'],length=64)).monitors[0]
            self.assertEqual(monitor.view,view)
            self.assertEqual(monitor.spectrum.nfft,32)

    def test_filter_resources_do_not_accept_wrong_types_noncausal_designs_or_missing_bindings(self):
        row=step('y','exp_filter',['x','h'])
        bilinear=step('b','discretize_bilinear',['h'],period_s=.01)
        for bindings,reason in [({},'Asigná'),({'h':self.x},'transferencia')]:
            with self.assertRaisesRegex(ValueError,reason):
                self.compile(row,inputs=('x','h'),bindings=bindings)
        with self.assertRaisesRegex(ValueError,'propia'):
            self.compile(bilinear,step('y','exp_filter',['x','b']),inputs=('x','h'),bindings={'h':self.h})
        with self.assertRaisesRegex(ValueError,'sistema del proyecto'):
            self.compile(step('h','dft',['x']),row)
        design=initial(FIELDS['design_fir'])
        design['taps']=1027
        with self.assertRaisesRegex(ValueError,'orden'):
            self.compile(step('h','design_fir',[],**design),row)
        for mode in ('same','full'):
            with self.assertRaisesRegex(ValueError,'FIR causal'):
                self.compile(step('y','apply_fir',['x','h'],mode=mode),inputs=('x','h'),bindings={'h':self.h})

    def test_static_taper_and_realization_require_available_independent_resources(self):
        row=step('y','signal_taper',['x','w'])
        with self.assertRaisesRegex(ValueError,'Asigná'):
            self.compile(row,inputs=('x','w'))
        with self.assertRaisesRegex(ValueError,'recurso reutilizable'):
            self.compile(step('w','dft',['x']),row)
        for operation,options,reason in [
            ('fixed_signal',initial(FIELDS['fixed_signal']),'realización'),
            ('state_trajectory',initial(FIELDS['state_trajectory']),'simulación')]:
            with self.assertRaisesRegex(ValueError,reason):
                self.compile(step('y',operation,['x'],**options))

    def test_state_resource_checks_before_samples_and_tracks_effective_channels(self):
        model=step('m','state_from_transfer',['h'],period_s=.001)
        settings=initial(FIELDS['state_simulate'])
        def simulate(inputs,**changes):
            return step('s','state_simulate',inputs,**{**settings,**changes})
        row=simulate(['m','x'])
        kwargs=dict(inputs=('x','h'),bindings={'h':self.h})
        for rows,reason in [
            ([model,simulate(['m','x','h'])],'una entrada'),
            ([simulate(['h','x'])],'modelo'),
            ([model,simulate(['m','x'],interpolation='linear')],'constante'),
            ([model,simulate(['m','x'],initial=[[0,0],[0,0]])],'inicial'),
            ([model,row,step('y','state_trajectory',['s'],component=0,family='outputs',channel=2)],'trayectoria'),
            ([model,row,step('y','state_trajectory',['s'],component=1,family='outputs',channel=1)],'trayectoria'),
        ]:
            with self.subTest(reason=reason),self.assertRaisesRegex(ValueError,reason):
                self.compile(*rows,**kwargs)
        with self.assertRaisesRegex(ValueError,'recursos'):
            self.compile(model,row,inputs=('x','h'))
        with self.assertRaisesRegex(ValueError,'antes de abrir'):
            self.compile(step('m','state_from_transfer',['x'],period_s=.001),row)
        plan=self.compile(model,row,**kwargs)
        context=ExperimentalContext(ExperimentalClock(1000.))
        result,_=plan.process(SampleBlock([1.,0.,0.,0.],0,context))
        np.testing.assert_allclose(result.values,[1.,.5,.25,.125],atol=1e-14)
