"""Interrupted workers must not turn partial coverage into a passing run."""

import json
from contextlib import closing
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import check_engineering_baseline as baseline


class BaselineIntegrity(unittest.TestCase):
    def test_lost_exception_arc_stops_before_running_the_suite(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)/'reports'
            with (patch.object(baseline,'require_pinned_python'),
                  patch.object(baseline,'clean_revision',return_value='a'*40),
                  patch.object(baseline,'run_stage',side_effect=[0,1]) as stages,
                  patch.object(baseline,'distributions',return_value=[]),
                  patch('builtins.print')):
                self.assertEqual(baseline.run(root,keep_going=True),1)
            self.assertEqual([call.args[1] for call in stages.call_args_list],['static','branch-calibration'])
            report=json.loads((root/'baseline.json').read_bytes())
            self.assertFalse(report['passed'])
            self.assertEqual(report['stages']['branch_calibration'],1)
            self.assertIsNone(report['coverage'])

    def test_arc_metadata_distinguishes_an_idle_worker_from_a_line_only_run(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name, arcs in (('idle','1'), ('lines','0'), ('unfinished',None)):
                with closing(sqlite3.connect(root/('.coverage.'+name))) as db:
                    db.execute('CREATE TABLE meta(key TEXT, value TEXT)')
                    if arcs is not None:
                        db.execute("INSERT INTO meta VALUES ('has_arcs',?)", (arcs,))
                    db.commit()
            invalid = baseline.invalid_databases(root.glob('.coverage.*'))
            self.assertEqual(set(invalid), {'.coverage.lines', '.coverage.unfinished'})

    def test_partial_or_missing_worker_data_rejects_the_run_and_keeps_originals(self):
        for fragments in ({}, {'.coverage.empty': b'', '.coverage.partial': b'broken'}):
            with self.subTest(files=list(fragments)), TemporaryDirectory() as folder:
                root = Path(folder)/'reports'
                def simulate(output, name, env, *args):
                    self.assertIn(name, ('static', 'branch-calibration', 'integral'))
                    self.assertEqual(env['COVERAGE_CORE'],'ctrace')
                    if name == 'integral':
                        for file, content in fragments.items():
                            (output/file).write_bytes(content)
                    return 0

                with (patch.object(baseline, 'require_pinned_python'),
                      patch.object(baseline, 'clean_revision', return_value='a'*40),
                      patch.object(baseline, 'run_stage', side_effect=simulate),
                      patch.object(baseline, 'distributions', return_value=[]),
                      patch('builtins.print')):
                    self.assertEqual(baseline.run(root, keep_going=True), 1)
                report = json.loads((root/'baseline.json').read_bytes())
                self.assertFalse(report['passed'])
                self.assertIsNone(report['coverage'])
                self.assertEqual(report['stages']['coverage_validation'], 1)
                self.assertEqual(set(report['coverage_parts']['invalid_files']), set(fragments))
                self.assertEqual({p.name:p.read_bytes() for p in root.glob('.coverage.*')}, fragments)
