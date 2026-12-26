"""Verify every cumulative gate and experimental contract for a 2.8.x Preview."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from check_quality_gate_02c import PLATFORMS, read, within_threshold
from check_quality_gate_09 import evaluate as evaluate_phase_nine
from qualify_experimental import suite_requirements


ROOT = Path(__file__).resolve().parents[1]
BASELINE = {'windows-2022': (90.55, 79.06), 'ubuntu-22.04': (90.52, 79.04)}
CRITICAL = (
    'experimental_signal.py', 'experimental_stream.py', 'experimental_generation.py',
    'experimental_measurements.py', 'experimental_editing.py', 'experimental_comparison.py',
    'experimental_time_frequency.py', 'experimental_wavelets.py', 'wavelet_study.py',
    'experimental_dsp.py', 'experimental_stream_analysis.py', 'experimental_workflow.py',
    'sdr_device.py', 'sdr_virtual.py', 'sdr_soapy.py', 'sdr_isolation.py',
    'sdr_acquisition.py', 'sdr_transmission.py', 'iq_encoding.py', 'sigmf_metadata.py',
    'sigmf_storage.py', 'raw_iq_application.py', 'experimental_cli.py',
    'instrument_application.py', 'instrument_scope.py', 'instrument_scpi.py',
    'instrument_virtual.py', 'instrument_visa.py', 'instrument_isolation.py',
    'driver_runtime.py', 'assets/driver_wire.py', 'assets/driver_host.py',
    'assets/native_soapy.py', 'assets/native_visa.py',
)
RATES = (1_000_000, 2_000_000, 5_000_000, 10_000_000, 20_000_000, 40_000_000)
MODES = ('transport', 'record', 'monitor')
ONE_GIB = 1024**3
DEPENDENCY_FILES = ('requirements-lock.txt', 'requirements-quality.txt', 'requirements-engineering.txt',
                    'requirements-experimental-reference.txt')
SECURITY_EVIDENCE = ROOT/'docs/engineering/phase_10/evidence/osv-pypi-2026-12-03.json'


def phase_ten_version(version):
    return isinstance(version, str) and re.fullmatch(r'2\.8\.(?:0|[1-9][0-9]*)', version) is not None


def upgrade_fixture(version):
    if not phase_ten_version(version):
        raise ValueError('Se requiere una versión Preview 2.8.x.')
    patch = int(version.rsplit('.', 1)[1])
    return f'2.8.{patch-1}' if patch else '2.7.4'


def _number(value):
    return type(value) in (int,float) and math.isfinite(value)


def _close(row, field, expected, tolerance=0.):
    value = row.get(field)
    return _number(value) and abs(value-expected) <= tolerance


def _error(row, field, bound):
    value = row.get(field)
    return _number(value) and 0 <= value <= bound


def _hash(value, length=64):
    return isinstance(value,str) and re.fullmatch(f'[0-9a-f]{{{length}}}',value) is not None


def assess_demonstrators(report, platform):
    """Check the actual independent numerical measurements, not just a passed flag."""
    studies = report.get('demonstrators', {})
    a,b,c,d,e,f,g,h,i,l = (studies.get(key,{}) for key in 'ABCDEFGHIL')
    external = f.get('reference_interoperability', {})
    hardware=report.get('hardware',{})
    return {
        'experimental_demonstrator_identity': report.get('phase')=='10' and report.get('schema')==1
        and str(report.get('platform','')).startswith(PLATFORMS[platform]) and set(studies)==set('ABCDEFGHIL')
        and report.get('pywavelets_distribution')=='1.10.0',
        'A_virtual_acquisition': _close(a,'samples',4096) and _close(a,'first_index',-17)
        and _close(a,'start_s',.125) and _close(a,'sample_rate_hz',8192) and _close(a,'peak_hz',1024)
        and _close(a,'power',.25,1e-13) and _error(a,'max_sample_error',3e-13),
        'B_ddc': _close(b,'input_samples',1024) and _close(b,'output_samples',512)
        and _close(b,'sample_rate_hz',4096) and _close(b,'residual_hz',0.,1e-10)
        and _error(b,'max_sample_error',2e-13) and _error(b,'max_partition_error',2e-14)
        and _error(b,'steady_amplitude_error',2e-13),
        'C_duc': _close(c,'input_samples',1024) and _close(c,'output_samples',2048)
        and _close(c,'peak_hz',1152) and _close(c,'image_hz',-2944)
        and _close(c,'wanted_amplitude',.25*(1+math.cos(math.tau*128/8192)),1e-12)
        and _close(c,'image_amplitude',.25*(1-math.cos(math.tau*128/8192)),1e-12)
        and _error(c,'max_sample_error',3e-13) and _error(c,'max_partition_error',2e-14),
        'D_time_frequency': _close(d,'chirp_samples',1024) and _error(d,'chirp_sample_error',3e-13)
        and _error(d,'maximum_stft_ridge_error_hz',4) and _error(d,'maximum_cwt_ridge_error_hz',25)
        and _close(d,'cwt_pulse_peak_time_s',.5,.02),
        'E_reconstruction': _close(e,'source_samples',1024) and _error(e,'stft_max_error',2e-14)
        and _error(e,'dwt_coefficient_max_error',2e-15) and _error(e,'dwt_reconstruction_max_error',3e-15),
        'F_sigmf_interoperability': _close(f,'samples',4096) and _close(f,'sample_error',0.)
        and _close(f,'external_error_at_reader_precision',0.) and _hash(f.get('dataset_sha512'),128)
        and f.get('sample_format')=='cf64_le' and external.get('reference_implementation')=='SigMF-Python'
        and external.get('version')=='1.14.0' and _hash(external.get('dataset_sha512'),128)
        and _close(external,'samples',4) and _close(external,'sample_rate_hz',4096)
        and set(external.get('verified',[]))=={'external pair decoded','archive copied without recoding',
                                           'independent schema validation','samples, clock, metadata and annotations checked'},
        'G_communications': _close(g,'bits',256) and _close(g,'symbols',128)
        and _close(g,'bit_errors',3) and _close(g,'symbol_errors',2)
        and _close(g,'ber',3/256) and _close(g,'ser',2/128)
        and _close(g,'evm_rms',math.sqrt((126*.2**2+2*(1+.8**2))/128),1e-14),
        'H_model_vs_record': _error(h,'error_max_vs_oracle',1e-13)
        and _close(h,'residual_rms',math.sqrt((.06**2+.02**2)/2),1e-14)
        and _close(h,'aligned_fs_hz',2048) and _close(h,'frequency_correction_hz',80)
        and _close(h,'time_uncertainty_s',2e-6) and h.get('measurement_origin')=='synthetic recorded fixture',
        'I_instrument_simulation': _close(i,'samples',6) and _error(i,'scale_error_v',1e-15)
        and _close(i,'rms_v',math.sqrt(sum((.125+.0025*code)**2 for code in (0,100,-100,10,13,250))/6),1e-14)
        and _close(i,'sample_rate_hz',4000) and _close(i,'time_start_s',-.00125)
        and _hash(i.get('data_sha256')) and i.get('device')=='virtual/read-only',
        'K_physical_not_claimed': hardware=={'K':'pending_physical_qualification','automated_rf_emissions':False},
        'L_project_reproducibility': l.get('headless') is True
        and l.get('matched_outputs')==['aligned','measurement','comparison']
        and all(_hash(l.get(field),32) for field in ('source_record','replayed_record','workflow_record')),
    }


def _profile(row, rate, mode, duration):
    if not isinstance(row,dict) or (row.get('status'), row.get('mode'), row.get('rate_requested_hz'),
            row.get('rate_effective_hz'),row.get('requested_nominal_duration_s')) != ('measured',mode,rate,rate,duration):
        return False
    received=row.get('received_samples',0)
    requested=math.ceil(rate*duration)
    if type(received) is not int or not 4096<=received<=requested:
        return False
    if row.get('shortened_for_disk_space') is not (received<requested):
        return False
    # A shortened recording must be attributable to the transactional disk bound.
    # Transport always has the full requested count.
    if received<requested:
        disk=row.get('disk_free_before_bytes')
        if mode=='transport' or type(disk) is not int:
            return False
        if received != max(0,(disk-104*1024**2)//16):
            return False
    wall=row.get('wall_elapsed_s')
    return (
        row.get('processed_samples')==received and _close(row,'nominal_signal_duration_s',received/rate,1e-12)
        and all(row.get(key)==0 for key in ('known_lost_samples','unknown_loss_events','overflows'))
        and row.get('source')=='virtual accelerated, no physical radio'
        and row.get('sustained_realtime_proven') is False
        and _number(wall) and 0<wall<=180
        and _close(row,'throughput_samples_per_s',received/wall,1e-6)
        and _number(row.get('peak_rss_bytes')) and 0<row['peak_rss_bytes']<=ONE_GIB
        and (row.get('disk_archive_bytes')==0 if mode=='transport'
             else _number(row.get('disk_archive_bytes')) and row['disk_archive_bytes']>=received*8)
        and row.get('fft_length')==(1024 if mode=='monitor' else None)
        and (row.get('display_frames_published',0)>0 if mode=='monitor' else True)
    )


def assess_performance(report, platform, version, *, require_radio=None):
    if require_radio is None:
        if not phase_ten_version(version):
            raise ValueError('Se requiere una versión Preview 2.8.x.')
        require_radio=int(version.rsplit('.',1)[1])>=6
    required_views={'fft','psd','waterfall','time','iq'}
    if require_radio:
        required_views.add('radio')
    profiles=report.get('profiles',[])
    recovery=report.get('recovery',{})
    continuity=recovery.get('observed_continuity',{})
    rendering=report.get('rendering',{})
    expected=[(rate,mode) for rate in RATES for mode in MODES]
    views=rendering.get('views',{})
    return {
        'J_virtual_performance_identity': report.get('phase')=='10' and report.get('schema')==1
        and report.get('complete') is True and report.get('hardware_rf_evaluated') is False
        and str(report.get('platform','')).startswith(PLATFORMS[platform]),
        'J_six_rates_three_modes': len(profiles)==len(expected)
        and all(_profile(row,rate,mode,1.) for row,(rate,mode) in zip(profiles,expected)),
        'J_long_profile': _profile(report.get('long_profile'),RATES[0],'monitor',10.),
        'J_loss_cancel_recovery': recovery.get('injected_known_loss')==65536
        and continuity.get('known_lost_samples')==65536
        and recovery.get('injected_unknown_loss_events')==continuity.get('unknown_loss_events')==1
        and continuity.get('received_samples')==196608 and recovery.get('observed_segments')==3
        and _error(recovery,'cancel_latency_s',3.)
        and recovery.get('previous_archive_unchanged') is True and recovery.get('recovery_samples')==1024,
        'J_offscreen_rendering': rendering.get('platform')=='Qt offscreen, CPU rendering only'
        and isinstance(views,dict) and required_views <= views.keys()
        and all(row.get('count')==12 and _error(row,'max_ms',2000)
                and _number(row.get('median_ms')) and _number(row.get('p95_ms'))
                and 0<=row['median_ms']<=row['p95_ms']<=row['max_ms'] for row in views.values()),
    }


def assess_coverage(coverage, platform):
    files={name.replace('\\','/'):item.get('summary',{}) for name,item in coverage.get('files',{}).items()}
    total=within_threshold(coverage.get('totals',{}),85,75)
    critical={name:within_threshold(files.get('signallab_pc/'+name,{}),90,85) for name in CRITICAL}
    global_difference={key:round(100*row['covered']/row['total']-baseline,3) if row['total'] else None
                       for (key,row),baseline in zip(total.items(),BASELINE[platform])}
    return {'checks':{'phase_10_global_coverage':all(row['state']=='pass' for row in total.values()),
                      'phase_10_critical_coverage':all(row['state']=='pass' for item in critical.values() for row in item.values())},
            'global_coverage':total,'critical':critical,'difference_from_2_7_4_points':global_difference}


def qualified_wavelet_wheels(inventory,platform):
    suffix='win_amd64.whl' if platform=='windows-2022' else 'manylinux_2_28_x86_64.whl'
    expected=[]
    for line in (ROOT/'requirements-lock.txt').read_text(encoding='utf-8').splitlines():
        name,_,reference=line.partition(' @ ')
        url,_,checksum=reference.partition('#sha256=')
        checksum=checksum.partition(' ; ')[0]
        if name=='PyWavelets' and url.startswith('https://files.pythonhosted.org/packages/') and url.endswith(suffix) and _hash(checksum):
            expected.append((url,checksum))
    if len(expected)!=1:
        return False
    modules=set()
    for row in inventory.get('native_files',[]):
        path=row['path'].replace('\\','/')
        if '/_extensions/' not in path or 'pywt/' not in path:
            continue
        origins=[item for item in row.get('sources',[]) if item.get('package','').lower()=='pywavelets']
        if not origins or not all((item.get('wheel_url'),item.get('wheel_sha256'))==expected[0]
                                  and item.get('source')=='PyPI' and item.get('version')=='1.10.0' for item in origins):
            return False
        modules.add(path.rsplit('/',1)[-1].split('.')[0])
    return {'_pywt','_dwt','_cwt','_swt'} <= modules


def dependency_review(report):
    """Ensure the archived OSV response covers the requirements used in qualification."""
    expected=set()
    for filename in DEPENDENCY_FILES:
        for line in (ROOT/filename).read_text(encoding='utf-8').splitlines():
            line=line.strip()
            if not line or line.startswith('#'):
                continue
            match=re.match(r'([A-Za-z0-9_.-]+)==([^; ]+)',line)
            if match is None:
                match=re.match(r'([A-Za-z0-9_.-]+)\s+@\s+.*?/[^/]+?-([0-9]+(?:\.[0-9]+)+)-[^/]+\.whl',line)
            if match is None:
                return False
            expected.add(match.groups())
    observed=[]
    for row in report.get('results',[]):
        query=row.get('query',{})
        package=query.get('package',{})
        if row.get('advisories')!=[] or package.get('ecosystem')!='PyPI':
            return False
        observed.append((package.get('name'),query.get('version')))
    return (report.get('schema')==1 and report.get('source')=='https://api.osv.dev/v1/querybatch'
            and report.get('inputs')==list(DEPENDENCY_FILES) and len(observed)==len(expected)
            and set(observed)==expected)


def evaluate(folder,candidate,version, *, previous_preview=None, require_radio=None,rf_supplement=None):
    previous=evaluate_phase_nine(folder,candidate,version,from_previous=previous_preview or upgrade_fixture(version),
                              rf_supplement=rf_supplement)
    security=json.loads(SECURITY_EVIDENCE.read_bytes()) if SECURITY_EVIDENCE.is_file() else {}
    platforms={}
    for platform in PLATFORMS:
        folders=sorted(path for path in folder.glob('engineering-*') if path.is_dir() and f'-{platform}-' in path.name)
        qualification=read(folders,'experimental-qualification.json') or {}
        integral=read(folders,'integral-checks.json') or {}
        integral_files=[path for entry in folders for path in entry.rglob('integral-checks.json')]
        inherited=previous['platforms'][platform]
        requirements=suite_requirements(integral)
        coverage=assess_coverage(read(folders,'coverage.json') or {},platform)
        package=read(folders,'packaged-smoke.json') or {}
        native=read(folders,'native-inventory.json') or {}
        identity=(qualification.get('schema')==1 and qualification.get('phase')=='10'
                 and qualification.get('commit')==candidate and qualification.get('clean_checkout') is True
                 and len(integral_files)==1
                 and qualification.get('integral_sha256')==sha256(integral_files[0].read_bytes()).hexdigest()
                 and requirements==qualification.get('requirements') and all(row['passed'] for row in requirements.values()))
        checks={'cumulative_phase_09':all(inherited['checks'].values()),
                'experimental_same_integral_candidate':identity,
                'locked_python_dependencies_reviewed':dependency_review(security),
                'packaged_science_without_drivers':package.get('executable_check',{}).get('checks',{}).get('packaged_experimental_without_drivers') is True,
                'wavelet_native_wheel_origins':qualified_wavelet_wheels(native,platform),
                **coverage.pop('checks'),
                **assess_demonstrators(qualification.get('demonstrators',{}),platform),
                **assess_performance(qualification.get('performance',{}),platform,version,require_radio=require_radio)}
        platforms[platform]={'checks':checks,**coverage,'requirements':requirements,
                             'demonstrators':qualification.get('demonstrators',{}),
                             'performance':qualification.get('performance',{}),
                             'candidate_bundle':inherited['candidate_bundle'],'phase_09':inherited}
    passed=previous['automated_passed'] and all(all(row['checks'].values()) for row in platforms.values())
    return {'schema':1,'phase':'10','commit':candidate,'version':version,'automated_passed':passed,
            'same_suite_on_both_platforms':previous['same_suite_on_both_platforms'],
            'physical_qualification':'pending; owner acceptance required; no physical RF tested',
            'platforms':platforms,'combined_native_coverage':previous['combined_native_coverage'],
            'dependency_review_sha256':sha256(SECURITY_EVIDENCE.read_bytes()).hexdigest()
            if SECURITY_EVIDENCE.is_file() else None}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--candidate',required=True)
    parser.add_argument('--version',required=True)
    args=parser.parse_args()
    report=evaluate(args.input,args.candidate,args.version)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'quality-gate-10.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    lines=['# Quality Gate · Fase 10','',f'SHA `{args.candidate}` · {args.version} Preview','',
           'Aprobado' if report['automated_passed'] else 'Pendiente','',
           'Calificación física: pendiente de aceptación del propietario. No se realizaron emisiones RF.',
           '', '| Plataforma | Control | Resultado |','| --- | --- | --- |']
    for platform,value in report['platforms'].items():
        for name,passed in value['checks'].items():
            lines.append(f'| {platform} | {name} | {"Aprobado" if passed else "Pendiente"} |')
        for name,metrics in value['critical'].items():
            for metric,row in metrics.items():
                lines.append(f"| {platform} | {name} · {metric} | {row['covered']}/{row['total']} ({row['state']}) |")
        for metric,difference in value['difference_from_2_7_4_points'].items():
            lines.append(f'| {platform} | Diferencia {metric} frente a 2.7.4 (puntos) | {difference} |')
    (args.output/'quality-gate-10.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return 0 if report['automated_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
