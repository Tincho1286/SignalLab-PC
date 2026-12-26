"""Measure extra RF tests on an untouched, previously packaged revision."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import coverage


CHECKS = Path(__file__).resolve().parents[1]
SOURCE = Path.cwd()
TEST = 'tests/test_application_rf_sweeps.py'
MODULE = str(Path('signallab_pc') / 'rf_application.py')


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root, text=True).strip()


def run(output):
    candidate = os.environ['CANDIDATE']
    revision = git(CHECKS, 'rev-parse', 'HEAD')
    if git(SOURCE, 'rev-parse', 'HEAD') != candidate or git(SOURCE, 'status', '--porcelain'):
        raise ValueError('Se requiere el candidato original limpio.')
    if git(CHECKS, 'status', '--porcelain'):
        raise ValueError('Los ensayos deben estar identificados por su commit.')
    git(CHECKS, 'merge-base', '--is-ancestor', candidate, revision)
    git(CHECKS, 'diff', '--exit-code', candidate, revision, '--', 'signallab_pc', 'main.py',
        '.python-version', 'requirements-lock.txt', 'requirements-engineering.txt')
    sys.path[:0] = [str(SOURCE), str(SOURCE/'tools'), str(CHECKS/'tests')]
    from check_engineering_baseline import clean_revision
    from check_integral import RecordedResult, identifiers
    from check_python_runtime import require_pinned_python
    from distribution_receipt import source_fingerprint

    python = require_pinned_python()
    fingerprint = source_fingerprint()
    output.mkdir(parents=True, exist_ok=False)
    measured = coverage.Coverage(config_file='tools/engineering.coveragerc',
                                 data_file=str(output/'.coverage'))
    measured.start()
    try:
        suite = unittest.defaultTestLoader.loadTestsFromName(Path(TEST).stem)
        expected = list(identifiers(suite))
        result = unittest.TextTestRunner(verbosity=2, resultclass=RecordedResult).run(suite)
    finally:
        measured.stop()
        measured.save()
    if (not result.wasSuccessful() or result.skipped or not expected
            or [row['id'] for row in result.records] != expected
            or not all(row['passed'] for row in result.records)):
        raise ValueError('El conjunto adicional de RF no se completó.')
    if clean_revision() != candidate or source_fingerprint() != fingerprint:
        raise ValueError('Cambió el candidato durante las pruebas.')
    report = output/'rf-coverage.json'
    measured.json_report(morfs=[MODULE], outfile=str(report))
    if not json.loads(report.read_bytes())['totals']['covered_lines']:
        raise ValueError('No se registraron líneas del módulo RF en la ruta nativa.')
    test_source = (CHECKS/TEST).read_bytes().replace(b'\r\n', b'\n')
    evidence = dict(candidate=candidate, checks_revision=revision, source_fingerprint=fingerprint,
                    python=python, coverage_version=coverage.__version__, platform=sys.platform,
                    tests=result.records, test_sha256=sha256(test_source).hexdigest(),
                    coverage_sha256=sha256(report.read_bytes()).hexdigest())
    (output/'rf-evidence.json').write_text(json.dumps(evidence, indent=2), encoding='utf8')


def _partition(entry, kind):
    """Use executable statements and arcs, including the arcs not taken."""
    def items(status):
        values = entry[status+'_'+kind]
        if kind == 'branches':
            values = [tuple(arc) for arc in values]
        if len(values) != len(set(values)):
            raise ValueError('La medición contiene elementos repetidos.')
        return set(values)

    hit, missed = items('executed'), items('missing')
    total = 'num_statements' if kind == 'lines' else 'num_branches'
    counts = entry['summary']
    if (hit & missed or len(hit) != counts['covered_'+kind]
            or len(hit | missed) != counts[total]):
        raise ValueError('El detalle de cobertura no coincide con su resumen.')
    return hit, hit | missed


def supplement(folder, candidate, platform, directories, original, bundle):
    """Combine only the RF module's observations, preserving the full-suite reports."""
    from check_quality_gate_02c import read
    from distribution_receipt import source_fingerprint

    raw = (folder/'rf-evidence.json').read_bytes()
    evidence = json.loads(raw)
    coverage_bytes = (folder/'rf-coverage.json').read_bytes()
    measurement = json.loads(coverage_bytes)
    baseline = read(directories, 'baseline.json')
    integral = read(directories, 'integral-checks.json')
    revision = evidence['checks_revision']
    if (evidence['candidate'] != candidate or baseline['commit'] != candidate
            or bundle['commit'] != candidate
            or evidence['source_fingerprint'] != bundle['source_fingerprint']
            or source_fingerprint() != bundle['source_fingerprint']
            or evidence['platform'] != {'windows-2022':'win32', 'ubuntu-22.04':'linux'}[platform]
            or evidence['python'] != baseline['python']
            or evidence['coverage_version'] != baseline['coverage_version']
            or measurement['meta']['version'] != baseline['coverage_version']
            or measurement['meta']['branch_coverage'] is not True
            or evidence['coverage_sha256'] != sha256(coverage_bytes).hexdigest()):
        raise ValueError('Los ensayos de RF no corresponden a la construcción y plataforma verificadas.')
    git(CHECKS, 'merge-base', '--is-ancestor', candidate, revision)
    git(CHECKS, 'diff', '--exit-code', candidate, revision, '--', 'signallab_pc', 'main.py',
        '.python-version', 'requirements-lock.txt', 'requirements-engineering.txt')
    source = subprocess.check_output(['git','show',revision+':'+TEST], cwd=CHECKS)
    if sha256(source).hexdigest() != evidence['test_sha256']:
        raise ValueError('El código de los ensayos adicionales difiere del registrado.')
    from ast import parse, ClassDef, FunctionDef
    expected = {f'{Path(TEST).stem}.{cls.name}.{method.name}' for cls in parse(source).body
                if isinstance(cls, ClassDef) for method in cls.body
                if isinstance(method, FunctionDef) and method.name.startswith('test_')}
    tests = [row['id'] for row in evidence['tests']]
    if (not tests or len(tests) != len(expected) or set(tests) != expected
            or any(row['passed'] is not True for row in evidence['tests'])
            or set(tests) & {row['id'] for row in integral['records']}):
        raise ValueError('Los ensayos de RF deben ser adicionales, completos y aprobados.')
    (filename, extra), = measurement['files'].items()
    if (filename.replace('\\','/') != 'signallab_pc/rf_application.py'
            or extra['excluded_lines'] != original['excluded_lines']):
        raise ValueError('La medición adicional no corresponde al módulo y exclusiones originales.')
    combined = {}
    added = {}
    for kind, total in (('lines','num_statements'), ('branches','num_branches')):
        before, universe = _partition(original, kind)
        hits, target = _partition(extra, kind)
        if target != universe:
            raise ValueError('La prueba adicional cambió el inventario de líneas o ramas.')
        combined[total] = len(universe)
        combined['covered_'+kind] = len(before | hits)
        added[kind] = sorted(hits - before)
    return dict(tests=tests, checks_revision=revision, test_sha256=evidence['test_sha256'],
                evidence_sha256=sha256(raw).hexdigest(), coverage_sha256=evidence['coverage_sha256'],
                original=original['summary'], combined=combined, additional=added)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
