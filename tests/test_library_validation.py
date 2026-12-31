"""Reject incomplete library data and ambiguous teaching examples before rendering."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from signallab_pc import library_catalog as catalog, library_content as content


class LibraryValidation(unittest.TestCase):
    def test_acronyms_preserve_case_without_consuming_the_first_real_link(self):
        from signallab_pc.learning_content import GLOSSARY
        from signallab_pc.library_links import LibraryLinks

        links = LibraryLinks(catalog.sections())
        example = links.articles['example:referencia-com-carrier-portadora']
        render = links.renderer(example)
        procedure = dict(example['blocks'])['Procedimiento']
        self.assertIn('debe ser exp(jπ/4)', render(procedure))
        self.assertEqual(render('Ser, ser y Ser. SER'), 'Ser, ser y Ser. <a href="library:term/SER">SER</a>')
        for term in GLOSSARY:
            if term.isupper():
                for variant in (term.lower(), term.title()):
                    if variant != term:
                        with self.subTest(term=term, variant=variant):
                            self.assertEqual(render(variant), variant)
        self.assertIn('library:term/varianza', render('Varianza'))

        block = links.renderer(links.articles['workflow-block:communications_signal'])
        self.assertEqual(block('dft([1,2,3,4]) y bibo'), 'dft([1,2,3,4]) y bibo')
        self.assertIn('library:article/workflow-block:dft', block('DFT'))

    def test_titles_in_prose_do_not_link_unrelated_tools(self):
        from signallab_pc.library_links import LibraryLinks

        links = LibraryLinks(catalog.sections())
        render = links.renderer(links.articles['tool:basic:sum'])
        sentence = 'Combiná entradas para estudiar interferencia o reconstruir una señal.'
        self.assertEqual(render(sentence), sentence)
        self.assertIn('library:article/tool:communications:interference', render('Abrí Interferencia.'))
        self.assertIn('library:article/tool:sampling:3', render('Elegí Reconstruir una señal.'))

        render = links.renderer(links.articles['tool:signal_product:0'])
        self.assertEqual(render('Podés aplicar una ventana.'), 'Podés aplicar una ventana.')
        self.assertIn('library:article/workflow-block:signal_taper', render('Elegí Aplicar una ventana.'))
        self.assertEqual(render('Depende de la precisión numérica.'), 'Depende de la precisión numérica.')
        self.assertIn('library:article/tool:sampling:5', render('Abrí Precisión numérica.'))
        self.assertIn('library:article/tool:transform_lab:z', render('Calculá la transformada Z.'))

        example = links.articles['example:modelo-fir-noise-psd']
        statement = dict(example['blocks'])['Enunciado']
        for section in (example, links.articles['tool:random:generate']):
            self.assertEqual(links.renderer(section)(statement),
                             '<a href="library:term/PSD">Densidad de potencia bilateral</a>.')

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.topics = self.root/'topics'
        self.topics.mkdir()

    def write(self, name, value):
        (self.root/name).write_text(json.dumps(value), encoding='utf8')

    def test_fragments_and_guides_require_a_unique_route_and_complete_text(self):
        self.write('fragments.json', dict(version=2))
        with self.assertRaises(ValueError):
            content.read_content(self.root)
        self.write('fragments.json', dict(version=1, texts={'intro': 'Texto', 'empty': ''}, legacy_constants={}))
        with self.assertRaises(ValueError):
            content.read_content(self.root)
        guide = dict(key=['basic', 'dft'], flow=['Señal', 'DFT', 'Bins'],
                     parameters=[['N', {'ref': 'intro'}]], reading='Espectro')
        topic = dict(version=1, category='Fourier', guides=[guide])
        for changes in (dict(version=2), dict(guides=[guide, guide]),
                        *(dict(guides=[guide | change]) for change in (
                            dict(key=['basic', True]), dict(flow=['Señal']), dict(parameters=[]),
                            dict(parameters=[['', 'texto']]), dict(reading={'ref': 'empty'})))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.write('topics/test.json', topic | changes)
                content.read_content(self.root)
        self.write('topics/test.json', topic)
        _, guides, _ = content.read_content(self.root)
        self.assertEqual(guides['basic', 'dft']['parameters'], [('N', 'Texto')])
        for blocks in ([], [['Título', '']], [['Título']]):
            with self.assertRaises(ValueError):
                content.block_pairs(blocks)
        with self.assertRaises(ValueError):
            content.read_data('unknown.json', 'data')
        with patch.object(content, 'data_root', return_value=self.root):
            self.write('glossary.json', dict(version=1))
            with self.assertRaises(ValueError):
                content.read_data('glossary.json', 'absent')

    def test_examples_require_distinct_ids_known_destinations_and_complete_instructions(self):
        example = catalog.example_records()[0]
        with patch.object(catalog, 'data_root', return_value=self.root):
            for doc in (dict(version=0), dict(version=1, examples=[example, example]),
                        *(dict(version=1, examples=[example | change]) for change in (
                            dict(title=''), dict(id='bad id'), dict(tool=['unknown', 0])))):
                self.write('examples.json', doc)
                with self.assertRaises(ValueError):
                    catalog.example_records()
            self.write('examples.json', dict(version=1, examples=[example]))
            self.write('guided-examples.json', dict(version=1, examples=[example | dict(form={})]))
            with self.assertRaises(ValueError):
                catalog.guided_example_records.__wrapped__()
        with self.assertRaises(ValueError):
            catalog.example_operation(dict(id='sample', guide='missing'), [])
        self.assertIsNone(catalog.example_operation(dict(id='sample'), []))
