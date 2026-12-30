"""Authored guides for block ports, settings and finite or continuous use."""

from functools import lru_cache
from urllib.parse import urlsplit

from .library_content import block_pairs, read_data
from .workflow_examples import HELP_ARTICLE, sections as example_sections
from .workflow_operation_catalog import CATALOG, GUIDE_ROUTES, SEARCH_TERMS


def article_id(block):
    return 'workflow-block:'+block


@lru_cache(maxsize=1)
def _quick_starts():
    notes = read_data('workflow-blocks.json', 'quick_start')
    if notes.keys() != CATALOG.keys() or not all(isinstance(text, str) and text.strip() for text in notes.values()):
        raise ValueError('Cada bloque de Flujos requiere una explicación de uso.')
    return notes


def quick_guide(block):
    """Use the same port names in the diagram, the picker and the library."""
    operation = CATALOG[block]
    inputs = ' · '.join(operation.sources) if operation.sources else 'Sin cables de entrada. Configurá el bloque.'
    return f'{_quick_starts()[block]}\n\nEntradas · {inputs}\nSalida · {operation.result}'


def _references(entries):
    references = block_pairs(entries)
    if any(urlsplit(url).scheme != 'https' or not urlsplit(url).hostname for _, url in references):
        raise ValueError('Las referencias de Flujos requieren direcciones HTTPS válidas.')
    return references


@lru_cache(maxsize=1)
def settings_help():
    result = {}
    shared = read_data('workflow-blocks.json', 'settings_sets')
    all_labels = read_data('workflow-blocks.json', 'setting_labels')
    for row in read_data('workflow-blocks.json', 'guides'):
        block = row['block']
        sources = [shared[name] for name in row.get('settings_sets', ())]
        sources.append(row.get('settings', {}))
        if not all(isinstance(source, dict) and all(isinstance(text, str) and text.strip() for text in source.values())
                   for source in sources):
            raise ValueError(f'Ayuda de parámetros inválida para {block}.')
        description = {key: value for source in sources for key, value in source.items()}
        labels = all_labels[block]
        if description.keys() != labels.keys():
            raise ValueError(f'La guía de {block} requiere un rótulo por cada parámetro.')
        result[block] = {key: (label, description[key]) for key, label in labels.items()}
    return result


@lru_cache(maxsize=1)
def guides():
    source = 'workflow-blocks.json'
    references = {group: _references(entries) for group, entries in read_data(source, 'references').items()}
    studies = {example['study']:example for example in example_sections()}
    result = {}
    for row in read_data(source, 'guides'):
        key = row['block']
        if key not in CATALOG or key in result:
            raise ValueError('La guía corresponde a un bloque desconocido o duplicado.')
        sections = block_pairs(row['blocks'])
        title, purpose = sections[0]
        sections[0] = (title, quick_guide(key) + '\n\n' + purpose)
        diagram = row.get('diagram', ())
        if diagram and (len(diagram) != 3 or any(not isinstance(entry,str) or not entry.strip() for entry in diagram)):
            raise ValueError('El esquema de Flujos requiere tres etapas con texto.')
        related = [(HELP_ARTICLE, 'Flujos de proyecto')]
        if study := row.get('study'):
            example = studies[study]
            related.append((example['article_id'],example['title']))
        route = GUIDE_ROUTES[key]
        result[key] = dict(title=row['title'], article_id=article_id(key), category='Flujos', route=None,
                           content_kind='tool', blocks=sections, related=related,
                           references=references[row.get('reference_group', 'dsp')],
                           workflow_diagram=diagram, tools=(route,) if route else (),
                           search_aliases=[CATALOG[key].name, SEARCH_TERMS.get(key,'')],
                           workflow_settings=settings_help()[key])
    if result.keys() != CATALOG.keys():
        raise ValueError('Cada bloque del catálogo requiere una guía de Flujos.')
    return result


def sections():
    from copy import deepcopy
    return deepcopy(list(guides().values()))
