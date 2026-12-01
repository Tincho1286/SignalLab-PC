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
from signallab_pc.dsp_application import FIRRequest, apply_fir
from signallab_pc.execution import ExecutionContext
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.monte_carlo import campaign_spec, run_campaign, run_inline_campaign
from signallab_pc.project import Project
from signallab_pc.project_catalog import can_resume_campaign
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, workflow_definition


EXAMPLE=Path(__file__).resolve().parents[1]/'docs/engineering/phase_09/examples/statistical-filter-study.json'


def example():
    return json.loads(EXAMPLE.read_text(encoding='utf-8'))


class ProjectStatisticsWorkflowTests(unittest.TestCase):
    def test_stationary_filter_psd_and_conditional_uncertainties_against_independent_oracles(self):
        project=Project()
        receipt=run_workflow(project,WorkflowDefinition(example()),{})
        observations,filtered,spectrum=(project.get(receipt.outputs[k]) for k in ('observations','filtered','density'))
        x=observations.values.real
        fit=project.get(receipt.outputs['fit'])['estimated_distribution']['parameters']
        self.assertAlmostEqual(fit['mean'],float(x.mean()),delta=2e-14)
        self.assertAlmostEqual(fit['std'],float(x.std()),delta=2e-14)
        edge=math.sqrt(3)/(2*math.pi)
        h=np.array([edge,1/3,edge])
        y=np.convolve(x,h,mode='valid')
        np.testing.assert_allclose(filtered.values,y,rtol=0,atol=2e-14)
        self.assertEqual(filtered.values.size,510)
        self.assertEqual((filtered.origin,filtered.metadata['time_start_s']),(-1,2/32))
        self.assertEqual(spectrum.metadata['density_units'],'V²/Hz')
        empirical=float(np.mean((y-y.mean())**2))
        self.assertAlmostEqual(float(spectrum.values.real.sum()*spectrum.step),empirical,delta=2e-14)
        campaign=project.get(receipt.outputs['simulated'])
        summary=campaign['summaries'][0]
        study=json.loads(campaign['specification']['scientific_context'])
        conditional_variance=float(x.var()*np.dot(h,h))
        self.assertAlmostEqual(study['output_mean'],float(x.mean()*h.sum()),delta=2e-14)
        self.assertAlmostEqual(summary['theory']['value'],conditional_variance,delta=2e-14)
        self.assertAlmostEqual(study['empirical_psd_power'],empirical,delta=2e-14)
        sd=conditional_variance*math.sqrt(2/(64*63))
        self.assertAlmostEqual(summary['value'],conditional_variance,delta=6*sd)
        self.assertEqual(summary['replicas'],64)
        self.assertFalse(can_resume_campaign(campaign))
        self.assertEqual(project.dependencies()[receipt.outputs['simulated']],
                         tuple(receipt.outputs[k] for k in ('fit','filter','filtered','density')))
        uncertainty=project.get(receipt.outputs['uncertainty'])
        self.assertEqual(uncertainty['metric_units'],'V²')
        self.assertAlmostEqual(uncertainty['estimate'],float(np.var(y,ddof=1)),delta=2e-14)
        oracle=[]
        for row in range(48):
            rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence(2459,spawn_key=(row,))))
            starts=rng.integers(0,499,size=43)
            record=np.concatenate([y[begin:begin+12] for begin in starts])[:510]
            oracle.append(float(np.var(record,ddof=1)))
        np.testing.assert_allclose(uncertainty['replicate_estimates'],oracle,rtol=0,atol=2e-14)
        np.testing.assert_allclose(uncertainty['interval'],np.quantile(oracle,[.025,.975]),rtol=0,atol=2e-14)

    def test_inline_campaign_matches_file_backed_batches_and_cli_reopens_the_flow(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)
            output=path/'statistical.slproj'
            prefix=("import sys; from signallab_pc.__main__ import main; code=main(sys.argv[1:]); "
                    "assert not any(name.startswith(('PySide6','PyQt')) for name in sys.modules); "
                    "raise SystemExit(code)")
            proc=subprocess.run([sys.executable,'-X','utf8','-c',prefix,'project','workflow',
                                 '--definition',str(EXAMPLE),'--output',str(output)],capture_output=True,
                                text=True,encoding='utf-8',timeout=45)
            self.assertEqual(proc.returncode,0,proc.stderr)
            published=json.loads(proc.stdout)
            project,_=session.load(output)
            self.assertEqual(set(path.iterdir()),{output})
            stored=project.get(published['outputs']['simulated'])
            specification=campaign_spec(stored['specification'])
            disk=run_campaign(specification,path/'native')
            inline=run_inline_campaign(specification)
            self.assertEqual(inline.definition,disk.definition)
            self.assertEqual(inline.report,disk.report)
            self.assertEqual(stored['replicate_summaries'],[list(row) for row in disk.replicas])
            definition,bindings=workflow_definition(project,published['result_id'])
            second=run_workflow(project,definition,bindings)
            self.assertEqual(project.record_digest(second.outputs['simulated'],lambda:None),
                             project.record_digest(published['outputs']['simulated'],lambda:None))

    def test_wrong_spectral_parent_and_cancellation_do_not_publish_earlier_stages(self):
        project=Project()
        retained=project.add(Signal([3]))
        before=project.headers()
        document=example()
        document['steps'][4]['inputs']=['observations']
        with self.assertRaisesRegex(ValueError,'Etapa simulated.*esa misma salida'):
            run_workflow(project,WorkflowDefinition(document),{})
        self.assertEqual(project.headers(),before)
        stop=Event()

        def cancel(progress):
            if progress>=87:
                stop.set()

        with self.assertRaises(OperationCancelled):
            run_workflow(project,WorkflowDefinition(example()),{},context=ExecutionContext(cancel=stop,progress=cancel))
        self.assertEqual(project.headers(),before)
        self.assertEqual(project.get(retained).values[0],3)

    def test_valid_support_drops_only_unobserved_convolution_and_adjusts_available_clocks(self):
        source=Signal([1,2,3],-2,metadata={'time_start_s':.5})
        model=Transfer([.5,.5],[1])
        result=apply_fir(FIRRequest(source,model,'valid'))
        self.assertEqual(result.origin,-1)
        np.testing.assert_array_equal(result.values,[1.5,2.5])
        self.assertNotIn('time_start_s',result.metadata)
        known=apply_fir(FIRRequest(source,Transfer([.5,.5],[1],sample_period_s=.125),'valid'))
        self.assertEqual(known.metadata['time_start_s'],.625)
        with self.assertRaisesRegex(ValueError,'tantas muestras'):
            apply_fir(FIRRequest(Signal([1]),model,'valid'))
