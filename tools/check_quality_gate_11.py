"""Qualify 2.9.x Preview without weakening the cumulative Phase 10 gate."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from check_quality_gate_02c import PLATFORMS,read,within_threshold
from check_quality_gate_10 import evaluate as evaluate_phase_ten,upgrade_fixture as phase_ten_upgrade
from qualify_usability import suite_requirements

CRITICAL=('series_algebra.py','spectral_filter_workflow.py')


def phase_eleven_version(version):
    return isinstance(version,str) and re.fullmatch(r'2\.9\.(?:0|[1-9][0-9]*)',version) is not None


def upgrade_fixture(version):
    if not phase_eleven_version(version):raise ValueError('Se requiere una versión Preview 2.9.x.')
    patch=int(version.rsplit('.',1)[1]);return f'2.9.{patch-1}' if patch else '2.8.8'


def phase_twelve_version(version):
    from signallab_pc.update_manifest import FINAL_3_0, UpdateError, version_order

    try:
        order = version_order(version)
    except UpdateError:
        return False
    return order[:3] >= FINAL_3_0


def cumulative_upgrade_fixture(version):
    from signallab_pc.release_policy import FINAL_RELEASE, TRANSITION_PREVIEW

    if version == FINAL_RELEASE:
        return TRANSITION_PREVIEW
    if phase_twelve_version(version):
        from signallab_pc.update_manifest import FINAL_RANK, version_order

        major, minor, patch, number = version_order(version)
        if (major, minor) == (3, 1) and number < FINAL_RANK:
            return '3.0.1' if number == 1 else f'{major}.{minor}.{patch}-rc.{number - 1}'
        if version_order(version) > version_order(FINAL_RELEASE):
            return FINAL_RELEASE
        return '2.9.10' if number == 1 else f'3.0.0-rc.{number-1}'
    return upgrade_fixture(version) if phase_eleven_version(version) else phase_ten_upgrade(version)


def _valid_metrics(row,names):
    return isinstance(row,dict) and all(type(row.get(name)) in (int,float) and math.isfinite(row[name]) and row[name]>=0 for name in names)


def assess_profiles(report,candidate,platform):
    navigation=report.get('navigation',{});algebra=report.get('algebra',{})
    metrics=('startup_ms','open_ms','reopen_ms','calculate_ms','largest_calculation_gap_ms','figure_ms','end_peak_rss_bytes')
    sources=navigation.get('source',{});results=navigation.get('results',{})
    navigation_ok=(sources.get('commit')==candidate and sources.get('patch_sha256')==sha256(b'').hexdigest()
                   and not sources.get('untracked_source') and set(results)=={'generate','temporal','link'}
                   and navigation.get('backend')=='offscreen' and str(navigation.get('system','')).startswith(PLATFORMS[platform])
                   and all(len(row.get('trials',[]))==3 and _valid_metrics(row.get('median',{}),metrics)
                           and all(_valid_metrics(trial,metrics) for trial in row['trials']) for row in results.values()))
    timings=('startup_seconds','cold_tool_seconds','calculate_seconds','desktop_calculate_cpu_seconds','first_plot_seconds',
             'peak_desktop_rss_bytes','maximum_gap_seconds')
    algebra_ok=(algebra.get('source')==candidate and str(algebra.get('system','')).startswith(PLATFORMS[platform])
                and len(algebra.get('trials',[]))==3 and _valid_metrics(algebra.get('median',{}),timings)
                and all(_valid_metrics(row,timings) for row in algebra['trials']))
    return {'repeated_navigation_profiles':navigation_ok,'repeated_algebra_profile':algebra_ok}


def assess_critical(coverage):
    files={name.replace('\\','/'):item.get('summary',{}) for name,item in coverage.get('files',{}).items()}
    return {name:within_threshold(files.get('signallab_pc/'+name,{}),90,85) for name in CRITICAL}


def assess_library_profile(profile,candidate,platform,*,preloaded=False):
    from signallab_pc.tool_catalog import DETAIL_ENTRIES

    source = profile.get('source',{})
    if (source.get('commit') != candidate or source.get('patch_sha256') != sha256(b'').hexdigest()
            or source.get('untracked_source') or profile.get('backend') != 'offscreen'
            or not str(profile.get('platform','')).startswith(PLATFORMS[platform])):
        return False
    expected = {tuple(entry['key']) for entry in DETAIL_ENTRIES}
    trials = profile.get('trials',[])
    if len(trials) != 1:
        return False
    trial, = trials
    routes = trial.get('navigation',[])
    timings = ('startup_ms','recent_tool_open_ms','library_open_ms','lti_guide_ms',
               'cas_arguments_ms','library_search_ms','recent_tool_reopen_ms')
    startup_ok = (trial.get('preloaded') is True and trial.get('recent_view_reused') is True
                  if preloaded else trial.get('shell_only_at_startup') is True
                  and all(row.get('created_on_open') is True for row in routes))
    return (startup_ok
            and len(routes) == len(expected) and {tuple(row.get('route',[])) for row in routes} == expected
            and all(row.get('reused') is True and _valid_metrics(row,('first_ms','reopen_ms')) for row in routes)
            and _valid_metrics(trial.get('timings',{}),timings)
            and _valid_metrics(trial,('startup_peak_rss_bytes','final_peak_rss_bytes','search_matches')))


def evaluate(folder,candidate,version,*,rf_supplement=None):
    phase_twelve = phase_twelve_version(version)
    previous = cumulative_upgrade_fixture(version) if phase_twelve else upgrade_fixture(version)
    report=evaluate_phase_ten(folder,candidate,version,previous_preview=previous,require_radio=True,
                              rf_supplement=rf_supplement)
    report['phase']='11'
    inherited=report['automated_passed']
    for platform,row in report['platforms'].items():
        folders=sorted(path for path in folder.glob('engineering-*') if path.is_dir() and f'-{platform}-' in path.name)
        qualification=read(folders,'usability-qualification.json') or {}
        integral=read(folders,'integral-checks.json') or {}
        sources=[path for entry in folders for path in entry.rglob('integral-checks.json')]
        requirements=suite_requirements(integral)
        row['checks']['scientific_usability_same_integral_candidate']=(qualification.get('schema')==1 and qualification.get('phase')=='11'
            and qualification.get('commit')==candidate and qualification.get('clean_checkout') is True and len(sources)==1
            and qualification.get('integral_sha256')==sha256(sources[0].read_bytes()).hexdigest()
            and qualification.get('requirements')==requirements and all(item['passed'] for item in requirements.values()))
        row['checks']['frozen_exact_fourier']=(read(folders,'packaged-smoke.json') or {}).get('executable_check',{}).get('checks',{}).get('exact_fourier_runtime') is True
        row['checks'].update(assess_profiles(qualification,candidate,platform))
        if version == '2.9.6':
            row['checks']['same_candidate_library_and_all_tools_preload'] = assess_library_profile(
                qualification.get('library',{}),candidate,platform,preloaded=True)
        elif phase_twelve or int(version.rsplit('.',1)[1]) >= 7:
            row['checks']['same_candidate_library_and_document_navigation'] = assess_library_profile(
                qualification.get('library',{}),candidate,platform)
        critical=assess_critical(read(folders,'coverage.json') or {})
        row['checks']['phase_11_critical_coverage']=all(metric['state']=='pass' for values in critical.values() for metric in values.values())
        row['phase_11_critical']=critical
        row['usability']=qualification
    report['automated_passed']=inherited and all(all(row['checks'].values()) for row in report['platforms'].values())
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('input','output'):parser.add_argument('--'+name,type=Path,required=True)
    for name in ('candidate','version'):parser.add_argument('--'+name,required=True)
    args=parser.parse_args();report=evaluate(args.input,args.candidate,args.version)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'quality-gate-11.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    lines=['# Quality Gate · Fase 11','',f'SHA `{args.candidate}` · {args.version} Preview','',
           'Aprobado' if report['automated_passed'] else 'Pendiente','',
           'Las pruebas físicas y la aceptación funcional del propietario se evalúan por separado.','',
           '| Plataforma | Control | Resultado |','| --- | --- | --- |']
    for platform,row in report['platforms'].items():
        lines.extend(f'| {platform} | {name} | {"Aprobado" if passed else "Pendiente"} |' for name,passed in row['checks'].items())
        for name,metrics in row['phase_11_critical'].items():
            for metric,value in metrics.items():lines.append(f"| {platform} | {name} · {metric} | {value['covered']}/{value['total']} ({value['state']}) |")
    (args.output/'quality-gate-11.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return 0 if report['automated_passed'] else 1


if __name__=='__main__':raise SystemExit(main())
