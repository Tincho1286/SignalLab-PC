"""Finite experimental workflow lineage, scientific oracles and admission."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase

import numpy as np

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc.workflow_application import WorkflowDefinition, prepare_workflow, run_workflow, validate_workflow
from signallab_pc.workflow_fields import FIELDS, initial


def stage(name, operation, inputs, **parameters):
    return dict(id=name, operation=operation, inputs=inputs, parameters=parameters)


def definition(steps, outputs, inputs=()):
    return WorkflowDefinition(dict(schema=1, title='Tono y conversión comparados',
                                   inputs=list(inputs), steps=steps, outputs=list(outputs)))


class ExperimentalWorkflowTests(TestCase):
    def test_workflow_validation_and_replay_reject_incompatible_settings_and_bindings(self):
        from unittest.mock import patch
        from signallab_pc.workflow_application import workflow_definition

        project = Project()
        x = project.add(Signal([1, 2, 3, 4], -2, metadata={'amplitude_units': 'V'}))
        flow = definition([stage('spectrum', 'dft', ['x'], length=8),
                           stage('y', 'idft', ['spectrum'])], ['y'], ['x'])
        with self.assertRaises(ValueError):
            run_workflow(project, flow, [x])
        result = run_workflow(project, flow, {'x': x})
        restored = project.get(result.outputs['y'])
        np.testing.assert_allclose(restored.values, [1, 2, 3, 4, 0, 0, 0, 0], atol=1e-14)
        self.assertEqual(restored.origin, -2)
        self.assertEqual(restored.metadata['amplitude_units'], 'V')
        data, parents = project.calculation_for_replay(result.result_id, 'project_workflow')
        for changes in (dict(request_sha256='invalid'), dict(calculated_data={'records': {}})):
            with patch.object(project, 'calculation_for_replay', return_value=(data | changes, parents)):
                with self.assertRaises(ValueError):
                    workflow_definition(project, result.result_id)
        for step in (stage('y', 'measure', ['x'], extra=True),
                     stage('y', 'apply_fir', ['x', 'h'], mode='unsupported'),
                     stage('y', 'design_fir', [], kind='bandpass', taps=5, f1_rad=1),
                     stage('y', 'design_fir', [], kind='unknown', taps=5, f1_rad=1),
                     stage('y', 'design_fir', [], kind='lowpass', taps=0, f1_rad=1)):
            with self.subTest(step=step), self.assertRaises(ValueError):
                definition([step], ['y'], step['inputs'])
        invalid = definition([stage('y', 'idft', ['x'])], ['y'], ['x'])
        with self.assertRaises(ValueError):
            validate_workflow(project, invalid, {'x': x})

    def test_virtual_instrument_dft_round_trip_is_comparable_after_reopening(self):
        from signallab_pc import session
        from signallab_pc.experimental_signal import SampleBlock
        from signallab_pc.instrument_application import ScopeRequest, read_scope
        from signallab_pc.workflow_application import workflow_definition

        capture = read_scope(ScopeRequest())
        project = Project()
        acquired = project.add(capture.signal, operation='Capturar traza instrumental')
        request = definition([
            stage('bins', 'dft', ['trace'], centered=True),
            stage('recovered', 'idft', ['bins']),
            stage('comparison', 'compare', ['trace','recovered'], alignment='experimental', experiment={}),
        ], ['bins','recovered','comparison'], ['trace'])
        bindings = {'trace': acquired}
        validate_workflow(project, request, bindings)
        run = run_workflow(project, request, bindings)
        with TemporaryDirectory() as folder:
            location = Path(folder)/'scope.slproj'
            session.save(location, project, session.empty_workspace())
            reopened, _ = session.load(location)
            saved_request, saved_inputs = workflow_definition(reopened, run.result_id)
            replay = run_workflow(reopened, saved_request, saved_inputs)
        inverse_of_saved = definition([
            stage('recovered', 'idft', ['bins']),
            stage('comparison', 'compare', ['trace','recovered'], alignment='experimental', experiment={}),
        ], ['recovered','comparison'], ['trace','bins'])
        saved_bins = run.outputs['bins']
        original = run_workflow(reopened, inverse_of_saved, {**bindings, 'bins':saved_bins})
        for record in (run, replay):
            recovered = reopened.get(record.outputs['recovered'])
            block = SampleBlock.from_signal(recovered)
            np.testing.assert_allclose(block.values, [.125,.375,-.125,.15,.1575,.75], atol=1e-15)
            self.assertEqual((block.context.representation, block.context.amplitude_units), ('real','V'))
            self.assertEqual(block.context.clock.time_at(0), -.00125)
            self.assertEqual(block.context.clock.sample_rate_hz, 4000.)
            self.assertEqual(block.context.configuration['payload_sha256'], capture.data_sha256)
            self.assertEqual(block.context.sample_format, 'rf64_le')
            comparison = reopened.get(record.outputs['comparison'])
            self.assertEqual(comparison['metrics']['count'], 6)
            self.assertLess(comparison['metrics']['absolute_max'], 2e-16)
            self.assertTrue(comparison['experimental_basis']['record_b']['simulated'])
            lineage = reopened.dependencies()
            self.assertEqual(lineage[record.outputs['bins']], (acquired,))
            self.assertEqual(lineage[record.outputs['recovered']], (record.outputs['bins'],))
        result = reopened.get(original.outputs['comparison'])
        self.assertEqual(result['metrics']['count'], 6)
        self.assertLess(result['metrics']['absolute_max'], 2e-16)
        self.assertEqual(reopened.dependencies()[original.outputs['recovered']], (saved_bins,))

    def test_experimental_parameter_preflight_rejects_invalid_catalog_and_values(self):
        from signallab_pc.experimental_workflow import parameters,generation_plan
        from signallab_pc.experimental_generation import MAX_RECORD_SAMPLES
        cases=(('exp_filter',{'block_size':0}),('exp_filter',{'path':'no'}),
               ('exp_stft',{'length':8,'window_length':8}),('exp_stft',{'wrong':1}),
               ('exp_stft',{'mode':'unknown'}),('exp_stft',{'frame':0}),('exp_stft',{'beta':31}),
               ('exp_wavelet',{'unknown':1}),('exp_interval',{'first_sample':-1}),
               ('exp_convert',{'flush':'yes'}),('exp_measure',{'maximum_peaks':1025}),
               ('exp_measure',{'zero_component':'guess'}),('exp_normalize',{'mode':'guess'}),('unknown',{}))
        for operation,options in cases:
            with self.subTest(operation=operation,options=options),self.assertRaises(ValueError):
                parameters(operation,options)
        base={'kind':'multitone','sample_rate_hz':64.,'samples':8}
        with self.assertRaises(ValueError):generation_plan(dict(base,tones=[{'frequency_hz':8.}]))
        plan=generation_plan(dict(base,tones=[(1.,8.,.25)]))
        self.assertEqual(plan.tones,((1.,8.,.25),))
        with self.assertRaises(ResourceLimitError):
            generation_plan({'kind':'tone','sample_rate_hz':64.,'samples':MAX_RECORD_SAMPLES+1})

    def test_experimental_workspace_is_admitted_before_running_and_not_subtracted_twice(self):
        project=Project()
        input_id=project.add(Signal(np.ones(128),metadata={'sample_rate_hz':128.,'time_start_s':0.,'amplitude_units':'V'}))
        chosen={'x':input_id}
        stft=definition([stage('out','exp_stft',['x'],mode='reconstruct',window_length=32,overlap=24,nfft=256)],['out'],['x'])
        estimate=validate_workflow(project,stft,chosen)['steps'][0]['estimated_retained_and_decoded_bytes']
        self.assertGreater(estimate,256*5*64)
        before=project.headers()
        with self.assertRaises(ResourceLimitError):
            validate_workflow(project,stft,chosen,context=ExecutionContext(max_work_bytes=estimate-1))
        self.assertEqual(project.headers(),before)
        result=run_workflow(project,stft,chosen,context=ExecutionContext(max_work_bytes=estimate))
        np.testing.assert_allclose(project.get(result.outputs['out']).values,1.,atol=1e-14)
        from signallab_pc.comparison_application import ComparisonRequest
        from signallab_pc.experimental_comparison import ExperimentAlignment
        right_id=project.add(Signal(np.ones(128),metadata={'sample_rate_hz':128.,'time_start_s':0.,'amplitude_units':'V'}))
        settings=ComparisonRequest(input_id,right_id,'experimental',experiment=ExperimentAlignment()).settings()
        comparison=definition([stage('out','compare',['a','b'],**settings)],['out'],['a','b'])
        bindings={'a':input_id,'b':right_id}
        estimate=validate_workflow(project,comparison,bindings)['steps'][0]['estimated_retained_and_decoded_bytes']
        outcome=run_workflow(project,comparison,bindings,context=ExecutionContext(max_work_bytes=estimate))
        self.assertEqual(project.get(outcome.outputs['out'])['metrics']['rms'],0.)

    def test_preflight_rejects_wavelet_context_level_interval_and_stft_missing_clock(self):
        from signallab_pc.experimental_signal import ExperimentalContext,ExperimentalClock,SampleBlock
        project=Project()
        clock=ExperimentalClock(32.,0,0.,'recorded')
        context=ExperimentalContext(clock,amplitude_units='V',center_hz=1e6,calibrated_watts_per_unit2=1.)
        values=np.arange(8.)
        first=project.add(SampleBlock(values,0,context).to_signal())
        other=project.add(SampleBlock(values,0,replace(context,calibrated_watts_per_unit2=2.)).to_signal())
        no_clock=project.add(Signal(values))
        bindings={'x':first,'reference':other}
        for stage_options,parents in (({'mode':'reconstruct','wavelet':'haar'},['x','reference']),
                                     ({'mode':'denoise','wavelet':'haar'},['x','reference'])):
            flow=definition([stage('out','exp_wavelet',parents,**stage_options)],['out'],list(bindings))
            with self.assertRaises(ValueError):validate_workflow(project,flow,bindings)
        for op,settings,key in (('exp_wavelet',{'wavelet':'haar','level':4},first),
                                ('exp_wavelet',{'wavelet':'haar','selection':'detail','detail':4},first),
                                ('exp_interval',{'first_sample':2,'stop_sample':20},first),
                                ('exp_stft',{'mode':'frame','frequency_unit':'hz'},no_clock)):
            flow=definition([stage('out',op,['x'],**settings)],['out'],['x'])
            with self.subTest(op=op,settings=settings),self.assertRaises(ValueError):
                validate_workflow(project,flow,{'x':key})

    def test_real_filter_promotion_and_unknown_time_conversion_preserve_semantics(self):
        from signallab_pc.experimental_signal import ExperimentalContext,ExperimentalClock,SampleBlock
        from signallab_pc.filters import Transfer
        project=Project()
        context=ExperimentalContext(ExperimentalClock(32.,-2,None,'recorded'),representation='real',
                                    amplitude_units='V',calibrated_watts_per_unit2=.5,sample_format='rf64_le')
        source=project.add(SampleBlock([1.,2.,3.,4.],-2,context).to_signal())
        system=project.add(Transfer([1j],[1],sample_period_s=1/32))
        flow=definition([stage('out','exp_filter',['x','system'],block_size=2)],['out'],['x','system'])
        result=run_workflow(project,flow,{'x':source,'system':system})
        filtered=project.get(result.outputs['out'])
        np.testing.assert_array_equal(filtered.values,[1j,2j,3j,4j])
        self.assertEqual(filtered.metadata['experimental']['representation'],'iq')
        self.assertIsNone(filtered.metadata['experimental']['calibrated_watts_per_unit2'])
        self.assertNotIn('time_start_s',filtered.metadata)
        flow=definition([stage('out','exp_convert',['x'],mode='duc',offset_hz=4.,up=1,down=1)],['out'],['x'])
        result=run_workflow(project,flow,{'x':source})
        record=project.get(result.outputs['out'])
        np.testing.assert_allclose(record.values,np.array([1,2,3,4])*np.exp(2j*np.pi*np.arange(4)/8),atol=2e-15)
        self.assertNotIn('time_start_s',record.metadata)

    def model(self):
        return definition([
            stage('tone', 'exp_generate', [], kind='tone', sample_rate_hz=8192., samples=128,
                  first_index=-8, start_s=-1/1024, center_hz=433e6, frequency_hz=1024., amplitude=.5),
            stage('part', 'exp_interval', ['tone'], first_sample=8, stop_sample=120),
            stage('baseband', 'exp_convert', ['part'], mode='ddc', offset_hz=1024., down=2),
            stage('scaled', 'exp_normalize', ['baseband'], mode='power', target=1.),
            stage('measure', 'exp_measure', ['scaled'], maximum_peaks=0),
        ], ['part','baseband','scaled','measure'])

    def test_workflow_uses_the_original_clock_and_matches_a_dense_ddc_oracle(self):
        project = Project()
        request = self.model()
        receipt = validate_workflow(project, request, {})
        self.assertEqual(receipt['outputs'], ['part','baseband','scaled','measure'])
        self.assertEqual(project.headers(), [])
        saved = run_workflow(project, request, {})
        left, reduced, normalized = (project.get(saved.outputs[key]) for key in ('part','baseband','scaled'))

        n = np.arange(112)
        np.testing.assert_allclose(left.values, .5*np.exp(1j*np.pi*n/4), atol=4e-14)
        self.assertEqual(left.origin, 0)
        self.assertEqual(left.metadata['time_start_s'], 0)
        bins = np.arange(-20, 21)
        fir = np.sinc(.5*bins)*np.kaiser(41, 5)
        fir /= fir.sum()
        oracle = np.convolve(np.full(112,.5), fir)[:112:2]
        np.testing.assert_allclose(reduced.values, oracle, atol=4e-14)
        self.assertEqual(reduced.metadata['sample_rate_hz'], 4096.)
        self.assertEqual(reduced.metadata['center_frequency_hz'], 433e6+1024)
        np.testing.assert_allclose(normalized.values, oracle/np.sqrt(np.mean(oracle**2)), atol=6e-14)
        self.assertEqual(normalized.metadata['amplitude_units'], '1')
        metrics = project.get(saved.outputs['measure'])
        self.assertAlmostEqual(metrics['average_power']['value'], 1.)
        self.assertEqual(metrics['sample_count'], len(oracle))
        parents = {row['id']: row['parents'] for row in project.headers()}
        self.assertEqual(parents[saved.outputs['baseband']], [saved.outputs['part']])
        self.assertEqual(parents[saved.outputs['measure']], [saved.outputs['scaled']])

    def test_generation_editor_defaults_are_executable_and_multitone_is_typed(self):
        from signallab_pc.experimental_workflow import generation_plan

        spec = FIELDS['exp_generate']
        for kind, branch in spec.branches.items():
            self.assertEqual(generation_plan({'kind':kind, **initial(branch)}).kind, kind)
        self.assertEqual(generation_plan({'kind':'multitone', **initial(spec.branches['multitone'])}).tones,
                         ((1.,1000.,0.),))

    def test_workflow_rejects_mismatched_clock_and_never_publishes_partial_outputs(self):
        project = Project()
        invalid = project.add(Signal([1,2,3]))
        request = definition([stage('output','exp_convert',['input'], offset_hz=10.)], ['output'], ['input'])
        with self.assertRaisesRegex(ValueError, 'requieren Fs'):
            validate_workflow(project, request, {'input':invalid})
        valid = project.add(Signal([1,2,3], metadata={'sample_rate_hz':10.}))
        with self.assertRaisesRegex(ValueError, 'Nyquist'):
            run_workflow(project, request, {'input':valid})
        original = project.headers()
        with self.assertRaises(ResourceLimitError):
            run_workflow(project, self.model(), {}, context=ExecutionContext(max_work_bytes=128))
        self.assertEqual(project.headers(), original)
        cancel = Event()
        computed = prepare_workflow(project, self.model(), {}, context=ExecutionContext(cancel=cancel))
        cancel.set()
        with self.assertRaises(OperationCancelled):
            computed.publish(project)
        self.assertEqual(project.headers(), original)

    def test_path_based_capture_and_transmission_are_absent_from_workflow_contract(self):
        for operation in ('instrument-capture', 'sdr_capture', 'transmit_burst'):
            with self.assertRaises(ValueError):
                definition([stage('out', operation, [])], ['out'])
        with self.assertRaises(ValueError):
            definition([stage('out', 'exp_generate', [], kind='tone', sample_rate_hz=32., samples=8,
                              path='unsafe.sigmf')], ['out'])

    def test_wavelet_workflow_retains_reference_and_commits_the_haar_result(self):
        project = Project()
        grid = dict(origin=-2, metadata={'sample_rate_hz':8., 'time_start_s':-.25, 'amplitude_units':'V'})
        clean = np.repeat([2., -.5, 1., -4.], 2)
        signal_id = project.add(Signal(clean+np.tile([.5, -.5], 4), **grid))
        clean_id = project.add(Signal(clean, **grid))
        selection = {'signal':signal_id, 'reference':clean_id}
        spec = definition([stage('out', 'exp_wavelet', ['signal','reference'], mode='denoise', wavelet='haar',
                                 level=1, threshold=1.)], ['out'], ['signal','reference'])
        original = project.headers()
        cancel = Event()
        computed = prepare_workflow(project, spec, selection, context=ExecutionContext(cancel=cancel))
        cancel.set()
        with self.assertRaises(OperationCancelled):
            computed.publish(project)
        self.assertEqual(project.headers(), original)
        receipt = run_workflow(project, spec, selection)
        output = project.get(receipt.outputs['out'])
        np.testing.assert_allclose(output.values, clean, atol=1e-14)
        self.assertEqual(output.metadata['wavelet_metrics']['reference_errors']['input']['rms'], .5)
        self.assertEqual(output.metadata['sample_rate_hz'], 8.)
        self.assertEqual(project.headers('signal')[-1]['parents'], [signal_id, clean_id])

    def test_stft_workflow_reconstructs_and_extracts_a_clocked_spectrum_and_density(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import json
        from signallab_pc import session
        from signallab_pc.experimental_cli import main

        project = Project()
        source = Signal(np.exp(2j*np.pi*np.arange(8)/4), -4,
                        metadata={'sample_rate_hz':8.,'time_start_s':1.3125,'amplitude_units':'V'})
        record = project.add(source)
        settings = dict(length=4,overlap=0,nfft=4,window='boxcar',boundary='tail')
        nodes = [stage('inverse','exp_stft',['source'],**settings),
                 stage('frame','exp_stft',['source'],mode='frame',frame=2,frequency_unit='hz',**settings),
                 stage('density','exp_stft',['source'],mode='density',frame=2,frequency_unit='hz',**settings),
                 stage('welch','psd',['source'],method='welch',segment=4,overlap=0,window='boxcar')]
        request = definition(nodes,['inverse','frame','density','welch'],['source'])
        selected = {'source':record}
        validate_workflow(project,request,selected)
        result = run_workflow(project,request,selected)
        inverse, frame, density, psd = (project.get(result.outputs[name]) for name in request.outputs)
        np.testing.assert_allclose(inverse.values,source.values,atol=1e-14)
        self.assertEqual(inverse.metadata['time_start_s'],source.metadata['time_start_s'])
        frequencies = np.array([-4.,-2.,0.,2.])
        times = 1.3125 + np.arange(4,8)/8.
        oracle = np.array([sum(source.values[4:]*np.exp(-2j*np.pi*f*times))/4 for f in frequencies])
        np.testing.assert_allclose(frame.values,oracle,atol=2e-14)
        np.testing.assert_allclose(frame.axis,frequencies,atol=1e-14)
        np.testing.assert_allclose(density.values,abs(oracle)**2/2,atol=2e-14)
        self.assertAlmostEqual(float(np.sum(density.values.real)*density.step),1.)
        self.assertAlmostEqual(float(np.sum(psd.values.real)*psd.step),1.)
        self.assertEqual(density.metadata['density_units'],'V² / Hz')

        with TemporaryDirectory() as folder:
            src,dst = (Path(folder)/name for name in ('input.slproj','output.slproj'))
            session.save(src,project,session.empty_workspace())
            stdout = StringIO()
            with redirect_stdout(stdout):
                status = main(['stft-frame','--session',str(src),'--record',record,'--output',str(dst),
                               '--length','4','--overlap','0','--nfft','4','--window','boxcar','--boundary','tail',
                               '--frame','2','--frequency-unit','hz'])
            self.assertEqual(status,0)
            loaded,_ = session.load(dst)
            key = json.loads(stdout.getvalue())['result_id']
            np.testing.assert_array_equal(loaded.get(key).values,frame.values)
            self.assertEqual(loaded.get(key).metadata,frame.metadata)

        for overrides in ({'frame':3},{'length':9}):
            invalid = definition([stage('frame','exp_stft',['source'],mode='frame',**{**settings,**overrides})],
                                 ['frame'],['source'])
            with self.assertRaises(ValueError):
                validate_workflow(project,invalid,selected)

    def test_incremental_filter_retains_state_clock_and_nco_mixes_without_rate_change(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import json
        from signallab_pc import session
        from signallab_pc.experimental_cli import main
        from signallab_pc.filters import Transfer

        project = Project()
        source = Signal([1,2,-1,3,.5,3,-2,0],-3,
                        metadata={'sample_rate_hz':8.,'time_start_s':-.375,'amplitude_units':'V'})
        record = project.add(source)
        system = project.add(Transfer([1,.5],[1,-.25],sample_period_s=.125))
        selected={'input':record,'filter':system}
        spec=definition([stage('filtered','exp_filter',['input','filter'],block_size=3),
                         stage('mixed','exp_convert',['filtered'],offset_hz=1.,phase_rad=.2,output_origin=-3)],
                        ['filtered','mixed'],['input','filter'])
        result=run_workflow(project,spec,selected)
        filtered,mixed=(project.get(result.outputs[name]) for name in spec.outputs)
        expected=[]
        for i,x in enumerate(source.values):
            expected.append(x + (.5*source.values[i-1]+.25*expected[i-1] if i else 0))
        np.testing.assert_array_equal(filtered.values,expected)
        np.testing.assert_allclose(mixed.values,np.asarray(expected)*np.exp(1j*(-2*np.pi*np.arange(8)/8+.2)),atol=1e-13)
        self.assertEqual(filtered.metadata['experimental_filter']['final_state'][0][0],.25*expected[-1].real)
        self.assertEqual((filtered.origin,filtered.metadata['time_start_s'],filtered.metadata['sample_rate_hz']),(-3,-.375,8.))
        parents={row['id']:row['parents'] for row in project.headers()}
        self.assertEqual(parents[result.outputs['filtered']],[record,system])
        for invalid in (Transfer([1],[1,-.5],roc={'mode':'left'}),Transfer([1],[1],sample_period_s=.25)):
            with self.assertRaises(ValueError):
                validate_workflow(project,spec,dict(selected,filter=project.add(invalid)))

        with TemporaryDirectory() as folder:
            src,dst=(Path(folder)/name for name in ('input.slproj','out.slproj'))
            session.save(src,project,session.empty_workspace())
            stdout=StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(main(['filter-record','--session',str(src),'--record',record,'--system-record',system,
                                       '--output',str(dst),'--block-size','3']),0)
            loaded,_=session.load(dst)
            saved=loaded.get(json.loads(stdout.getvalue())['result_id'])
            np.testing.assert_array_equal(saved.values,filtered.values)
            self.assertEqual(saved.metadata,filtered.metadata)
