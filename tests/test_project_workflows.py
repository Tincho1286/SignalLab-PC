import cmath
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

import numpy as np

from signallab_pc import session
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc.workflow_application import (WorkflowDefinition, prepare_workflow, run_workflow,
                                                validate_workflow, workflow_definition)


def roundtrip():
    return {'schema':1,'title':'Reconstrucción DFT','inputs':['original'],'steps':[
        {'id':'spectrum','operation':'dft','inputs':['original'],'parameters':{}},
        {'id':'restored','operation':'idft','inputs':['spectrum'],'parameters':{}},
        {'id':'error','operation':'compare','inputs':['original','restored'],'parameters':{'alignment':'physical'}},
    ],'outputs':['restored','error']}


class ProjectWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.project=Project()
        self.samples=[2+1j,-3j,4,-1,2j]
        self.metadata={'amplitude_units':'V','sample_rate_hz':32.,'time_start_s':.25}
        self.source=self.project.add(Signal(self.samples,-3,units='muestra',metadata=self.metadata))
        self.bindings={'original':self.source}

    def test_preflight_is_identical_in_python_and_headless_cli(self):
        document=roundtrip()
        definition=WorkflowDefinition(document)
        before=self.project.document()
        receipt=validate_workflow(self.project,definition,self.bindings)
        self.assertEqual(receipt['status'],'preflight_validated')
        self.assertEqual(receipt['outputs'],['restored','error'])
        self.assertEqual(receipt['steps'][0],{
            'id':'spectrum','operation':'dft','inputs':['original'],
            'estimated_retained_and_decoded_bytes':3*4096+80+320,
        })
        with TemporaryDirectory() as directory:
            folder=Path(directory)
            source,request,bindings=(folder/name for name in ('sample.slproj','flow.json','inputs.json'))
            session.save(source,self.project,session.empty_workspace())
            request.write_text(json.dumps(document),encoding='utf-8')
            bindings.write_text(json.dumps(self.bindings),encoding='utf-8')
            original=source.read_bytes()
            prefix=("import sys; from signallab_pc.__main__ import main; code=main(sys.argv[1:]); "
                    "assert not any(name.startswith(('PySide6','PyQt')) for name in sys.modules); "
                    "raise SystemExit(code)")
            args=[sys.executable,'-B','-X','utf8','-c',prefix,'project','workflow','--session',str(source),
                  '--definition',str(request),'--bindings',str(bindings),'--validate-only']
            success=subprocess.run(args,capture_output=True,text=True,encoding='utf-8',timeout=35)
            self.assertEqual(success.returncode,0,success.stderr)
            self.assertEqual(json.loads(success.stdout),receipt)

            rejected=subprocess.run([*args,'--max-work-bytes','10000'],capture_output=True,
                                    text=True,encoding='utf-8',timeout=35)
            self.assertEqual(rejected.returncode,1,rejected.stderr)
            self.assertIn('Etapa spectrum',rejected.stderr)
            self.assertEqual(rejected.stdout,'')
            self.assertEqual(source.read_bytes(),original)
            self.assertEqual({path.name for path in folder.iterdir()},{source.name,request.name,bindings.name})
        self.assertEqual(self.project.document(),before)
        ran=run_workflow(self.project,definition,self.bindings)
        self.assertEqual(self.project.get(ran.result_id)['request_sha256'],receipt['request_sha256'])
        self.assertLess(self.project.get(ran.outputs['error'])['metrics']['absolute_max'],2e-14)

    def test_preflight_declines_missing_incompatible_and_cancelled_inputs(self):
        definition=WorkflowDefinition(roundtrip())
        other=self.project.add(Signal([1,2],0,.1,'s',domain='continuous'))
        before=self.project.headers()
        for bindings,message in (({'original':'missing'},'no está en el proyecto'),
                                 ({'original':other},'Etapa spectrum.*secuencia temporal'),
                                 (None,'identificador del proyecto')):
            with self.subTest(message=message),self.assertRaisesRegex(ValueError,message):
                validate_workflow(self.project,definition,bindings)
        cancelled=Event()
        cancelled.set()
        with self.assertRaises(OperationCancelled):
            validate_workflow(self.project,definition,self.bindings,context=ExecutionContext(cancel=cancelled))
        self.assertEqual(self.project.headers(),before)

    def test_preflight_preserves_clocks_through_inverse_and_rejects_missing_time(self):
        document=roundtrip()
        document['inputs'].append('reference')
        document['steps'][-1]['inputs']=['reference','restored']
        definition=WorkflowDefinition(document)
        clockless=self.project.add(Signal(self.samples,-3,units='muestra',
                                         metadata={'amplitude_units':'V','sample_rate_hz':32.}))
        before=self.project.document()
        with self.assertRaisesRegex(ValueError,'Etapa error.*Entrada restored.*primera muestra'):
            validate_workflow(self.project,definition,{'original':clockless,'reference':self.source})
        self.assertEqual(self.project.document(),before)
        receipt=validate_workflow(self.project,definition,{'original':self.source,'reference':self.source})
        self.assertEqual(receipt['status'],'preflight_validated')

    def test_preflight_rejects_unsuitable_comparison_axes_and_bad_design_fields(self):
        document = roundtrip()
        document['steps'] = [dict(id='difference', operation='compare',
                                  inputs=['original', 'reference'], parameters={'alignment': 'physical'})]
        document['inputs'].append('reference')
        document['outputs'] = ['difference']
        definition = WorkflowDefinition(document)
        continuous = self.project.add(Signal([1, 2], 0., .25, 's', domain='continuous'))
        before = self.project.document()
        for first in (self.source, continuous):
            with self.assertRaisesRegex(ValueError, 'Etapa difference.*ejes compatibles'):
                validate_workflow(self.project, definition, {'original': first, 'reference': continuous})
        self.assertEqual(self.project.document(), before)
        design = dict(id='filter', operation='design_fir', inputs=[])
        for options in (dict(kind='lowpass', taps=9), dict(kind='lowpass', taps=9, f1_rad=1, fs=8)):
            with self.assertRaisesRegex(ValueError, 'f1_rad'):
                WorkflowDefinition(dict(document, inputs=[], steps=[dict(design, parameters=options)],
                                        outputs=['filter']))

    def test_late_resource_failure_identifies_the_step_and_rolls_back(self):
        from signallab_pc.filters import Transfer
        from unittest.mock import patch

        key = self.project.add(Transfer([.5, .5], [1]))
        document = roundtrip()
        document['inputs'].append('filter')
        document['steps'][-1] = dict(id='filtered', operation='apply_fir',
                                     inputs=['restored', 'filter'], parameters={})
        document['outputs'] = ['filtered']
        before = self.project.document()
        with patch('signallab_pc.workflow_application.apply_fir',
                   side_effect=ResourceLimitError('Memoria de convolución')):
            with self.assertRaisesRegex(ResourceLimitError, 'Etapa filtered.*Memoria de convolución'):
                run_workflow(self.project, WorkflowDefinition(document), dict(self.bindings, filter=key))
        self.assertEqual(self.project.document(), before)

    def test_preflight_detects_mismatched_sampling_period_on_fir(self):
        from signallab_pc.filters import Transfer

        system=self.project.add(Transfer([.5,.5],[1],sample_period_s=.25))
        definition=WorkflowDefinition({
            'schema':1,'title':'FIR con reloj','inputs':['sequence','fir'],
            'steps':[{'id':'filtered','operation':'apply_fir','inputs':['sequence','fir'],'parameters':{}}],
            'outputs':['filtered'],
        })
        before=self.project.document()
        with self.assertRaisesRegex(ValueError,'Etapa filtered.*no coincide con el período'):
            validate_workflow(self.project,definition,{'sequence':self.source,'fir':system})
        self.assertEqual(self.project.document(),before)

    def test_sequence_blocks_preserve_support_and_reuse_outputs_from_fourier(self):
        first = self.project.add(Signal([1+1j, 2], -1, metadata={'sample_rate_hz':8., 'time_start_s':.125}))
        second = self.project.add(Signal([3j, 4], 0, metadata={'sample_rate_hz':8., 'time_start_s':.25}))
        steps = [
            ('bins','dft',['x'],{}), ('restored','idft',['bins'],{}),
            ('a','signal_gain',['restored'],{'factor':[0,1],'offset':[1,0]}),
            ('total','signal_sum',['a','h'],{}), ('pointwise','signal_product',['a','h'],{}),
            ('conv','signal_convolution',['x','h'],{}), ('corr','signal_correlation',['x','h'],{}),
        ]
        definition = WorkflowDefinition(dict(schema=1,title='Operaciones discretas',inputs=['x','h'],
            steps=[dict(id=label,operation=op,inputs=sources,parameters=settings)
                   for label,op,sources,settings in steps], outputs=['total','pointwise','conv','corr']))
        bindings = {'x':first,'h':second}
        validate_workflow(self.project,definition,bindings)
        run = run_workflow(self.project,definition,bindings)
        expected = {'total':(-1,[1j,1+5j,4]),'pointwise':(-1,[0,-6+3j]),
                    'conv':(-1,[-3+3j,4+10j,8]),'corr':(-2,[4+4j,11-3j,-6j])}
        for label, (origin, values) in expected.items():
            with self.subTest(label=label):
                result = self.project.get(run.outputs[label])
                self.assertEqual(result.origin,origin)
                np.testing.assert_allclose(result.values,values,atol=1e-13)
                self.assertEqual(result.metadata['sample_rate_hz'],8.)
        self.assertEqual(self.project.get(run.outputs['total']).metadata['time_start_s'],.125)
        self.assertEqual(self.project.get(run.outputs['conv']).metadata['time_start_s'],.375)
        self.assertEqual(self.project.get(run.outputs['corr']).metadata['time_start_s'],-.25)

    def test_sequence_preflight_rejects_clock_conflicts_before_publication(self):
        other = self.project.add(Signal([1, 2, 3], -3, units='muestra',
                                        metadata={'sample_rate_hz':32.,'time_start_s':.375}))
        definition = WorkflowDefinition(dict(schema=1,title='Suma',inputs=['a','b'],outputs=['s'],
            steps=[dict(id='s',operation='signal_sum',inputs=['a','b'],parameters={})]))
        before = self.project.document()
        with self.assertRaisesRegex(ValueError,'Etapa s.*tiempos físicos'):
            run_workflow(self.project,definition,{'a':self.source,'b':other})
        self.assertEqual(self.project.document(),before)

    def test_sequence_parameter_contract_rejects_invalid_modes_before_execution(self):
        from signallab_pc.sequence_workflow import parameters

        for operation, options in (
            ('signal_window', {'window':'unknown'}),
            ('signal_window', {'window':'hann','beta':4}),
            ('signal_window', {'window_length':2,'origin':2**63-1}),
            ('signal_gain', {'factor':[1]}),
            ('signal_gain', {'mode':'linear'}),
            ('signal_sum', {'factor':[1,0]}),
            ('signal_taper', {'repeat':1}),
            ('signal_convolution', {'mode':'invalid'}),
            ('signal_convolution', {'normalization':'mean'}),
            ('signal_correlation', {'normalization':'mean','mode':'linear'}),
            ('signal_correlation', {'normalization':'invalid','mode':'circular'}),
        ):
            with self.subTest(operation=operation,options=options),self.assertRaises(ValueError):
                parameters(operation,options)
        self.assertEqual(parameters('signal_window',{'window':'kaiser','beta':0,'window_length':3})['beta'],0)

    def test_sequence_planner_checks_types_units_and_support_before_reserving(self):
        from signallab_pc.sequence_workflow import plan_step

        left=self.project.describe(self.source)
        clocked=self.project.describe(self.project.add(Signal([1,2],3,metadata={'sample_rate_hz':32.,'time_start_s':1.})))
        spectral=dict(clocked,data_kind='dft')
        for operation, options, inputs, phrase in (
            ('signal_gain',{},[spectral],'secuencias temporales discretas'),
            ('signal_taper',{'repeat':False},[left,spectral],'ventana'),
            ('signal_product',{},[left,clocked],'mismo tipo de eje'),
            ('signal_convolution',{'mode':'linear'},[dict(left,origin=2**63-2),clocked],'rango de índices'),
        ):
            with self.subTest(operation=operation),self.assertRaisesRegex(ValueError,phrase):
                plan_step(operation,options,inputs)
        unresolved=dict(clocked)
        unresolved.pop('origin')
        with self.assertRaisesRegex(ValueError,'índices iniciales'):
            plan_step('signal_sum',{},[dict(left,units=clocked['units']),unresolved])
        output,_,_=plan_step('signal_convolution',{'mode':'linear'},[left,unresolved])
        self.assertNotIn('origin',output)
        self.assertEqual(output['count'],left['count']+clocked['count']-1)
        self.assertNotIn('time_start_s',output['physical_clock'])

    def test_circular_convolution_and_kaiser_zero_are_reusable_records(self):
        left=self.project.add(Signal([1,2,3],1))
        right=self.project.add(Signal([0,1],0))
        definition=WorkflowDefinition(dict(schema=1,title='Ventana y convolución',inputs=['x','h'],
            outputs=['circular','weighted'],steps=[
                dict(id='circular',operation='signal_convolution',inputs=['x','h'],parameters={'mode':'circular'}),
                dict(id='window',operation='signal_window',inputs=[],parameters={'window':'kaiser','window_length':3,'beta':0,'origin':1}),
                dict(id='weighted',operation='signal_taper',inputs=['x','window'],parameters={'repeat':False})]))
        run=run_workflow(self.project,definition,{'x':left,'h':right})
        circular=self.project.get(run.outputs['circular'])
        self.assertEqual(circular.origin,0)
        # The circular convolution convention uses stored offsets from zero.
        # h=[0,1,0] delays the stored vector by one modulo three.
        np.testing.assert_allclose(circular.values,[3,1,2],atol=1e-13)
        self.assertEqual(circular.metadata['input_origins'],[1,0])
        np.testing.assert_allclose(self.project.get(run.outputs['weighted']).values,[1,2,3],atol=1e-13)

    def test_circular_correlation_keeps_lags_and_rejects_incomplete_periods(self):
        impulse = self.project.add(Signal([1,0,0], 2))
        reference = self.project.add(Signal([1j,0,0], 1))
        short = self.project.add(Signal([1,0], 1))
        definition = WorkflowDefinition(dict(schema=1,title='Correlación periódica',inputs=['a','b'],
            outputs=['lags'],steps=[dict(id='lags',operation='signal_correlation',inputs=['a','b'],
                                       parameters={'mode':'circular','normalization':'mean'})]))
        with self.assertRaisesRegex(ValueError,'períodos de igual largo'):
            validate_workflow(self.project,definition,{'a':impulse,'b':short})
        run = run_workflow(self.project,definition,{'a':impulse,'b':reference})
        result = self.project.get(run.outputs['lags'])
        self.assertEqual((result.origin,result.units),(0,'retardo'))
        np.testing.assert_allclose(result.values,[0,-1j/3,0],atol=1e-14)

    def test_workflow_branch_mixing_example_has_the_expected_fourier_bins(self):
        from signallab_pc.workflow_examples import definition

        run = run_workflow(self.project,definition('tone-branch-mixing'),{})
        spectrum = self.project.get(run.outputs['espectro'])
        np.testing.assert_allclose(spectrum.values,[0,0,6,0,12,0,6,0],atol=1e-13)
        self.assertEqual(spectrum.metadata['input_clock']['sample_rate_hz'],8000.)

    def test_generated_window_can_repeat_then_feed_dft_and_preserve_provenance(self):
        from signallab_pc.workflow_examples import definition

        run = run_workflow(self.project,definition('repeated-window-spectrum'),{})
        window = self.project.get(run.outputs['ventana'])
        tapered = self.project.get(run.outputs['enventanada'])
        spectrum = self.project.get(run.outputs['espectro'])
        np.testing.assert_allclose(window.values,[0,.5,1,.5],atol=1e-14)
        np.testing.assert_allclose(tapered.values,[0,.5,1,.5,0,.5,1,.5],atol=1e-14)
        np.testing.assert_allclose(spectrum.values,[0,0,-2,0,4,0,-2,0],atol=1e-13)
        self.assertEqual((tapered.origin, tapered.metadata['sample_rate_hz']), (0,8000.))
        row = next(header for header in self.project.headers() if header['id']==run.outputs['enventanada'])
        self.assertIn(run.outputs['ventana'], row['parents'])

    def test_invalid_flow_document_rejects_bad_references_and_scientific_parameters(self):
        cases = (
            ({'schema': True}, 'esquema'),
            ({'outputs': ['uncomputed']}, 'salidas'),
            ({'inputs': ['original','unused']}, 'entrada debe utilizarse'),
        )
        for change, message in cases:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                WorkflowDefinition(roundtrip() | change)

        for index, parameters, message in (
            (0, [], 'objeto JSON'), (0, {'length': 0}, 'longitud positiva'),
            (1, {'restore_origin': 'false'}, 'booleano'), (2, {'method': 'nearest'}, 'parámetros desconocidos'),
        ):
            data = roundtrip()
            data['steps'][index]['parameters'] = parameters
            with self.subTest(index=index, parameters=parameters), self.assertRaisesRegex(ValueError, message):
                WorkflowDefinition(data)
        definition = WorkflowDefinition(roundtrip())
        with self.assertRaisesRegex(ValueError, 'cada entrada del flujo'):
            run_workflow(self.project,definition,{})
        self.assertEqual(len(self.project.headers()),1)

    def test_independent_dft_oracle_and_replay_after_import(self):
        definition=WorkflowDefinition(roundtrip())
        receipt=run_workflow(self.project,definition,self.bindings)
        data=self.project.get(receipt.result_id)
        spectrum_key=data['calculated_data']['records']['spectrum']['result_id']
        count=len(self.samples)
        expected=[sum(value*cmath.exp(-2j*math.pi*k*n/count) for n,value in enumerate(self.samples,-3))
                  for k in range(-(count//2),count-count//2)]
        np.testing.assert_allclose(self.project.get(spectrum_key).values,expected,atol=2e-14)
        restored=self.project.get(receipt.outputs['restored'])
        np.testing.assert_allclose(restored.values,self.samples,atol=2e-14)
        self.assertEqual(restored.origin,-3)
        self.assertEqual(restored.units,'muestra')
        self.assertEqual(restored.metadata['core_provenance']['operation'],'idft')
        self.assertEqual({key:restored.metadata[key] for key in self.metadata},self.metadata)
        metrics=self.project.get(receipt.outputs['error'])['metrics']
        self.assertEqual(metrics['count'],count)
        self.assertLess(metrics['absolute_max'],2e-14)
        with TemporaryDirectory() as folder:
            path=Path(folder)/'flow.slproj'
            session.save(path,self.project,session.empty_workspace())
            reopened,_=session.load(path)
            imported=Project()
            remapped=imported.incorporate(reopened,root=receipt.result_id)
        verified=Project.from_document(imported.document())
        restored_definition,bindings=workflow_definition(verified,remapped[receipt.result_id])
        self.assertEqual(restored_definition.document(),definition.document())
        self.assertEqual(bindings,{'original':remapped[self.source]})
        repetition=run_workflow(verified,restored_definition,bindings)
        np.testing.assert_array_equal(verified.get(repetition.outputs['restored']).values,restored.values)

    def test_filter_demonstrator_against_closed_form_impulse_response(self):
        from signallab_pc.filters import Transfer

        example=Path(__file__).resolve().parents[1]/'docs/engineering/phase_09/examples/filter-analysis.json'
        definition=WorkflowDefinition(json.loads(example.read_text(encoding='utf-8')))
        signal=Signal([1,0,0,0],-2,metadata={**self.metadata,'time_start_s':.125})
        source=self.project.add(signal)
        receipt=run_workflow(self.project,definition,{'original':source})
        outputs=receipt.outputs
        design=self.project.get(outputs['filter'])
        self.assertIsInstance(design,Transfer)
        edge=math.sqrt(3)/(2*math.pi)
        np.testing.assert_allclose(design.b,[edge,1/3,edge],rtol=0,atol=2e-14)
        np.testing.assert_allclose(self.project.get(outputs['input_spectrum']).values,[1,-1,1,-1],rtol=0,atol=2e-14)
        expected=[edge,1/3,edge,0,0,0]
        for name in ('filtered','reconstructed'):
            result=self.project.get(outputs[name])
            np.testing.assert_allclose(result.values,expected,rtol=0,atol=2e-14)
            self.assertEqual(result.origin,signal.origin)
            self.assertEqual(result.metadata['sample_rate_hz'],32.)
            self.assertEqual(result.metadata['time_start_s'],.125)
        metrics=self.project.get(outputs['measures'])
        self.assertAlmostEqual(metrics['energy'],1/9+3/(2*math.pi**2),delta=2e-14)
        self.assertEqual(metrics['amplitude_units'],'V')
        error=self.project.get(outputs['error'])['metrics']
        self.assertEqual(error['count'],6)
        self.assertLess(error['absolute_max'],2e-14)
        data=self.project.get(receipt.result_id)
        spec_key=data['calculated_data']['details']['filter'][0]['result_id']
        self.assertEqual(self.project.dependencies()[spec_key],(outputs['filter'],))
        self.assertEqual(self.project.dependencies()[outputs['filtered']],(source,outputs['filter']))
        self.assertEqual(data['definition']['steps'][1]['parameters']['f1_rad'],math.pi/3)
        self.assertIn(spec_key,self.project.dependencies()[receipt.result_id])
        self.assertAlmostEqual(self.project.get(spec_key)['f1'],1/6)
        verified=Project.from_document(self.project.document())
        self.assertEqual(verified.get(receipt.result_id),data)
        with self.assertRaisesRegex(ValueError,'Etapa filtered.*período|Etapa filtered.*muestreo'):
            other=self.project.add(signal.copy_with(metadata={**signal.metadata,'sample_rate_hz':64.}))
            run_workflow(self.project,definition,{'original':other})

    def test_fir_selector_and_preflight_conserve_filter_semantics(self):
        from signallab_pc.filters import Transfer

        definition = WorkflowDefinition({'schema': 1, 'title': 'Convolución válida', 'inputs': ['original','filter'],
            'steps': [{'id': 'filtered', 'operation': 'apply_fir', 'inputs': ['original','filter'],
                       'parameters': {'mode':'valid'}}], 'outputs': ['filtered']})
        source = self.project.add(Signal([1,2,3], origin=-4, metadata=self.metadata))
        short = self.project.add(Signal([1], origin=-4, metadata=self.metadata))
        fir = self.project.add(Transfer([1,1],[1,0,0]))
        iir = self.project.add(Transfer([1,1],[1,-.5]))
        sections = self.project.add(Transfer([1],[1],sos=[[1,1,0,1,0,0]]))
        before = self.project.headers()
        self.assertTrue(definition.accepts_input('filter',self.project.describe(fir)))
        for other in (iir, sections):
            self.assertFalse(definition.accepts_input('filter',self.project.describe(other)))
            with self.assertRaisesRegex(ValueError,'Etapa filtered.*filtro FIR causal'):
                run_workflow(self.project,definition,{'original':source,'filter':other})
        with self.assertRaisesRegex(ValueError,'al menos tantas muestras'):
            run_workflow(self.project,definition,{'original':short,'filter':fir})
        self.assertEqual(self.project.headers(),before)
        receipt = run_workflow(self.project,definition,{'original':source,'filter':fir})
        output = self.project.get(receipt.outputs['filtered'])
        np.testing.assert_array_equal(output.values,[3,5])
        self.assertEqual((output.origin,output.metadata['time_start_s']),(-3,.25+1/32))

    def test_cancel_after_prepare_and_memory_pressure_preserve_catalog(self):
        definition=WorkflowDefinition(roundtrip())
        before=self.project.headers()
        stop=Event()
        context=ExecutionContext(cancel=stop)
        prepared=prepare_workflow(self.project,definition,self.bindings,context=context)
        self.assertEqual(self.project.headers(),before)
        stop.set()
        with self.assertRaises(OperationCancelled):
            prepared.publish(self.project)
        with self.assertRaises(ResourceLimitError):
            run_workflow(self.project,definition,self.bindings,context=ExecutionContext(max_work_bytes=10_000))
        self.assertEqual(self.project.headers(),before)
        self.assertTrue(run_workflow(self.project,definition,self.bindings).result_id)

    def test_prepared_batch_keeps_unrelated_writes_and_checks_parent_identity(self):
        definition=WorkflowDefinition(roundtrip())
        prepared=prepare_workflow(self.project,definition,self.bindings)
        other=Project.from_document(self.project.document())
        with self.assertRaisesRegex(ValueError,'entrada del cálculo cambió'):
            prepared.publish(other)
        concurrent=self.project.add(Signal([7]))
        self.project.organize(self.source,group='Entrada renombrada')
        key=prepared.publish(self.project).result_id
        expected=[self.source,concurrent]
        self.assertEqual([record['id'] for record in self.project.headers()[:2]],expected)
        self.assertEqual(self.project.headers()[-1]['id'],key)
        self.assertEqual(len(other.headers()),1)

    def test_replay_refuses_a_workflow_report_without_verified_inputs(self):
        definition = WorkflowDefinition(roundtrip())
        result = run_workflow(self.project, definition, self.bindings)
        report = self.project.get(result.result_id)
        report['calculated_data']['records']['original'] = {'result_id': self.project.add(Signal([2, 1]))}
        copied = self.project.add(report, title='Informe copiado', parents=(self.source,))
        before = self.project.headers()
        with self.assertRaisesRegex(ValueError, 'procedencia verificada'):
            workflow_definition(self.project, copied)
        restored, bound = workflow_definition(self.project, result.result_id)
        self.assertEqual(restored.document(), definition.document())
        self.assertEqual(bound, self.bindings)
        self.assertEqual(self.project.headers(), before)

    def test_early_and_late_failures_are_transactional(self):
        document=roundtrip()
        document['steps'][0]['inputs']=['restored']
        with self.assertRaisesRegex(ValueError,'adelantada o circular'):
            WorkflowDefinition(document)
        definition=WorkflowDefinition(roundtrip())
        with self.assertRaisesRegex(ValueError,'no está en el proyecto'):
            run_workflow(self.project,definition,{'original':'missing'})
        continuous=self.project.add(Signal([1,2],0,.1,'s',domain='continuous'))
        with self.assertRaisesRegex(ValueError,'Etapa spectrum.*temporal'):
            run_workflow(self.project,definition,{'original':continuous})
        # The planner now detects missing clocks even at the final comparison.
        no_clock=self.project.add(Signal([1,2],-2))
        before=self.project.headers()
        seen=[]
        with self.assertRaisesRegex(ValueError,'Etapa error.*Fs'):
            run_workflow(self.project,definition,{'original':no_clock},context=ExecutionContext(progress=seen.append))
        self.assertEqual(seen,[])
        self.assertEqual(self.project.headers(),before)

        # The exact realization checks complex samples only when it sees
        # the reconstructed record. Both preceding results must remain staged.
        from signallab_pc.filters import Transfer
        from signallab_pc.fixed_filter import FilterFormats, FixedFilterRequest
        from signallab_pc.precision import Encoding

        encoding=Encoding('fixed',integer_bits=3,fractional_bits=6)
        request=FixedFilterRequest(FilterFormats(encoding,encoding,encoding,encoding))
        system=self.project.add(Transfer([1],[1]))
        late=roundtrip()
        late['inputs'].append('filter')
        late['steps'][-1]={'id':'error','operation':'fixed_realize','inputs':['restored','filter'],
                          'parameters':request.document()}
        before=self.project.headers()
        with self.assertRaisesRegex(ValueError,'Etapa error.*muestras.*reales'):
            run_workflow(self.project,WorkflowDefinition(late),{'original':self.source,'filter':system},
                         context=ExecutionContext(progress=seen.append))
        self.assertGreaterEqual(max(seen),66)
        self.assertEqual(self.project.headers(),before)

    def test_cli_executes_and_replays_without_importing_qt(self):
        prefix=("import sys; from signallab_pc.__main__ import main; result=main(sys.argv[1:]); "
                "assert not any(name.startswith(('PySide6','PyQt','matplotlib.backends.backend_qt')) "
                "for name in sys.modules); raise SystemExit(result)")
        with TemporaryDirectory() as folder:
            source,definition,bindings,output=(Path(folder)/name for name in
                                               ('source.slproj','flow.json','bindings.json','output.slproj'))
            session.save(source,self.project,session.empty_workspace())
            definition.write_text(json.dumps(roundtrip()),encoding='utf-8')
            bindings.write_text(json.dumps(self.bindings),encoding='utf-8')

            def cli(project,*arguments):
                completed=subprocess.run([sys.executable,'-B','-X','utf8','-c',prefix,'project','workflow',
                                          '--session',str(project),'--output',str(output),*map(str,arguments)],
                                         capture_output=True,encoding='utf-8',timeout=30)
                self.assertEqual(completed.returncode,0,completed.stderr)
                return json.loads(completed.stdout)

            first=cli(source,'--definition',definition,'--bindings',bindings)
            replay=cli(output,'--record',first['result_id'])
            reopened,_=session.load(output)
        np.testing.assert_allclose(reopened.get(replay['outputs']['restored']).values,self.samples,atol=2e-14)
        self.assertEqual(reopened.get(first['outputs']['error'])['metrics'],
                         reopened.get(replay['outputs']['error'])['metrics'])
