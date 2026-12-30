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
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, validate_workflow, workflow_definition
from signallab_pc.workflow_examples import ROOT


EXAMPLE=ROOT/'statistical-filter-study.json'


def example():
    return json.loads(EXAMPLE.read_text(encoding='utf-8'))


class ProjectStatisticsWorkflowTests(unittest.TestCase):
    def test_statistical_stages_reject_unknown_parameters_and_unverified_evidence(self):
        from signallab_pc.statistics_workflow import _verify, parameters

        for name, options, reason in (
                ('random_iid', {}, 'familia'),
                ('random_iid', dict(family='normal', parameters={'mean': 0, 'std': 1}, count=10, seed=1,
                                    amplitude_units=' '), 'unidad'),
                ('stat_fit', {'iid': True}, 'familia'),
                ('monte_carlo_fir', {}, 'semilla'),
                ('monte_carlo_fir', {'seed': 1, 'metric': 'median'}, 'media')):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, reason):
                parameters(name, options)
        project = Project()
        key = project.add(Signal([1, 2, 3, 4]))
        with self.assertRaisesRegex(ValueError, 'procedencia verificada'):
            _verify(project, key, ExecutionContext(), {})
        definition = WorkflowDefinition(dict(
            schema=1, title='Registro sin reloj', inputs=['source'], outputs=['density'],
            steps=[dict(id='density', operation='psd', inputs=['source'],
                        parameters={'method': 'periodogram'})]))
        before = project.headers()
        with self.assertRaises(ValueError):
            run_workflow(project, definition, {'source': key})
        self.assertEqual(project.headers(), before)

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
        from signallab_pc.result_summary import calculation_summary
        text = calculation_summary(campaign).plain_text()
        self.assertIn('Marginal del proceso filtrado',text)
        self.assertIn('Unidad de amplitud: V',text)
        self.assertIn('Integral de la PSD observada',text)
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
        progress=[]
        with self.assertRaisesRegex(ValueError,'Etapa simulated.*esa misma salida'):
            run_workflow(project,WorkflowDefinition(document),{},context=ExecutionContext(progress=progress.append))
        self.assertEqual(progress,[])
        self.assertEqual(project.headers(),before)
        stop=Event()

        def cancel(progress):
            if progress>=87:
                stop.set()

        with self.assertRaises(OperationCancelled):
            run_workflow(project,WorkflowDefinition(example()),{},context=ExecutionContext(cancel=stop,progress=cancel))
        self.assertEqual(project.headers(),before)
        self.assertEqual(project.get(retained).values[0],3)

    def test_marginal_preflight_matches_reopened_records_by_identity(self):
        project=Project()
        first=run_workflow(project,WorkflowDefinition(example()),{}).outputs
        second=run_workflow(project,WorkflowDefinition(example()),{}).outputs
        keys=('fit','filter','filtered','density')
        step=example()['steps'][5]
        document={'schema':1,'title':'Nueva campaña para la evidencia anterior','inputs':list(keys),
                  'steps':[step],'outputs':['simulated']}
        definition=WorkflowDefinition(document)
        with TemporaryDirectory() as folder:
            path=Path(folder)/'study.slproj'
            session.save(path,project,session.empty_workspace())
            restored,_=session.load(path)
        bindings={name:first[name] for name in keys}
        before=restored.headers()
        self.assertEqual(validate_workflow(restored,definition,bindings)['outputs'],['simulated'])
        for name in ('fit','filter','filtered','density'):
            with self.subTest(name=name),self.assertRaisesRegex(ValueError,'Etapa simulated.*esa misma salida'):
                validate_workflow(restored,definition,{**bindings,name:second[name]})
        self.assertEqual(restored.headers(),before)
        campaign=run_workflow(restored,definition,bindings).outputs['simulated']
        self.assertEqual(restored.record_digest(campaign,lambda:None),
                         restored.record_digest(first['simulated'],lambda:None))

    def test_zero_filter_marginal_is_an_exact_point_mass(self):
        project=Project()
        zero=project.add(Transfer([0],[1],sample_period_s=1/32))
        document=example()
        document['inputs']=['filter']
        document['steps'].pop(2)
        document['outputs'].remove('filter')
        density=next(step for step in document['steps'] if step['id']=='density')
        density['parameters']['sidedness']='one-sided'
        results=run_workflow(project,WorkflowDefinition(document),{'filter':zero}).outputs
        stored=project.get(results['simulated'])
        context=json.loads(stored['specification']['scientific_context'])
        self.assertEqual(context['output_std'],0)
        self.assertEqual(context['empirical_psd_power'],0)
        self.assertIn('Masa puntual',context['output_model'])
        self.assertEqual(stored['summaries'][0]['value'],0)
        self.assertEqual(stored['summaries'][0]['theory']['value'],0)
        np.testing.assert_array_equal(project.get(results['filtered']).values,np.zeros(512))

    def test_bootstrap_event_and_one_sided_density_retain_their_units(self):
        project=Project()
        samples=[1.,2.,3.,4.]
        source=project.add(Signal(samples,metadata={'sample_rate_hz':8,'amplitude_units':'V'}))
        steps=[
            {'id':'density','operation':'psd','inputs':['source'],
             'parameters':{'method':'bartlett','segment':2,'sidedness':'one-sided'}},
            {'id':'interval','operation':'bootstrap_uncertainty','inputs':['source'],
             'parameters':{'seed':7,'block_length':1,'iid':True,'metric':'probability','low':2,'high':3,'replicas':12}},
        ]
        document={'schema':1,'title':'Potencia y probabilidad de evento','inputs':['source'],
                  'steps':steps,'outputs':['density','interval']}
        definition=WorkflowDefinition(document)
        results=run_workflow(project,definition,{'source':source}).outputs
        spectrum=project.get(results['density'])
        self.assertEqual(spectrum.metadata['density_units'],'V²/Hz')
        np.testing.assert_allclose(spectrum.axis,[0,4],rtol=0,atol=0)
        self.assertAlmostEqual(float(spectrum.values.real.sum()*spectrum.step),7.5,delta=1e-14)
        report=project.get(results['interval'])
        self.assertEqual(report['metric_units'],'1')
        self.assertEqual(report['estimate'],.5)
        expected=[]
        for index in range(12):
            rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence(7,spawn_key=(index,))))
            values=np.array(samples)[rng.integers(0,4,4)]
            expected.append(np.mean((2<=values)&(values<=3)))
        np.testing.assert_array_equal(report['replicate_estimates'],expected)

    def test_statistics_preflight_declines_incompatible_requests(self):
        project=Project()
        short=project.add(Signal([1,2],metadata={'sample_rate_hz':8}))
        continuous=project.add(Signal([1,2],0,.125,'s',domain='continuous'))
        before=project.headers()
        document={'schema':1,'title':'Configuración estadística','inputs':['source'],'steps':[],'outputs':['result']}
        for name,settings,source,message in (
            ('psd',{'method':'welch','segment':4},short,'debe caber'),
            ('psd',{'method':'bartlett','segment':2,'overlap':1},short,'Bartlett usa ventana'),
            ('psd',{'method':'periodogram','window':'otro'},short,'estimador PSD'),
            ('psd',{'method':'periodogram','extra':1},short,'parámetros desconocidos'),
            ('psd',{'method':'periodogram'},continuous,'tipo científico'),
            ('stat_fit',{'family':'normal','estimator':'otro'},short,'estimador'),
            ('stat_fit',{'family':'normal','confidence':.95},short,'independientes'),
            ('stat_fit',{'family':'normal','trials':3},short,'binomial'),
            ('bootstrap_uncertainty',{'seed':4},short,'longitud'),
            ('bootstrap_uncertainty',{'seed':4,'block_length':1,'iid':True,'metric':'median'},short,'media'),
            ('bootstrap_uncertainty',{'seed':4,'block_length':1},short,'independencia'),
            ('bootstrap_uncertainty',{'seed':4,'block_length':2},short,'más corto'),
            ('bootstrap_uncertainty',{'seed':4,'block_length':2,'confidence':1},short,'menor que uno'),
            ('bootstrap_uncertainty',{'seed':4,'block_length':2,'metric':'probability','low':2,'high':1},short,'extremos'),
            ('bootstrap_uncertainty',{'seed':4,'block_length':2,'low':2},short,'corresponden'),
        ):
            document['steps']=[{'id':'result','operation':name,'parameters':settings,'inputs':['source']}]
            with self.subTest(name=name,settings=settings),self.assertRaisesRegex(ValueError,message):
                validate_workflow(project,WorkflowDefinition(document),{'source':source})
        self.assertEqual(project.headers(),before)

    def test_bootstrap_units_follow_the_statistic_and_require_no_physical_clock(self):
        for metric, unit, expected in (('mean', 'mV', 'mV'), ('variance', 'mV', 'mV²'),
                                       ('mean', None, None)):
            with self.subTest(metric=metric, unit=unit):
                project = Project()
                metadata = {'amplitude_units': unit} if unit else {}
                source = project.add(Signal([1, 2, 3, 4], metadata=metadata))
                options = dict(seed=7, block_length=1, iid=True, metric=metric, replicas=12)
                definition = WorkflowDefinition(dict(
                    schema=1, title='Bootstrap', inputs=['source'], outputs=['interval'],
                    steps=[dict(id='interval', operation='bootstrap_uncertainty',
                                inputs=['source'], parameters=options)]))
                outputs = run_workflow(project, definition, {'source': source}).outputs
                result = project.get(outputs['interval'])
                self.assertEqual(result.get('metric_units'), expected)
                self.assertAlmostEqual(result['estimate'], 2.5 if metric == 'mean' else 5 / 3)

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
