"""Qualify Phase 12 Preview from cumulative and final evidence on a single SHA."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from check_documentation_links import audit as audit_links
from check_engineering_baseline import clean_revision
from check_phase12_coverage import evaluate as evaluate_coverage
from phase12_milestone import FIRST_RC, SECOND_RC, THRESHOLD, coverage_eligible
from signallab_pc.update_manifest import FINAL_RANK, version_order
from check_python_runtime import require_pinned_python
from check_quality_gate_02c import PLATFORMS
from check_quality_gate_11 import evaluate as evaluate_cumulative, phase_twelve_version


REVIEWS = {
    'security': 'Seguridad y riesgos críticos',
    'persistence': 'Persistencia y compatibilidad histórica',
    'library': 'Biblioteca y sus variantes',
    'public_documentation': 'Documentación pública',
    'documented_examples': 'Ejemplos reproducidos',
}


def verify_reviews(path, candidate, version):
    if path is None:
        return {name:{'passed':False, 'detail':'Falta el expediente de revisión.'} for name in REVIEWS}
    try:
        document = json.loads(path.read_bytes())
        if (document['schema'],document['commit'],document['version']) != (1,candidate,version):
            raise ValueError('El expediente de revisión pertenece a otro candidato.')
        rows = document['checks']
        if not isinstance(rows,dict) or set(rows) != REVIEWS.keys():
            raise ValueError('El expediente debe identificar los cinco controles de revisión.')
    except (OSError,ValueError,KeyError,TypeError) as error:
        return {name:{'passed':False, 'detail':str(error)} for name in REVIEWS}
    root = path.parent.resolve()
    results = {}
    for name, row in rows.items():
        try:
            if row['passed'] is not True:
                raise ValueError('La revisión registra trabajo pendiente.')
            files = row['evidence']
            if not isinstance(files,list) or not files:
                raise ValueError('La revisión requiere evidencia.')
            for file in files:
                artifact = (root/file['path']).resolve()
                if not artifact.is_relative_to(root) or not artifact.is_file():
                    raise ValueError('La evidencia indicada falta o sale del expediente.')
                if sha256(artifact.read_bytes()).hexdigest() != file['sha256']:
                    raise ValueError(f'La huella de {file["path"]} difiere de la revisión.')
        except (OSError,ValueError,KeyError,TypeError) as error:
            results[name] = {'passed':False, 'detail':str(error)}
        else:
            results[name] = {'passed':True, 'evidence':files}
    return results


def coverage_evidence(folder, candidate):
    inputs = {}
    missing = {}
    for platform in PLATFORMS:
        matches = [path.parent for directory in folder.glob(f'engineering-baseline-{platform}-*')
                   if directory.is_dir() for path in directory.rglob('baseline.json')]
        if len(matches) == 1:
            inputs[platform] = matches[0]
        else:
            missing[platform] = len(matches)
    if missing:
        return {'passed':False, 'ambiguous_or_missing_baselines':missing, 'platforms':{}}
    return evaluate_coverage(candidate,inputs)


def evaluate(folder, candidate, version, *, review=None,rf_supplement=None):
    if not phase_twelve_version(version) or not re.fullmatch(r'[a-f0-9]{40}',candidate):
        raise ValueError('Se requiere una versión desde 3.0.0 y su SHA completo.')
    if rf_supplement is None:
        inherited = evaluate_cumulative(folder,candidate,version)
    else:
        if version != FIRST_RC:
            raise ValueError('La verificación complementaria de RF corresponde exclusivamente a RC1.')
        inherited = evaluate_cumulative(folder,candidate,version,rf_supplement=rf_supplement)
        proofs = [row['phase_09']['phase_08']['phase_07']['phase_06']['rf_supplement']
                  for row in inherited['platforms'].values()]
        if len(proofs) != 2 or proofs[0]['tests'] != proofs[1]['tests']:
            raise ValueError('Los ensayos complementarios difieren entre sistemas.')
    coverage = coverage_evidence(folder,candidate)
    links = audit_links()
    reviews = verify_reviews(review,candidate,version)
    checks = {
        'cumulative': inherited['automated_passed'] is True,
        'coverage_and_suite': coverage_eligible(coverage,candidate,version),
        'internal_links': links['passed'] is True,
    }
    technical = all(checks.values())
    return {
        'schema':1, 'phase':'12', 'commit':candidate, 'version':version,
        'technical_passed':technical,
        'automated_passed':technical and all(item['passed'] for item in reviews.values()),
        'checks':checks, 'reviews':reviews, 'links':links, 'coverage':coverage,
        'same_suite_on_both_platforms':inherited['same_suite_on_both_platforms'],
        'physical_qualification':inherited['physical_qualification'],
        'platforms':inherited['platforms'],
        'combined_native_coverage':inherited['combined_native_coverage'],
    }


def write_report(folder, report):
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'quality-gate-12.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    labels = {'cumulative':'Controles acumulativos', 'coverage_and_suite':'Cobertura y suite integral',
              'internal_links':'Enlaces internos'}
    verdict = 'Aprobado' if report['automated_passed'] else 'Pendiente'
    if report['version'] in (FIRST_RC, SECOND_RC):
        rc1 = report['version'] == FIRST_RC
        metrics = 'líneas globales' if rc1 else 'líneas y ramas globales'
        labels['coverage_and_suite'] = f'Suite integral y {metrics} ≥ 90 % por plataforma'
        verdict += f' para {"RC1" if rc1 else "RC2"}.'
    else:
        labels['coverage_and_suite'] = f'Suite integral y líneas globales ≥ {THRESHOLD} % por plataforma'
    lines = ['# Quality Gate · Fase 12','',f'{report["version"]} · `{report["commit"]}`','',verdict,'',
             '| Control | Resultado |','| --- | --- |']
    for name, passed in report['checks'].items():
        lines.append(f'| {labels[name]} | {"Aprobado" if passed else "Pendiente"} |')
    for name, review in report['reviews'].items():
        lines.append(f'| {REVIEWS[name]} | {"Aprobado" if review["passed"] else review["detail"]} |')
    for platform, row in report['platforms'].items():
        if 'phase_09' not in row:
            continue
        rf = row['phase_09']['phase_08']['phase_07']['phase_06']
        if 'rf_supplement' in rf:
            proof = rf['rf_supplement']
            hits = proof['combined']
            lines.append(f'| {platform} · RF, suite y {len(proof["tests"])} pruebas adicionales | '
                         f'{hits["covered_lines"]}/{hits["num_statements"]} líneas · '
                         f'{hits["covered_branches"]}/{hits["num_branches"]} ramas |')
    (folder/'quality-gate-12.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--candidate',required=True)
    parser.add_argument('--version',required=True)
    parser.add_argument('--review',type=Path)
    parser.add_argument('--rf-supplement',type=Path,help='Evidencia adicional de RF por plataforma para RC1.')
    parser.add_argument('--technical-only',action='store_true',
                        help='Evalúa las pruebas técnicas y conserva el estado de las revisiones en el informe.')
    args = parser.parse_args()
    require_pinned_python()
    if clean_revision() != args.candidate:
        parser.error('Ejecutá el Quality Gate desde el checkout limpio del candidato.')
    from signallab_pc import __release_channel__, __version__

    channel = 'stable' if version_order(args.version)[3] == FINAL_RANK else 'preview'
    if __release_channel__ != channel or __version__ != args.version:
        parser.error('La versión y el canal deben corresponder a las fuentes del candidato.')
    report = evaluate(args.input,args.candidate,args.version,review=args.review,rf_supplement=args.rf_supplement)
    write_report(args.output,report)
    passed = report['technical_passed'] if args.technical_only else report['automated_passed']
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
