"""Join historical form and actual execution observations without conflating them."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'docs/engineering/phase_11/evidence'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


INSTRUMENTS = {
    ('sdr_capture', 0): ['test_sdr_desktop.test_virtual_record_and_figure_from_the_standard_results_header',
                         'test_sdr_desktop.test_cancel_reception_discards_an_open_sigmf_transaction'],
    ('instrument_scope', 0): ['test_instrument_desktop'],
}


def build():
    inventory = read(EVIDENCE / 'operation-inventory.json')
    workbench = read(EVIDENCE / 'workbench-inventory.json')
    calculations = defaultdict(list)
    sources = {}
    for path in sorted(EVIDENCE.glob('*.json')):
        if not path.name.startswith(('calculations-', 'guide-')):
            continue
        evidence = read(path)
        sources[path.name] = evidence['source']
        for i, case in enumerate(evidence['cases']):
            calculations[tuple(case['route'])].append({
                'file': path.name, 'row': i, 'case': case['case'],
                'conditions': case.get('conditions'), 'outcome': case['outcome'],
                'output_kinds': dict(Counter(r['kind'] for r in case.get('records', []))),
                'figure_axes': case.get('figure_axes'), 'fixture': case.get('fixture'),
            })
    forms = defaultdict(list)
    for i, operation in enumerate(inventory['operations']):
        forms[tuple(operation['route'])].append((i, operation))
    rows = []
    totals = Counter()
    for i, route in enumerate(workbench['routes']):
        key = tuple(route['route'])
        cases = calculations[key]
        guide_rows = []
        selector_rows = []
        initial = []
        for row, operation in forms[key]:
            totals[operation['configuration']] += 1
            if operation['configuration'] == 'initial':
                initial.append(row)
            elif operation['configuration'] == 'selector':
                selector_rows.append({'row': row, 'selector': operation['selector'],
                                      'option': operation['option'], 'option_index': operation['option_index']})
            elif operation['configuration'] == 'guide':
                references = [case for case in cases
                              if case['case'] == operation['operation']
                              and case['conditions'] == operation['when']]
                successful = [case for case in references if case['outcome'] == 'records-delivered']
                if successful:
                    state = 'records-delivered'
                elif key in INSTRUMENTS:
                    state = 'simulated-instrument'
                else:
                    state = 'no-matching-delivery'
                totals['guide:' + state] += 1
                guide_rows.append({'row': row, 'operation': operation['operation'],
                                   'when': operation['when'], 'state': state,
                                   'executions': references})
        rows.append({'route': route['route'], 'title': route['title'], 'area': route['area'],
                     'workbench_row': i, 'initial_form_rows': initial, 'guides': guide_rows,
                     'selectors_observed': selector_rows, 'executions': cases,
                     'simulated_instrument_tests': INSTRUMENTS.get(key, []),
                     'output_tabs_observed': route['result_tabs']})
    return {'schema': 1, 'scope': 'Historical form inspection and real delivery observations; independent mathematics and current platform qualification are separate evidence.',
            'form_source': inventory['source'], 'workbench_source': workbench['source'],
            'execution_sources': sources, 'counts': dict(totals), 'routes': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = build()
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(report['counts'])


if __name__ == '__main__':
    main()
