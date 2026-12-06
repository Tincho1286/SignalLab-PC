"""Authored scientific guidance for concrete operations, shared by F1 and the library."""

from dataclasses import dataclass
from functools import lru_cache
import json
import re
from urllib.parse import urlsplit

from .library_content import block_pairs, data_root


_GUIDE_SECTIONS = {
    'Parámetros de entrada': 'input_notes',
    'Procedimiento': 'procedure',
    'Cómo empezar': 'procedure',
    'Cargar la señal': 'procedure',
    'Resultados': 'reading',
    'Qué muestra el informe': 'reading',
    'Validez y errores frecuentes': 'limits',
    'Ejemplo reproducible': 'example',
    'Ejemplo verificable': 'example',
    'Ejemplo': 'example',
    'Datos reproducibles': 'example',
}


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
    procedure: str = ''
    input_notes: str = ''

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
            details = []
            sections = {}
            for heading, text in block_pairs(row['blocks']):
                section = _GUIDE_SECTIONS.get(heading)
                if section:
                    sections.setdefault(section, []).append(text)
                else:
                    details.append((heading, text))
            content = {name: row.get(name) or '\n\n'.join(sections.get(name, ()))
                       for name in set(_GUIDE_SECTIONS.values())}
            sources = row['references']
            if isinstance(sources, str):
                sources = document.get('reference_sets', {})[sources]
            references = tuple(block_pairs(sources)) if sources else ()
            if not all(urlsplit(url).scheme == 'https' and urlsplit(url).hostname for _, url in references):
                raise ValueError(f'Una referencia no tiene una dirección HTTPS válida en {path.name}.')
            fields, labels = row.get('fields', {}), row.get('field_labels', {})
            if not all(isinstance(entries, dict) and all(isinstance(name, str) and isinstance(value, str) and value.strip()
                                                         for name, value in entries.items()) for entries in (fields, labels)):
                raise ValueError(f'Parámetros de ayuda inválidos para {route} / {key}.')
            if not fields.keys() <= labels.keys():
                raise ValueError(f'Faltan nombres visibles de parámetros para {route} / {key}.')
            guide_list.append(OperationGuide(key, row['title'], row['summary'], row.get('when', {}),
                                             tuple(details), references, fields, labels, row.get('diagram', ''),
                                             **content))
    return {key: tuple(values) for key, values in catalog.items()}


def panel_fields(panel):
    fields = {}
    for scope in (getattr(panel,'panel',None), panel):
        if scope is not None:
            fields.update(vars(scope))
            for attribute in ('fields', 'editors', 'example_fields'):
                controls = getattr(scope, attribute, {})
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

    key = tuple(key)
    guides = operation_guides().get(key, ())
    if not guides:
        return
    bound = getattr(panel, '_operation_help_routes', set())
    subpanel_bound = getattr(getattr(panel, 'panel', None), '_operation_help_routes', set())
    if key in bound or key in subpanel_bound:
        return
    panel._operation_help_routes = bound | {key}
    fields = panel_fields(panel)
    for name in {name for guide in guides for name in guide.when}:
        field = fields.get(name)
        if isinstance(field, QComboBox):
            field.currentIndexChanged.connect(lambda *_: update_field_help(key, panel))
        elif isinstance(field, QAbstractButton):
            field.toggled.connect(lambda *_: update_field_help(key, panel))
    update_field_help(key, panel)
