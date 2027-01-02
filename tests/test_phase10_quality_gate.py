"""Keep historical controls and verify the actual experimental evidence."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools.github_release import validate_publication_files


ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from check_quality_gate_10 import (CRITICAL, assess_coverage, assess_demonstrators, assess_performance,
                                   dependency_review, qualified_wavelet_wheels, upgrade_fixture)
from qualify_experimental import REQUIREMENTS, suite_requirements


class PhaseTenGateTests(TestCase):
    def setUp(self):
        evidence=ROOT/'docs/engineering/phase_10/evidence'
        self.science=json.loads((evidence/'windows-local-demonstrators.json').read_bytes())
        self.performance=json.loads((evidence/'windows-local-stream-performance.json').read_bytes())

    def test_numerical_measurements_and_physical_limits_are_independently_verified(self):
        self.assertTrue(all(assess_demonstrators(self.science,'windows-2022').values()))
        self.assertFalse(assess_demonstrators(self.science,'ubuntu-22.04')['experimental_demonstrator_identity'])
        for case,field,changed,check in (
                ('A','max_sample_error',1.,'A_virtual_acquisition'),
                ('E','dwt_reconstruction_max_error',1.,'E_reconstruction'),
                ('F','external_error_at_reader_precision',1.,'F_sigmf_interoperability'),
                ('G','bit_errors',0,'G_communications'),
                ('H','residual_rms',float('nan'),'H_model_vs_record'),
                ('L','headless',False,'L_project_reproducibility')):
            modified=deepcopy(self.science)
            modified['demonstrators'][case][field]=changed
            self.assertFalse(assess_demonstrators(modified,'windows-2022')[check])
        self.science['hardware']['automated_rf_emissions']=True
        self.assertFalse(assess_demonstrators(self.science,'windows-2022')['K_physical_not_claimed'])

    def test_profile_gate_rejects_missing_rates_lost_samples_and_unfounded_realtime_claims(self):
        self.assertTrue(all(assess_performance(self.performance,'windows-2022','2.8.0').values()))
        study=deepcopy(self.performance)
        study['profiles'].pop()
        self.assertFalse(assess_performance(study,'windows-2022','2.8.0')['J_six_rates_three_modes'])
        for field,value in (('known_lost_samples',1),('sustained_realtime_proven',True),
                            ('throughput_samples_per_s',2.),('peak_rss_bytes',2**31)):
            study=deepcopy(self.performance)
            study['profiles'][0][field]=value
            self.assertFalse(assess_performance(study,'windows-2022','2.8.0')['J_six_rates_three_modes'])
        study=deepcopy(self.performance)
        study['recovery']['previous_archive_unchanged']=False
        self.assertFalse(assess_performance(study,'windows-2022','2.8.0')['J_loss_cancel_recovery'])
        study=deepcopy(self.performance)
        study['long_profile']['received_samples']=1024
        self.assertFalse(assess_performance(study,'windows-2022','2.8.0')['J_long_profile'])

    def test_live_radio_view_is_required_and_all_rendering_measurements_are_checked(self):
        study=deepcopy(self.performance)
        check='J_offscreen_rendering'
        self.assertTrue(assess_performance(study,'windows-2022','2.8.5')[check])
        self.assertFalse(assess_performance(study,'windows-2022','2.8.6')[check])
        views=study['rendering']['views']
        views['radio']=deepcopy(views['fft'])
        self.assertTrue(assess_performance(study,'windows-2022','2.8.6')[check])
        views['radio']['max_ms']=2001
        self.assertFalse(assess_performance(study,'windows-2022','2.8.6')[check])
        views['radio']=deepcopy(views['fft'])
        views['future']=dict(views['fft'],count=11)
        self.assertFalse(assess_performance(study,'windows-2022','2.8.6')[check])
        views['future']=deepcopy(views['fft'])
        self.assertTrue(assess_performance(study,'windows-2022','2.8.6')[check])
        del views['iq']
        self.assertFalse(assess_performance(study,'windows-2022','2.8.6')[check])

    def test_all_required_test_suites_and_critical_modules_are_mandatory(self):
        records=[{'id':suite+'.Case.test_oracle','passed':True} for suites in REQUIREMENTS.values() for suite in suites]
        self.assertTrue(all(row['passed'] for row in suite_requirements({'records':records}).values()))
        records[0]['passed']=False
        self.assertFalse(suite_requirements({'records':records})['contracts']['passed'])
        summary={'num_statements':100,'covered_lines':90,'num_branches':100,'covered_branches':85}
        coverage={'totals':summary,'files':{'signallab_pc/'+name:{'summary':summary} for name in CRITICAL}}
        self.assertTrue(all(assess_coverage(coverage,'windows-2022')['checks'].values()))
        coverage['files'].pop('signallab_pc/assets/native_soapy.py')
        self.assertFalse(assess_coverage(coverage,'windows-2022')['checks']['phase_10_critical_coverage'])
        self.assertFalse(assess_coverage({'totals':{'num_statements':100,'covered_lines':84}},'windows-2022')['checks']['phase_10_global_coverage'])

    def test_wavelet_native_members_require_the_locked_wheel_origins(self):
        lock=ROOT/'requirements-lock.txt'
        for platform,suffix in (('windows-2022','win_amd64.whl'),('ubuntu-22.04','manylinux_2_28_x86_64.whl')):
            references=[line.partition(' @ ')[2].partition(' ; ')[0] for line in lock.read_text(encoding='utf-8').splitlines()
                        if line.startswith('PyWavelets @ ') and suffix in line]
            reference,=references
            url,checksum=reference.split('#sha256=')
            members=[{'path':f'pywt/_extensions/{module}.pyd',
                      'sources':[{'package':'PyWavelets','version':'1.10.0','source':'PyPI','wheel_url':url,'wheel_sha256':checksum}]}
                     for module in ('_pywt','_dwt','_cwt','_swt')]
            self.assertTrue(qualified_wavelet_wheels({'native_files':members},platform))
            members[0]['sources'][0]['wheel_sha256']='0'*64
            self.assertFalse(qualified_wavelet_wheels({'native_files':members},platform))

    def test_dependency_review_requires_each_locked_distribution_and_no_unaddressed_advisory(self):
        from check_quality_gate_10 import SECURITY_EVIDENCE
        source=SECURITY_EVIDENCE
        report=json.loads(source.read_bytes())
        self.assertTrue(dependency_review(report))
        missing=deepcopy(report)
        missing['results'].pop()
        self.assertFalse(dependency_review(missing))
        report['results'][0]['advisories']=[{'id':'unresolved'}]
        self.assertFalse(dependency_review(report))

    def test_preview_predecessor_and_publisher_require_the_phase_ten_gate(self):
        self.assertEqual(upgrade_fixture('2.8.0'),'2.7.4')
        self.assertEqual(upgrade_fixture('2.8.1'),'2.8.0')
        with self.assertRaises(ValueError):upgrade_fixture('2.7.4')
        with self.assertRaisesRegex(ValueError,'Fase 10'):
            validate_publication_files('v2.8.0','a'*40,'preview',[],
                                       {'commit':'a'*40,'automated_passed':True,'phase':'09','version':'2.8.0'})

    def test_incomplete_cumulative_candidate_writes_a_failed_gate(self):
        with TemporaryDirectory() as root:
            folder=Path(root)
            result=subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'tools/check_quality_gate_10.py'),
                                   '--input',str(folder),'--output',str(folder/'report'),'--candidate','a'*40,'--version','2.8.0'],
                                   cwd=ROOT,capture_output=True,encoding='utf-8',timeout=20)
            self.assertEqual(result.returncode,1,result.stderr)
            gate=json.loads((folder/'report/quality-gate-10.json').read_bytes())
            self.assertFalse(gate['automated_passed'])
            self.assertFalse(gate['platforms']['windows-2022']['checks']['experimental_same_integral_candidate'])
