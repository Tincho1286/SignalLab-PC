"""Inspect draft ports with the same descriptions used by finite execution."""

import json

from .workflow_application import _Step, _accepts_source, _describe_step, _parameters
from .workflow_operation_catalog import CATALOG


def _request(row, sources):
    operation = row['operation']
    # Independent placeholders allow each port to be inspected before the others
    # are connected. Structural validation still owns duplicates and cycles.
    settings = _parameters(operation, tuple(f'in_{i}' for i in range(len(sources))), row['parameters'])
    return _Step(row['id'], operation, tuple(sources), json.dumps(settings, allow_nan=False))


def draft_descriptions(project, draft, *, live=False):
    """Return available port descriptions; an unfinished stage has an unknown output."""
    known = {}
    for label, key in draft.bindings.items():
        try:
            known[label] = project.describe(key)
        except KeyError:
            continue
    # A live block may expose a different type than its persistent report.
    if live:
        return known
    for row in draft.steps:
        if all(source in known for source in row['inputs']):
            try:
                known[row['id']], _, _ = _describe_step(_request(row, row['inputs']), known)
            except (ValueError, TypeError, KeyError, MemoryError):
                continue
    return known


def validate_inlet(row, sources, position, known, *, live=False):
    """Reject a known incompatible connection before committing it to the draft."""
    label = sources[position]
    if label not in known:
        return
    step = _request(row, sources)
    if not _accepts_source(step.operation, known[label], position, step.options):
        inlet = CATALOG[step.operation].input_name(position)
        raise ValueError(f'«{step.label}» requiere {inlet.lower()} en la entrada {position+1}. «{label}» entrega otro tipo de dato.')
    if not live and all(source in known for source in sources):
        _describe_step(step, known)
