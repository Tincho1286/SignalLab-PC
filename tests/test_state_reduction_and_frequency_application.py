import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc import session
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.project import Project
from signallab_pc.state_application import StateRequest,run_state,store_state
from signallab_pc.state_frequency_application import StateFrequencyRequest,run_state_frequency,store_state_frequency
from signallab_pc.state_reduction import balanced_truncation
from signallab_pc.state_space import StateModel


class ReductionAndFrequencyTests(unittest.TestCase):
    def test_balanced_truncation_matches_analytic_hankel_values_and_transfer_error(self):
        A=np.diag([-.5,-2])
        B=C=np.diag([1,.2])
        D=np.array([[.1,.2],[.3,.4]])
        w=np.linspace(0,10,51)
        for sample_period in (None,.125):
            with self.subTest(sample_period=sample_period):
                a=A if sample_period is None else np.diag([.5,.25])
                system=StateModel(a,B,C,D,sample_period)
                expected=[1.,.01] if sample_period is None else [1/(1-.25),.04/(1-.0625)]
                execution=run_state(system,StateRequest('reduce',order=1))
                result=execution.result
                assert_allclose(result.hankel_values,expected,rtol=1e-13)
                assert_allclose(result.project@result.lift,[[1]],atol=1e-13)
                assert_allclose(result.reduced.D,D,atol=1e-13)
                self.assertEqual(result.reduced.dt,sample_period)
                self.assertAlmostEqual(result.theoretical_error_bound,2*expected[1])
                difference=system.response(w)-result.reduced.response(w)
                z=1j*w if sample_period is None else np.exp(1j*w*sample_period)
                assert_allclose(difference[:,1,1],.04/(z-a[1,1]),atol=1e-13)
                self.assertLessEqual(np.max(np.linalg.svd(difference,compute_uv=False)),result.theoretical_error_bound*(1+1e-13))
                project=Project()
                receipt=store_state(project,execution)
                self.assertEqual(project.get(receipt['result_id']).states,1)
                self.assertEqual(project.get(receipt['report_id'])['request']['order'],1)

    def test_reduction_rejects_internal_instability_hidden_modes_and_ambiguous_cut(self):
        for a,b,fragment in (([1,-2],np.eye(2),'estabilidad interna'),
                             ([-1,-2],np.diag([1,0]),'gramiano'),
                             ([-1,-1],np.eye(2),'corte')):
            with self.subTest(a=a),self.assertRaisesRegex(ValueError,fragment):
                balanced_truncation(StateModel(np.diag(a),b,np.eye(2),np.zeros((2,2))),1)
        stop=Event()
        with self.assertRaises(OperationCancelled):
            balanced_truncation(StateModel(np.diag([-1,-2]),np.eye(2),np.eye(2),np.zeros((2,2))),1,
                                context=ExecutionContext(cancel=stop,progress=lambda value:stop.set() if value>=35 else None))

    def test_mimo_cli_preserves_singular_points_and_uses_requested_physical_grid(self):
        source=StateModel(np.diag([1,.5]),np.eye(2),np.eye(2),np.zeros((2,2)),.1)
        request=StateFrequencyRequest(0,5,21)
        execution=run_state_frequency(source,request)
        z=np.exp(.1j*execution.omega)
        self.assertTrue(np.isnan(execution.singular_values[0]).all())
        assert_allclose(execution.response[:,1,1],1/(z-.5),atol=1e-13)
        assert_allclose(execution.response[1:,0,0],1/(z[1:]-1),atol=1e-12)
        project=Project()
        model_key=project.add(source)
        with TemporaryDirectory() as folder:
            start,plan,result=(Path(folder,name) for name in ('input.json','request.json','output.json'))
            session.save(start,project,session.empty_workspace())
            plan.write_text(json.dumps(request.document()),encoding='utf-8')
            script=("import sys; from signallab_pc.__main__ import main; rc=main(sys.argv[1:]); "
                    "assert not any(k.startswith(('PySide6','PyQt')) for k in sys.modules); raise SystemExit(rc)")
            command=[sys.executable,'-B','-X','utf8','-c',script,'state','--session',str(start),'--record',model_key,
                     '--request',str(plan),'--output',str(result)]
            completed=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(completed.returncode,0,completed.stderr)
            receipt=json.loads(completed.stdout)
            stored,_=session.load(result)
            singular=stored.get(receipt['channels']['y1/u1']['result_id'])
            self.assertIsNone(singular['response'][0])
            finite=stored.get(receipt['channels']['y2/u2']['result_id'])
            self.assertEqual(finite.units,'rad/s')
            assert_allclose(finite.values,1/(z-.5),atol=1e-13)

    def test_frequency_cancellation_leaves_channels_and_summary_unpublished(self):
        model=StateModel([[-1]],[[1]],[[1]],[[0]])
        execution=run_state_frequency(model,StateFrequencyRequest(0,5,6))
        project=Project()
        event=Event();event.set()
        with self.assertRaises(OperationCancelled):
            store_state_frequency(project,execution,context=ExecutionContext(cancel=event))
        self.assertFalse(project.headers())

    def test_workbench_reduction_and_frequency_publish_observable_results(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.state_space_panel import StateSpacePanel
        from test_workflow_contracts import Host

        app=QApplication.instance() or QApplication([])
        host=Host()
        plant=StateModel(np.diag([-.5,-2]),np.eye(2),np.eye(2),np.zeros((2,2)))
        model_id=host.project.add(plant)
        structure,frequency=StateSpacePanel(host,'analysis'),StateSpacePanel(host,'frequency')
        try:
            structure.set_model(plant,model_id)
            structure.calculate()
            structure.reduction.calculate()
            self.assertIn('Valores singulares de Hankel',structure.reduction.report.toPlainText())
            self.assertEqual(structure.reduction.actions.model.states,1)
            frequency.set_model(plant,model_id)
            frequency.count.setText('12')
            frequency.calculate()
            self.assertIn('2 × 2 canales · 12 frecuencias',frequency.report.toPlainText())
            self.assertTrue(frequency.result_tabs.isTabVisible(frequency.singular_index))
            self.assertEqual(len(host.project.headers('signal')),4)
        finally:
            structure.close();frequency.close()
            app.processEvents()
