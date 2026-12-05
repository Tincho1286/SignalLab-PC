"""Authored guides for block ports, settings and finite or continuous use."""

from functools import lru_cache
from urllib.parse import urlsplit

from .library_content import block_pairs, read_data
from .workflow_examples import HELP_ARTICLE, sections as example_sections
from .workflow_operation_catalog import CATALOG, GUIDE_ROUTES, SEARCH_TERMS


def article_id(block):
    return 'workflow-block:'+block


def _references(entries):
    references = block_pairs(entries)
    if any(urlsplit(url).scheme != 'https' or not urlsplit(url).hostname for _, url in references):
        raise ValueError('Las referencias de Flujos requieren direcciones HTTPS válidas.')
    return references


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
                           search_aliases=[CATALOG[key].name, SEARCH_TERMS.get(key,'')])
    if result.keys() != CATALOG.keys():
        raise ValueError('Cada bloque del catálogo requiere una guía de Flujos.')
    return result


def sections():
    from copy import deepcopy
    return deepcopy(list(guides().values()))
