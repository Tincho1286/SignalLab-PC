"""Bind Phase 07 mathematics and desktop evidence to the exact clean candidate."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from check_engineering_baseline import clean_revision
from qualify_statistics import WithoutQt


ROOT=Path(__file__).resolve().parents[1]
REQUIREMENTS={
    'DSP-01':('test_fixed_point','test_fixed_application'),
    'DSP-02':('test_fixed_quantization','test_fir_band_design','test_filter_profiles'),
    'DSP-03':('test_fixed_filter','test_phase07_boundaries'),
    'DSP-04':('test_multirate_stream',),
    'DSP-05':('test_converter_models',),
    'DSP-06':('test_embedded_exchange','test_phase07_cli'),
    'DSP-07':('test_workbench_filter_studies','test_guided_examples','test_workbench_help_catalog'),
}


def qualify(folder,defects):
    revision=clean_revision()
    baseline=json.loads((folder/'baseline.json').read_bytes())
    raw=(folder/'integral-checks.json').read_bytes()
    integral=json.loads(raw)
    if (baseline.get('commit'),baseline.get('commit_after'),baseline.get('passed'),integral.get('passed'))!=(revision,revision,True,True):
        raise ValueError('La calificación requiere la suite acumulada aprobada sobre un SHA limpio.')
    groups={}
    for row in integral['records']:
        groups.setdefault(row['id'].split('.')[0],[]).append(row)
    requirements={}
    for name,suites in REQUIREMENTS.items():
        observed=[groups.get(group,()) for group in suites]
        requirements[name]={'passed':all(group and all(row['passed'] is True for row in group) for group in observed),
                            'reference_cases':sum(map(len,observed)),'suites':list(suites)}
    findings=[row for row in json.loads(defects.read_bytes())['findings'] if row['status']!='closed']
    sys.path.insert(0,str(ROOT))
    finder=WithoutQt()
    sys.meta_path.insert(0,finder)
    try:
        from fixed_dsp_demonstrators import run
        from signallab_pc.atomic_file import write_json
        demonstrators=run(folder/'fixed-dsp-demonstrators')
    finally:
        sys.meta_path.remove(finder)
    if clean_revision()!=revision:
        raise RuntimeError('Cambió el candidato mientras se ejecutaban los demostradores.')
    result={'schema':1,'phase':'07','commit':revision,'clean_checkout':True,
            'integral_sha256':sha256(raw).hexdigest(),'requirements':requirements,'demonstrators':demonstrators,
            'headless':True,'desktop':requirements['DSP-07']['passed'],'interface_parity':requirements['DSP-06']['passed'],
            'p0_open':sum(row['priority']=='P0' for row in findings),
            'p1_internal_open':sum(row['priority']=='P1' and row['internal'] for row in findings)}
    write_json(folder/'fixed-dsp-qualification.json',result)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--defects',type=Path,required=True)
    args=parser.parse_args()
    evidence=qualify(args.output,args.defects)
    if not all(row['passed'] for row in evidence['requirements'].values()) or evidence['p0_open'] or evidence['p1_internal_open']:
        raise SystemExit('La calificación DSP contiene condiciones pendientes.')
