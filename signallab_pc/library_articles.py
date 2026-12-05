"""Compatibility API for authored library articles stored as thematic data."""
from functools import lru_cache
from urllib.parse import urlsplit

from .library_content import block_pairs, default_content, read_data
ARTICLES=default_content()[0]

_CHAPTERS = {
    'Qué podés hacer': 'purpose',
    'Cuándo usarla': 'purpose',
    'Qué calcula': 'purpose',
    'Cómo preparar el cálculo': 'procedure',
    'Cómo elegir el intervalo': 'procedure',
    'Cómo cargar los datos': 'procedure',
    'Cómo cargar datos': 'procedure',
    'Cómo definir una red': 'procedure',
    'Cómo cargar un sistema': 'procedure',
    'Cómo preparar el generador': 'procedure',
    'Cómo preparar la lectura': 'procedure',
    'Cómo interpretar la salida': 'reading',
    'Interpretar la salida': 'reading',
    'Cómo interpretar bandas y acumulada': 'reading',
    'Leer los resultados': 'reading',
    'Cómo leer las medidas': 'reading',
    'Interpretar el gráfico': 'reading',
    'Cómo leer el resultado': 'reading',
    'Cómo leer los gráficos': 'reading',
    'Cómo leer el informe': 'reading',
    'Cómo leer la convergencia': 'reading',
    'Qué indica cada medida': 'reading',
    'Qué tener en cuenta': 'limits',
    'Alcance y limitaciones': 'limits',
    'Condiciones de validez': 'limits',
    'Ejemplo': 'example',
    'Ejemplo reproducible': 'example',
}


def article_chapters(blocks):
    """Group authored chapters by meaning, preserving every other named section."""
    chapters, details = {}, []
    for heading, content in blocks:
        if chapter := _CHAPTERS.get(heading):
            chapters.setdefault(chapter, []).append(content)
        else:
            details.append((heading, content))
    return {name: '\n\n'.join(content) for name, content in chapters.items()}, details


@lru_cache(maxsize=1)
def article_materials():
    """Load authored exercises and references for the overview articles."""
    filename = 'article-materials.json'
    groups = {key: tuple(block_pairs(value)) for key, value in read_data(filename, 'references').items()}
    if any(urlsplit(url).scheme != 'https' or not urlsplit(url).hostname
           for refs in groups.values() for _, url in refs):
        raise ValueError('Las referencias de los artículos requieren enlaces HTTPS.')
    materials = {}
    for row in read_data(filename, 'articles'):
        key = tuple(row['route'])
        if key not in ARTICLES or key in materials:
            raise ValueError('Material sin artículo o duplicado en la Biblioteca.')
        example = row.get('example', '')
        if not isinstance(example, str) or (example and not example.strip()):
            raise ValueError('El ejemplo de un artículo debe estar escrito.')
        materials[key] = (example, groups[row['references']])
    return materials


def article_references(route):
    return article_materials().get(tuple(route[1:3]), ('', ()))[1]


def add(keys,purpose,load,result,conditions):
    if isinstance(keys[0],str):keys=[keys]
    for key in keys:ARTICLES[key]=[('Qué podés hacer',purpose),('Cómo preparar el cálculo',load),('Cómo interpretar la salida',result),('Qué tener en cuenta',conditions)]


def article_blocks(route):
    # Missing authorship is an error during development, not generic prose in UI.
    key = tuple(route[1:3])
    blocks = list(ARTICLES[key])
    example, _ = article_materials().get(key, ('', ()))
    if example:
        blocks.append(('Ejemplo reproducible', example))
    return blocks
