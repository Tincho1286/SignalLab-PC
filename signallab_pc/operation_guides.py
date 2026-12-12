"""Authored scientific guidance for concrete operations, shared by F1 and the library."""

from dataclasses import dataclass, field
from functools import lru_cache
import json
import re
from urllib.parse import urlsplit

from .calculation_mode import METHOD_GUIDANCE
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
    field_details: dict = field(default_factory=dict)
    figure_sections: dict = field(default_factory=dict)
    field_groups: dict = field(default_factory=dict)

    def field_rows(self):
        return [(self.field_labels[key], '\n\n'.join(filter(None, (text, self.field_details.get(key)))))
                for key, text in self.fields.items()]

    def grouped_field_rows(self):
        rows = dict(zip(self.fields, self.field_rows()))
        groups = [(title, [rows.pop(key) for key in keys]) for title, keys in self.field_groups.items()]
        if rows:
            groups.insert(0, ('Qué cargar en cada campo', list(rows.values())))
        return groups

    def describe_controls(self, controls):
        for key, control in controls.items():
            control.setAccessibleName(self.field_labels[key])
            control.setToolTip(self.fields[key])


@lru_cache(maxsize=1)
def operation_guides():
    from .workspaces import ROUTES

    catalog = {}
    for path in sorted((data_root() / 'operations').glob('*.json')):
        document = json.loads(path.read_text(encoding='utf-8'))
        if document.get('version') != 1:
            raise ValueError(f'Versión de ayuda incompatible en {path.name}.')
        field_sets = {
            'calculation-method': {
                'fields': {'method': ' '.join(f'{name}. {text}' for name, text in METHOD_GUIDANCE)},
                'field_labels': {'method': 'Método de cálculo'},
            },
            **document.get('field_sets', {}),
        }
        rows = document['guides']
        if any(row.get('campaign_families') for row in rows):
            from .campaign_guides import campaign_guide_rows

            rows = campaign_guide_rows(rows)
        for row in rows:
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
            shared_fields = [field_sets[name] for name in row.get('field_sets', ())]
            if row.get('local_sources'):
                from .local_input_guides import source_fields

                shared_fields.extend(source_fields(**source) for source in row['local_sources'])
            field_groups = dict(row.get('field_groups', {}))
            if domain := row.get('band_specification'):
                from .band_specification import guide_fields

                edges, by_shape = guide_fields(domain)
                shared_fields.append(edges)
                field_groups.update(by_shape)
            if block := row.get('workflow_block'):
                from .workflow_help import settings_help

                parameters = settings_help()[block]
                names = row['workflow_fields']
                shared_fields.append({
                    'fields': {name: parameters[name][1] for name in names},
                    'field_labels': {name: parameters[name][0] for name in names},
                })
            fields, labels, field_details = ({name: value for source in (*shared_fields, row)
                                             for name, value in source.get(group, {}).items()}
                                            for group in ('fields', 'field_labels', 'field_details'))
            figure_sections = row.get('figure_sections', {})
            if not all(isinstance(entries, dict) and all(isinstance(name, str) and isinstance(value, str) and value.strip()
                                                         for name, value in entries.items())
                       for entries in (fields, labels, field_details, figure_sections)):
                raise ValueError(f'Parámetros de ayuda inválidos para {route} / {key}.')
            if not field_details.keys() <= fields.keys() <= labels.keys():
                raise ValueError(f'Faltan nombres visibles de parámetros para {route} / {key}.')
            if not isinstance(field_groups, dict) or not all(
                    isinstance(title, str) and title.strip() and isinstance(keys, list) and keys
                    and all(isinstance(name, str) and name in fields for name in keys)
                    for title, keys in field_groups.items()):
                raise ValueError(f'Grupo de parámetros inválido para {route} / {key}.')
            grouped_keys = [name for keys in field_groups.values() for name in keys]
            if len(grouped_keys) != len(set(grouped_keys)):
                raise ValueError(f'Un parámetro aparece en varios grupos para {route} / {key}.')
            if not set(figure_sections.values()) <= {heading for heading, _ in details}:
                raise ValueError(f'Una figura apunta a una sección inexistente de {route} / {key}.')
            guide_list.append(OperationGuide(key, row['title'], row['summary'], row.get('when', {}),
                                             tuple(details), references, fields, labels, row.get('diagram', ''),
                                             field_details=field_details, figure_sections=figure_sections, field_groups=field_groups,
                                             **content))
    return {key: tuple(values) for key, values in catalog.items()}


def panel_fields(panel):
    fields = {}
    for scope in (getattr(panel,'panel',None), panel):
        if scope is not None:
            fields.update(vars(scope))
            for attribute in ('fields', 'editors', 'example_fields', 'help_fields'):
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
