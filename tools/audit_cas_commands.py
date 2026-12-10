"""Index the live CAS registry, templates, help and mathematical evidence."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

from audit_workbench_ux import ROOT, source_identity


def command_names(text):
    # Retain the leading invocable command, then include operators that
    # have no function-call syntax of their own.
    return list(dict.fromkeys(re.findall(r'\b([A-Za-z][A-Za-z0-9_]*)\s*\(',text)
                              + re.findall(r'\b(ans|and|or|not)\b',text)))


def inventory():
    sys.path.insert(0,str(ROOT))
    from signallab_pc.cas_engine import FUNCTIONS,SPECIAL
    from signallab_pc.cas_commands import COMMAND_ALIASES,GROUPS

    docs=ROOT/'docs/engineering/phase_11/CAS_VERIFICATION.md'
    help_path=ROOT/'signallab_pc/assets/library/cas.json'
    forms=json.loads(help_path.read_text(encoding='utf-8'))['forms']
    function_path=ROOT/'signallab_pc/assets/library/functions.json'
    function_articles=json.loads(function_path.read_text(encoding='utf-8'))['references']
    names=set(FUNCTIONS)|SPECIAL|{'N'}
    rows={name:{'name':name,'dispatch':'special' if name in SPECIAL or name=='N' else 'function',
                'templates':[],'help':[],'verification_rows':[]} for name in sorted(names)}
    for group,templates in GROUPS:
        for title,template in templates:
            name=command_names(template)[0]
            if name not in rows:
                raise ValueError(f'Plantilla sin comando registrado: {template}')
            for reference in set(command_names(template)) & names:
                rows[reference]['templates'].append({'group':group,'title':title,'syntax':template})
    sections=[('reference:cas-arguments',forms),*((article['id'],article.get('forms',[])) for article in function_articles)]
    for article,form_list in sections:
        for form in form_list:
            for name in {item if item == 'N' else item.lower() for item in command_names(form['syntax'])} & names:
                rows[name]['help'].append({'article':article,'title':form['title'],'syntax':form['syntax']})
    for line_number,line in enumerate(docs.read_text(encoding='utf-8').splitlines(),1):
        if line.startswith('| `'):
            for name in set(command_names(line.split('|')[1])) & names:
                rows[name]['verification_rows'].append(line_number)
    counts=Counter({'registered_names':len(rows)})
    for name,row in rows.items():
        canonical=COMMAND_ALIASES.get(name.lower())
        if canonical:
            row['canonical_command']=canonical
        for field in ('templates','help','verification_rows'):
            counts['with_'+field]+=bool(row[field])
            effective=row[field] or (rows[canonical][field] if canonical else [])
            row['effective_'+field]=effective
            counts['with_effective_'+field]+=bool(effective)
        if row['templates'] or canonical and rows[canonical]['templates']:
            counts['searchable_names']+=1
    return {'source':source_identity(),'counts':dict(counts),'catalog_help':str(help_path.relative_to(ROOT).as_posix()),
            'verification_document':str(docs.relative_to(ROOT).as_posix()),
            'scope':'Registry and cross-references. A verification row records a test reference; its presence does not certify every command variant.',
            'commands':list(rows.values())}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    report=inventory()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(report['counts'])


if __name__=='__main__':
    main()
