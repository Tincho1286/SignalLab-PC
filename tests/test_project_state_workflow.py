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
from signallab_pc.state_space import StateModel
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow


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
        inputs=[Signal([1,1,1],-1,metadata={'sample_rate_hz':rate,'amplitude_units':'V'}) for rate in (4,8)]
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
        before=project.headers()
        with self.assertRaisesRegex(ValueError,'Etapa run.*tasa'):
            run_workflow(project,definition,bindings)
        self.assertEqual(project.headers(),before)
        outputs=run_workflow(project,definition,{**bindings,'u2':bindings['u1']}).outputs
        observed=project.get(outputs['source'])
        np.testing.assert_array_equal(observed.values,[1,1,1])
        self.assertEqual(observed.metadata['amplitude_units'],'V')
        np.testing.assert_array_equal(project.get(outputs['output']).values,[0,3,3])
