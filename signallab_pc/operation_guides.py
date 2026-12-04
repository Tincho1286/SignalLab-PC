"""Authored scientific guidance for concrete operations, shared by F1 and the library."""

from dataclasses import dataclass
from functools import lru_cache
import json
import re
from urllib.parse import urlsplit

from .library_content import block_pairs, data_root


@dataclass(frozen=True)
class OperationGuide:
    key: str
    title: str
    summary: str
    when: dict
    blocks: tuple
    references: tuple
    fields: dict
    field_labels: dict
    diagram: str
    reading: str = ''
    limits: str = ''
    example: str = ''

    def field_rows(self):
        return [(self.field_labels[key],text) for key,text in self.fields.items() if key in self.field_labels]


@lru_cache(maxsize=1)
def operation_guides():
    from .workspaces import ROUTES

    catalog = {}
    for path in sorted((data_root() / 'operations').glob('*.json')):
        document = json.loads(path.read_text(encoding='utf-8'))
        if document.get('version') != 1:
            raise ValueError(f'Versión de ayuda incompatible en {path.name}.')
        for row in document['guides']:
            route = tuple(row['route'])
            key = row['id']
            guide_list = catalog.setdefault(route, [])
            if route not in ROUTES or not re.fullmatch('[a-z0-9-]+', key) or any(guide.key == key for guide in guide_list):
                raise ValueError(f'Guía de operación inválida en {path.name} para {route} / {key}.')
            blocks = tuple(block_pairs(row['blocks']))
            references = tuple(block_pairs(row['references'])) if row['references'] else ()
            if not all(urlsplit(url).scheme == 'https' and urlsplit(url).hostname for _, url in references):
                raise ValueError(f'Una referencia no tiene una dirección HTTPS válida en {path.name}.')
            guide_list.append(OperationGuide(key, row['title'], row['summary'], row.get('when', {}),
                                             blocks, references, row.get('fields', {}),
                                             row.get('field_labels', {}), row.get('diagram', ''),
                                             row.get('reading',''),row.get('limits',''),row.get('example','')))
    return {key: tuple(values) for key, values in catalog.items()}


def panel_fields(panel):
    fields = dict(vars(panel))
    for attribute in ('fields', 'editors'):
        controls = getattr(panel, attribute, {})
        if isinstance(controls, dict):
            fields.update(controls)
    return fields


def field_option(control):
    if hasattr(control, 'currentData'):
        value = control.currentData()
        return control.currentIndex() if value is None else value
    if hasattr(control, 'isChecked'):
        return control.isChecked()
    return None


def panel_guide(key, panel):
    guides = operation_guides().get(tuple(key), ())
    if not guides:
        return None
    fields = panel_fields(panel)
    matches = (guide for guide in guides if all(field_option(fields.get(name)) == value for name, value in guide.when.items()))
    return max(matches, key=lambda guide: len(guide.when), default=None)


def update_field_help(key, panel):
    """Apply the visible operation descriptors without overwriting active errors."""
    guide = panel_guide(key, panel)
    fields = panel_fields(panel)
    entries = guide.fields if guide is not None else {}
    for name in getattr(panel, '_guided_field_keys', set()) | entries.keys():
        control = fields.get(name)
        if not hasattr(control, 'setToolTip') or control.property('inputError'):
            continue
        baseline = getattr(control, '_form_help_baseline', None)
        if baseline is None:
            baseline = control.toolTip()
            control._form_help_baseline = baseline
        control.setToolTip(entries.get(name, baseline))
    panel._guided_field_keys = set(entries)
    return guide


def bind_operation_help(key, panel):
    """Refresh field hints when an authored guide depends on a selector."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox

    guides = operation_guides().get(tuple(key), ())
    fields = panel_fields(panel)
    for name in {name for guide in guides for name in guide.when}:
        field = fields.get(name)
        if isinstance(field, QComboBox):
            field.currentIndexChanged.connect(lambda *_: update_field_help(key, panel))
        elif isinstance(field, QAbstractButton):
            field.toggled.connect(lambda *_: update_field_help(key, panel))
    update_field_help(key, panel)
