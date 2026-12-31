"""Internal links between guides. Library text and HTML remain separate."""

from collections import defaultdict
import html
import re

from .learning_content import GLOSSARY, GLOSSARY_ID
from .workflow_operation_catalog import CATALOG


# Acronyms are case-sensitive even when a guide overrides their destination.
# For example, "ser" is a verb and "dft" is a calculator command.
_ACRONYMS = {word.casefold(): word for word in GLOSSARY if word.isupper()}


def _pattern(terms):
    phrases = sorted(terms, key=len, reverse=True)
    return re.compile(r'(?<!\w)(?:' + '|'.join(map(re.escape, phrases)) + r')(?!\w)', re.IGNORECASE)


class LibraryLinks:
    def __init__(self, sections):
        self.articles = {s['article_id']: s for s in sections}
        self.terms = {word.casefold(): 'term/'+word for word in GLOSSARY}
        titles = defaultdict(set)
        for section in sections:
            if section['content_kind'] in ('tool', 'concept') or section.get('study'):
                titles[section['title'].casefold()].add(section['article_id'])
        for name, targets in titles.items():
            if len(targets) == 1 and len(name) >= 3:
                self.terms.setdefault(name, 'article/'+next(iter(targets)))
        self.terms.update({
            'experimento digital': 'article/workflow-block:communications_link',
            'experimento de comunicaciones': 'article/tool:communications:link',
            'dft inversa': 'article/tool:basic:idft',
            'filtro adaptado': 'article/tool:communications:pulse',
            'espectrograma': 'article/workflow-block:exp_stft',
        })
        self.common = _pattern(self.terms)
        self.blocks = {op.name.casefold(): 'article/workflow-block:'+key for key, op in CATALOG.items()}
        self.blocks.update({'dft': 'article/workflow-block:dft', 'dft inversa': 'article/workflow-block:idft',
                            'diseño fir': 'article/workflow-block:design_fir',
                            'aplicar fir': 'article/workflow-block:apply_fir',
                            'filtrar por bloques': 'article/workflow-block:exp_filter'})
        for section in sections:
            for target in section.get('inline_links', {}).values():
                if target not in self.articles:
                    raise ValueError(f'La guía enlaza a un artículo desconocido: {target}')

    def renderer(self, section):
        current = section['article_id']
        local = {name.casefold(): 'article/'+target for target, name in section.get('related', ())}
        if current.startswith('workflow-block:') or section.get('study'):
            local.update(self.blocks)
        local.update({name.casefold(): 'article/'+target for name, target in section.get('inline_links', {}).items()})
        specific = _pattern(local) if local else None
        seen = set()

        def render(text):
            pieces = []
            position = 0
            while position < len(text):
                match = self.common.search(text, position)
                if specific:
                    preferred = specific.search(text, position)
                    if preferred and (not match or preferred.start() <= match.start()):
                        match = preferred
                if match is None:
                    break
                word = match.group()
                key = word.casefold()
                destination = local.get(key) or self.terms[key]
                pieces.append(html.escape(text[position:match.start()]))
                position = match.end()
                if ((_ACRONYMS.get(key, word) != word) or
                        (key in seen and key not in local) or destination == 'article/'+current or
                        destination.startswith('term/') and current == GLOSSARY_ID):
                    pieces.append(html.escape(word))
                    continue
                seen.add(key)
                pieces.append(f'<a href="library:{html.escape(destination)}">{html.escape(word)}</a>')
            pieces.append(html.escape(text[position:]))
            return ''.join(pieces).replace('\n', '<br>')

        return render
