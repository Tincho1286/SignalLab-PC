import csv
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from signallab_pc import session
from signallab_pc.communications_experiment import ExperimentSpec, run_experiment
from signallab_pc.communications_pulses import PulseSpec
from signallab_pc.communications_storage import save_experiment
from signallab_pc.communications_sweep import SWEEP_MANIFEST, SweepAxis, SweepSpec, run_sweep
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.monte_carlo import CAMPAIGN_MANIFEST, CampaignSpec, Scenario, _draw_row, load_campaign, run_campaign, store_campaign
from signallab_pc.operation_provenance import settings_digest
from signallab_pc.probability import Distribution
from signallab_pc.project import Project
from signallab_pc.project_campaign import prepare_campaign


def event_spec():
    return CampaignSpec((Scenario('Evento imposible',Distribution('bernoulli',{'p':0.})),),
                        'probability',123,samples=20,replicas=8,batch=4,low=1,high=1)


def interrupt_campaign(test,spec,path,stop_at=50):
    stop=Event()
    with test.assertRaises(OperationCancelled):
        run_campaign(spec,path,ExecutionContext(cancel=stop,progress=lambda value:stop.set() if value>=stop_at else None))


class ProjectCampaignTests(unittest.TestCase):
    def test_invalid_project_records_cannot_resume_or_write_replica_files(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            interrupt_campaign(self, event_spec(), folder)
            path = folder / CAMPAIGN_MANIFEST
            project = Project()
            prior = prepare_campaign(project, path).publish(project)
            original = project.get(prior)
            before = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
            with patch('signallab_pc.monte_carlo._draw_row') as draw:
                for field, invalid, message in (('checkpoint', {}, 'punto de control'),
                                                ('definition', {}, 'definición')):
                    record = project._records[prior]
                    record['data'] = {**original, field: invalid}
                    record['verified_provenance']['content'] = project.record_digest(prior, lambda: None)
                    with self.subTest(field=field), self.assertRaisesRegex(ValueError, message):
                        prepare_campaign(project, path, prior=prior)
                record['data'] = {**original, 'report': {}}
                with self.assertRaisesRegex(ValueError, 'cambió después'):
                    prepare_campaign(project, path, prior=prior)
                legacy = store_campaign(project, load_campaign(folder))
                payload = project.get(legacy)
                invalid = project.add({**payload, 'replicate_summaries': []})
                with self.assertRaisesRegex(ValueError, 'réplicas históricas'):
                    prepare_campaign(project, path, prior=invalid)
                draw.assert_not_called()
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}, before)

    def test_resume_from_legacy_monte_carlo_and_keep_the_native_files_intact(self):
        spec = event_spec()
        with TemporaryDirectory() as directory:
            base = Path(directory)
            folder = base / 'historical'
            interrupt_campaign(self, spec, folder)
            project = Project()
            with self.assertRaisesRegex(ValueError, 'manifiesto regular'):
                prepare_campaign(project, base / CAMPAIGN_MANIFEST)
            original = store_campaign(project, load_campaign(folder))
            self.assertEqual(project.describe(original)['status'], 'incomplete')
            manifest = folder / CAMPAIGN_MANIFEST
            prefix = folder / 'batch-0000000000.json'
            first_batch = prefix.read_bytes()

            alternate = base / 'other-seed'
            interrupt_campaign(self, replace(spec, seed=spec.seed + 1), alternate)
            with self.assertRaisesRegex(ValueError, 'otra configuración'):
                prepare_campaign(project, alternate / CAMPAIGN_MANIFEST, prior=original)

            prepared = prepare_campaign(project, manifest, prior=original)
            with self.assertRaisesRegex(ValueError, 'fuera de la carpeta'):
                prepared.export_csv(folder / 'measurements.csv')
            prepared.export_csv(base / 'measurements.csv')
            self.assertTrue((base / 'measurements.csv').is_file())
            completed = prepared.publish(project)
            self.assertEqual(project.dependencies()[completed], (original,))
            self.assertEqual(prefix.read_bytes(), first_batch)
            self.assertEqual(prepared.receipt()['executed'], 4)
            self.assertEqual(project.get(completed)['report']['summaries'][0]['successes'], 0)
            from signallab_pc.result_summary import calculation_summary
            report = calculation_summary(project.get(completed)).plain_text()
            self.assertIn('Evento imposible',report)
            self.assertIn('Réplicas verificadas: 8',report)
            self.assertIn('SHA-256 de corridas verificadas',report)

            copy = project.add(project.get(completed), title='Informe copiado')
            with self.assertRaisesRegex(ValueError, 'procedencia verificada'):
                prepare_campaign(project, manifest, prior=copy)
            other = project.add({'report':'Medición sin campaña'})
            with self.assertRaisesRegex(ValueError, 'no contiene una campaña'):
                prepare_campaign(project, manifest, prior=other)
            repeated = prepare_campaign(project, manifest, prior=completed)
            self.assertEqual(repeated.receipt()['executed'], 0)
            project.remove_unreferenced(completed, workspace=session.empty_workspace())
            with self.assertRaisesRegex(ValueError, 'ya no está en el proyecto'):
                repeated.publish(project)
            self.assertEqual(len(load_campaign(folder).replicas), 8)

    def test_registered_monte_carlo_resumes_only_missing_replicas_and_reopens(self):
        spec=event_spec()
        with TemporaryDirectory() as base:
            base=Path(base)
            folder=base/'campaign'
            interrupt_campaign(self,spec,folder)
            manifest=folder/CAMPAIGN_MANIFEST
            block=folder/'batch-0000000000.json'
            original=block.read_bytes()
            project=Project()
            pending=prepare_campaign(project,manifest)
            self.assertEqual(project.headers(),[])
            key=pending.publish(project)
            self.assertEqual((pending.completed,pending.planned,pending.complete),(4,8,False))
            self.assertEqual(project.describe(key)['status'],'incomplete')
            path=base/'project.slproj'
            session.save(path,project,session.empty_workspace())
            reopened,_=session.load(path)
            with patch('signallab_pc.monte_carlo._draw_row',wraps=_draw_row) as calculate:
                finished=prepare_campaign(reopened,manifest,prior=key)
            self.assertEqual([call.args[1] for call in calculate.call_args_list],[4,5,6,7])
            final_key=finished.publish(reopened)
            self.assertEqual(reopened.dependencies()[final_key],(key,))
            self.assertEqual(block.read_bytes(),original)
            rows=reopened.get(final_key)['report']['summaries'][0]
            self.assertEqual((rows['trials'],rows['successes'],rows['value']),(160,0,0))
            self.assertAlmostEqual(rows['interval'][1],1-.025**(1/160),delta=2e-14)
            self.assertEqual(load_campaign(folder).replicas,run_campaign(spec,base/'reference').replicas)
            self.assertEqual(finished.receipt()['executed'],4)
            already_complete=prepare_campaign(reopened,manifest,prior=final_key)
            self.assertEqual(already_complete.receipt()['executed'],0)
            self.assertEqual(already_complete.publish(reopened),final_key)
            self.assertEqual(len(reopened.headers()),2)
            self.assertNotIn(str(folder),json.dumps(reopened.get(final_key)))

    def test_changed_or_older_native_prefix_is_rejected_before_calculating(self):
        spec=event_spec()
        with TemporaryDirectory() as base:
            base=Path(base)
            source=base/'study'
            interrupt_campaign(self,spec,source)
            project=Project()
            key=prepare_campaign(project,source/CAMPAIGN_MANIFEST).publish(project)
            older=base/'older'
            interrupt_campaign(self,spec,older,0)
            with patch('signallab_pc.monte_carlo._draw_row') as execute:
                with self.assertRaisesRegex(ValueError,'punto de control'):
                    prepare_campaign(project,older/CAMPAIGN_MANIFEST,prior=key)
                execute.assert_not_called()
            path=source/'batch-0000000000.json'
            block=json.loads(path.read_text(encoding='utf-8'))
            block['rows'][0][0]=1
            definition=json.loads((source/CAMPAIGN_MANIFEST).read_text(encoding='utf-8'))
            block['sha256']=settings_digest([definition['sha256'],0,block['rows']])
            path.write_text(json.dumps(block),encoding='utf-8')
            self.assertEqual(load_campaign(source).replicas[0],(1,))
            with patch('signallab_pc.monte_carlo._draw_row') as execute:
                with self.assertRaisesRegex(ValueError,'punto de control'):
                    prepare_campaign(project,source/CAMPAIGN_MANIFEST,prior=key)
                execute.assert_not_called()
            self.assertEqual(len(project.headers()),1)

    def test_communications_resume_adopts_existing_archive_and_matches_uninterrupted(self):
        spec=SweepSpec(ExperimentSpec(bit_count=24,seed=11,eb_n0_db=None,pulse=PulseSpec('rectangular',2,1)),
                       (SweepAxis('symbol_count',(8,9,10)),))
        with TemporaryDirectory() as base:
            base=Path(base)
            folder=base/'sweep'
            stop=Event()

            def interrupt(path,result,context):
                stored=save_experiment(path,result,context)
                if path.name=='run-0002.slproj':
                    stop.set()
                return stored

            with patch('signallab_pc.communications_sweep.save_experiment',side_effect=interrupt):
                with self.assertRaises(OperationCancelled):
                    run_sweep(spec,folder,ExecutionContext(cancel=stop))
            manifest=folder/SWEEP_MANIFEST
            originals={file:file.read_bytes() for file in folder.glob('run-*.slproj')}
            self.assertEqual(len(originals),2)
            project=Project()
            partial=prepare_campaign(project,manifest)
            self.assertEqual(partial.receipt()['completed'],1)
            previous=partial.publish(project)
            with patch('signallab_pc.communications_sweep.run_experiment',wraps=run_experiment) as engine:
                resumed=prepare_campaign(project,manifest,prior=previous)
                self.assertEqual(engine.call_count,1)
            self.assertEqual(resumed.receipt()['executed'],1)
            self.assertEqual({file:file.read_bytes() for file in originals},originals)
            key=resumed.publish(project)
            from signallab_pc.result_summary import calculation_summary
            report = calculation_summary(project.get(key)).plain_text()
            self.assertIn('Corridas verificadas: 3 de 3',report)
            self.assertIn('BER: 0',report)
            self.assertIn('SER: 0',report)
            self.assertNotIn('Intervalo de BER',report)
            reference=run_sweep(spec,base/'reference')
            for actual,expected in zip(project.get(key)['runs'],reference.runs,strict=True):
                for field in ('parameters','seed','metrics','synchronization'):
                    self.assertEqual(actual[field],expected[field])
                self.assertEqual(actual['metrics']['ber']['value'],0)
                self.assertEqual(actual['metrics']['ser']['value'],0)
            resumed.export_csv(base/'measurements.csv')
            with (base/'measurements.csv').open(encoding='utf-8',newline='') as stream:
                csv_rows=list(csv.DictReader(stream))
            self.assertEqual([int(row['ordinal']) for row in csv_rows],[1,2,3])

    def test_repeated_sweep_reports_confidence_only_for_replicated_points(self):
        from signallab_pc.result_summary import calculation_summary
        spec = SweepSpec(ExperimentSpec(bit_count=32,seed=11,eb_n0_db=None),
                         (SweepAxis('symbol_count',(8,)),),repetitions=3)
        with TemporaryDirectory() as base:
            folder = Path(base)/'sweep'
            run_sweep(spec,folder)
            project = Project()
            key = prepare_campaign(project,folder/SWEEP_MANIFEST).publish(project)
            report = calculation_summary(project.get(key)).plain_text()
            self.assertIn('BER: 0 · 3 válidas',report)
            self.assertNotIn('Intervalo de BER',report)
            self.assertIn('Intervalo de EVM',report)
            interval = project.get(key)['report']['summaries'][0]['measurements']['evm']['confidence']
            self.assertLess(interval['lower'],interval['upper'])

    def test_cli_registers_and_resumes_without_importing_qt(self):
        entry=("import sys; from signallab_pc.__main__ import main; status=main(sys.argv[1:]); "
               "assert not any(module.startswith(('PyQt','PySide6')) for module in sys.modules); "
               "raise SystemExit(status)")
        with TemporaryDirectory() as base:
            base=Path(base)
            folder=base/'study'
            interrupt_campaign(self,event_spec(),folder)
            partial,completed=base/'partial.slproj',base/'completed.slproj'
            manifest=folder/CAMPAIGN_MANIFEST
            command=[sys.executable,'-B','-X','utf8','-c',entry,'project','campaign','--manifest',str(manifest)]

            def cli(*args):
                result=subprocess.run([*command,*map(str,args)],capture_output=True,text=True,
                                      encoding='utf-8',timeout=30)
                self.assertEqual(result.returncode,0,result.stderr)
                return json.loads(result.stdout)

            receipt=cli('--output',partial)
            self.assertFalse(receipt['complete'])
            final=cli('--session',partial,'--resume-record',receipt['result_id'],'--output',completed)
            self.assertTrue(final['complete'])
            self.assertEqual(final['executed'],4)
            project,_=session.load(completed)
            self.assertEqual(project.dependencies()[final['result_id']],(receipt['result_id'],))
