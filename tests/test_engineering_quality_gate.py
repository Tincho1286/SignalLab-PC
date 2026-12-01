"""The audit must distinguish incomplete evidence from a passing criterion."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.check_quality_gate_02c import CANCELLATION_OPERATIONS, evidence, within_threshold
from tools.check_workflows import supervise


class QualityGateTests(unittest.TestCase):
    def test_qt_gate_requires_both_pinned_wheels_for_the_same_platform(self):
        from tools.check_quality_gate_09 import DEPENDENCY_LOCK, qualified_qt_wheels

        lock = DEPENDENCY_LOCK.read_text(encoding='utf-8')
        for platform, suffix, binaries in (
            ('windows-2022', 'win_amd64.whl', ('PySide6\\Qt6Core.dll', 'shiboken6\\Shiboken.pyd')),
            ('ubuntu-22.04', 'manylinux_2_34_x86_64.whl',
             ('PySide6/Qt/lib/libQt6Core.so.6', 'shiboken6/Shiboken.abi3.so')),
        ):
            with self.subTest(platform=platform):
                rows = []
                for name, binary in zip(('PySide6_Essentials', 'shiboken6'), binaries, strict=True):
                    line = next(row for row in lock.splitlines() if row.startswith(name+' @ ') and suffix in row)
                    reference = line.split(' @ ', 1)[1].split(' ; ', 1)[0]
                    url, checksum = reference.split('#sha256=')
                    rows.append({'path': binary, 'sources': [{'source': 'PyPI', 'package': name,
                                                             'wheel_url': url, 'wheel_sha256': checksum}]})
                self.assertTrue(qualified_qt_wheels({'native_files': rows}, platform))
                self.assertFalse(qualified_qt_wheels({'native_files': rows[:1]}, platform))
                rows[-1]['sources'][0]['wheel_sha256'] = '0'*64
                self.assertFalse(qualified_qt_wheels({'native_files': rows}, platform))

    def test_missing_platform_artifacts_and_inconsistent_candidate_are_distinct(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            absent = evidence([folder], 'target', 'Windows')
            self.assertEqual(absent['checks']['clean_revision'], 'missing')
            self.assertEqual(absent['coverage']['lines']['state'], 'missing')
            (folder/'baseline.json').write_text(json.dumps({
                'commit': 'target', 'commit_after': 'previous',
                'os': 'Windows runner', 'stages': {'static': 0},
            }), encoding='utf-8')
            result = evidence([folder], 'target', 'Windows')
            self.assertEqual(result['checks']['clean_revision'], 'fail')
            self.assertEqual(result['checks']['static'], 'pass')
            self.assertEqual(result['checks']['portable'], 'missing')
            self.assertEqual(result['components']['project_archive.py']['branches']['state'], 'missing')

    def test_threshold_uses_exact_counts_instead_of_rounded_display(self):
        row = dict(num_statements=20001, covered_lines=17000, num_branches=4, covered_branches=3)
        measured = within_threshold(row, 85, 75)
        self.assertEqual(measured['lines']['state'], 'fail')
        self.assertEqual(measured['lines']['additional_required'], 1)
        self.assertEqual(measured['branches']['state'], 'pass')
        self.assertEqual(within_threshold(dict(row, covered_lines=20002), 85, None)['lines']['state'], 'fail')

    def test_cancellation_evidence_rejects_a_changed_output_and_missing_operation(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            report = folder/'core-performance.json'
            cases = [dict(operation=name, status='cancelled', files_preserved=True)
                     for name in sorted(CANCELLATION_OPERATIONS)]
            cases += [dict(row, samples=1048576) for row in cases[:8]]

            def verdict():
                report.write_text(json.dumps({'cancellation': cases, 'symbolic_cancellation': {'ms': 50}}),
                                  encoding='utf-8')
                return evidence([folder], 'target', 'Windows')['checks']['cancellation_profiles']

            self.assertEqual(verdict(), 'pass')
            cases[0]['files_preserved'] = False
            self.assertEqual(verdict(), 'fail')
            cases[0]['files_preserved'] = True
            for row in cases:
                if row['operation'] == 'mat_hdf5':
                    row['operation'] = 'mat_classic'
            self.assertEqual(verdict(), 'fail')


class WorkflowSupervisorTests(unittest.TestCase):
    def test_watchdog_reports_a_stalled_worker_and_lets_a_completed_worker_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            progress = Path(directory)/'progress.txt'
            options = ({'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP}
                       if sys.platform == 'win32' else {'start_new_session': True})
            with subprocess.Popen([sys.executable, '-c', 'pass'], **options) as process:
                self.assertEqual(supervise(process, progress, budget=60, idle_limit=30), (0, None))
            with subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], **options) as process:
                code, reason = supervise(process, progress, budget=60, idle_limit=1)
                self.assertEqual(code, 1)
                self.assertIn('made no progress', reason)
                self.assertIsNotNone(process.poll())
