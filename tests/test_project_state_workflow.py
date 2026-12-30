import json
from pathlib import Path
from threading import Event
import unittest

import numpy as np

from signallab_pc.comparison_application import comparison_request
from signallab_pc.execution import ExecutionContext
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc.state_space import StateModel
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, validate_workflow


EXAMPLE = Path(__file__).resolve().parents[1]/'docs/engineering/phase_09/examples/state-feedback.json'


def example():
    return json.loads(EXAMPLE.read_text(encoding='utf-8'))


def state_inputs(project, *, discrete=False):
    if discrete:
        plant = Transfer([0,1],[1,-.5],sample_period_s=.125,roc={'mode':'right'},name='Planta discreta')
        command = Signal(np.ones(9),-3,metadata={'amplitude_units':'V','sample_rate_hz':8,'time_start_s':.5})
    else:
        plant = Transfer([1],[1,1],domain='analog',roc={'mode':'right'},name='Planta pasa bajos')
        command = Signal(np.ones(9),.5,.25,'s','Escalón','continuous',metadata={'amplitude_units':'V'})
    return {'plant':project.add(plant), 'command':project.add(command)}


def science_receipt(project, outputs):
    def typed(key):
        row=project._records[outputs[key]]
        return row['verified_provenance']['content']

    sensitivity=project.get(outputs['sensitivity'])
    result=project.get(outputs['difference'])
    return {'typed':{key:typed(key) for key in ('model','controlled','open_output','closed_output')},
            'topology':sensitivity['topology'],'sensitivity':sensitivity['result'],
            'comparison':{key:result[key] for key in ('settings','metrics','domain','units')}}


class ProjectStateWorkflowTests(unittest.TestCase):
    def test_feedback_rejects_incompatible_sources_and_corrupt_gains(self):
        from signallab_pc.state_workflow import _feedback_gain, plan_step

        with self.assertRaisesRegex(ValueError, 'no es compatible'):
            plan_step('state_from_transfer', {}, [{'kind': 'signal'}])
        for shape, dtype, values, message in (
                ([1, 2], 'float64', [1], 'todos los estados'),
                ([1, 1], 'float64', [True], 'formato numérico'),
                ([1, 1], 'float64', [float('inf')], 'finita')):
            document = {'diagnostics': {'gain': dict(shape=shape, dtype=dtype, values=values)}}
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, message):
                _feedback_gain(document, 1)

    def test_report_cannot_export_a_result_from_an_unrelated_step(self):
        from signallab_pc.state_workflow import run_step

        project = Project()
        bindings = state_inputs(project)
        document = example()
        document['outputs'].append('open_run')
        outputs = run_workflow(project, WorkflowDefinition(document), bindings).outputs
        for operation, key in (('state_feedback_model', 'design'), ('state_trajectory', 'open_run')):
            identifier = outputs[key]
            row = project._records[identifier]
            data = row['data']['calculated_data']
            if key == 'design':
                data['result']['result_id'] = bindings['command']
            else:
                data['trajectories']['0:outputs'][0]['result_id'] = bindings['plant']
            # Keep the content digest valid to exercise the parent relationship itself.
            context = ExecutionContext()
            row['verified_provenance']['content'] = project.record_digest(identifier, context.checkpoint)
            options = {'family': 'outputs', 'channel': 1, 'component': 0}
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, 'lazo cerrado|trayectoria'):
                run_step(project, operation, options, [identifier], context)

    def test_invalid_state_settings_are_rejected_when_loading_a_workflow(self):
        for operation, settings, message in (
            ('state_feedback', {'schema':1, 'operation':'analysis'}, 'asignación de polos o LQR'),
            ('state_feedback_model', {'gain':1}, 'conserva todos los parámetros'),
            ('state_trajectory', {'component':0, 'family':'temperature', 'channel':1}, 'familia de variables'),
            ('state_actuator_sensitivity', {'frequency_hz':[0,1]}, 'omega_rad'),
            ('state_actuator_sensitivity', {'omega_rad':[0,1,1]}, 'crecientes y distintas'),
            ('state_from_transfer', {'frequency_hz':8}, 'período físico opcional en segundos'),
        ):
            document = {'schema':1, 'title':'Espacio de estados', 'inputs':['model'], 'outputs':['output'],
                        'steps':[{'id':'output', 'operation':operation, 'inputs':['model'], 'parameters':settings}]}
            with self.subTest(operation=operation, settings=settings), self.assertRaisesRegex(ValueError, message):
                WorkflowDefinition(document)

    def test_continuous_control_and_actuator_sensitivity_match_independent_functions(self):
        project=Project()
        bindings=state_inputs(project)
        results=run_workflow(project,WorkflowDefinition(example()),bindings).outputs
        open_loop,closed_loop=(project.get(results[key]) for key in ('model','controlled'))
        np.testing.assert_array_equal(open_loop.A,[[-1]])
        np.testing.assert_array_equal(closed_loop.A,[[-2]])
        saved=project.get(results['design'])
        self.assertEqual(saved['diagnostics']['gain']['values'],[1.])
        elapsed=np.arange(9)/4
        open_values=1-np.exp(-elapsed)
        controlled=(1-np.exp(-2*elapsed))/2
        for role,expected in (('open_output',open_values),('closed_output',controlled)):
            observed=project.get(results[role])
            np.testing.assert_allclose(observed.values,expected,rtol=0,atol=2e-14)
            self.assertEqual(observed.units,'s')
            self.assertEqual(observed.origin,.5)
            self.assertEqual(observed.metadata['time_start_s'],.5)
        comparison=project.get(results['difference'])
        self.assertAlmostEqual(comparison['metrics']['absolute_max'],float(max(abs(open_values-controlled))),delta=2e-14)
        self.assertAlmostEqual(comparison['metrics']['rms'],float(np.sqrt(np.mean((open_values-controlled)**2))),delta=2e-14)
        self.assertEqual(comparison_request(project,results['difference']).sources,
                         (results['open_output'],results['closed_output']))
        self.assert_sensitivity(project,results,lambda w:(1+1j*w)/(2+1j*w),'rad/s')

    def assert_sensitivity(self,project,outputs,oracle,units):
        document=project.get(outputs['sensitivity'])
        self.assertEqual(document['topology']['break'],'actuator')
        self.assertEqual(document['result']['units'],units)
        grid=np.array(document['request']['frequencies'])
        functions={label:project.get(document['calculated_data'][label]['result_id']) for label in ('S','T')}
        expected=oracle(grid)
        np.testing.assert_allclose(functions['S'].response(grid),expected,rtol=0,atol=2e-14)
        np.testing.assert_allclose(functions['T'].response(grid),1-expected,rtol=0,atol=2e-14)
        parent=project.dependencies()[outputs['sensitivity']][0]
        self.assertIn(outputs['design'],project.dependencies()[parent])

    def test_lqr_and_discrete_period_use_the_same_feedback_path(self):
        project=Project()
        bindings=state_inputs(project,discrete=True)
        definition=example()
        definition['steps'][1]['parameters']={'schema':1,'operation':'lqr','q':[[[.875,0]]],'r':[[[1,0]]]}
        definition['steps'][5]['parameters']={'omega_rad':[0,.5,1,2,3]}
        definition['steps'][-1]['parameters']={'alignment':'physical'}
        results=run_workflow(project,WorkflowDefinition(definition),bindings).outputs
        # P=1 satisfies the scalar DARE with A=.5, Q=7/8 and R=B=1.
        design = project.describe(results['design'])
        self.assertEqual(design['data_kind'], 'state_feedback_design')
        self.assertEqual(design['model'], project.describe(results['model']))
        detached = project.add(project.get(results['design']), parents=[bindings['command']])
        self.assertNotIn('model', project.describe(detached))
        self.assertNotEqual(project.describe(detached).get('data_kind'), 'state_feedback_design')
        pole=.25
        model=project.get(results['controlled'])
        np.testing.assert_allclose(model.A,[[pole]],rtol=0,atol=2e-14)
        self.assertEqual(model.dt,.125)
        observed=project.get(results['closed_output'])
        np.testing.assert_allclose(observed.values,(1-pole**np.arange(9))/(1-pole),rtol=0,atol=2e-14)
        self.assertEqual(observed.metadata['sample_rate_hz'],8.)
        self.assertEqual(observed.origin,-3)
        self.assert_sensitivity(project,results,lambda w:(np.exp(1j*w)-.5)/(np.exp(1j*w)-pole),'rad/muestra')

    def test_conflicting_period_and_cancelled_simulation_leave_the_project_intact(self):
        project=Project()
        bindings=state_inputs(project,discrete=True)
        document=example()
        document['steps'][0]['parameters']={'period_s':.25}
        before=project.headers()
        with self.assertRaisesRegex(ValueError,'Etapa model.*período'):
            run_workflow(project,WorkflowDefinition(document),bindings)
        self.assertEqual(project.headers(),before)
        document['steps'][0]['parameters']={}
        document['steps'][1]['parameters']['poles']=[[.25,0]]
        stop=Event()

        def cancel(progress):
            if progress>=46:
                stop.set()

        with self.assertRaises(OperationCancelled):
            run_workflow(project,WorkflowDefinition(document),bindings,
                         context=ExecutionContext(cancel=stop,progress=cancel))
        self.assertEqual(project.headers(),before)

    def test_simulation_rejects_implicit_resampling_and_exports_typed_mimo_input(self):
        project=Project()
        plant=StateModel([[0]],[[1,2]],[[1]],[[0,0]],.25)
        stored=project.add(plant)
        inputs=[Signal([1,1,1],-1,metadata={'sample_rate_hz':rate,'time_start_s':.5,'amplitude_units':'V'})
                for rate in (4,8)]
        bindings=dict(zip(('model','u1','u2'),(stored,*(project.add(signal) for signal in inputs)),strict=True))
        document={'schema':1,'title':'Simulación MIMO','inputs':list(bindings),'steps':[
            {'id':'run','operation':'state_simulate','inputs':list(bindings),'parameters':{
                'schema':1,'operation':'simulate','initial':[],'interpolation':'hold','separate':True}},
            {'id':'source','operation':'state_trajectory','inputs':['run'],
             'parameters':{'family':'inputs','channel':2,'component':1}},
            {'id':'output','operation':'state_trajectory','inputs':['run'],
             'parameters':{'family':'outputs','channel':1,'component':0}},
            ],'outputs':['source','output']}
        definition=WorkflowDefinition(document)
        from signallab_pc.state_workflow import plan_step
        description = project.describe(bindings['u1'])
        description.pop('origin')
        description.pop('step')
        planned, _, _ = plan_step('state_simulate', document['steps'][0]['parameters'],
                                  [project.describe(stored), description, description])
        output = planned['signals']['0:outputs'][0]
        self.assertEqual(output['count'], 3)
        self.assertNotIn('origin', output)
        self.assertNotIn('time_start_s', output)
        wrong_time=project.add(inputs[0].copy_with(metadata={**inputs[0].metadata,'time_start_s':.75}))
        wrong_index=project.add(inputs[0].copy_with(origin=0))
        wrong_size=project.add(inputs[0].copy_with(values=[1,1]))
        wrong_domain=project.add(Signal([1,1,1],0,.25,'s',domain='continuous'))
        before=project.headers()
        for key,message in ((bindings['u2'],'tasa'),(wrong_time,'tiempos físicos'),(wrong_index,'primer índice'),
                            (wrong_size,'cantidad de muestras'),(wrong_domain,'mismo dominio')):
            progress=[]
            with self.subTest(message=message),self.assertRaisesRegex(ValueError,'Etapa run.*'+message):
                run_workflow(project,definition,{**bindings,'u2':key},context=ExecutionContext(progress=progress.append))
            self.assertEqual(progress,[])
        self.assertEqual(project.headers(),before)
        outputs=run_workflow(project,definition,{**bindings,'u2':bindings['u1']}).outputs
        observed=project.get(outputs['source'])
        np.testing.assert_array_equal(observed.values,[1,1,1])
        self.assertEqual(observed.metadata['amplitude_units'],'V')
        np.testing.assert_array_equal(project.get(outputs['output']).values,[0,3,3])

    def test_simulation_validates_continuous_units_and_uses_derived_fir_axis(self):
        project=Project()
        discrete=project.add(StateModel([[0]],[[1,2]],[[1]],[[0,0]],.25))
        continuous=project.add(StateModel([[0]],[[1,2]],[[1]],[[0,0]]))
        signal=project.add(Signal([1,2,3],-2,metadata={'sample_rate_hz':4,'time_start_s':.25}))
        aligned=project.add(Signal([2,2],-1,metadata={'sample_rate_hz':4,'time_start_s':.5}))
        filter_id=project.add(Transfer([1,1],[1],sample_period_s=.25))
        seconds=project.add(Signal([1,1],.25,.25,'s',domain='continuous'))
        milliseconds=project.add(Signal([1,1],.25,.25,'ms',domain='continuous'))
        shifted=project.add(Signal([1,1],.5,.25,'s',domain='continuous'))
        sim={'id':'run','operation':'state_simulate','inputs':['model','filtered','aligned'],
             'parameters':{'schema':1,'operation':'simulate','initial':[],'interpolation':'hold','separate':False}}
        extraction={'id':'output','operation':'state_trajectory','inputs':['run'],
                    'parameters':{'family':'outputs','channel':1,'component':0}}
        direct={'schema':1,'title':'Integración de dos entradas','inputs':sim['inputs'],'steps':[sim,extraction],
                'outputs':['output']}
        direct=WorkflowDefinition(direct)
        for other,message in ((milliseconds,'eje temporal en segundos'),(shifted,'mismo inicio y paso')):
            with self.subTest(message=message),self.assertRaisesRegex(ValueError,message):
                validate_workflow(project,direct,{'model':continuous,'filtered':seconds,'aligned':other})
        calculated={'id':'filtered','operation':'apply_fir','inputs':['signal','filter'],'parameters':{'mode':'valid'}}
        chained={'schema':1,'title':'Filtrado y simulación','inputs':['model','signal','filter','aligned'],
                 'steps':[calculated,sim,extraction],'outputs':['output']}
        definition=WorkflowDefinition(chained)
        bindings={'model':discrete,'signal':signal,'filter':filter_id,'aligned':aligned}
        self.assertEqual(validate_workflow(project,definition,bindings)['outputs'],['output'])
        result=run_workflow(project,definition,bindings).outputs['output']
        output=project.get(result)
        np.testing.assert_array_equal(output.values,[0,7])
        self.assertEqual((output.origin,output.metadata['time_start_s']),(-1,.5))

    def test_realization_preflight_checks_clock_and_dimension_contracts(self):
        project=Project()
        continuous,discrete,oversized=(project.add(system) for system in (
            Transfer([1],[1,1],domain='analog'),Transfer([0,1],[1,-.5]),
            Transfer([1],[1,*([1]*129)],domain='analog')))
        step={'id':'model','operation':'state_from_transfer','inputs':['plant'],'parameters':{}}
        document={'schema':1,'title':'Realización de transferencia','inputs':['plant'],'steps':[step],'outputs':['model']}
        before=project.headers()
        for key,options,error,message in (
            (continuous,{'period_s':.25},ValueError,r'H\(s\) continua'),
            (discrete,{},ValueError,'requiere un período'),
            (oversized,{},ResourceLimitError,'128 estados'),
        ):
            step['parameters']=options
            with self.subTest(options=options),self.assertRaisesRegex(error,message):
                validate_workflow(project,WorkflowDefinition(document),{'plant':key})
        self.assertEqual(project.headers(),before)
        step['parameters']={'period_s':.25}
        result=run_workflow(project,WorkflowDefinition(document),{'plant':discrete}).outputs['model']
        model=project.get(result)
        self.assertEqual(model.dt,.25)
        np.testing.assert_array_equal(model.A,[[.5]])
