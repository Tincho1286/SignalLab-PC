"""Bind the scientific usability suites and repeated UI profiles to one candidate."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

REQUIREMENTS={
    'fourier_and_spectral_workflows': ('test_phase11_fourier_spectral','test_workbench_fourier_variants','test_live_workflow'),
    'visualization': ('test_plot_inspection','test_sdr_desktop','test_workbench_results'),
    'desktop_and_compatibility': ('test_desktop_startup','test_desktop_session','test_workbench_help_catalog','test_workflow_builder'),
    'algebra_and_cas': ('test_cas_worksheet','test_phase11_cas_reference','test_symbolic_fourier','test_math_algebra_workflows'),
    'library_examples': ('test_library_reference_examples',),
}


def suite_requirements(integral):
    groups={}
    for row in integral.get('records',()):groups.setdefault(row['id'].split('.')[0],[]).append(row)
    return {name:{'suites':list(suites),'reference_cases':sum(len(groups.get(suite,())) for suite in suites),
                  'passed':all(groups.get(suite) and all(row.get('passed') is True for row in groups[suite]) for suite in suites)}
            for name,suites in REQUIREMENTS.items()}


def qualify(output):
    from check_engineering_baseline import clean_revision
    from signallab_pc.atomic_file import write_json
    revision=clean_revision();source=(output/'integral-checks.json').read_bytes();integral=json.loads(source)
    baseline=json.loads((output/'baseline.json').read_bytes())
    if (baseline.get('commit'),baseline.get('commit_after'),baseline.get('passed'),integral.get('passed'),
        integral.get('complete_discovery_coverage'))!=(revision,revision,True,True,True):
        raise ValueError('La calificación de usabilidad requiere la suite integral aprobada sobre el mismo SHA limpio.')
    requirements=suite_requirements(integral)
    if not all(row['passed'] for row in requirements.values()):raise ValueError('Faltan recorridos de Fase 11 en la suite integral.')
    navigation=output/'usability-navigation.json';algebra=output/'usability-algebra.json'
    for script,path in (('measure_workbench_navigation.py',navigation),('measure_algebraic_desktop.py',algebra)):
        subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'tools'/script),'--output',str(path)],cwd=ROOT,check=True,timeout=600)
    library = output/'usability-library.json'
    subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'tools/measure_library.py'),
                    '--trials','1','--output',str(library)],cwd=ROOT,check=True,timeout=300)
    if clean_revision()!=revision:raise RuntimeError('El candidato cambió durante los perfiles de usabilidad.')
    report={'schema':1,'phase':'11','commit':revision,'clean_checkout':True,'integral_sha256':sha256(source).hexdigest(),
            'requirements':requirements,'navigation':json.loads(navigation.read_bytes()),
            'algebra':json.loads(algebra.read_bytes()),'library':json.loads(library.read_bytes())}
    write_json(output/'usability-qualification.json',report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    qualify(parser.parse_args().output.resolve())
