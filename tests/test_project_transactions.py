"""Regression tests for transaction boundaries, persisted links and inherited clocks."""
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
