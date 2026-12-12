"""Measure entries into Python functions without inferring them from line hits."""

from hashlib import sha256
from inspect import CO_OPTIMIZED
import json
from pathlib import Path
import sys
from types import CodeType


def units(code):
    if code.co_flags & CO_OPTIMIZED:
        yield code
    for constant in code.co_consts:
        if isinstance(constant, CodeType):
            yield from units(constant)


def identifier(code):
    # Separate same-name, same-line lambdas by their source spans.
    spans = repr(tuple(code.co_positions())).encode('ascii')
    return f'{code.co_qualname}:{code.co_firstlineno}:{sha256(spans).hexdigest()}'


def inventory(package):
    result = {}
    for path in sorted(package.rglob('*.py')):
        code = compile(path.read_bytes(), str(path), 'exec', dont_inherit=True, optimize=0)
        names = [identifier(function) for function in units(code)]
        if len(names) != len(set(names)):
            raise ValueError(f'Identidades de funciones ambiguas en {path}')
        result[path.relative_to(package).as_posix()] = set(names)
    return result


def report(package, observations):
    expected = inventory(package)
    paths = sorted(observations.glob('*.json'))
    if not paths:
        raise ValueError('La medición no recibió evidencia de ningún proceso.')
    hits = {}
    for path in paths:
        data = json.loads(path.read_text(encoding='utf-8'))
        for file, identifiers in data.items():
            if file not in expected or not expected[file].issuperset(identifiers):
                raise ValueError(f'La observación de {file} no coincide con el código fuente.')
            hits.setdefault(file, set()).update(identifiers)
    files = {}
    for file, names in expected.items():
        covered = hits.get(file, set())
        files[file] = {'total': len(names), 'covered': len(covered),
                       'missing': sorted(names - covered)}
    totals = {key: sum(row[key] for row in files.values()) for key in ('total', 'covered')}
    if not totals['covered']:
        raise ValueError('La medición no observó ninguna entrada a una función.')
    return {'schema': 1, 'python': sys.version.split()[0], 'processes': len(paths),
            'totals': totals, 'files': files}
