"""Verify how the Phase 12 gate consumes documented evidence and earlier controls."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from check_documentation_links import audit
from check_quality_gate_11 import cumulative_upgrade_fixture
from check_quality_gate_12 import REVIEWS, evaluate, verify_reviews
from phase12_milestone import coverage_eligible


CANDIDATE = 'a'*40
RC = '3.0.0-rc.1'


def rc_coverage():
    return dict(commit=CANDIDATE,passed=False,same_suite=True,same_source_snapshot=True,
                same_file_denominators=True,platforms={
                    runner:{'suite_tests':10,'global':{'lines':dict(covered=90000,total=100000),
                                                       'branches':dict(covered=84000,total=100000)}}
                    for runner in ('windows-2022','ubuntu-22.04')})


class Phase12QualityGate(unittest.TestCase):
    def test_source_preflight_selects_the_pinned_interpreter_before_catalog_imports(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root/'.github/workflows/mathematics.yml').read_text(encoding='utf-8')
        preflight = workflow.split('  phase-05-source:', 1)[1].split('  engineering-baseline:', 1)[0]
        self.assertLess(preflight.index('actions/setup-python@'), preflight.index('Validate the selected Preview source'))
        self.assertIn("python-version-file: '.python-version'", preflight)
        self.assertLess(preflight.index('require_pinned_python()'), preflight.index('from signallab_pc.library_catalog'))

    def test_rc1_threshold_is_per_platform_exact_and_does_not_close_the_phase(self):
        report=rc_coverage()
        self.assertTrue(coverage_eligible(report,CANDIDATE,RC))
        self.assertFalse(coverage_eligible(report,CANDIDATE,'3.0.0-rc.2'))
        self.assertFalse(coverage_eligible(report,CANDIDATE,'3.0.0'))
        self.assertFalse(coverage_eligible(report,'f'*40,RC))
        for key in ('same_suite','same_source_snapshot','same_file_denominators'):
            self.assertFalse(coverage_eligible(report | {key:False},CANDIDATE,RC))
        for runner in report['platforms']:
            for covered,total in ((89999,100000),(100001,100000),(0,0),(True,1),(90000,99999)):
                inconsistent=rc_coverage()
                inconsistent['platforms'][runner]['global']['lines']=dict(covered=covered,total=total)
                inconsistent['platforms'][runner]['global']['branches']['covered']=100000
                self.assertFalse(coverage_eligible(inconsistent,CANDIDATE,RC))
            missing_lines=rc_coverage()
            del missing_lines['platforms'][runner]['global']['lines']
            self.assertFalse(coverage_eligible(missing_lines,CANDIDATE,RC))
            missing=rc_coverage()
            del missing['platforms'][runner]
            self.assertFalse(coverage_eligible(missing,CANDIDATE,RC))
    def test_rc2_requires_exact_branch_counts_on_both_platforms(self):
        version = '3.0.0-rc.2'
        report = rc_coverage()
        for platform in report['platforms'].values():
            platform['global']['branches']['covered'] = 90000
        self.assertTrue(coverage_eligible(report, CANDIDATE, version))
        self.assertFalse(coverage_eligible(report, CANDIDATE, '3.0.0-rc.3'))
        for runner in report['platforms']:
            row = report['platforms'][runner]
            for covered, total in ((89999, 100000), (90000, 99999), (True, 1), (0, 0)):
                with self.subTest(runner=runner, covered=covered, total=total):
                    row['global']['branches'] = dict(covered=covered, total=total)
                    self.assertFalse(coverage_eligible(report, CANDIDATE, version))
            del row['global']['branches']
            self.assertFalse(coverage_eligible(report, CANDIDATE, version))
            row['global']['branches'] = dict(covered=90000, total=100000)
            row['global']['lines']['covered'] = 89999
            self.assertFalse(coverage_eligible(report, CANDIDATE, version))
            row['global']['lines']['covered'] = 90000

    def test_review_evidence_is_bound_to_the_release_and_its_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            evidence = root/'report.md'
            evidence.write_text('Review findings',encoding='utf-8')
            proof = {'path':evidence.name,'sha256':sha256(evidence.read_bytes()).hexdigest()}
            report = root/'phase12-reviews.json'
            document = dict(schema=1,commit=CANDIDATE,version=RC,
                            checks={name:dict(passed=True,evidence=[proof]) for name in REVIEWS})
            report.write_text(json.dumps(document),encoding='utf-8')
            self.assertTrue(all(row['passed'] for row in verify_reviews(report,CANDIDATE,RC).values()))
            self.assertFalse(any(row['passed'] for row in verify_reviews(report,CANDIDATE,'3.0.0-rc.2').values()))
            evidence.write_text('Changed findings',encoding='utf-8')
            results = verify_reviews(report,CANDIDATE,RC)
            self.assertIn('huella',results['security']['detail'])
            self.assertFalse(results['library']['passed'])

    def test_new_releases_require_exact_global_line_coverage_on_both_systems(self):
        report = rc_coverage()
        for row in report['platforms'].values():
            row['global']['lines']['covered'] = 95000
        for version in ('3.0.0-rc.3', '3.0.0', '3.0.1', '4.1.2-rc.3', '4.1.2'):
            self.assertTrue(coverage_eligible(report, CANDIDATE, version))
            for row in report['platforms'].values():
                row['global']['lines']['covered'] = 94999
                self.assertFalse(coverage_eligible(report, CANDIDATE, version))
                row['global']['lines']['covered'] = 95000
            self.assertFalse(coverage_eligible(report | {'same_suite':False}, CANDIDATE, version))

    def test_incomplete_candidate_keeps_no_go_and_checks_the_upgrade_path(self):
        self.assertEqual(cumulative_upgrade_fixture('3.0.0'), '3.0.0-rc.3')
        self.assertEqual(cumulative_upgrade_fixture('3.0.1'), '3.0.0')
        self.assertEqual(cumulative_upgrade_fixture('3.1.0-rc.1'), '3.0.1')
        self.assertEqual(cumulative_upgrade_fixture('3.1.0-rc.2'), '3.1.0-rc.1')
        self.assertEqual(cumulative_upgrade_fixture(RC),'2.9.10')
        self.assertEqual(cumulative_upgrade_fixture('3.0.0-rc.10'),'3.0.0-rc.9')
        with TemporaryDirectory() as folder:
            result = evaluate(Path(folder),CANDIDATE,RC)
        self.assertFalse(result['technical_passed'])
        self.assertFalse(result['automated_passed'])
        self.assertFalse(result['checks']['cumulative'])
        self.assertEqual(result['coverage']['ambiguous_or_missing_baselines'],{'windows-2022':0,'ubuntu-22.04':0})
        self.assertFalse(any(row['passed'] for row in result['reviews'].values()))

    def test_technical_qualification_cannot_replace_review_or_preceding_controls(self):
        inherited = dict(automated_passed=True,same_suite_on_both_platforms=True,
                         physical_qualification='pending',platforms={},combined_native_coverage={})
        reviews = {name:{'passed':True} for name in REVIEWS}
        with (patch('check_quality_gate_12.evaluate_cumulative',return_value=inherited) as previous,
              patch('check_quality_gate_12.coverage_evidence',return_value=rc_coverage()),
              patch('check_quality_gate_12.audit_links',return_value={'passed':True}),
              patch('check_quality_gate_12.verify_reviews',return_value=reviews) as check):
            self.assertTrue(evaluate(Path('.'),CANDIDATE,RC)['automated_passed'])
            previous.assert_called_once_with(Path('.'),CANDIDATE,RC)
            check.return_value = reviews | {'persistence':{'passed':False}}
            pending = evaluate(Path('.'),CANDIDATE,RC)
            self.assertTrue(pending['technical_passed'])
            self.assertFalse(pending['automated_passed'])
            previous.return_value = inherited | {'automated_passed':False}
            check.return_value = reviews
            self.assertFalse(evaluate(Path('.'),CANDIDATE,RC)['automated_passed'])

    def test_documentation_resolves_the_workspace_before_checking_containment(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            root = base/'project'
            root.mkdir()
            (root/'docs').mkdir()
            (root/'README.md').write_text('[Guía](docs/guide.md)\n[Fuera](../other.md)\n', encoding='utf-8')
            (root/'docs'/'guide.md').write_text('# Guía\n', encoding='utf-8')
            (base/'other.md').write_text('# Otro\n', encoding='utf-8')
            result = audit(root/'docs'/'..')
            self.assertEqual(result['local_links'], 2)
            self.assertEqual(result['problems'], [dict(file='README.md', line=2,
                target='../other.md', reason='ruta ausente o fuera del repositorio')])

    def test_readme_links_detect_missing_anchors_and_skip_examples_in_code(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manual = root/'A guide.md'
            manual.write_text('## Cálculo de raíz\n',encoding='utf-8')
            readme = root/'README.md'
            readme.write_text('[Guía](<A guide.md#cálculo-de-raíz>)\n'
                              '```text\n[Ejemplo](falso.md)\n```\n'
                              '[Sección](A%20guide.md#otra)\n',encoding='utf-8')
            result = audit(root)
            self.assertEqual(result['local_links'],2)
            self.assertFalse(result['passed'])
            self.assertEqual(result['problems'],[dict(file='README.md',line=5,
                                                       target='A%20guide.md#otra',reason='ancla ausente')])
