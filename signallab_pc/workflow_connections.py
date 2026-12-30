"""Inspect draft ports with the same descriptions used by finite execution."""

import json

from .workflow_application import _ARITY, _Step, _accepts_source, _describe_step, _parameters
from .workflow_fields import FIELDS, initial
from .workflow_operation_catalog import CATALOG


def can_stream_record(info):
    """Check a project description without decoding a potentially large signal."""
    clock = info.get('physical_clock') or {}
    return (info.get('kind') == 'signal' and info.get('data_kind') == 'temporal'
            and info.get('domain') == 'discrete' and info.get('step', 1) == 1
            and not info.get('irregular_time_grid') and not clock.get('irregular_time_grid')
            and bool(info.get('sample_rate_hz') or clock.get('sample_rate_hz')))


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
        raise ValueError(f'«{label}» entrega otro tipo de dato. Para «{step.label}», elegí una salida '
                         f'compatible con la entrada {position+1} («{inlet}»).')
    if not live and all(source in known for source in sources):
        _describe_step(step, known)


def record_filter(row, position, *, known=None, live=False):
    aliases = tuple(f'in_{index}' for index in range(len(row['inputs'])))
    step = _request(row, aliases)
    settings = step.options
    peers = {alias: known[source] for index, (alias, source) in enumerate(zip(aliases, row['inputs'], strict=True))
             if index != position and known is not None and source in known}
    ready = known is not None and not live and len(peers) == len(aliases) - 1

    def accepts(info):
        if not _accepts_source(step.operation, info, position, settings):
            return False
        if ready:
            try:
                _describe_step(step, {**peers, aliases[position]: info})
            except (ValueError, TypeError, KeyError, MemoryError):
                return False
        return True

    return accepts


def record_destinations(info):
    """Offer only ports whose operation accepts this type of project record."""
    for operation, item in CATALOG.items():
        settings = initial(FIELDS[operation])
        if operation in ('communications_signal', 'fixed_signal'):
            signals = info.get('signals', ())
            if settings['role'] not in signals and signals:
                roles = FIELDS[operation]['role'].labels
                settings['role'] = next((role for role in roles if role in signals), settings['role'])
        minimum = min(_ARITY[operation])
        # All additional state-simulation inputs have the same signal contract.
        ports = min(max(_ARITY[operation]), 2) if operation == 'state_simulate' else max(_ARITY[operation])
        for position in range(ports):
            size = max(minimum, position+1)
            if operation == 'state_simulate' and position == 0 and info['kind'] == 'state_space':
                size = info['inputs']+1
                if size not in _ARITY[operation]:
                    continue
            row = dict(id=operation, operation=operation, inputs=['']*size, parameters=settings)
            try:
                accepted = record_filter(row, position)(info)
            except ValueError:
                continue
            if accepted:
                caption = item.name if ports == 1 else f'{item.name} · {item.input_name(position)}'
                yield operation, position, size, settings, caption
