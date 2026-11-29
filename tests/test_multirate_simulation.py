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
from signallab_pc.model import Signal
from signallab_pc.multirate_simulation import CascadeRequest,ClockBridge,StageContract,run_cascade,store_cascade
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc.state_space import StateModel


def plants():
    tracker=StateModel([[.5]],[[1]],[[1]],[[0]],.1,'Seguidor')
    delay=StateModel([[0]],[[1]],[[1]],[[0]],.15,'Retardo')
    return tracker,delay


def request(method='hold',unit='V'):
    return CascadeRequest((StageContract((unit,),(unit,),(1,)),StageContract((unit,),(unit,),(-1,))),
                          (ClockBridge(2,3,method),))


def source(unit='V'):
    return Signal(np.ones(5),21,metadata={'amplitude_units':unit,'sample_rate_hz':10,'time_start_s':.45})


class MultiRateTests(unittest.TestCase):
    def test_coincident_events_follow_upstream_then_update_downstream_delay(self):
        signal=source()
        execution=run_cascade(plants(),(signal,),request())
        first,second=execution.stages
        self.assertEqual(execution.tick_s,'1/20')
        self.assertEqual((first.tick_stride,second.tick_stride,execution.clock_cycle_ticks),(2,3,6))
        assert_allclose(first.states[0].values,2-.5**np.arange(5))
        assert_allclose(second.inputs[0].values,[1,1.5,1.875])
        assert_allclose(second.outputs[0].values,[-1,1,1.5])
        self.assertEqual(first.outputs[0].origin,21)
        self.assertEqual(second.outputs[0].origin,0)
        self.assertEqual(second.outputs[0].metadata['time_start_s'],.45)
        self.assertAlmostEqual(second.outputs[0].metadata['sample_rate_hz'],20/3)
        self.assertEqual(second.outputs[0].metadata['amplitude_units'],'V')
        linear=run_cascade(plants(),(signal,),request('linear'))
        assert_allclose(linear.stages[-1].outputs[0].values,[-1,1,1.625])

    def test_polyphase_bridge_matches_an_independent_convolution(self):
        def identity(period):
            return StateModel(np.empty((0,0)),np.empty((0,1)),np.empty((1,0)),[[1]],period)

        samples=np.array([0.,1.,-1.,2.,3.,2.,1.,0.,0.])
        clock=source().copy_with(values=samples)
        plan=CascadeRequest((StageContract(('V',),('V',)),StageContract(('V',),('V',))),(ClockBridge(2,3,'polyphase'),))
        converted=run_cascade((identity(.1),identity(.15)),(clock,),plan).stages[-1].outputs[0]
        m=np.arange(-30,31)
        kernel=np.sinc(m/3)*np.kaiser(61,5)
        kernel=2*kernel/sum(kernel)
        expanded=np.zeros(2*len(samples));expanded[::2]=samples
        expected=np.convolve(expanded,kernel)[30+3*np.arange((len(samples)-1)*2//3+1)]
        assert_allclose(converted.values,expected,atol=2e-14)

    def test_ports_clocks_budgets_and_cancellation_reject_incompatible_runs(self):
        with self.assertRaisesRegex(ValueError,'dimensiones y unidades'):
            CascadeRequest((StageContract(('V',),('V',)),StageContract(('mA',),('A',))),(ClockBridge(2,3),))
        with self.assertRaisesRegex(ValueError,'no coinciden'):
            run_cascade(plants(),(source('mA'),),request())
        bad_clock=CascadeRequest(request().stages,(ClockBridge(3,2),))
        with self.assertRaisesRegex(ValueError,'no conecta'):
            run_cascade(plants(),(source(),),bad_clock)
        with self.assertRaises(ResourceLimitError):
            run_cascade(plants(),(source(),),request(),context=ExecutionContext(max_work_bytes=1))
        event=Event()
        with self.assertRaises(OperationCancelled):
            run_cascade(plants(),(source(),),request(),context=ExecutionContext(cancel=event,progress=lambda value:event.set() if value>=50 else None))

    def test_cli_roundtrip_reuses_models_and_preserves_verified_parents(self):
        project=Project()
        first,second=map(project.add,plants())
        source_id=project.add(source())
        with TemporaryDirectory() as data:
            start,plan,output=(Path(data,name) for name in ('input.slproj','request.json','output.slproj'))
            session.save(start,project,session.empty_workspace())
            plan.write_text(json.dumps(request().document()),encoding='utf-8')
            script=("import sys; from signallab_pc.__main__ import main; rc=main(sys.argv[1:]); "
                    "assert not any(k.startswith(('PySide6','PyQt')) for k in sys.modules); raise SystemExit(rc)")
            command=[sys.executable,'-B','-X','utf8','-c',script,'state','--session',str(start),'--record',first,
                     '--stage',second,'--input',source_id,'--request',str(plan),'--output',str(output)]
            completed=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(completed.returncode,0,completed.stderr)
            receipt=json.loads(completed.stdout)
            loaded,_=session.load(output)
            hops=receipt['stages']
            upstream=hops[0]['outputs'][0]['result_id'];downstream=hops[1]['inputs'][0]['result_id']
            downstream_record=next(row for row in loaded.headers('signal') if row['id']==downstream)
            self.assertEqual(downstream_record['parents'],[second,upstream])
            values=loaded.get(hops[1]['outputs'][0]['result_id']).values
            assert_allclose(values,[-1,1,1.5])
            self.assertEqual(loaded.get(receipt['result_id'])['request'],request().document())

    def test_storage_is_atomic_when_output_changes_after_execution(self):
        project=Project()
        result=run_cascade(plants(),(source(),),request())
        result.stages[1].outputs[0].values[0]=99
        with self.assertRaises(ValueError):
            store_cascade(project,result)
        self.assertFalse(project.headers())

    def test_desktop_uses_the_same_clock_and_channel_contract(self):
        from PySide6.QtWidgets import QApplication
        from signallab_pc.multirate_panel import CascadePanel
        from test_workflow_contracts import Host

        app=QApplication.instance() or QApplication([])
        host=Host()
        panel=CascadePanel(host)
        try:
            for model in plants():panel.set_model(model,host.project.add(model))
            signal=source('1')
            panel.set_source(0,signal,host.project.add(signal))
            panel.rows[0].initial.setText('1')
            panel.rows[1].initial.setText('-1')
            panel.rows[1].up.setText('2');panel.rows[1].down.setText('3')
            panel.calculate()
            self.assertIn('1/20',panel.report.toPlainText())
            self.assertTrue(panel.plot_button.isEnabled())
            self.assertEqual(panel.plot_choices.count(),6)
            key=host.project.headers('calculation')[-1]['id']
            panel.rows[1].up.setText('1')
            panel.load_run(key)
            self.assertEqual((panel.rows[1].up.text(),panel.rows[1].down.text()),('2','3'))
            self.assertEqual(panel.sources[0][0].origin,21)
        finally:
            panel.close()
            app.processEvents()
