from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from signallab_pc import session
from signallab_pc.dft_application import DFTRequest, calculate_dft, store_dft
from signallab_pc.execution import ExecutionContext
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.project_cli import main


class ProjectCatalogTests(unittest.TestCase):
    def setUp(self):
        self.project=Project()
        self.signal=Signal([1,2,3],origin=-1,metadata={'amplitude_units':'V','sample_rate_hz':40.})
        self.source=self.project.add(self.signal)
        self.system=self.project.add(Transfer([1,2],[1],sample_period_s=.025),title='Filtro')
        _,self.spectrum=store_dft(self.project,calculate_dft(DFTRequest(self.signal)),source_id=self.source)

    def test_organization_survives_both_formats_and_keeps_verified_results(self):
        check=ExecutionContext().checkpoint
        content=self.project.record_digest(self.source,check)
        self.project.organize(self.source,title='Registro de tensión',group='Adquisición',
                              description='Sensor A\r\nTiempo inicial conocido.',tags=['Fase','fase','Tensión'],archived=True)
        self.assertEqual(self.project.record_digest(self.source,check),content)
        self.assertEqual(self.project.dependencies()[self.spectrum],(self.source,))
        self.assertNotIn(self.source,[record['id'] for record in self.project.headers(include_archived=False)])
        with TemporaryDirectory() as folder:
            for suffix in ('.json','.slproj'):
                path=Path(folder)/('project'+suffix)
                session.save(path,self.project,session.empty_workspace())
                restored,_=session.load(path)
                self.assertEqual(restored.headers()[0]['organization'],
                                 {'group':'Adquisición','description':'Sensor A\nTiempo inicial conocido.',
                                  'tags':['Fase','Tensión'],'archived':True})
                self.assertEqual(restored.headers()[0]['title'],'Registro de tensión')
                self.assertEqual(restored.get(self.system).sample_period_s,.025)
                self.assertEqual(restored.record_digest(self.source,check),content)
                self.assertEqual(restored.dependencies()[self.spectrum],(self.source,))
        self.project.organize(self.source,archived=False)
        self.assertEqual(len(self.project.headers(include_archived=False)),3)

    def test_removal_checks_parents_payload_links_and_workspace_before_deleting(self):
        alias=self.project.add({'calculated_data':{'source':{'record':self.system}}},title='Vínculo heredado')
        before=self.project.headers()
        cases=((self.source,session.empty_workspace(),'depende'),
               (self.system,session.empty_workspace(),'Vínculo heredado'),
               (self.spectrum,{'cas':{'entries':[{'result_id':self.spectrum}]}},'escritorio'),
               (alias,{'tools':[{'inputs':{'expression_context':{'references':{'_system_source':alias}}}}]},'escritorio'))
        for key,state,message in cases:
            with self.subTest(message=message),self.assertRaisesRegex(ValueError,message):
                self.project.remove_unreferenced(key,workspace=state)
        self.assertEqual(self.project.headers(),before)
        stop=Event()
        stop.set()
        with self.assertRaises(OperationCancelled):
            self.project.remove_unreferenced(alias,workspace=session.empty_workspace(),
                                             checkpoint=ExecutionContext(cancel=stop).checkpoint)
        self.project.remove_unreferenced(alias,workspace=session.empty_workspace())
        self.project.remove_unreferenced(self.system,workspace=session.empty_workspace())
        self.assertEqual([record['id'] for record in self.project.headers()],[self.source,self.spectrum])

    def test_invalid_edit_preserves_previous_name_and_metadata(self):
        self.project.organize(self.source,tags=['a'])
        before=self.project.document()
        with self.assertRaisesRegex(ValueError,'estado de archivo'):
            self.project.organize(self.source,title='Nuevo título',archived='true')
        self.assertEqual(self.project.document(),before)
        invalid=self.project.document()
        invalid['records'][0]['organization']['group']='a'*81
        with self.assertRaisesRegex(ValueError,'grupo'):
            Project.from_document(invalid)
        unknown=self.project.document()
        unknown['records'][0]['organization']['status']='measured'
        with self.assertRaisesRegex(ValueError,'campos desconocidos'):
            Project.from_document(unknown)
        self.assertEqual(self.project.document(),before)

    def test_result_status_uses_engine_evidence(self):
        from signallab_pc.monte_carlo_bootstrap import bootstrap_record

        estimate=bootstrap_record(self.signal,replicas=16,seed=37)
        documents=[
            ({'cas_answer':{'result_status':'exact'}},'exact'),
            ({'cas_answer':{'result_status':'conditioned','result_qualifiers':['approximate']}},'conditioned'),
            ({'kind':'numerical-transform','result':{'converged':{'dtype':'bool','values':[True,False]}}},'incomplete'),
            ({'request':{},'result':{'convergence_empty':True}},'undefined'),
            ({'energy':2.,'average_power':1.,'rms':1.,'sample_count':2},'measured'),
            (estimate,'estimated'),
            ({'report':'OK'},'unknown'),
        ]
        for document,status in documents:
            with self.subTest(status=status):
                key=self.project.add(document)
                self.assertEqual(self.project.describe(key)['status'],status)

    def test_cli_search_and_cleanup_save_a_new_session(self):
        with TemporaryDirectory() as folder:
            original,organized,clean,edit=(Path(folder)/name for name in
                                           ('original.slproj','organized.slproj','clean.slproj','edit.json'))
            session.save(original,self.project,session.empty_workspace())
            before=original.read_bytes()
            edit.write_text(json.dumps({'group':'Diseño','tags':['vía directa'],'archived':True}),encoding='utf-8')

            def invoke(*arguments,expected=0):
                output,error=StringIO(),StringIO()
                with redirect_stdout(output),redirect_stderr(error):
                    code=main(list(map(str,arguments)))
                self.assertEqual(code,expected,error.getvalue())
                return json.loads(output.getvalue()) if code==0 else error.getvalue()

            invoke('organize','--session',original,'--record',self.system,'--changes',edit,'--output',organized)
            rows=invoke('inspect','--session',organized,'--query','VIA directa')['records']
            self.assertEqual([row['id'] for row in rows],[self.system])
            self.assertEqual(invoke('inspect','--session',organized,'--group','Diseño','--active-only')['records'],[])
            message=invoke('remove','--session',organized,'--record',self.source,'--output',clean,expected=1)
            self.assertIn('depende',message)
            self.assertFalse(clean.exists())
            invoke('remove','--session',organized,'--record',self.system,'--output',clean)
            restored,_=session.load(clean)
            self.assertEqual([record['id'] for record in restored.headers()],[self.source,self.spectrum])
            self.assertEqual(original.read_bytes(),before)

    def test_catalog_distinguishes_nonconvergent_root_and_valid_zero_integral(self):
        from signallab_pc.numerical_application import NumericalRequest, run_numerical, store_numerical

        root = run_numerical(NumericalRequest('root','brent',('x^2+1',),(('interval',(-1,1)),)))
        self.assertFalse(root.result.converged)
        self.assertEqual(root.result.reason,'no-sign-change')
        integral = run_numerical(NumericalRequest('integrate','gauss',('x',),(('bounds',((-1,1),)),('size',8))))
        self.assertAlmostEqual(abs(integral.result.value),0,delta=2e-16)
        self.assertEqual(self.project.describe(store_numerical(self.project,root))['status'],'incomplete')
        self.assertEqual(self.project.describe(store_numerical(self.project,integral))['status'],'approximate')
