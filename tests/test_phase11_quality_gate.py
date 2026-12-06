"""Protect the new qualification and publication boundary from false approval."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from check_quality_gate_11 import CRITICAL,assess_critical,assess_profiles,cumulative_upgrade_fixture,phase_eleven_version,upgrade_fixture
from qualify_usability import REQUIREMENTS,suite_requirements
from tools.github_release import validate_publication_files


class ScientificUsabilityGate(unittest.TestCase):
    def test_upgrade_channels_and_phase_gate_are_independent(self):
        self.assertTrue(phase_eleven_version('2.9.0'));self.assertFalse(phase_eleven_version('2.8.8'))
        self.assertFalse(phase_eleven_version('2.9.01'))
        self.assertEqual(upgrade_fixture('2.9.0'),'2.8.8');self.assertEqual(upgrade_fixture('2.9.2'),'2.9.1')
        self.assertEqual(cumulative_upgrade_fixture('2.8.8'),'2.8.7')
        with self.assertRaises(ValueError):upgrade_fixture('2.8.8')
        sha='a'*40
        with self.assertRaisesRegex(ValueError,'Fase 11'):
            validate_publication_files('v2.9.0',sha,'preview',[],{'commit':sha,'automated_passed':True,'phase':'10','version':'2.9.0'})

    def test_required_suites_detect_missing_and_failed_evidence(self):
        rows=[{'id':name+'.Case.test','passed':True} for suites in REQUIREMENTS.values() for name in suites]
        self.assertTrue(all(group['passed'] for group in suite_requirements({'records':rows}).values()))
        rows[0]['passed']=False
        self.assertFalse(suite_requirements({'records':rows})['fourier_and_spectral_workflows']['passed'])
        missing=[row for row in rows if not row['id'].startswith('test_plot_inspection.')]
        self.assertFalse(suite_requirements({'records':missing})['visualization']['passed'])

    def test_critical_coverage_keeps_platform_paths_and_actual_denominators(self):
        coverage={'files':{f'signallab_pc\\{name}':{'summary':{'num_statements':100,'covered_lines':90,'num_branches':100,'covered_branches':85}} for name in CRITICAL}}
        self.assertTrue(all(row['state']=='pass' for item in assess_critical(coverage).values() for row in item.values()))
        coverage['files']['signallab_pc\\spectral_filter_workflow.py']['summary']['covered_branches']=84
        self.assertEqual(assess_critical(coverage)['spectral_filter_workflow.py']['branches']['state'],'fail')
        coverage['files'].pop('signallab_pc\\series_algebra.py')
        self.assertEqual(assess_critical(coverage)['series_algebra.py']['lines']['state'],'missing')

    def test_profiles_are_bound_to_candidate_platform_and_repeated_observations(self):
        evidence=ROOT/'docs/engineering/phase_11/evidence'
        navigation=json.loads((evidence/'navigation-after.json').read_bytes())
        algebra=json.loads((evidence/'algebraic-desktop-baseline.json').read_bytes())
        # The two historical local profiles are from different revisions. Do
        # not certify them as a single candidate, even though they are valid measurements.
        report={'navigation':navigation,'algebra':algebra};sha=navigation['source']['commit']
        result=assess_profiles(report,sha,'windows-2022')
        self.assertTrue(result['repeated_navigation_profiles']);self.assertFalse(result['repeated_algebra_profile'])
        self.assertTrue(assess_profiles(report,algebra['source'],'windows-2022')['repeated_algebra_profile'])
        self.assertFalse(assess_profiles(report,sha,'ubuntu-22.04')['repeated_navigation_profiles'])
        changed=deepcopy(report);changed['navigation']['results']['link']['trials'].pop()
        self.assertFalse(assess_profiles(changed,sha,'windows-2022')['repeated_navigation_profiles'])
