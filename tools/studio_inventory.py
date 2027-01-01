"""Compare the public desktop contracts with the audited SignalLab baseline."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BASELINE = ROOT / 'docs/engineering/studio/parity.json'


def inventory():
    from signallab_pc.command_palette import commands
    from signallab_pc.desktop_keys import SHORTCUTS
    from signallab_pc.library_catalog import sections
    from signallab_pc.tool_catalog import BY_KEY, DETAILS_BY_KEY
    from signallab_pc.workflow_operation_catalog import CATALOG
    from signallab_pc.workspaces import ROUTES

    guides = {tuple(s['route'][1:3]): s for s in sections() if s.get('route') and s['content_kind'] == 'tool'}
    tools = {}
    for key, entry in DETAILS_BY_KEY.items():
        guide = guides[key]
        tools[guide['article_id']] = {
            'route': list(ROUTES[key]), 'family': list(BY_KEY[key]['key']), 'area': entry['area'],
            'operations': [op.key for op in guide.get('operations', ())],
        }
    return {
        'tools': tools,
        'legacy': {f'{kind}:{task}': list(route) for (kind, task), route in ROUTES.items()
                   if (kind, task) not in BY_KEY},
        'blocks': {key: {'inputs': list(op.sources), 'output': op.result} for key, op in CATALOG.items()},
        'commands': {choice.target[1]: choice.title for choice in commands()},
        'shortcuts': dict(SHORTCUTS),
        'articles': [s['article_id'] for s in sections()],
    }


def differences(reference, current):
    for category, expected in reference.items():
        actual = current[category]
        if category == 'articles':
            for key in sorted(set(expected) - set(actual)):
                yield f'Falta el artículo {key}'
            continue
        for key, item in expected.items():
            if key not in actual:
                yield f'Falta {category}/{key}'
            elif actual[key] != item:
                yield f'Cambió {category}/{key}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, default=BASELINE)
    args = parser.parse_args()
    current = inventory()
    reference = json.loads(args.reference.read_text(encoding='utf-8'))
    issues = list(differences(reference, current))
    print({name: len(items) for name, items in current.items()})
    for issue in issues:
        print(issue)
    return int(bool(issues))


if __name__ == '__main__':
    raise SystemExit(main())
