import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import unittest

from numpy.testing import assert_allclose

from signallab_pc import session
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.state_response_studies import capture, inspect
from signallab_pc.state_simulation import SimulationRequest,run_state_simulation,store_state_simulation
from signallab_pc.state_space import StateModel


class StateSimulationTests(unittest.TestCase):
    def setUp(self):
        self.model = StateModel([[0]],[[2]],[[3]],[[.5]])
        self.source = Signal([0,1,2],4,.5,'s','Rampa','continuous')
        self.request = SimulationRequest((2,), 'linear', True)

    def test_physical_foh_uses_both_input_samples_and_keeps_the_clock(self):
        execution = run_state_simulation(self.model,[self.source],self.request)
        trace = capture(execution.run)
        assert_allclose(trace['states'][:,0],[2,2.5,4])
        assert_allclose(trace['output'][:,0],[6,8,13])
        assert_allclose(trace['axis'],[4,4.5,5])
        step = inspect(trace,0,family='state')
        self.assertEqual(step['rows'][-1]['source'],'Entrada siguiente')
        self.assertAlmostEqual(step['rows'][-1]['contribution'].real,.5)
        expected = self.model.simulate(self.source.values,step=.5,initial=[2],interpolation='linear')
        assert_allclose(expected[1],trace['output'])
        for family in ('outputs','states'):
            total,forced,natural = (execution.signals[i,family][0].values for i in range(3))
            assert_allclose(total,forced+natural)
        self.assertEqual(execution.signals[0,'inputs'][0].metadata['input_interpolation'],'linear')

    def test_cli_simulates_a_registered_model_without_qt_and_keeps_existing_ids(self):
        project = Project()
        model_id = project.add(self.model)
        input_id = project.add(self.source)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder,'source.json')
            request_file = Path(folder,'request.json')
            output = Path(folder,'result.json')
            request_file.write_text(json.dumps(self.request.document()),encoding='utf-8')
            session.save(source,project,session.empty_workspace())
            program = (
                "import sys; from signallab_pc.__main__ import main; result=main(sys.argv[1:]); "
                "assert not any(k.startswith(('PySide6','PyQt')) for k in sys.modules); raise SystemExit(result)"
            )
            completed = subprocess.run(
                [sys.executable,'-B','-X','utf8','-c',program,'state','--session',str(source),'--record',model_id,
                 '--input',input_id,'--request',str(request_file),'--output',str(output)],
                capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(completed.returncode,0,completed.stderr)
            receipt = json.loads(completed.stdout)
            saved,_ = session.load(output)
            self.assertEqual(receipt['model_id'],model_id)
            self.assertEqual(receipt['input_ids'],[input_id])
            result = saved.get(receipt['outputs']['0:outputs'][0])
            assert_allclose(result.values,[6,8,13])
            self.assertEqual(result.origin,4)
            report = saved.get(receipt['result_id'])
            self.assertEqual(report['input_hold'],'FOH')
            self.assertEqual(report['physical_propagation']['right'],[[[.5,0]]])

    def test_refused_provenance_and_cancellation_cannot_leave_partial_records(self):
        execution = run_state_simulation(self.model,[self.source],self.request)
        project = Project()
        wrong = project.add(Signal([1,2,3],4,.5,'s','Otra señal','continuous'))
        before = project.headers()
        with self.assertRaisesRegex(ValueError,'origen'):
            store_state_simulation(project,execution,source_ids=[wrong])
        self.assertEqual(project.headers(),before)
        cancelled = Event()
        cancelled.set()
        with self.assertRaises(OperationCancelled):
            store_state_simulation(project,execution,context=ExecutionContext(cancel=cancelled))
        self.assertEqual(project.headers(),before)


if __name__ == '__main__':
    unittest.main()
