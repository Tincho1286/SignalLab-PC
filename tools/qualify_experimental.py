"""Bind the experimental demonstrators and virtual performance to the integral candidate."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

REQUIREMENTS = {
    'contracts': ('test_experimental_contracts', 'test_experimental_generation'),
    'scientific_records': ('test_experimental_boundaries', 'test_experimental_time_frequency', 'test_experimental_comparison'),
    'streaming': ('test_experimental_dsp', 'test_multirate_stream', 'test_sdr_acquisition'),
    'storage': ('test_sigmf_storage',),
    'drivers': ('test_native_soapy', 'test_driver_runtime', 'test_instrument_scope', 'test_instrument_visa',
                'test_instrument_isolation_contracts', 'test_sdr_adapters', 'test_sdr_isolation_contracts', 'test_sdr_transmission'),
    'interfaces': ('test_experimental_cli', 'test_sdr_desktop', 'test_instrument_desktop', 'test_wavelet_desktop',
                   'test_experimental_record_desktop', 'test_experimental_comparison_desktop', 'test_experimental_workflow'),
}


def suite_requirements(integral):
    groups = {}
    for row in integral.get('records', ()):
        groups.setdefault(row['id'].split('.')[0], []).append(row)
    result = {}
    for name, suites in REQUIREMENTS.items():
        observations = [groups.get(suite, ()) for suite in suites]
        result[name] = {'passed': all(rows and all(row.get('passed') is True for row in rows)
                                      for rows in observations),
                        'reference_cases': sum(map(len, observations)), 'suites': list(suites)}
    return result


def qualify(output):
    from check_engineering_baseline import clean_revision
    from experimental_demonstrators import run as demonstrate
    from measure_experimental_stream import run as measure
    from signallab_pc.atomic_file import write_json

    revision = clean_revision()
    baseline = json.loads((output/'baseline.json').read_bytes())
    source = (output/'integral-checks.json').read_bytes()
    integral = json.loads(source)
    if (baseline.get('commit'), baseline.get('commit_after'), baseline.get('passed'), integral.get('passed'),
            integral.get('complete_discovery_coverage')) != (revision, revision, True, True, True):
        raise ValueError('La calificación experimental requiere la suite integral aprobada sobre el mismo SHA limpio.')
    requirements = suite_requirements(integral)
    if not all(row['passed'] for row in requirements.values()):
        raise ValueError('Faltan suites experimentales obligatorias en el informe integral.')
    demonstrators = demonstrate(output/'experimental-demonstrators')
    performance = measure(output/'experimental-performance.json', duration=1., long_duration=10.)
    if clean_revision() != revision:
        raise RuntimeError('El candidato se modificó durante la calificación experimental.')
    result = {'schema': 1, 'phase': '10', 'commit': revision, 'clean_checkout': True,
              'integral_sha256': sha256(source).hexdigest(), 'requirements': requirements,
              'demonstrators': demonstrators, 'performance': performance}
    write_json(output/'experimental-qualification.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    qualify(parser.parse_args().output)
