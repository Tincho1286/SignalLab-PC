"""Authored guides for block ports, settings and finite or continuous use."""

from functools import lru_cache
from urllib.parse import urlsplit

from .library_content import block_pairs, read_data
from .workflow_examples import HELP_ARTICLE, sections as example_sections
from .workflow_operation_catalog import CATALOG, GUIDE_ROUTES, SEARCH_TERMS


# Concrete examples of how to wire each port. A dash means the block takes
# its data from the project or generates them from its own settings.
_INPUTS = {
    'scope_time': ('stream_generate',), 'scope_frequency': ('stream_generate',),
    'scope_iq': ('stream_generate',), 'dft': ('exp_generate',), 'idft': ('dft',),
    'compare': ('exp_generate', 'idft'), 'apply_fir': ('exp_generate', 'design_fir'),
    'measure': ('exp_generate',), 'signal_gain': ('exp_generate',),
    'signal_sum': ('exp_generate', 'signal_gain'), 'signal_product': ('exp_generate', 'signal_window'),
    'signal_taper': ('exp_generate', 'signal_window'), 'spectral_filter': ('exp_generate', None),
    'signal_convolution': ('exp_generate', 'signal_window'),
    'signal_correlation': ('signal_gain', 'exp_generate'), 'exp_interval': ('exp_generate',),
    'exp_convert': ('exp_generate',), 'exp_measure': ('exp_generate',), 'exp_normalize': ('exp_generate',),
    'exp_wavelet': ('exp_generate', 'exp_generate'), 'exp_stft': ('exp_generate',),
    'exp_filter': ('exp_generate', 'design_fir'), 'rf_cascade': ('rf_match', 'rf_match'),
    'rf_flat_link': ('rf_match',), 'communications_link': (None,),
    'communications_from_rf': ('rf_flat_link', None),
    'communications_compare': ('communications_link', 'communications_link'),
    'communications_signal': ('communications_link',), 'discretize_bilinear': ('design_rc',),
    'fixed_realize': ('exp_generate', 'design_fir'), 'fixed_signal': ('fixed_realize',),
    'state_from_transfer': ('design_rc',), 'state_feedback': ('state_from_transfer',),
    'state_feedback_model': ('state_feedback',), 'state_simulate': ('state_from_transfer', 'exp_generate'),
    'state_trajectory': ('state_simulate',), 'state_actuator_sensitivity': ('state_feedback',),
    'stat_fit': ('random_iid',), 'psd': ('exp_generate',),
    'monte_carlo_fir': ('stat_fit', 'design_fir', 'apply_fir', 'psd'),
    'bootstrap_uncertainty': ('random_iid',),
}

_NEXT = {
    'stream_generate': 'scope_time', 'dft': 'idft', 'idft': 'compare', 'design_fir': 'apply_fir',
    'apply_fir': 'psd', 'signal_gain': 'signal_sum', 'signal_sum': 'dft', 'signal_product': 'dft',
    'signal_window': 'signal_taper', 'signal_taper': 'dft', 'spectral_filter': 'dft',
    'signal_convolution': 'measure', 'signal_correlation': 'measure',
    'exp_generate': 'dft', 'exp_interval': 'exp_measure', 'exp_convert': 'dft',
    'exp_normalize': 'dft', 'exp_wavelet': 'compare', 'exp_filter': 'scope_time',
    'rf_match': 'rf_cascade', 'rf_cascade': 'rf_flat_link', 'rf_flat_link': 'communications_from_rf',
    'communications_link': 'communications_signal', 'communications_from_rf': 'communications_signal',
    'communications_signal': 'dft', 'design_rc': 'discretize_bilinear', 'discretize_bilinear': 'fixed_realize',
    'fixed_realize': 'fixed_signal', 'fixed_signal': 'compare', 'state_from_transfer': 'state_simulate',
    'state_feedback': 'state_feedback_model', 'state_feedback_model': 'state_simulate',
    'state_simulate': 'state_trajectory', 'state_trajectory': 'measure', 'random_iid': 'stat_fit',
    'stat_fit': 'monte_carlo_fir', 'psd': 'monte_carlo_fir',
}


def article_id(block):
    return 'workflow-block:'+block


def connection_help(block):
    """Give the port names a destination and show a concrete, compatible route."""
    op = CATALOG[block]
    sources = _INPUTS.get(block, ())
    if len(sources) != len(op.sources):
        raise ValueError(f'Faltan ejemplos de entrada para {block}.')
    links = {}
    steps = []
    for name, source in zip(op.sources, sources, strict=True):
        if source:
            links[name] = article_id(source)
            steps.append(f'{name} · Usá la salida de {CATALOG[source].name}.')
        elif block == 'spectral_filter':
            links[name] = 'tool:frequency_filter:0'
            steps.append(f'{name} · Elegí una respuesta en frecuencia guardada en el proyecto.')
        else:
            links[name] = 'tool:communications:link'
            steps.append(f'{name} · Elegí un registro de bits del proyecto o dejá el puerto libre para generarlos.')
    if block == 'communications_signal':
        links.update({'experimento': article_id('communications_link'),
                      'Experimento de comunicaciones': 'tool:communications:link'})
        steps.append('También podés usar el informe de Simular enlace con presupuesto RF.')
    if block == 'exp_stft':
        steps.append('Con Reconstruir, podés enviar las muestras a una DFT. Con Densidad, consultá la potencia de la ventana elegida.')
    elif target := _NEXT.get(block):
        links[op.result] = article_id(target)
        steps.append(f'Para continuar, conectá la salida a {CATALOG[target].name}.')
    elif block.startswith('scope_'):
        steps.append('El visor muestra el resultado en vivo. Para seguir procesando la señal, ramificá el cable de entrada.')
    else:
        steps.append('Abrí el informe en Resultados. En Recorrido podés consultar los datos que recibió cada bloque.')
    return '\n'.join(steps), links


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
        connections, links = connection_help(key)
        sections[0] = (title, quick_guide(key) + '\n\n' + connections + '\n\n' + purpose)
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
                           workflow_settings=settings_help()[key], inline_links=links)
    if result.keys() != CATALOG.keys():
        raise ValueError('Cada bloque del catálogo requiere una guía de Flujos.')
    return result


def sections():
    from copy import deepcopy
    return deepcopy(list(guides().values()))
