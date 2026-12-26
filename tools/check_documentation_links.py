"""Check local Markdown links, image paths and heading anchors in the public guides."""

from collections import Counter
from functools import cache
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
DESTINATION = r'(<[^>\n]*>|(?:[^()\s]|\([^()\n]*\))+)'
LINK = re.compile(r'\[[^\]\n]*\]\(\s*'+DESTINATION)
REFERENCE = re.compile(r'^\s{0,3}\[[^\]\n]+\]:\s*'+DESTINATION)
HTML_LINK = re.compile(r'''\b(?:href|src)=["']([^"']+)["']''',re.IGNORECASE)
HTML_ANCHOR = re.compile(r'''<a\b[^>]*\b(?:id|name)=["']([^"']+)["']''',re.IGNORECASE)
FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})')
HEADING = re.compile(r'^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$')
CODE = re.compile(r'`+[^`\n]+`+')


def content_lines(path):
    fence = ''
    for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(),1):
        delimiter = FENCE.match(line)
        if delimiter:
            chars = delimiter[1]
            if not fence:
                fence = chars
            elif chars[0] == fence[0] and len(chars) >= len(fence) and not line[delimiter.end():].strip():
                fence = ''
        elif not fence:
            yield number,line


@cache
def anchors(path):
    counts = Counter()
    result = set()
    for _, line in content_lines(path):
        result.update(HTML_ANCHOR.findall(line))
        if heading := HEADING.match(line):
            title = re.sub(r'\[([^\]]+)\]\([^)]+\)',r'\1',heading[1])
            title = re.sub(r'<[^>]*>','',title).lower()
            slug = ''.join(char for char in title if char.isalnum() or char in ' _-')
            slug = slug.replace(' ','-')
            number = counts[slug]
            result.add(f'{slug}-{number}' if number else slug)
            counts[slug] += 1
    return result


def public_pages(root):
    docs = root/'docs'
    return sorted([*root.glob('*.md'), *docs.glob('*.md'), *docs.joinpath('scope').rglob('*.md'),
                   *docs.joinpath('development').rglob('*.md'), *docs.joinpath('releases').rglob('*.md')])


def audit(root=ROOT):
    # Resolve both sides of the containment check in the same namespace.
    # Windows may provide the workspace through an 8.3 directory alias.
    root = root.resolve()
    pages = public_pages(root)
    problems = []
    checked = 0
    anchors.cache_clear()
    for page in pages:
        for number, line in content_lines(page):
            plain = CODE.sub('',line)
            destinations = LINK.findall(plain)+REFERENCE.findall(plain)+HTML_LINK.findall(plain)
            for destination in destinations:
                url = urlsplit(destination.removeprefix('<').removesuffix('>'))
                if url.scheme or url.netloc:
                    continue
                checked += 1
                target = (page.parent/unquote(url.path)).resolve() if url.path else page
                if not target.is_relative_to(root) or not target.exists():
                    reason = 'ruta ausente o fuera del repositorio'
                elif url.fragment and target.is_file() and target.suffix.lower() == '.md' and unquote(url.fragment) not in anchors(target):
                    reason = 'ancla ausente'
                else:
                    continue
                problems.append({'file':page.relative_to(root).as_posix(),'line':number,
                                 'target':destination,'reason':reason})
    return {'pages':len(pages),'local_links':checked,'problems':problems,
            'passed': bool(pages and checked and not problems)}
