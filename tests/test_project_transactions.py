"""Regression tests for transaction boundaries, persisted links and inherited clocks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from signallab_pc import session
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.operation_provenance import encoded_digest
from signallab_pc.project import Project
from signallab_pc.state_space import StateModel


def ready():
    pass


class CatalogTransactions(unittest.TestCase):
    def setUp(self):
        self.live = Project()
        self.source = self.live.add(Signal([1, 2, 3]), title='Entrada')
        self.live.mark_saved(self.live.revision)

    def reopened(self):
        for extension in ('.json', '.slproj'):
            with TemporaryDirectory() as folder:
                path = Path(folder) / ('registro' + extension)
                session.save(path, self.live, session.empty_workspace())
                project, _ = session.load(path)
                self.assertEqual(project.document(), self.live.document())
                yield project

    def test_import_cannot_resolve_dangling_links_against_the_open_project(self):
        before = self.live.document()
        revision = self.live.revision
        external = Project()
        original = external.add(Signal([98, 99]))
        external.add({'calculated_data':{'channels':[{'record':original}]}})
        document = external.document()
        entry = document['records'][1]['data']['calculated_data']['channels']
        with TemporaryDirectory() as folder:
            path = Path(folder)/'import.json'
            for field in ('record','result_id'):
                entry[0] = {field:self.source}
                path.write_text(json.dumps(document),encoding='utf-8')
                with self.subTest(field=field):
                    with self.assertRaisesRegex(ValueError, 'referencia|Referencia'):
                        self.live.merge(path)
                    self.assertEqual(self.live.document(),before)
                    self.assertEqual(self.live.revision,revision)
                    self.assertFalse(self.live.dirty)
            entry[0] = {'record':original}
            path.write_text(json.dumps(document),encoding='utf-8')
            self.assertEqual(self.live.merge(path),2)
        _, imported, report = self.live.headers()
        target = self.live.get(report['id'])['calculated_data']['channels'][0]['record']
        self.assertEqual(target,imported['id'])
        self.assertEqual(self.live.get(target).values.tolist(),[98,99])

    def test_nested_links_are_checked_before_publication_even_inside_tuples(self):
        before = self.live.document()
        for fields in ({'operation':False}, {'title':123}, {'parents':['missing']}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.live.add({'energy':14},**fields)
        with self.assertRaises(ValueError):
            self.live.add({'calculated_data':({'record':'missing'},)})
        self.assertEqual(self.live.document(),before)
        self.assertFalse(self.live.dirty)
        child = self.live.add({'calculated_data':({'result_id':self.source},)})
        self.assertEqual(self.live.dependencies()[child],(self.source,))
        with self.assertRaises(ValueError):
            self.live.remove_unreferenced(self.source,workspace={})
        other = Project()
        ids = other.incorporate(self.live, root=child)
        self.assertEqual(other.dependencies()[ids[child]],(ids[self.source],))

    def test_historical_forward_link_is_remapped_but_combined_cycles_are_rejected(self):
        history = Project()
        first = history.add({'report':'Canales'})
        last = history.add({'report':'Detalle'})
        document = history.document()
        document['schema_version'] = 1
        a,b = document['records']
        a['data']['calculated_data'] = {'result_id':last}
        restored = Project.from_document(document)
        ids = self.live.incorporate(restored,root=first)
        self.assertEqual(self.live.dependencies()[ids[first]],(ids[last],))
        b['parents'] = [first]
        with self.assertRaisesRegex(ValueError,'circular'):
            Project.from_document(document)
        b['parents'] = []
        b['data']['calculated_data'] = {'record':first}
        with self.assertRaisesRegex(ValueError,'circular'):
            Project.from_document(document)

    def test_retained_batch_cannot_mutate_a_saved_project_or_its_revision(self):
        with self.live.stage_records(before_commit=ready) as batch:
            child = batch.add({'energy':14}, parents=[self.source])
        saved = self.live.document()
        revision = self.live.revision
        self.live.mark_saved(revision)
        batch.organize(self.source,title='Cambio fuera del proyecto')
        batch.remove_unreferenced(child,workspace={})
        batch.add({'energy':0})
        self.assertEqual(self.live.document(),saved)
        self.assertFalse(self.live.dirty)
        self.assertEqual(self.live.revision,revision)
        self.live.add({'metadata':1})
        self.assertEqual(len(batch.headers()),2)
        for project in self.reopened():
            self.assertEqual(project.get(child),{'energy':14})

    def test_corrupt_imports_never_publish_the_valid_prefix(self):
        original=self.live.document()
        source=Project()
        key=source.add(Signal([9,4]))
        source.add({'energy':97},parents=[key])
        cases=[None,{},dict(source.document(),schema_version=True),
               dict(source.document(),records={})]
        for fields in ({'id':key},{'kind':'unknown'},{'data':[]},{'operation':1},
                       {'parents':[None]},{'kind':'signal','data':{}},
                       {'verified_provenance':{'schema':1,'parents':[]}}):
            doc=source.document()
            doc['records'][-1].update(fields)
            cases.append(doc)
        with TemporaryDirectory() as folder:
            path=Path(folder)/'broken.json'
            for index,case in enumerate(cases):
                path.write_text(json.dumps(case),encoding='utf-8')
                with self.subTest(index=index):
                    with self.assertRaises(ValueError):
                        self.live.merge(path)
                    self.assertEqual(self.live.document(),original)
                    self.assertFalse(self.live.dirty)
            path=path.with_suffix('.slproj')
            session.save(path,source,session.empty_workspace())
            self.assertEqual(self.live.merge(path),2)
            self.assertEqual(self.live.get(self.live.headers()[-1]['id']),{'energy':97})

    def test_empty_transactions_and_mutated_samples_leave_revision_clean(self):
        from signallab_pc.project import decode
        revision=self.live.revision
        with self.live.stage_records(before_commit=ready) as batch:
            batch.organize(self.source,title='Entrada')
        with self.assertRaises(TypeError):
            self.live.add('unsupported')
        with self.assertRaises(ValueError):
            decode('calculation', [])
        bad=Signal([1,2])
        bad.values[1]=float('nan')
        with self.assertRaisesRegex(ValueError,'finitas'):
            self.live.add(bad)
        self.assertEqual(self.live.revision,revision)
        self.assertFalse(self.live.dirty)

    def test_channel_subset_keeps_calculation_ancestry_and_hides_source_channels(self):
        report=self.live.add({'energy':14},parents=[self.source])
        child=self.live.add(Signal([3,2,1]),parents=[report])
        self.live.add(Signal([0]),title='Otro canal')
        self.assertEqual(self.live.origin_count([child]),2)
        subset=self.live.channel_selection([child])
        self.assertEqual(subset.get(report),{'energy':14})
        parent,selected=subset.channel_headers()
        self.assertFalse(parent['view']['visible'])
        self.assertTrue(selected['view']['selected'])
        self.assertEqual(self.live.channel_headers()[0]['view'],{})
        for invalid in ([],[child,child],[report]):
            with self.assertRaises(ValueError):
                self.live.channel_selection(invalid)
        for project in self.reopened():
            self.assertEqual(project.dependencies()[child],(report,))

    def test_incomplete_measure_report_does_not_guess_a_time_variable(self):
        result={'operation':'signal_measures_expression'}
        for request, fields in ((None,{}),({'expression':'t'},{}),
                                ({'expression':'x'}, {'domain':'frequency'}),
                                ({'expression':'n','input_conditions':None},{'domain':'discrete'})):
            with self.subTest(request=request):
                record=self.live.add({'request':request,'result':{**result,**fields}})
                self.assertNotIn('input_variable',self.live.describe(record))
        for domain,variable in (('continuous','t'),('discrete','n')):
            record=self.live.add({'request':{'expression':'exp(-a*'+variable+')','input_conditions':['a>0']},
                                  'result':{**result,'domain':domain}})
            info=self.live.describe(record)
            self.assertEqual(info['input_variable'],variable)
            self.assertEqual(info['input_conditions'],('a>0',))

    def test_incomplete_simulations_cannot_supply_live_trajectory_inputs(self):
        def verified(payload,parents):
            proof=(encoded_digest('calculation',payload,ready),
                   [self.live.record_digest(p,ready) for p in parents],ready)
            return self.live.add(payload,parents=parents,verification=proof)
        for fields in ({},{'kind':'state-simulation'},
                       {'kind':'state-simulation','calculated_data':{'model':{'result_id':self.source}}}):
            with self.subTest(simulation=fields):
                simulation=self.live.add(fields,parents=[self.source])
                key=verified({'calculated_data':{'simulation':{'result_id':simulation},
                                                 'trajectories':{}}},[simulation])
                self.assertNotEqual(self.live.describe(key).get('data_kind'),'state_trajectories')
        model=self.live.add(StateModel([[.5]],[[1]],[[1]],[[0]],dt=.01))
        simulation=self.live.add({'kind':'state-simulation','calculated_data':{'model':{'result_id':model}}},
                                 parents=[model])
        key=verified({'calculated_data':{'simulation':{'result_id':simulation},
                       'trajectories':{'0:outputs':[{'result_id':model}]}}},[simulation,model])
        self.assertNotEqual(self.live.describe(key).get('data_kind'),'state_trajectories')
        from signallab_pc.state_workflow import accepts_source
        dual=self.live.add(StateModel([[.5]],[[1]],[[1],[2]],[[0],[0]],dt=.01))
        run=self.live.add({'kind':'state-simulation','calculated_data':{'model':{'result_id':dual}}},
                          parents=[dual])
        partial=verified({'calculated_data':{'simulation':{'result_id':run},
                          'trajectories':{'0:outputs':[{'result_id':dual},{'result_id':self.source}]}}},
                         [run,dual,self.source])
        info=self.live.describe(partial)
        for channel in (1,2):
            options=dict(component=0,family='outputs',channel=channel)
            self.assertEqual(accepts_source('state_trajectory',info,0,options),channel==2)

    def test_reentrant_edit_survives_and_only_the_conflicting_batch_is_discarded(self):
        def rename():
            self.live.organize(self.source,title='Nombre nuevo')
        with self.assertRaisesRegex(ValueError,'proyecto cambió'):
            with self.live.stage_records(before_commit=rename) as batch:
                batch.add({'energy':14},parents=[self.source])
        self.assertEqual([row['title'] for row in self.live.headers()],['Nombre nuevo'])
        self.assertTrue(self.live.dirty)
        with self.live.stage_records(before_commit=ready) as retry:
            key=retry.add({'energy':14},parents=[self.source])
        for project in self.reopened():
            self.assertEqual(project.dependencies()[key],(self.source,))

    def test_prepared_output_cannot_outlive_its_deleted_input(self):
        base=self.live.snapshot()
        result=base.snapshot()
        result.add({'value':1},parents=[self.source])
        with self.assertRaisesRegex(ValueError,'proyecto cambió'):
            self.live.publish_prepared(result,based_on=base,before_commit=self.delete_source)
        self.assertEqual(self.live.headers(),[])
        self.assertEqual(Project.from_document(self.live.document()).headers(),[])

    def delete_source(self):
        self.live.remove_unreferenced(self.source,workspace={})

    def test_removed_input_during_verified_add_does_not_leave_an_orphan(self):
        data={'value':42}
        verification=(encoded_digest('calculation',data,ready),
                      [self.live.record_digest(self.source,ready)],self.delete_source)
        with self.assertRaisesRegex(ValueError,'proyecto cambió'):
            self.live.add(data,parents=[self.source],verification=verification)
        self.assertEqual(self.live.headers(),[])

    def test_cancellation_and_noop_do_not_dirty_either_catalog(self):
        def stop():
            raise OperationCancelled('cancel')
        rev=self.live.revision
        with self.assertRaises(OperationCancelled):
            with self.live.stage_records(before_commit=stop) as batch:
                batch.add({'value':1})
        self.live.publish_prepared(self.live.snapshot(),based_on=self.live,before_commit=ready)
        self.live.incorporate(Project())
        self.live.set_channel_views({self.source:{}})
        self.assertFalse(self.live.dirty)
        self.assertEqual(self.live.revision,rev)
        with self.assertRaises(KeyError):
            self.live.remove_unreferenced('missing',workspace={})
        with self.assertRaisesRegex(ValueError,'borrador'):
            self.live.remove_unreferenced(self.source,workspace={self.source:{}})

    def test_prepared_legacy_links_are_dependencies_even_without_explicit_parents(self):
        base=self.live.snapshot()
        for kind in ('record','result_id'):
            prepared=base.snapshot()
            prepared.add({'calculated_data':{'entries':[{kind:self.source}]}})
            target=base.snapshot()
            target.remove_unreferenced(self.source,workspace={})
            with self.assertRaisesRegex(ValueError,'entrada del cálculo'):
                target.publish_prepared(prepared,based_on=base,before_commit=ready)
            self.assertEqual(target.headers(),[])

    def test_replaced_input_rejected_but_live_presentation_changes_survive(self):
        base=self.live.snapshot()
        prepared=base.snapshot()
        prepared.organize(self.source,title='Reemplazo')
        with self.assertRaisesRegex(ValueError,'reemplazó'):
            self.live.publish_prepared(prepared,based_on=base,before_commit=ready)
        prepared=base.snapshot()
        result=prepared.add({'value':42},parents=[self.source])
        self.live.set_channel_views({self.source:{'selected':True}})
        self.live.publish_prepared(prepared,based_on=base,before_commit=ready)
        self.assertEqual(self.live.get(result),{'value':42})
        self.assertTrue(self.live.channel_headers()[0]['view']['selected'])


class InheritedPeriod(unittest.TestCase):
    def test_legacy_transfer_cannot_use_irregular_or_boolean_rate_as_uniform(self):
        for metadata in ({'sample_rate_hz':16.,'irregular_time_grid':True,'observation_times_s':[0,.07,.12]},
                         {'sample_rate_hz':True},{'sample_rate_hz':0.},{'sample_rate_hz':'invalid'}):
            project=Project()
            source=project.add(Signal([1,2,3],metadata=metadata))
            system=project.add(Transfer([1],[1]),parents=[source])
            doc=project.document()
            del doc['records'][-1]['data']['sample_period_s']
            legacy=Project.from_document(doc)
            with self.subTest(metadata=metadata):
                self.assertIsNone(legacy.get(system).sample_period_s)
                self.assertIsNone(legacy.describe(system)['sample_period_s'])

    def test_diamond_and_mixed_clocks_respect_domain_boundaries(self):
        project=Project()
        source=project.add(Signal([1],metadata={'sample_rate_hz':10.}))
        branches=[project.add({'operation':label},parents=[source]) for label in ('a','b')]
        self.assertEqual(project.sample_period(project.add({},parents=branches)),.1)
        state=project.add(StateModel([[1]],[[1]],[[1]],[[0]],dt=.25),parents=[source])
        analog=project.add(Transfer([1],[1,1],'analog'),parents=[source])
        self.assertEqual(project.sample_period(state),.25)
        self.assertIsNone(project.sample_period(analog))
        self.assertIsNone(project.sample_period(project.add({},parents=[state,source])))
        irregular=project.add(Signal([1,2],metadata={'sample_rate_hz':10.,'irregular_time_grid':True}))
        self.assertIsNone(project.sample_period(project.add({},parents=[source,irregular])))
        explicit=project.add(Transfer([1],[1],sample_period_s=.5),parents=[irregular])
        self.assertEqual(project.sample_period(explicit),.5)
