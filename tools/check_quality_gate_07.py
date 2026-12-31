"""Evaluate cumulative Phase 07 science, resources and release prerequisites."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from check_quality_gate_02c import PLATFORMS,read,within_threshold
from check_quality_gate_06 import _bounded,_demonstrators,evaluate as evaluate_rf


CRITICAL=('fixed_point.py','fixed_filter.py','multirate_stream.py','cic.py',
          'converters.py','converter_spectrum.py','embedded_exchange.py')
REQUIREMENTS=tuple(f'DSP-{number:02}' for number in range(1,8))
PROFILES=('wide_words','quantization','fir_design','realization','multirate','adc_dac','sigma_delta','exchange')
DESKTOP_ROUTES={'precision','rates','converter','fir'}
BASELINE={'windows-2022':(90.30,78.43),'ubuntu-22.04':(90.25,78.42)}


def phase_seven_version(version):
    return isinstance(version,str) and re.fullmatch(r'2\.5\.(?:0|[1-9][0-9]*)',version) is not None


def upgrade_fixture(version):
    if not phase_seven_version(version):
        raise ValueError('Se requiere una versión Preview de Fase 07.')
    patch=int(version.rsplit('.',1)[1])
    return f'2.5.{patch-1}' if patch else '2.4.1'


def _belongs(document,revision):
    return (document.get('schema')==1 and document.get('phase')=='07'
            and document.get('commit')==revision and document.get('clean_checkout') is True)


def _science(folders,document,revision):
    files=[path for folder in folders for path in folder.rglob('integral-checks.json')]
    identity=(_belongs(document,revision) and len(files)==1
              and sha256(files[0].read_bytes()).hexdigest()==document.get('integral_sha256'))
    requirements=document.get('requirements',{})
    return {
        'phase_07_evidence_sha':identity,
        'phase_07_scientific_paths':identity and tuple(requirements)==REQUIREMENTS and all(
            row.get('passed') is True and type(row.get('reference_cases')) is int and row['reference_cases']>0
            for row in requirements.values()),
        'phase_07_abi_and_gui':identity and all(document.get(key) is True for key in ('headless','desktop','interface_parity')),
        'phase_07_demonstrators':identity and _demonstrators(files[0].parent/'fixed-dsp-demonstrators',
                               document.get('demonstrators',{}),tuple('ABCDEFG')),
        'phase_07_open_defects':identity and type(document.get('p0_open')) is int and document['p0_open']==0
          and type(document.get('p1_internal_open')) is int and document['p1_internal_open']==0,
    }


def _resources(document,revision,platform):
    identity=(_belongs(document,revision) and document.get('threads')==1
              and str(document.get('platform','')).startswith(PLATFORMS[platform]))
    profiles=document.get('profiles',{})
    profiled=tuple(profiles)==PROFILES and all(isinstance(values,list) and len(values)==2 and all(
        entry.get('verified') is True and entry.get('scale')==index and bool(entry.get('parameters'))
        and _bounded(entry.get('seconds'),30) and _bounded(entry.get('peak_rss_bytes'),1024**3)
        and _bounded(entry.get('max_observed_reservation_bytes'),256*1024**2,empty=True)
        for index,entry in enumerate(values,1)) for values in profiles.values())
    cancel=document.get('cancellation',{})
    desktop=document.get('desktop',{})
    cold=desktop.get('cold_open_seconds',{})
    return {
        'phase_07_resources':identity and profiled,
        'phase_07_cancellation_and_recovery':identity and all(cancel.get(key) is True for key in ('discarded','retry','budget_rejected'))
          and _bounded(cancel.get('seconds_after_request'),1.5,empty=True),
        'phase_07_desktop_performance':identity and desktop.get('verified') is True and desktop.get('platform_plugin')=='offscreen'
          and all(_bounded(desktop.get(key),limit) for key,limit in (
              ('seconds_startup',15),('warm_navigation_median_seconds',.6),('warm_navigation_max_seconds',2),
              ('seconds_render',3),('peak_rss_bytes',1024**3)))
          and set(cold)==DESKTOP_ROUTES and all(_bounded(seconds,3) for seconds in cold.values()),
    }


def evaluate(folder,candidate,version,*,from_previous=None,rf_supplement=None):
    if from_previous is None and not phase_seven_version(version):
        raise ValueError('Fase 07 requiere una versión Preview 2.5.x.')
    previous=evaluate_rf(folder,candidate,version,cumulative=True,
                              rf_supplement=rf_supplement)
    platforms={}
    for platform in PLATFORMS:
        directories=sorted(path for path in folder.glob('engineering-*') if path.is_dir() and f'-{platform}-' in path.name)
        prior=previous['platforms'][platform]
        coverage=read(directories,'coverage.json') or {}
        modules={path.replace('\\','/').rsplit('/',1)[-1]:row.get('summary',{}) for path,row in coverage.get('files',{}).items()}
        totals=within_threshold(coverage.get('totals',{}),85,75)
        critical={name:within_threshold(modules.get(name,{}),90,85) for name in CRITICAL}
        difference=dict(zip(('lines','branches'),(
            round(100*cell['covered']/cell['total']-base,3) if cell['total'] else None
            for cell,base in zip(totals.values(),BASELINE[platform],strict=True)
        ),strict=True))
        science=read(directories,'fixed-dsp-qualification.json') or {}
        resources=read(directories,'fixed-dsp-performance.json') or {}
        package=(read(directories,'packaged-smoke.json') or {}).get('executable_check',{}).get('checks',{})
        update=read(directories,'update.json') or {}
        preview=update.get('upgrade_from_previous') or update.get('upgrade_from_preview') or {}
        checks={'cumulative_phase_06':all(prior['checks'].values()),
                'phase_07_global_coverage':all(cell['state']=='pass' for cell in totals.values()),
                'phase_07_critical_coverage':all(cell['state']=='pass' for row in critical.values() for cell in row.values()),
                'packaged_embedded_dsp_and_help':all(package.get(key) is True for key in ('packaged_embedded_dsp','packaged_converter_help')),
                'phase_07_preview_upgrade':preview.get('from')==(from_previous or upgrade_fixture(version)) and preview.get('to')==version
                and preview.get('candidate_sha256')==update.get('sha256')
                and all(preview.get(key) is True for key in ('native_handoff','in_place','session_preserved','corrupt_download_rejected')),
                **_science(directories,science,candidate),**_resources(resources,candidate,platform)}
        platforms[platform]={'checks':checks,'critical':critical,'global_coverage':totals,
            'global_difference_from_2_4_1_points':difference,'science':science,'resources':resources,
            'candidate_bundle':prior['candidate_bundle'],'phase_06':prior}
    passed=previous['automated_passed'] and all(all(data['checks'].values()) for data in platforms.values())
    return {'schema':1,'phase':'07','version':version,'commit':candidate,'automated_passed':passed,
            'platforms':platforms,'combined_native_coverage':previous['combined_native_coverage']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--candidate',required=True)
    parser.add_argument('--version',required=True)
    args=parser.parse_args()
    result=evaluate(args.input,args.candidate,args.version)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'quality-gate-07.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    state='Aprobado' if result['automated_passed'] else 'Pendiente'
    lines=['# Quality Gate de Fase 07','',f"SHA `{args.candidate}`",'',state,'',
           '| Plataforma | Control | Resultado |','| --- | --- | --- |']
    for platform,data in result['platforms'].items():
        for key,passed in data['checks'].items():
            lines.append(f"| {platform} | {key} | {'Aprobado' if passed else 'Pendiente'} |")
        for key,value in data['global_difference_from_2_4_1_points'].items():
            lines.append(f'| {platform} | Diferencia frente a 2.4.1 en {key} (puntos) | {value} |')
    (args.output/'quality-gate-07.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return 0 if result['automated_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
