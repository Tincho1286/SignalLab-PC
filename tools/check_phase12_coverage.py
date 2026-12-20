"""Reconcile coverage and integral-suite evidence for one Phase 12 revision."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from check_engineering_baseline import clean_revision
from check_python_runtime import require_pinned_python
from check_quality_gate_02c import COMPONENTS, PLATFORMS
from check_quality_gate_03 import CRITICAL as COMMUNICATIONS
from check_quality_gate_04 import CHANNEL_CRITICAL
from check_quality_gate_05 import CRITICAL as STATISTICS
from check_quality_gate_06 import CRITICAL as RF
from check_quality_gate_07 import CRITICAL as EMBEDDED
from check_quality_gate_08 import CRITICAL as NUMERICAL
from check_quality_gate_09 import CRITICAL as WORKFLOWS
from check_quality_gate_10 import CRITICAL as EXPERIMENTAL
from check_quality_gate_11 import CRITICAL as ALGEBRA
from function_probe.function_inventory import inventory


ROOT = Path(__file__).resolve().parents[1]
THRESHOLD = 99
ADDITIONAL_CRITICAL = {
    'model.py', 'filters.py', 'jobs.py', 'ode_numerical.py',
    'fourier_phase.py', 'fourier_numerical.py', 'inverse_dtft.py',
    'spectral_scaling.py', 'interpolation_kernels.py', 'symbolic.py', 'symbolic_process.py',
    'expression_definition.py', 'numeric_integration.py', 'numeric_modes.py',
    'z_algebra.py', 'z_inverse.py', 'laplace_algebra.py', 'cas_engine.py', 'cas_solve.py',
    'matlab_import.py', 'matlab_process.py', 'session.py', 'project_json.py',
    'update_manifest.py', 'update_download.py', 'update_channels.py',
    'installations.py', 'linux_installation.py',
}
CRITICAL = set().union(COMPONENTS, COMMUNICATIONS, CHANNEL_CRITICAL, STATISTICS, RF,
                       EMBEDDED, NUMERICAL, WORKFLOWS, EXPERIMENTAL, ALGEBRA, ADDITIONAL_CRITICAL)
METRICS = {
    'lines': ('covered_lines', 'num_statements'),
    'branches': ('covered_branches', 'num_branches'),
    'functions': ('covered', 'total'),
}


def totals(coverage, key):
    covered, count = (coverage[name] for name in METRICS[key])
    if type(covered) is not int or type(count) is not int or not 0 <= covered <= count:
        raise ValueError(f'Recuentos inválidos de {key}.')
    return covered, count


def verdict(covered, count):
    target = (THRESHOLD*count+99)//100
    return {'covered': covered, 'total': count, 'additional_required': max(0,target-covered),
            'state': 'pass' if count and covered >= target else 'fail' if count else 'not_applicable'}


def summarize(rows):
    return {key: verdict(sum(row[key][0] for row in rows), sum(row[key][1] for row in rows))
            for key in METRICS}


def read_artifacts(folder, candidate, platform):
    baseline = json.loads((folder/'baseline.json').read_bytes())
    if (baseline['commit'] != candidate or baseline['commit_after'] != candidate
            or not baseline['os'].startswith(PLATFORMS[platform]) or baseline['passed'] is not True):
        raise ValueError('La línea base aprobada no corresponde al candidato y plataforma.')
    reports = []
    for name in ('integral-checks.json','coverage.json','function-coverage.json'):
        data = (folder/name).read_bytes()
        if sha256(data).hexdigest() != baseline['artifact_sha256'].get(name):
            raise ValueError(f'La huella de {name} no coincide con la línea base.')
        reports.append(json.loads(data))
    integral, coverage, functions = reports
    if (coverage['totals'] != baseline['coverage']['total'] or functions['totals'] != baseline['functions']
            or functions['schema'] != 1 or functions['commit'] != candidate or functions['python'] != baseline['python']):
        raise ValueError('Los informes de cobertura no corresponden a la medición declarada.')
    tests = integral['tests']
    records = integral['records']
    test_ids = {record['id'] for record in records}
    if (integral['passed'] is not True or integral['complete_discovery_coverage'] is not True
            or integral['source_unchanged'] is not True or integral['skipped'] != 0
            or tests < 1 or len(test_ids) != len(records) or len(records) != tests
            or any(record['passed'] is not True for record in records)):
        raise ValueError('Faltan ejecuciones aprobadas en la suite integral.')
    return coverage, functions, test_ids, integral['source_snapshot']


def measure_rows(coverage, functions, source):
    prefix = 'signallab_pc/'
    files = {name.replace('\\','/').removeprefix(prefix): row['summary']
             for name, row in coverage['files'].items()}
    if len(files) != len(coverage['files']) or files.keys() != source.keys() or functions['files'].keys() != source.keys():
        missing = ', '.join(sorted(source.keys() - files.keys()))
        raise ValueError(f'El universo de archivos no coincide con el candidato. Archivos sin líneas/ramas: {missing}.')
    rows = {}
    for name, definitions in source.items():
        observed = functions['files'][name]
        hits, count = totals(observed, 'functions')
        missing = observed['missing']
        if count != len(definitions) or len(set(missing)) != len(missing) or hits+len(missing) != count or not definitions.issuperset(missing):
            raise ValueError(f'El inventario de funciones no coincide con {name}.')
        rows[name] = {key: totals(files[name],key) for key in ('lines','branches')}
        rows[name]['functions'] = hits, count
    for key in METRICS:
        summary = functions['totals'] if key == 'functions' else coverage['totals']
        if totals(summary,key) != tuple(sum(row[key][index] for row in rows.values()) for index in (0,1)):
            raise ValueError(f'Los totales de {key} no son la suma de sus archivos.')
    return rows


def evaluate(candidate, folders):
    if set(folders) != PLATFORMS.keys() or not re.fullmatch(r'[0-9a-f]{40}',candidate):
        raise ValueError('Se requiere el SHA completo y evidencia de las dos plataformas.')
    source = inventory(ROOT/'signallab_pc')
    if not CRITICAL <= source.keys():
        raise ValueError('Faltan componentes críticos históricos en el universo del candidato.')
    results = {}
    denominators = {}
    test_sets = []
    snapshots = []
    for platform, folder in folders.items():
        try:
            coverage, functions, test_ids, snapshot = read_artifacts(folder,candidate,platform)
            rows = measure_rows(coverage,functions,source)
        except (OSError, ValueError, KeyError, TypeError) as error:
            results[platform] = {'passed': False, 'error': str(error)}
            continue
        global_metrics = summarize(list(rows.values()))
        critical_metrics = summarize([rows[name] for name in CRITICAL])
        critical_files = {name: summarize([rows[name]]) for name in sorted(CRITICAL)}
        results[platform] = {
            'suite_tests': len(test_ids), 'global': global_metrics,
            'critical': critical_metrics, 'critical_files': critical_files,
            'passed': (all(item['state'] == 'pass' for item in (*global_metrics.values(),*critical_metrics.values()))
                       and all(item['state'] != 'fail' for metrics in critical_files.values() for item in metrics.values())),
        }
        denominators[platform] = {name: tuple(row[key][1] for key in METRICS) for name,row in rows.items()}
        test_sets.append(test_ids)
        snapshots.append(snapshot)
    same_denominators = len(denominators) == 2 and len({tuple(sorted(value.items())) for value in denominators.values()}) == 1
    same_suite = len(test_sets) == 2 and test_sets[0] == test_sets[1]
    same_source_snapshot = len(snapshots) == 2 and snapshots[0] == snapshots[1]
    return {'schema': 1, 'phase': '12', 'commit': candidate, 'threshold': THRESHOLD,
            'same_file_denominators': same_denominators, 'same_suite': same_suite,
            'same_source_snapshot': same_source_snapshot, 'platforms': results,
            'passed': (same_denominators and same_suite and same_source_snapshot
                       and all(row['passed'] for row in results.values()))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--windows', type=Path, required=True)
    parser.add_argument('--linux', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    require_pinned_python()
    if clean_revision() != args.candidate:
        parser.error('Ejecutá el control desde el checkout limpio del SHA candidato.')
    report = evaluate(args.candidate, {'windows-2022': args.windows, 'ubuntu-22.04': args.linux})
    args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('Fase 12 · cobertura y suite:', 'PASS' if report['passed'] else 'FAIL')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
