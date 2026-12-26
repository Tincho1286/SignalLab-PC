"""Evaluate cumulative Phase 08 science, resources, packaging and candidate identity."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from check_quality_gate_02c import PLATFORMS,read,within_threshold
from check_quality_gate_06 import _bounded,_demonstrators
from check_quality_gate_07 import evaluate as evaluate_embedded

CRITICAL=('state_control.py','state_simulation.py','realization_state.py','multirate_simulation.py',
          'state_reduction.py','state_frequency_application.py','root_locus.py','loop_sensitivity.py',
          'numerical_linear.py','numerical_calculus.py','numerical_roots.py','numerical_interpolation.py',
          'numerical_optimization.py','ode_numerical.py','numerical_pde.py','transform_numeric.py')
REQUIREMENTS=tuple(f'SIM-{number:02}' for number in range(1,7))
PROFILES=('states','graphs','clocks','matrices','nonlinear','optimization','ode','pde','transforms','cas','sweeps')
DESKTOP={'ode','pde','cascade','matrix','optimization','transform'}
BASELINE={'windows-2022':(90.27,78.30),'ubuntu-22.04':(90.22,78.29)}


def phase_eight_version(version):
    return isinstance(version,str) and re.fullmatch(r'2\.6\.(?:0|[1-9][0-9]*)',version) is not None


def upgrade_fixture(version):
    if not phase_eight_version(version):raise ValueError('Se requiere una versión Preview 2.6.x.')
    patch=int(version.rsplit('.',1)[1])
    return f'2.6.{patch-1}' if patch else '2.5.1'


def _belongs(report,candidate):
    return report.get('schema')==1 and report.get('phase')=='08' and report.get('commit')==candidate and report.get('clean_checkout') is True


def science_checks(folders,report,candidate):
    files=[path for folder in folders for path in folder.rglob('integral-checks.json')]
    identity=_belongs(report,candidate) and len(files)==1 and sha256(files[0].read_bytes()).hexdigest()==report.get('integral_sha256')
    requirements=report.get('requirements',{})
    return {'phase_08_evidence_sha':identity,
            'phase_08_science':identity and tuple(requirements)==REQUIREMENTS and all(
                row.get('passed') is True and type(row.get('reference_cases')) is int and row['reference_cases']>0
                for row in requirements.values()),
            'phase_08_interface_parity':identity and report.get('headless') is True and report.get('interface_parity') is True,
            'phase_08_demonstrators':identity and _demonstrators(files[0].parent/'numerical-engineering-demonstrators',
                                                                 report.get('demonstrators',{}),tuple('ABCDEFGHIJ')),
            'phase_08_open_defects':identity and type(report.get('p0_open')) is int and report['p0_open']==0
                and type(report.get('p1_internal_open')) is int and report['p1_internal_open']==0}


def resource_checks(report,candidate,platform):
    identity=_belongs(report,candidate) and report.get('threads')==1 and str(report.get('platform','')).startswith(PLATFORMS[platform])
    profiles=report.get('profiles',{})
    qualified=tuple(profiles)==PROFILES and all(isinstance(values,list) and len(values)==2 and all(
        row.get('verified') is True and row.get('scale')==index and bool(row.get('parameters'))
        and _bounded(row.get('seconds'),30) and _bounded(row.get('peak_rss_bytes'),1024**3)
        and _bounded(row.get('max_observed_reservation_bytes'),256*1024**2,empty=True)
        for index,row in enumerate(values,1)) for values in profiles.values())
    cancel=report.get('cancellation',{})
    desktop=report.get('desktop',{})
    cold=desktop.get('cold_open_seconds',{})
    return {'phase_08_resource_profiles':identity and qualified,
            'phase_08_cancellation_and_recovery':identity and all(cancel.get(key) is True for key in ('discarded','retry','budget_rejected'))
                and _bounded(cancel.get('seconds_after_request'),1.5,empty=True),
            'phase_08_desktop_performance':identity and desktop.get('verified') is True and desktop.get('platform_plugin')=='offscreen'
                and all(_bounded(desktop.get(key),limit) for key,limit in (('seconds_startup',15),('warm_navigation_median_seconds',.6),
                    ('warm_navigation_max_seconds',2),('seconds_render',3),('peak_rss_bytes',1024**3)))
                and set(cold)==DESKTOP and all(_bounded(value,3) for value in cold.values())}


def evaluate(folder,candidate,version,*,from_previous=None,rf_supplement=None):
    previous=evaluate_embedded(folder,candidate,version,from_previous=from_previous or upgrade_fixture(version),
                              rf_supplement=rf_supplement)
    platforms={}
    for platform in PLATFORMS:
        folders=sorted(path for path in folder.glob('engineering-*') if path.is_dir() and f'-{platform}-' in path.name)
        prior=previous['platforms'][platform]
        coverage=read(folders,'coverage.json') or {}
        modules={path.replace('\\','/').rsplit('/',1)[-1]:record.get('summary',{}) for path,record in coverage.get('files',{}).items()}
        total=within_threshold(coverage.get('totals',{}),85,75)
        critical={name:within_threshold(modules.get(name,{}),90,85) for name in CRITICAL}
        differences={key:round(100*cell['covered']/cell['total']-base,3) if cell['total'] else None
                     for (key,cell),base in zip(total.items(),BASELINE[platform],strict=True)}
        science=read(folders,'numerical-engineering-qualification.json') or {}
        resources=read(folders,'numerical-engineering-performance.json') or {}
        package=(read(folders,'packaged-smoke.json') or {}).get('executable_check',{}).get('checks',{})
        checks={'cumulative_phase_07':all(prior['checks'].values()),
                'phase_08_global_coverage':all(cell['state']=='pass' for cell in total.values()),
                'phase_08_critical_coverage':all(cell['state']=='pass' for row in critical.values() for cell in row.values()),
                'packaged_numerical_engineering':all(package.get(key) is True for key in ('packaged_numerical_engineering','packaged_numerical_help')),
                **science_checks(folders,science,candidate),**resource_checks(resources,candidate,platform)}
        platforms[platform]={'checks':checks,'critical':critical,'global_coverage':total,'global_difference_from_2_5_1_points':differences,
                             'science':science,'resources':resources,'candidate_bundle':prior['candidate_bundle'],'phase_07':prior}
    passed=previous['automated_passed'] and all(all(row['checks'].values()) for row in platforms.values())
    return {'schema':1,'phase':'08','version':version,'commit':candidate,'automated_passed':passed,'platforms':platforms,
            'combined_native_coverage':previous['combined_native_coverage']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--candidate',required=True)
    parser.add_argument('--version',required=True)
    args=parser.parse_args()
    report=evaluate(args.input,args.candidate,args.version)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'quality-gate-08.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    lines=['# Quality Gate de Fase 08','',f'SHA `{args.candidate}`','',
           'Aprobado' if report['automated_passed'] else 'Pendiente','',
           '| Plataforma | Control | Resultado |','| --- | --- | --- |']
    for platform,row in report['platforms'].items():
        for key,verdict in row['checks'].items():lines.append(f"| {platform} | {key} | {'Aprobado' if verdict else 'Pendiente'} |")
        for key,value in row['global_difference_from_2_5_1_points'].items():
            lines.append(f'| {platform} | Diferencia global frente a 2.5.1 en {key} (puntos) | {value} |')
    (args.output/'quality-gate-08.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return 0 if report['automated_passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
