"""Bind Phase 08 tests and independent demonstrations to one clean candidate."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from check_engineering_baseline import clean_revision
from qualify_statistics import WithoutQt

ROOT=Path(__file__).resolve().parents[1]
REQUIREMENTS={
    'SIM-01':('test_state_simulation','test_realization_state','test_multirate_simulation'),
    'SIM-02':('test_loop_studies','test_temporal_tools','test_state_control','test_state_reduction_and_frequency_application'),
    'SIM-03':('test_numerical_linear','test_matrix_workflow','test_numerical_calculus','test_numerical_roots','test_numerical_workflow'),
    'SIM-04':('test_numerical_interpolation','test_numerical_optimization','test_ode_numerical','test_ode_workflow','test_numerical_pde'),
    'SIM-05':('test_transform_numeric','test_cas_worksheet','test_math_cas_session','test_workbench_cas_controls'),
    'SIM-06':('test_state_application','test_workbench_navigation','test_guided_examples','test_time_frequency_library',
              'test_phase08_demonstrators','test_phase08_admission'),
}


def qualify(output,findings):
    revision=clean_revision()
    baseline=json.loads((output/'baseline.json').read_bytes())
    source=(output/'integral-checks.json').read_bytes()
    integral=json.loads(source)
    if (baseline.get('commit'),baseline.get('commit_after'),baseline.get('passed'),integral.get('passed'))!=(revision,revision,True,True):
        raise ValueError('La calificación necesita la suite integral aprobada sobre el mismo SHA limpio.')
    groups={}
    for row in integral['records']:groups.setdefault(row['id'].split('.')[0],[]).append(row)
    requirements={}
    for name,suites in REQUIREMENTS.items():
        observations=[groups.get(suite,()) for suite in suites]
        requirements[name]={'passed':all(rows and all(row['passed'] is True for row in rows) for rows in observations),
                            'reference_cases':sum(map(len,observations)),'suites':list(suites)}
    open_findings=[row for row in json.loads(findings.read_bytes())['findings'] if row['status']!='closed']
    finder=WithoutQt()
    sys.path.insert(0,str(ROOT))
    sys.meta_path.insert(0,finder)
    try:
        from numerical_engineering_demonstrators import run
        from signallab_pc.atomic_file import write_json

        demonstrators=run(output/'numerical-engineering-demonstrators')
    finally:
        sys.meta_path.remove(finder)
    if clean_revision()!=revision:raise RuntimeError('El candidato cambió durante los demostradores.')
    report={'schema':1,'phase':'08','commit':revision,'clean_checkout':True,'integral_sha256':sha256(source).hexdigest(),
            'requirements':requirements,'demonstrators':demonstrators,'headless':True,
            'interface_parity':all(requirements[key]['passed'] for key in ('SIM-01','SIM-02','SIM-05','SIM-06')),
            'p0_open':sum(row['priority']=='P0' for row in open_findings),
            'p1_internal_open':sum(row['priority']=='P1' and row['internal'] for row in open_findings)}
    write_json(output/'numerical-engineering-qualification.json',report)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--findings',type=Path,required=True)
    args=parser.parse_args()
    report=qualify(args.output,args.findings)
    if not all(row['passed'] for row in report['requirements'].values()) or report['p0_open'] or report['p1_internal_open']:
        raise SystemExit('La calificación numérica conserva controles pendientes.')


if __name__=='__main__':
    main()
