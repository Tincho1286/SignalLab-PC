"""Test the Phase 12 evidence contract without changing production coverage."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from check_phase12_coverage import evaluate, verdict
from function_probe.function_inventory import inventory


CANDIDATE = '6'*40


def write_evidence(folder, platform, definitions, *, test_id='test_contract', include=True):
    def save(name, value):
        path = folder/name
        path.write_text(json.dumps(value), encoding='utf-8')
        return sha256(path.read_bytes()).hexdigest()

    folder.mkdir()
    coverage = dict(covered_lines=3,num_statements=3,covered_branches=2,num_branches=2)
    function_totals = dict(covered=len(definitions),total=len(definitions))
    coverage_files = {'signallab_pc/source.py': {'summary': coverage}} if include else {}
    hashes = {
        'integral-checks.json': save('integral-checks.json', dict(
            passed=True, complete_discovery_coverage=True, source_unchanged=True, skipped=0,
            tests=1, records=[{'id':test_id,'passed':True}], source_snapshot={'application':'fixture'})),
        'coverage.json': save('coverage.json', dict(totals=coverage,files=coverage_files)),
        'function-coverage.json': save('function-coverage.json', dict(
            schema=1, commit=CANDIDATE, python='3.14.10', totals=function_totals,
            files={'source.py': dict(missing=[],**function_totals)})),
    }
    save('baseline.json',dict(commit=CANDIDATE,commit_after=CANDIDATE,os=platform,
                             passed=True,python='3.14.10',coverage={'total':coverage},
                             functions=function_totals,artifact_sha256=hashes))


class Phase12CoverageGate(unittest.TestCase):
    def test_threshold_uses_counts_before_rounding(self):
        self.assertEqual(verdict(9899,10000)['state'],'fail')
        self.assertEqual(verdict(99,100)['state'],'pass')
        self.assertEqual(verdict(0,0)['state'],'not_applicable')

    def test_gate_rejects_distinct_suites_missing_sources_and_tampering(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            package = root/'signallab_pc'
            package.mkdir()
            (package/'source.py').write_text('def impulse(index):\n    return index == 0\n',encoding='utf-8')
            definitions = inventory(package)['source.py']
            windows, linux = root/'windows',root/'linux'
            write_evidence(windows,'Windows fixture',definitions)
            write_evidence(linux,'Linux fixture',definitions)
            with patch('check_phase12_coverage.ROOT',root), patch('check_phase12_coverage.CRITICAL',{'source.py'}):
                folders = {'windows-2022':windows,'ubuntu-22.04':linux}
                self.assertTrue(evaluate(CANDIDATE,folders)['passed'])

                altered = root/'different-suite'
                write_evidence(altered,'Linux fixture',definitions,test_id='test_other')
                result = evaluate(CANDIDATE,folders | {'ubuntu-22.04':altered})
                self.assertTrue(result['platforms']['ubuntu-22.04']['passed'])
                self.assertFalse(result['same_suite'])
                self.assertFalse(result['passed'])

                incomplete = root/'omitted-source'
                write_evidence(incomplete,'Linux fixture',definitions,include=False)
                result = evaluate(CANDIDATE,folders | {'ubuntu-22.04':incomplete})
                self.assertIn('Archivos sin líneas/ramas: source.py',result['platforms']['ubuntu-22.04']['error'])
                self.assertFalse(result['passed'])

                with (linux/'function-coverage.json').open('a',encoding='utf-8') as stream:
                    stream.write('\n')
                result = evaluate(CANDIDATE,folders)
                self.assertIn('huella de function-coverage.json',result['platforms']['ubuntu-22.04']['error'])
                self.assertFalse(result['passed'])
