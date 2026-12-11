"""Join observed desktop fields with the current library and scientific catalogs."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _commands(library):
    from signallab_pc.cas_commands import COMMAND_ALIASES, GROUPS
    from signallab_pc.cas_engine import CONSTANTS, FUNCTIONS, SPECIAL
    from signallab_pc.cas_reference import command_names

    by_name = defaultdict(list)
    for article in library:
        for form in article.get('forms', ()):
            for name in command_names(form['syntax']):
                by_name[name].append({'article': article['article_id'], 'syntax': form['syntax']})
    templates = defaultdict(list)
    for group, entries in GROUPS:
        for label, template in entries:
            templates[template.split('(', 1)[0]].append({'group': group, 'label': label, 'template': template})
    return {
        'commands': [{'name': name, 'arguments_documented_by_form': by_name[name],
                      'templates': templates[name], 'template_alias_of': COMMAND_ALIASES.get(name),
                      'editorial_review': 'pending'} for name in sorted(FUNCTIONS.keys() | SPECIAL | {'N'})],
        'aliases_offered_by_template_search': COMMAND_ALIASES,
        'constants': sorted(CONSTANTS),
        'syntax_requiring_manual_review': [':=', '=', '==', '!=', '<', '<=', '>', '>=', '+', '-', '*', '/', '^',
                                           '**', '%', 'and', 'or', 'not', 'subscript', 'function definition', 'rN'],
    }


def _flow_parameters(spec, path=(), when=()):
    from signallab_pc.workflow_fields import Choice, ComplexGrid, Optional, Sequence, Variant, initial

    if isinstance(spec, dict):
        for name, item in spec.items():
            yield from _flow_parameters(item, (*path, name), when)
    elif isinstance(spec, Variant):
        selector = (*path, spec.selector or '$variant')
        yield from _flow_parameters(spec.choices, selector, when)
        for value, branch in spec.branches.items():
            yield from _flow_parameters(branch, path, (*when, {'selector': selector, 'value': value}))
    elif isinstance(spec, Optional):
        yield {'path': path, 'when': when, 'type': 'optional', 'default': None, 'omit_when_empty': spec.omit}
        yield from _flow_parameters(spec.field, path, (*when, {'enabled': path}))
    elif isinstance(spec, Sequence):
        yield {'path': path, 'when': when, 'type': 'sequence', 'default': initial(spec)}
        yield from _flow_parameters(spec.field, (*path, '[]'), when)
    else:
        row = {'path': path, 'when': when, 'type': type(spec).__name__, 'default': initial(spec)}
        if isinstance(spec, Choice):
            row.update(options=spec.labels, custom=spec.custom)
        if isinstance(spec, ComplexGrid):
            row.update(mode=spec.mode, dimension=spec.dimension)
        yield row


def _workflows(library):
    from signallab_pc.workflow_application import _ARITY
    from signallab_pc.workflow_fields import FIELDS, parameter_help_keys, parameter_names
    from signallab_pc.workflow_help import article_id
    from signallab_pc.workflow_operation_catalog import CATALOG, operation_mode

    for key, operation in CATALOG.items():
        article = library[article_id(key)]
        documented = article.get('workflow_settings', {})
        settings = [{'path': path, 'label': label,
                     'help_key': next((name for name in parameter_help_keys(path) if name in documented), None)}
                    for path, label in parameter_names(FIELDS[key])]
        yield {'id': key, 'title': operation.name, 'article': article['article_id'], 'mode': operation_mode(key),
               'input_counts': _ARITY[key], 'ports': operation.sources, 'result': operation.result,
               'parameters': list(_flow_parameters(FIELDS[key])),
               'configurable_parameters': settings,
               'chapters': [name for name, _ in article['blocks']],
               'diagram': article.get('workflow_diagram'), 'related': article['related'],
               'editorial_review': 'pending'}


def _observed_fields(tool, guide_fields, article_fields):
    from signallab_pc.tool_catalog import normalize

    focused_tables = {key: {normalize(label) for label in labels} for key, labels in guide_fields.items()}
    general_table = {normalize(label) for label in article_fields}

    def observe(fields, context, authored):
        names = {normalize(name) for name in authored}
        for index, field in enumerate(fields):
            name = field['name']
            identified = name not in ('', 'Este campo')
            focus = field.get('focused_help')
            focused_names = focused_tables.get(field.get('focused_operation'), general_table)
            yield {**field, 'context': context, 'position': index,
                   'label_identified': identified, 'documented_by_exact_label': identified and normalize(name) in names,
                   'has_focused_parameter': normalize(focus) in focused_names if focus is not None else None}

    yield from observe(tool['default_fields'], {'configuration': 'initial'}, article_fields)
    if 'expanded_fields' in tool:
        initial = tool['default_fields']
        yield from observe([field for field in tool['expanded_fields'] if field not in initial],
                           {'configuration': 'advanced'}, article_fields)
    for row in tool['guides']:
        if row['active']:
            authored = guide_fields.get(row['id'], article_fields)
            yield from observe(row['fields'], {'configuration': 'guide', 'id': row['id']}, authored)
            yield from observe(row.get('expanded_fields', ()), {'configuration': 'guide-advanced', 'id': row['id']}, authored)
            for choice in row.get('input_choices', ()):
                yield from observe(choice['fields'], {'configuration': 'guide-input', 'id': row['id'],
                                                     'label': choice['selector'], 'option': choice['option']}, authored)
    for row in tool['choices']:
        yield from observe(row['fields'], {'configuration': 'selector', 'label': row['selector'],
                                          'option': row['option'], 'index': row['index']}, article_fields)
    for choice in tool.get('input_choices', ()):
        yield from observe(choice['fields'], {'configuration': 'input', 'label': choice['selector'],
                                             'option': choice['option'], 'index': choice['index']}, article_fields)


def build(baseline, *, render_figures=False):
    from audit_workbench_ux import source_identity
    from signallab_pc.library_catalog import sections
    from signallab_pc.library_fields import field_rows
    from signallab_pc.tool_catalog import DETAILS_BY_KEY

    content_source = source_identity()
    library = sections()
    by_article = {article['article_id']: article for article in library}
    by_route = {tuple(article['route'][1:3]): article for article in library
                if article.get('route') and article['content_kind'] == 'tool'}
    if len(by_article) != len(library):
        raise ValueError('Hay identificadores de artículos repetidos.')
    counts = Counter()
    figure_backend = None
    if render_figures:
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from signallab_pc.visual_help import diagrams_for

        application = QApplication.instance() or QApplication([])
        figure_backend = application.platformName()
    articles = []
    for article in library:
        section = {key: article[key] for key in ('article_id', 'title', 'topic', 'content_kind')}
        section['headings'] = [title for title, _ in article['blocks']]
        section['related'] = [key for key, _ in article.get('related', ())]
        section['missing_related'] = [key for key in section['related'] if key not in by_article]
        section['references'] = [url for _, url in article.get('references', ())]
        if render_figures:
            section['figures'] = [{'title': name, 'caption': caption, 'pixels': [image.width(), image.height()]}
                                  for name, image, caption in diagrams_for(article)]
        section['editorial_review'] = 'pending'
        counts['articles_'+article['content_kind']] += 1
        counts['missing_related_links'] += len(section['missing_related'])
        articles.append(section)

    routes = []
    for tool in baseline['tools']:
        key = tuple(tool['route'])
        article = by_route[key]
        article_fields = sorted({name for name, _ in field_rows(article['route'])})
        observations = {row['id']: row for row in tool['guides']}
        variants = [{'id': guide.key, 'title': guide.title, 'when': guide.when,
                     'reached': observations.get(guide.key, {}).get('active'), 'field_ids': guide.field_labels,
                     'authored_tooltip_ids': sorted(guide.fields), 'declares_example': bool(guide.example),
                     'declares_procedure': bool(guide.procedure), 'declares_reading': bool(guide.reading),
                     'declares_validity': bool(guide.limits), 'diagram_key': guide.diagram,
                     'references': [url for _, url in guide.references],
                     'directly_loadable_examples': article.get('examples_by_operation', {}).get(guide.key, []),
                     'headings': [title for title, _ in guide.blocks], 'editorial_review': 'pending'}
                    for guide in article['operations']]
        # Match the currently rendered table, which prefers operation-specific
        # entries and can omit the general table when the guide has input notes.
        guide_fields = {guide.key: [name for name, _ in guide.field_rows()]
                        or ([] if guide.input_notes else article_fields) for guide in article['operations']}
        fields = list(_observed_fields(tool, guide_fields, article_fields))
        counts['calculation_routes'] += 1
        counts['operation_guides'] += len(variants)
        counts['operation_guides_without_example_text'] += sum(not row['declares_example'] for row in variants)
        counts['observed_field_occurrences'] += len(fields)
        counts['occurrences_without_exact_documented_label'] += sum(not row['documented_by_exact_label'] for row in fields)
        counts['occurrences_without_tooltip'] += sum(not row['help'].strip() for row in fields)
        counts['occurrences_without_resolved_label'] += sum(not row['label_identified'] for row in fields)
        counts['occurrences_with_focused_parameter'] += sum(row['has_focused_parameter'] is True for row in fields)
        counts['occurrences_without_focused_parameter'] += sum(row['has_focused_parameter'] is False for row in fields)
        counts['occurrences_without_focus_evidence'] += sum(row['has_focused_parameter'] is None for row in fields)
        routes.append({'key': key, 'article': article['article_id'], 'area': tool['area'], 'variants': variants,
                       'article_field_labels': article_fields, 'observations': fields,
                       'directly_loadable_examples': [identifier for identifier, _ in article.get('examples', ())]})
    if {row['key'] for row in routes} != set(DETAILS_BY_KEY):
        raise ValueError('El recorrido de la interfaz no cubre todo el catálogo vigente.')

    cas = _commands(library)
    workflows = list(_workflows(by_article))
    counts.update(workflow_blocks=len(workflows), cas_commands_and_aliases=len(cas['commands']),
                  workflow_configurable_occurrences=sum(len(row['configurable_parameters']) for row in workflows),
                  workflow_occurrences_without_help=sum(not field['help_key'] for row in workflows
                                                        for field in row['configurable_parameters']),
                  cas_without_own_argument_form=sum(not row['arguments_documented_by_form'] for row in cas['commands']))
    return {'form_snapshot': baseline['source'], 'content_source': content_source, 'figure_backend': figure_backend,
            'counts': dict(counts), 'articles': articles,
            'routes': routes, 'cas': cas, 'workflow_blocks': workflows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--forms', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--render-figures', action='store_true')
    args = parser.parse_args()
    data = build(json.loads(args.forms.read_bytes()), render_figures=args.render_figures)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', encoding='utf-8', newline='\n') as output:
        output.write('{\n')
        for index, (key, value) in enumerate(data.items()):
            if index:
                output.write(',\n')
            output.write('  '+json.dumps(key)+': ')
            if isinstance(value, list):
                output.write('[\n')
                output.write(',\n'.join('    '+json.dumps(row, ensure_ascii=False) for row in value))
                output.write('\n  ]')
            else:
                output.write(json.dumps(value, ensure_ascii=False))
        output.write('\n}\n')
    print(json.dumps(data['counts'], ensure_ascii=False))


if __name__ == '__main__':
    main()
