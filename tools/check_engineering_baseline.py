"""Run the engineering baseline on one clean Git revision and retain its evidence."""

import argparse
from collections import deque
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import distributions, version
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import threading
from tempfile import TemporaryDirectory
from unittest.mock import patch
from check_python_runtime import require_pinned_python


ROOT = Path(__file__).resolve().parents[1]


def clean_revision():
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()

    if git('status', '--porcelain'):
        raise SystemExit('La línea base requiere un checkout limpio. Guardá los cambios antes de medir.')
    return git('rev-parse', 'HEAD')


@contextmanager
def trace_qt_workers():
    """Let native Qt pool threads inherit the Python tracer used by this run."""
    from signallab_pc.ui import _OperationWorker

    original = _OperationWorker.run

    def traced_run(worker):
        # QThreadPool starts threads in C++, bypassing threading.Thread's bootstrap.
        trace = threading.gettrace()
        if trace is not None and sys.gettrace() is None:
            sys.settrace(trace)
        return original(worker)

    with patch.object(_OperationWorker, 'run', traced_run):
        yield


def isolated_integral(output, *, keep_going=False):
    sys.path.insert(0, str(ROOT))
    from PySide6.QtCore import QSettings, QStandardPaths
    from check_integral import main

    writable = QStandardPaths.writableLocation
    locations = QStandardPaths.StandardLocation
    isolated = {locations.GenericCacheLocation, locations.GenericDataLocation,
                locations.AppLocalDataLocation, locations.AppConfigLocation}
    with TemporaryDirectory(prefix='signallab-profile-', dir=output) as profile:
        def scratch(location):
            return str(Path(profile)/location.name) if location in isolated else writable(location)

        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, profile)
        with patch.object(QStandardPaths, 'writableLocation', side_effect=scratch), trace_qt_workers():
            return main(['--verbose', '--desktop-first' if keep_going else '--fail-fast', '--report', str(output/'integral-checks.json')])


def run_stage(output, name, env, *arguments):
    print(name, flush=True)
    log_path = output/(name+'.log')
    with log_path.open('wb') as log:
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', *arguments], cwd=ROOT,
                                env=env, stdout=log, stderr=subprocess.STDOUT)
    print(f'{name}: {result.returncode}', flush=True)
    if result.returncode:
        with log_path.open(encoding='utf-8', errors='replace') as log:
            print(''.join(deque(log, maxlen=45)), end='', flush=True)
    return result.returncode


def invalid_databases(parts):
    import sqlite3
    from contextlib import closing

    invalid = {}
    for path in parts:
        try:
            # Check before CoverageData can initialize a truncated SQLite file.
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
                if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                    raise ValueError('SQLite integrity check failed')
                if db.execute("SELECT value FROM meta WHERE key='has_arcs'").fetchone() != ('1',):
                    raise ValueError('missing branch coverage metadata')
        except (sqlite3.Error, ValueError, OSError) as error:
            invalid[path.name] = str(error)
    return invalid


def coverage_parts(output):
    parts = sorted(output.glob('.coverage.*'))
    invalid = invalid_databases(parts)
    if not parts or invalid:
        return {'data_files_before_combine': len(parts), 'data_files_executing_symbolic_worker': None,
                'invalid_files': invalid}

    from coverage import CoverageData
    from coverage.exceptions import CoverageException
    from inspect import getsourcelines
    from signallab_pc.symbolic_process import worker

    source_lines, first_line = getsourcelines(worker)
    worker_lines = set(range(first_line+1, first_line+len(source_lines)))
    instrumented = 0
    for path in parts:
        try:
            part = CoverageData(basename=str(path))
            part.read()
            for name in part.measured_files():
                if Path(name).name == 'symbolic_process.py' and worker_lines.intersection(part.lines(name) or []):
                    instrumented += 1
                    break
        except (CoverageException, ValueError, OSError) as error:
            invalid[path.name] = str(error)
    return {'data_files_before_combine': len(parts), 'data_files_executing_symbolic_worker': instrumented,
            'invalid_files': invalid}


def run(output, *, keep_going=False, measure_functions=False):
    require_pinned_python()
    revision = clean_revision()
    output.mkdir(parents=True, exist_ok=False)
    env = os.environ | {'QT_QPA_PLATFORM': 'offscreen', 'OPENBLAS_NUM_THREADS': '1',
                        'OMP_NUM_THREADS': '1', 'PYTHONDONTWRITEBYTECODE': '1',
                        'PYTHONFAULTHANDLER': '1',
                        'MPLCONFIGDIR': str(output/'matplotlib'),
                        'COVERAGE_CORE': 'ctrace',
                        'COVERAGE_RCFILE': str(ROOT/'tools/engineering.coveragerc'),
                        'COVERAGE_FILE': str(output/'.coverage')}
    stages = {'static': run_stage(output, 'static', env, 'tools/check_static.py')}
    if stages['static'] == 0:
        stages['branch_calibration'] = run_stage(output, 'branch-calibration', env,
                                                'tools/check_branch_tracing.py')
    if stages.get('branch_calibration') == 0:
        options=['--keep-going'] if keep_going else []
        integral_env = env
        if measure_functions:
            observations = output/'function-observations'
            observations.mkdir()
            paths = [str(ROOT/'tools/function_probe')]
            if env.get('PYTHONPATH'):
                paths.append(env['PYTHONPATH'])
            integral_env = env | {
                'PYTHONPATH': os.pathsep.join(paths),
                'SIGNALLAB_FUNCTION_PACKAGE': str(ROOT/'signallab_pc'),
                'SIGNALLAB_FUNCTION_OBSERVATIONS': str(observations),
            }
        stages['integral'] = run_stage(output, 'integral', integral_env, '-m', 'coverage', 'run',
                                       'tools/check_engineering_baseline.py', '--integral', str(output),*options)
    parts = {'data_files_before_combine': 0, 'data_files_executing_symbolic_worker': 0}
    if stages.get('integral') == 0 or keep_going and (output/'integral-checks.json').is_file():
        sys.path.insert(0, str(ROOT))
        parts = coverage_parts(output)
        if not parts['data_files_before_combine'] or parts['invalid_files']:
            stages['coverage_validation'] = 1
            print('Cobertura incompleta. Se conservan los archivos originales.', parts, flush=True)
        else:
            stages['coverage_combine'] = run_stage(output, 'coverage-combine', env, '-m', 'coverage', 'combine')
        if stages.get('coverage_combine') == 0:
            stages['coverage_json'] = run_stage(output, 'coverage-json', env, '-m', 'coverage', 'json',
                                               '-o', str(output/'coverage.json'))
    line_and_branch_coverage = None
    if stages.get('coverage_json') == 0:
        data = json.loads((output/'coverage.json').read_text(encoding='utf-8'))
        selected = {'sampling.py', 'fourier.py', 'filters.py', 'model.py', 'session.py', 'symbolic_process.py',
                    'execution.py', 'dft_application.py', 'dsp_application.py', 'dsp_pipeline.py',
                    'scientific_storage.py', 'cli_session.py', 'project.py', 'operation_provenance.py',
                    'series_algebra.py', 'spectral_filter_workflow.py'}
        line_and_branch_coverage = {
            'total': data['totals'],
            'modules': {Path(name).name: row['summary'] for name, row in data['files'].items()
                        if Path(name).name in selected},
        }
    functions = None
    if measure_functions and stages.get('coverage_json') == 0:
        from function_probe.function_inventory import report as function_report
        functions = function_report(ROOT/'signallab_pc', observations)
        functions['commit'] = revision
        (output/'function-coverage.json').write_text(
            json.dumps(functions, indent=2, sort_keys=True)+'\n', encoding='utf-8')
    fingerprint_end = clean_revision()
    artifact_sha256 = {name: sha256((output/name).read_bytes()).hexdigest()
                       for name in ('integral-checks.json', 'coverage.json', 'function-coverage.json')
                       if (output/name).is_file()}
    report = dict(commit=revision, commit_after=fingerprint_end, os=platform.platform(),
                  machine=platform.machine(), python=platform.python_version(),
                  coverage_version=version('coverage'), coverage_core=env['COVERAGE_CORE'],
                  profile='Qt offscreen, BLAS/OMP 1 thread',
                  packages={dist.metadata['Name']: dist.version for dist in distributions()},
                  stages=stages, coverage=line_and_branch_coverage, coverage_parts=parts,
                  functions=functions['totals'] if functions else None,
                  artifact_sha256=artifact_sha256,
                  passed=revision == fingerprint_end and all(code == 0 for code in stages.values()))
    (output/'baseline.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n', encoding='utf-8')
    print('Engineering baseline:', 'PASS' if report['passed'] else 'FAIL', revision, flush=True)
    return 0 if report['passed'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    paths = parser.add_mutually_exclusive_group(required=True)
    paths.add_argument('--output', type=Path, help='New directory for the baseline reports')
    paths.add_argument('--integral', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--keep-going',action='store_true',help='Local diagnostic mode: retain all failures and coverage; any failure still rejects the run.')
    parser.add_argument('--measure-functions',action='store_true',
                        help='Measure Python function entries in the same integral run.')
    args = parser.parse_args()
    if args.integral:
        return isolated_integral(args.integral,keep_going=args.keep_going)
    return run(args.output.resolve(),keep_going=args.keep_going,measure_functions=args.measure_functions)


if __name__ == '__main__':
    raise SystemExit(main())
