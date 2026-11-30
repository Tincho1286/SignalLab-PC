from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc import session
from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.operation_provenance import encoded_digest
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc.state_application import StateRequest, run_state, store_state
from signallab_pc.state_space import StateModel


class StateApplicationTests(unittest.TestCase):
    def test_validation_and_atomic_publication(self):
        model = StateModel([[-1]], [[1]], [[2]], [[0]])
        cancel = Event()

        class CancellableProject(Project):
            cancel_publication = False

            @contextmanager
            def stage_records(self, *, before_commit):
                with super().stage_records(before_commit=before_commit) as staged:
                    yield staged
                    if self.cancel_publication:
                        cancel.set()

        project = CancellableProject()
        parent = project.add(model)
        request = StateRequest('analysis')
        execution = run_state(model, request)
        with self.assertRaises(ResourceLimitError):
            run_state(model, request, context=ExecutionContext(max_work_bytes=1))
        before = project.records()
        project.cancel_publication = True
        with self.assertRaises(OperationCancelled):
            store_state(project, execution, source_parent=parent, context=ExecutionContext(cancel=cancel))
        self.assertEqual(project.records(), before)
        project.cancel_publication = False
        execution.result['stabilizable'] = False
        with self.assertRaisesRegex(ValueError, 'cambió'):
            store_state(project, execution, model_id=parent)
        self.assertEqual(project.records(), before)
        receipt = store_state(project, run_state(model, request), model_id=parent)
        self.assertTrue(project.get(receipt['result_id'])['analysis']['stabilizable'])

    def test_cli_foh_preserves_the_session_and_agrees_with_the_api_without_qt(self):
        model = StateModel([[0]], [[2j]], [[3]], [[.25]], name='Integrador')
        original = Project()
        model_id = original.add(model)
        request = StateRequest('discretize', .125, 'foh')
        expected = run_state(model, request)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, 'historical.json')
            request_file = Path(folder, 'request.json')
            output = Path(folder, 'output.json')
            session.save(source, original, session.empty_workspace())
            request_file.write_text(json.dumps(request.document()), encoding='utf-8')
            program = (
                "import sys; from signallab_pc.__main__ import main; result = main(sys.argv[1:]); "
                "assert not any(k.startswith(('PySide6', 'PyQt')) for k in sys.modules); "
                "raise SystemExit(result)"
            )
            cli = subprocess.run(
                [sys.executable, '-B', '-X', 'utf8', '-c', program, 'state', '--session', str(source),
                 '--record', model_id, '--request', str(request_file), '--output', str(output)],
                capture_output=True, text=True, encoding='utf-8', timeout=30,
            )
            self.assertEqual(cli.returncode, 0, cli.stderr)
            receipt = json.loads(cli.stdout)
            reopened, _ = session.load(output)
            result = reopened.get(receipt['result_id'])
            self.assertEqual(result.dt, .125)
            assert_allclose(result.B, [[.25j]])
            assert_allclose(result.D, [[.25 + .375j]])
            self.assertEqual(receipt['model_id'], model_id)
            self.assertEqual(reopened.get(receipt['report_id'])['result_sha256'], expected.result_sha256)
            self.assertEqual(len(original.records()), 1)

    def test_request_schema_distinguishes_missing_settings_from_invalid_settings(self):
        for document in ({}, {'schema': True, 'operation': 'analysis'},
                         {'schema': 1, 'operation': 'analysis', 'period_s': None},
                         {'schema': 1, 'operation': 'discretize', 'period_s': np.inf, 'method': 'foh'}):
            with self.subTest(document=document), self.assertRaises(ValueError):
                StateRequest.from_document(document)

    def test_lqr_publication_links_the_regulator_and_preserves_the_cost_request(self):
        model = StateModel([[0]], [[1]], [[1]], [[0]], .25)
        project = Project()
        parent = project.add(model)
        request = StateRequest('lqr', q=[[1]], r=[[1]])
        self.assertEqual(StateRequest.from_document(request.document()), request)
        execution = run_state(model, request)
        receipt = store_state(project, execution, model_id=parent)
        self.assertEqual(receipt['model_id'], parent)
        report = project.get(receipt['report_id'])
        self.assertEqual(report['request'], request.document())
        self.assertEqual(report['calculated_data']['result'], {'result_id': receipt['result_id']})
        self.assertLess(report['diagnostics']['riccati_residual'], 1e-10)
        self.assertEqual(project.get(receipt['result_id']).dt, .25)
        previous = receipt['report_id']
        verification = ExecutionContext().checkpoint
        child = {'report': 'Segundo resultado'}
        child_id = project.add(child, parents=[previous],
                               verification=(encoded_digest('calculation',child,verification),
                                             (encoded_digest('calculation',report,verification),), verification))
        imported = Project()
        mapping = imported.incorporate(project)
        reopened = Project.from_document(imported.document())
        report = reopened.get(mapping[receipt['report_id']])
        self.assertEqual(report['calculated_data']['result'], {'result_id': mapping[receipt['result_id']]})
        self.assertEqual(reopened.get(mapping[child_id]),child)
        before = project.records()
        execution.result.gain[0,0] += 1
        with self.assertRaisesRegex(ValueError,'cambió'):
            store_state(project, execution, model_id=parent)
        self.assertEqual(project.records(), before)


if __name__ == '__main__':
    unittest.main()
