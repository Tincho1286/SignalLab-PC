"""Check the illustrations and links shown to students by the help catalog."""
from unittest.mock import patch

from PySide6.QtCore import QUrl
import numpy as np
from PySide6.QtGui import QColor, QTextDocument, QImage, QPainter
from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QMessageBox

from signallab_pc.library_catalog import sections
from signallab_pc.visual_help import diagrams_for
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


def visible_diagram(picture):
    """Measure foreground across the full interior, ignoring transparent pixels and borders."""
    if picture.isNull() or picture.width() <= 200 or picture.height() <= 100:
        return False
    image = picture.convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)
    h, w = image.height(), image.width()
    pixels = pixels[h//12:-h//12,w//24:-w//24]
    # Integer luma for contrast against the dominant background of this diagram.
    luminance = (pixels[:,:,:3] @ np.array([54,183,19],dtype=np.uint16)) >> 8
    visible = pixels[:,:,3] >= 128
    base = np.bincount(luminance[visible],minlength=256).argmax()
    ink = visible & (np.abs(luminance.astype(np.int16)-base) >= 32)
    rows, cols = np.nonzero(ink)
    return (rows.size >= ink.size/1000 and np.ptp(rows) >= h/6 and np.ptp(cols) >= w/5
            and np.count_nonzero(ink.any(axis=1)) >= h/12 and np.count_nonzero(ink.any(axis=0)) >= w/8)


class HelpCatalogContracts(DesktopSessionFixture):
    def test_every_formula_reference_opens_its_diagram_at_fit_and_original_size(self):
        from PySide6.QtWidgets import QCheckBox, QDialogButtonBox
        from signallab_pc.responsive_help import _DiagramScroll

        window = self.window()
        window.show_menu('Biblioteca')
        panel = window.pages['menu', 'Biblioteca']
        references = [section for section in sections() if section.get('illustration')]
        self.assertTrue(references)
        opened = []

        def inspect_dialog(dialog):
            diagram = dialog.findChild(_DiagramScroll)
            fit = dialog.findChild(QCheckBox)
            dialog.resize(440, 350)
            dialog.show()
            self.app.processEvents()
            self.assertTrue(fit.isChecked())
            self.assertLessEqual(diagram.picture.width(), diagram.maximumViewportSize().width())
            fit.click()
            self.assertEqual(diagram.picture.size(), diagram.original.size())
            fit.click()
            self.assertLessEqual(diagram.picture.width(), diagram.maximumViewportSize().width())
            opened.append(dialog.windowTitle())
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Close).click()
            return dialog.result()

        with patch.object(QDialog, 'exec', inspect_dialog):
            for section in references:
                with self.subTest(reference=section['illustration']):
                    panel.select_article(section['article_id'])
                    image = panel.text.document().resource(
                        QTextDocument.ResourceType.ImageResource, QUrl('help-diagram-0'))
                    self.assertTrue(visible_diagram(image))
                    panel.follow_reference(QUrl('library:diagram/0'))
                    self.assertEqual(opened[-1], panel.diagram_descriptions[0][0])
            panel.text.show_diagram(999, 'Desconocido', '')
        self.assertEqual(len(opened), len(references))

    def test_interactive_lessons_rebuild_controls_and_keep_their_units(self):
        from PySide6.QtWidgets import QLabel, QListWidget, QPushButton, QSlider
        from signallab_pc.interactive_lesson import InteractiveLesson
        from signallab_pc.tool_help_catalog import GUIDES

        lesson = InteractiveLesson()
        self.addCleanup(lesson.deleteLater)
        lesson.set_section({'route': None})
        self.assertFalse(lesson.findChildren(QPushButton))
        for key, value, expected in ((('fourier', 6), 20, 'densidad multiplicada por 4'),
                                     (('sampling', 1), 250, 'T = 0.004 s'),
                                     (('course_tools', 'fir'), None, 'bordes')):
            with self.subTest(key=key):
                lesson.set_section({'title': str(key), 'route': ROUTES[key]})
                fields = lesson.findChild(QListWidget)
                self.assertEqual(fields.count(), len(GUIDES[key]['parameters']))
                fields.setCurrentRow(-1)
                fields.setCurrentRow(0)
                for button in lesson.findChildren(QPushButton):
                    if button.isCheckable():
                        button.click()
                if value is not None:
                    lesson.findChild(QSlider).setValue(value)
                self.assertTrue(any(expected in label.text() for label in lesson.findChildren(QLabel)))

    def test_diagram_contrast_and_spatial_content(self):
        image=QImage(960,310,QImage.Format.Format_ARGB32)
        for color in ('transparent','white','black'):
            image.fill(QColor(color))
            self.assertFalse(visible_diagram(image))
        for color, expected in (('#101010',False),('white',True)):
            image.fill(QColor('black'))
            painter=QPainter(image)
            painter.fillRect(90,60,2,160,QColor(color))
            painter.fillRect(90,220,720,2,QColor(color))
            painter.end()
            self.assertEqual(visible_diagram(image),expected)
        from signallab_pc.generator_guide_visuals import gate_width
        self.assertTrue(visible_diagram(gate_width()[1]))

    def test_targeted_library_selection_replaces_search_in_one_pass(self):
        window = self.window()
        window.show_menu('Biblioteca', browse=False)
        panel = window.pages['menu','Biblioteca']
        panel.search.setText('retardo')
        self.assertTrue(panel.filtered)
        target = 'reference:cas-arguments'
        with patch.object(panel, 'show_section', wraps=panel.show_section) as shown:
            panel.select_article(target, kind=3)
        self.assertEqual(panel.selected_article_id, target)
        self.assertEqual(panel.kind.currentIndex(), 3)
        self.assertEqual(panel.search.text(), '')
        self.assertEqual(shown.call_count, 1)
        self.assertIn(panel.filtered[panel.selected_index()]['title'], panel.text.toPlainText())
        panel.kind.setCurrentIndex(0)
        panel.search.setText('transformáción')
        accent_matches = [item['article_id'] for item in panel.filtered]
        panel.search.setText('transformacion')
        self.assertTrue(accent_matches)
        self.assertEqual([item['article_id'] for item in panel.filtered], accent_matches)

    def test_library_linear_algebra_and_interpolation_verify_published_results(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        def array(record):
            values=np.asarray(record['values'])
            if record['dtype'].startswith('complex'):
                values=values[:,0]+1j*values[:,1]
            return values.reshape(record['shape'])

        window=self.window()
        cases=[case for case in guided_example_records()
               if case['id'].startswith(('interpolacion-referencia-','matriz-referencia-'))]
        self.assertEqual(len(cases),14)
        for case in cases:
            with self.subTest(case=case['id']):
                route=ROUTES[tuple(case['tool'])]
                apply_example(window,case)
                page=window.pages[route]
                panel=page.panel
                guide=configured_guide(route,page).operation
                self.assertEqual(guide.key,case['guide'])
                if case['tool'][0]=='numerical_interpolation':
                    self.assertEqual(field_in_focus(page,panel.method,guide),'Método')
                    window.calculate_active()
                    self.wait_for_calculation(window)
                    result=window.project.get(panel.result_key)['result']
                    x=array(result['coordinates'])
                    expected=x*x if case['form']['method'] in ('barycentric','newton','polynomial') else 1+2*x
                    np.testing.assert_allclose(x,[0,.5,1,1.5,2])
                    np.testing.assert_allclose(array(result['values']),expected,atol=1e-12)
                    continue
                self.assertEqual(field_in_focus(page,panel.operation,guide),'Operación')
                previous={row['id'] for row in window.project.headers()}
                window.calculate_active()
                self.wait_for_calculation(window)
                method=case['form']['operation']
                row,=[row for row in window.project.headers() if row['id'] not in previous and row['operation']==method]
                study=window.project.get(row['id'])['study']
                values={name:array(value) for name,value in study['arrays'].items()}
                diagonal=np.diag([.5,1])
                if method=='diagnostics':
                    self.assertEqual(study['rank'],2)
                    self.assertEqual(study['condition'],2)
                    np.testing.assert_allclose(array(study['singular_values_scaled']),[1,.5])
                elif method=='solve':
                    np.testing.assert_allclose(values['solution'],[[1],[2]])
                elif method=='lu':
                    np.testing.assert_allclose(values['P']@values['L']@values['U'],diagonal,atol=1e-12)
                elif method=='qr':
                    np.testing.assert_allclose(values['Q']@values['R'],diagonal,atol=1e-12)
                elif method=='cholesky':
                    np.testing.assert_allclose(values['L']@values['L'].conj().T,diagonal,atol=1e-12)
                elif method=='svd':
                    np.testing.assert_allclose((values['U']*values['s'])@values['Vh'],diagonal,atol=1e-12)
                elif method=='eigen':
                    np.testing.assert_allclose(np.sort(values['eigenvalues']),[2,4])
                    np.testing.assert_allclose(np.diag([2,4])@values['eigenvectors'],
                                               values['eigenvectors']*values['eigenvalues'])
                elif method=='pseudoinverse':
                    np.testing.assert_allclose(values['pseudoinverse'],np.diag([.5,.25]))
                else:
                    basis=values['basis']
                    self.assertEqual(study['rank'],1)
                    self.assertEqual(basis.shape,(2,1))
                    np.testing.assert_allclose([[1,2],[2,4]]@basis,0,atol=1e-12)
                    np.testing.assert_allclose(basis.conj().T@basis,1)
        self.warning.assert_not_called()

    def test_library_filter_examples_verify_folding_and_continuous_quadrature(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        window=self.window()
        route=ROUTES['frequency_filter',0]
        expected={
            'filtro-identidad-discreto':([1,0,0,0],[1,2,3]),
            'filtro-plegado-discreto':([1,0,0,0],[6,2,3,4,6]),
            'filtro-continuo-impulso':([1,.5,0],None),
            'filtro-continuo-aplicar':([1,.5,0],[.5,.25,0]),
        }
        cases=[case for case in guided_example_records() if case['id'] in expected]
        self.assertEqual(len(cases),4)
        for case in cases:
            with self.subTest(example=case['id']):
                apply_example(window,case)
                page=window.pages[route]
                panel=page.panel
                self.assertEqual(configured_guide(route,page).operation.key,case['guide'])
                window.calculate_active()
                self.wait_for_calculation(window)
                impulse,output=expected[case['id']]
                np.testing.assert_allclose(panel.results[1].values,impulse,atol=1e-12)
                if output is not None:
                    np.testing.assert_allclose(panel.results[-1].values,output,atol=1e-12)
                if case['id']=='filtro-plegado-discreto':
                    self.assertTrue(panel.results[-1].metadata['periodic_input_folded'])
        self.warning.assert_not_called()

    def test_reused_source_help_and_fourier_examples_preserve_grid_and_phase(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        identifiers={'dtft-superpuesta-dos','ctft-cuadratura-dos','ictft-tres-puntos','ventana-fft-rejilla',
                     'serie-continua-coseno-0','serie-continua-coseno-1','serie-discreta-alternada-0',
                     'serie-discreta-alternada-1','serie-continua-sintesis-coseno',
                     'serie-discreta-sintesis-alternada'}
        cases=[case for case in guided_example_records() if case['id'] in identifiers]
        self.assertEqual(len(cases),len(identifiers))
        window=self.window()
        for case in cases:
            with self.subTest(case=case['id']):
                apply_example(window,case)
                route=ROUTES[tuple(case['tool'])]
                page=window.pages[route]
                panel=page.panel
                guide=configured_guide(route,page).operation
                self.assertEqual(guide.key,case['guide'])
                source=getattr(page,'example_fields',{}).get('source',getattr(panel,'source',None))
                if source is not None and 'source' in case['form']:
                    self.assertIn(field_in_focus(page,source.origin,guide),guide.field_labels.values())
                name=case['id']
                if name=='dtft-superpuesta-dos':
                    panel.compare()
                else:
                    window.calculate_active()
                self.wait_for_calculation(window)
                if name=='ventana-fft-rejilla':
                    bins,dense=panel.items[:2]
                    for spectrum in (bins,dense):
                        expected=np.exp(-2j*spectrum.axis)+np.exp(-3j*spectrum.axis)
                        np.testing.assert_allclose(spectrum.values,expected,atol=1e-12)
                    continue
                result=panel.result
                if name=='dtft-superpuesta-dos':
                    for omega,values in ((result.axis,result.values),panel.comparison):
                        expected=np.exp(-2j*omega)+np.exp(-3j*omega)
                        np.testing.assert_allclose(values,expected,atol=1e-12)
                elif name=='ctft-cuadratura-dos':
                    np.testing.assert_allclose(result.values,.5+np.exp(-.5j*result.axis),atol=1e-12)
                elif name=='ictft-tres-puntos':
                    np.testing.assert_allclose(result.values,[1,.5,0],atol=1e-12)
                elif name=='serie-continua-sintesis-coseno':
                    np.testing.assert_allclose(result.values,[1,0,-1,0,1],atol=1e-12)
                elif name=='serie-discreta-sintesis-alternada':
                    np.testing.assert_allclose(result.values,[1,-1],atol=1e-12)
                elif name.startswith('serie-continua'):
                    np.testing.assert_allclose(result.values,[0,.5,0,.5,0],atol=1e-12)
                else:
                    np.testing.assert_allclose(result.values,[0,1],atol=1e-12)
        self.warning.assert_not_called()

    def test_library_dsp_and_wavelet_examples_use_independent_expected_signals(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records
        from signallab_pc.stft_tools import synthesize

        window=self.window()
        prefixes=('bloques-convolucion-','hilbert-coseno-','stft-rectangular-','wavelets-','editar-registro-')
        cases=[case for case in guided_example_records() if case['id'].startswith(prefixes)]
        self.assertEqual(len(cases),15)
        for case in cases:
            with self.subTest(case=case['id']):
                apply_example(window,case)
                route=ROUTES[tuple(case['tool'])]
                page=window.pages[route]
                panel=page.panel
                guide=configured_guide(route,page).operation
                self.assertEqual(guide.key,case['guide'])
                form=case['form']
                for name,control in getattr(panel,'example_fields',{}).items():
                    if name in form:
                        self.assertIn(field_in_focus(page,control.origin,guide),guide.field_labels.values())
                name=case['id']
                if name=='editar-registro-complejo':
                    panel.load()
                    panel.table.item(0,1).setText('2')
                    result=panel.commit()
                    np.testing.assert_allclose(result.values,[2,1j])
                    self.assertEqual(result.origin,-1)
                    continue
                window.calculate_active()
                self.wait_for_calculation(window)
                if name.startswith('bloques-'):
                    np.testing.assert_allclose(panel.result.values,[1,1,-3,1],atol=1e-12)
                    self.assertEqual(panel.result.origin,1)
                elif name.startswith('hilbert-'):
                    np.testing.assert_allclose(panel.outputs[0].values,[1,1j,-1,-1j],atol=1e-12)
                    np.testing.assert_allclose(panel.outputs[1].values,[0,1,0,-1],atol=1e-12)
                    np.testing.assert_allclose(panel.outputs[2].values,np.ones(4))
                elif name.startswith('stft-'):
                    expected=np.array([[0,0],[0,0],[1,1],[0,0]])
                    np.testing.assert_allclose(panel.result['values'],expected,atol=1e-12)
                    np.testing.assert_allclose(synthesize(panel.result).values,np.ones(8),atol=1e-12)
                elif name=='wavelets-escalas':
                    surface=panel.map.surface
                    np.testing.assert_allclose(surface.scales,[2,4,8])
                    np.testing.assert_allclose(surface.frequencies,[.5,.25,.125])
                    np.testing.assert_allclose(surface.coefficients,0)
                    np.testing.assert_array_equal(surface.coordinates,np.arange(-4,28))
                else:
                    result=panel.view.result[1]
                    mode=form['operation']
                    if mode=='reconstruct':
                        expected={'all':[1,3,5,7],'approximation':[2,2,6,6],
                                  'detail':[-1,1,-1,1]}[form['selection']]
                    elif form['threshold_mode']=='hard':
                        expected=[1,3,5,7]
                    else:
                        shift=1/np.sqrt(2)
                        expected=[1+shift,3-shift,5+shift,7-shift]
                    np.testing.assert_allclose(result.values,expected,atol=1e-12)
                    self.assertEqual(result.origin,-2)
        self.warning.assert_not_called()

    def test_examples_are_linked_to_their_configured_guide_without_guessing_selectors(self):
        from signallab_pc.library_catalog import example_operation, guided_example_records
        from signallab_pc.operation_guides import operation_guides

        cases = {case['id']:case for case in guided_example_records()}
        for identifier, key in (('dft-referencia-origen','dft-registro'),
                                ('senales-suma-discreta','suma-discreta'),
                                ('senales-suma-continua','suma-continua'),
                                ('modelo-bernoulli-poblacion','bernoulli-poblacion'),
                                ('laplace-directa-bilateral-franja','laplace-0-1')):
            case = cases[identifier]
            route = ROUTES[tuple(case['tool'])]
            tool = next(item for item in sections()
                        if item.get('route')==route and item['content_kind']=='tool')
            self.assertIn(identifier,tool['examples_by_operation'][key])
        variants = operation_guides()['basic','sum']
        self.assertIsNone(example_operation({'id':'incompleto','form':{}},variants))
        self.assertEqual(example_operation({'id':'discreto','form':{'domain':0}},variants),'suma-discreta')

    def test_library_energy_cases_keep_the_complex_spectrum_and_band_integral(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records
        from signallab_pc.fourier import energy_density
        from signallab_pc.model import Signal
        from signallab_pc.toolbox import signal_destinations

        window = self.window()
        route = ROUTES['fourier',6]
        cases = [case for case in guided_example_records() if tuple(case['tool']) == route[1:3]]
        self.assertEqual(len(cases),6)
        for case in cases:
            with self.subTest(example=case['id']):
                apply_example(window,case)
                page = window.pages[route]
                panel = page.panel
                guide = configured_guide(route,page).operation
                self.assertEqual(guide.key,case['guide'])
                source = panel.inputs[case['form']['input_kind']]
                self.assertIn(field_in_focus(page,source.origin,guide),guide.field_labels.values())
                previous = panel.results
                window.calculate_active()
                self.wait_for_calculation(window)
                self.assertIsNot(panel.results,previous)
                density,spectrum = panel.results
                w = spectrum.axis
                name = case['id']
                if name in ('energia-periodo','energia-banda'):
                    expected = np.exp(1j*w)+1j
                    integral = 2 if name=='energia-periodo' else .5+1/np.pi
                elif name == 'energia-ctft':
                    expected = (1+np.exp(-.5j*w))/2
                    integral = .5+1/np.pi
                elif name == 'energia-dirac':
                    expected = np.exp(-.5j*w)
                    integral = .5
                    self.assertIn('energía ordinaria total de la señal',panel.energy_report)
                elif name == 'energia-espectro-continuo':
                    expected = 1+1j*w
                    integral = 4/(3*np.pi)
                else:
                    expected = np.exp(-2j*w)
                    integral = 1
                np.testing.assert_allclose(spectrum.values,expected,atol=1e-12)
                np.testing.assert_allclose(density.values,abs(expected)**2,atol=1e-12)
                line = next(line for line in panel.energy_report.splitlines()
                            if line.startswith('Energía integrada en ese intervalo:'))
                self.assertAlmostEqual(float(line.split(':')[1]),integral,delta=6e-6)
                panel.selector.setCurrentIndex(0)
                panel.view.present_report()
                self.assertTrue(density.metadata['calculated_formula']['source'])
                panel.selector.setCurrentIndex(1)
                self.assertIs(panel.view.result,spectrum)

        source = panel.inputs[2]
        for operation in ('cross_spectral_density','irregular_periodogram','chirp_z'):
            value = Signal([1,2,3],-1,1,'rad/s',domain='frequency',metadata={'operation':operation})
            with self.subTest(incompatible=operation):
                with self.assertRaisesRegex(ValueError,'valores complejos'):
                    energy_density(value)
                with self.assertRaises(ValueError):
                    source.validate_source(value)
                self.assertNotIn(route,signal_destinations(value,[route]))
        self.warning.assert_not_called()

    def test_library_correlation_scales_and_sign_agree_with_direct_product_integrals(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        # Integrate each overlapping pair of linear segments by two-point
        # Gauss quadrature. Only their relative integer shift enters the integral.
        def continuous_product(x,y,lag,periodic):
            total = 0j
            for index in range(len(x) if periodic else len(x)-1):
                reference = index-lag
                if not periodic and not 0<=reference<len(y)-1:
                    continue
                for u in ((1-1/np.sqrt(3))/2,(1+1/np.sqrt(3))/2):
                    first = (1-u)*x[index]+u*x[(index+1)%len(x)]
                    second = (1-u)*y[reference%len(y)]+u*y[(reference+1)%len(y)]
                    total += .25*first*np.conj(second)
            return total

        window = self.window()
        cases = [case for case in guided_example_records() if case['tool'][0]=='correlation']
        self.assertEqual(len(cases),20)
        for case in cases:
            with self.subTest(example=case['id']):
                form = case['form']
                temporal = case['tool'][1]==1
                route = ROUTES[tuple(case['tool'])]
                apply_example(window,case)
                page = window.pages[route]
                panel = page.panel
                guide = configured_guide(route,page).operation
                self.assertEqual(guide.key,case['guide'])
                self.assertIn(field_in_focus(page,panel.left.origin,guide),guide.field_labels.values())
                if form['kind']:
                    self.assertIn(field_in_focus(page,panel.right.samples,guide),guide.field_labels.values())
                previous = panel.result.result
                window.calculate_active()
                self.wait_for_calculation(window)
                result = panel.result.result
                self.assertIsNot(result,previous)
                x = np.array([1,2j,-1])
                y = np.array([1j,2,0]) if form['kind'] else x
                periodic = bool(form['model'])
                scale = form['normalization']
                shift = (1.5 if temporal else 3) if form['kind'] else 0
                if temporal:
                    lags = np.arange(3) if periodic else np.arange(-2,3)
                    expected = np.array([continuous_product(x,y,k,periodic) for k in lags])
                    axis = shift+.5*lags
                    if scale == 1:
                        denominator = np.sqrt((continuous_product(x,x,0,periodic)*
                                               continuous_product(y,y,0,periodic)).real)
                        expected /= denominator
                    elif scale == 2:
                        expected /= 1.5
                else:
                    lags = np.arange(3) if periodic else np.arange(-2,3)
                    expected = np.array([sum(x[n]*y[(n-k)%3].conj() for n in range(3)
                                             if periodic or 0<=n-k<3) for k in lags])
                    axis = lags if periodic else shift+lags
                    if periodic:
                        expected = np.roll(expected,int(shift)%3)
                    if scale == 1:
                        expected /= np.sqrt(np.vdot(x,x).real*np.vdot(y,y).real)
                    elif scale == 2:
                        expected /= 3
                np.testing.assert_allclose(result.axis,axis,atol=1e-12)
                np.testing.assert_allclose(result.values,expected,atol=1e-12)
                peak = int(np.argmax(abs(expected)))
                self.assertAlmostEqual(result.metadata['peak_magnitude'],abs(expected[peak]))
                if not form['kind'] and scale==1:
                    self.assertAlmostEqual(result.values[np.argmin(abs(axis))].real,1)
        self.warning.assert_not_called()

    def test_library_optimization_cases_distinguish_minima_and_diagnostics(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        route = ROUTES['numerical_optimization',0]
        window = self.window()
        cases = [case for case in guided_example_records() if tuple(case['tool']) == route[1:3]]
        expected = {
            'minimo-cuadratico-acotado': ([1/3], 0., 0., True),
            'optimizacion-gradient': ([0.], 1., 0., True),
            'optimizacion-newton': ([1.,-2.], 0., 0., True),
            'optimizacion-bfgs': ([1.], 0., 0., True),
            'optimizacion-lbfgsb': ([1.,-1.], 1., 0., True),
            'optimizacion-slsqp': ([1.5,.5], 2.5, 0., True),
            'optimizacion-least-squares': ([2.], 1., 0., True),
            'optimizacion-presupuesto': ([-2.], 4., 0., False),
            'optimizacion-infactible': ([1.], 1., 1., False),
        }
        self.assertEqual({case['id'] for case in cases},set(expected))
        for case in cases:
            with self.subTest(case=case['id']):
                apply_example(window,case)
                page = window.pages[route]
                panel = getattr(page,'panel',page)
                guide = configured_guide(route,page).operation
                self.assertEqual(guide.key,case['guide'])
                self.assertEqual(field_in_focus(page,panel.fields['tolerance'],guide),guide.field_labels['tolerance'])
                existing = {item['id'] for item in window.project.headers()}
                window.calculate_active()
                self.wait_for_calculation(window)
                entries = [item for item in window.project.headers() if item['id'] not in existing and item['operation'] == 'optimize']
                entry, = entries
                result = window.project.get(entry['id'])['result']
                point, score, violation, converged = expected[case['id']]
                np.testing.assert_allclose(result['point']['values'],point,atol=1e-6)
                self.assertAlmostEqual(result['objective'],score,places=7)
                self.assertAlmostEqual(result['violation'],violation,places=7)
                self.assertEqual(result['feasible'],violation == 0.)
                self.assertEqual(result['converged'],converged)
                method = case['form']['method']
                if method == 'least_squares':
                    np.testing.assert_allclose(result['residual']['values'],[1.,-1.],atol=1e-6)
                elif method == 'newton':
                    self.assertAlmostEqual(result['minimum_curvature'],2.)
                elif case['id'] == 'optimizacion-presupuesto':
                    self.assertEqual(result['evaluations'],2)
                    self.assertIn('presupuesto',result['reason'])
        self.warning.assert_not_called()

    def test_library_windows_preserve_both_grids_independent_spectra_and_support(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        route = ROUTES['window_signal',0]
        window = self.window()
        cases = [case for case in guided_example_records() if tuple(case['tool']) == route[1:3]]
        self.assertEqual(len(cases),22)
        position = np.arange(9)
        theta = np.pi*position/4
        hann = .5-.5*np.cos(theta)
        band = 2/9
        concentration = 2*band*np.sinc(2*band*(position[:,None]-position))
        dpss = np.linalg.eigh(concentration)[1][:,-1]
        argument = np.cosh(np.arccosh(1000)/8)*np.cos(np.pi*position/9)
        antitransform = np.polynomial.chebyshev.chebval(argument,[0]*8+[1])
        chebyshev = np.array([np.dot(antitransform,np.cos(2*np.pi*position*k/9)) for k in range(5)])
        weights = {
            'boxcar': np.ones(9), 'hann': hann, 'hamming': .54-.46*np.cos(theta),
            'blackman': .42-.5*np.cos(theta)+.08*np.cos(2*theta),
            'bartlett': 1-np.abs(position-4)/4,
            'kaiser': np.i0(4*np.sqrt(1-((position-4)/4)**2))/np.i0(4),
            'tukey': hann, 'dpss': dpss/dpss[4],
            'chebwin': np.r_[chebyshev[1:][::-1],chebyshev]/chebyshev[0],
            'flattop': sum(coefficient*np.cos(k*theta) for k,coefficient in enumerate(
                (.21557895,-.41663158,.277263158,-.083578947,.006947368))),
            'nuttall': sum(coefficient*np.cos(k*theta) for k,coefficient in enumerate(
                (.3635819,-.4891775,.1365995,-.0106411))),
        }
        for case in cases:
            with self.subTest(case=case['id']):
                apply_example(window,case)
                page = window.pages[route]
                panel = getattr(page,'panel',page)
                guide = configured_guide(route,page).operation
                self.assertEqual(guide.key,case['guide'])
                form = case['form']
                kind, symmetric = form['kind'], form['grid_mode']
                control = panel.parameters.get(kind,panel.center)
                self.assertIn(field_in_focus(page,control,guide),guide.field_labels.values())
                prior = panel.result
                window.calculate_active()
                self.wait_for_calculation(window)
                result = panel.result
                self.assertIsNot(prior,result)
                size, origin = (9,3) if symmetric else (8,-4)
                expected = weights[kind][:size]
                self.assertEqual(result.metadata['symmetric'],symmetric)
                np.testing.assert_array_equal(result.axis,np.arange(origin,origin+size))
                np.testing.assert_allclose(result.values,expected,atol=1e-12)
                data = panel.spectrum_view.data
                dc = expected.sum()
                w = data['frequency'][::32]
                direct = abs(np.exp(-1j*np.outer(w,result.axis))@expected)/abs(dc)
                np.testing.assert_allclose(data['magnitude'][::32],direct,atol=1e-12)
                self.assertAlmostEqual(data['metrics']['coherent_gain'],dc/size)
                self.assertAlmostEqual(data['metrics']['enbw_bins'],size*np.dot(expected,expected)/dc**2)
        self.warning.assert_not_called()

    def test_compact_variant_switch_keeps_inputs_and_context_accessible(self):
        from signallab_pc.guide_context import configured_guide
        from signallab_pc.operation_guides import operation_guides, panel_fields

        cases = (
            (('fourier',4), 'cfs-sintesis'), (('fourier',5), 'dfs-sintesis'),
            (('frequency_filter',0), 'filtro-0-1'), (('numerical_ode',0), 'rk4'),
            (('rf','network'), 'cascada'), (('rational_resampling',0), 'cic-bloques'),
            (('rational_resampling',0), 'fir-multietapa'),
        )
        window = self.window()
        window.resize(720, 540)
        window.show()
        for key, name in cases:
            with self.subTest(guide=name):
                route = ROUTES[key]
                window.open_tool(route)
                page = window.pages[route]
                guide = next(item for item in operation_guides()[key] if item.key == name)
                fields = panel_fields(page)
                for field, value in guide.when.items():
                    control = fields[field]
                    index = next(i for i in range(control.count())
                                 if (control.itemData(i) if control.itemData(i) is not None else i) == value)
                    control.setCurrentIndex(index)
                page.workspace.show_inputs()
                self.app.processEvents()
                self.assertEqual(configured_guide(route,page).operation.key,name)
                self.assertEqual(page.workspace.inputs.content.horizontalScrollBar().maximum(),0)
        panel = page.panel
        panel.implementation.setCurrentIndex(panel.implementation.findData('offline'))
        for mode in (0,1):
            panel.mode.setCurrentIndex(mode)
            self.app.processEvents()
            self.assertEqual(configured_guide(route,page).operation.key,f'tasa-{mode}')

    def test_tool_articles_and_operation_guides_have_examples_sources_and_visible_parameters(self):
        from signallab_pc.library_articles import article_chapters

        for article in sections():
            if not article.get('field_reference'):
                continue
            with self.subTest(article=article['article_id']):
                chapters, _ = article_chapters(article['blocks'])
                guides = article['operations']
                self.assertTrue(article['references'])
                self.assertTrue(chapters.get('example') or article.get('examples') or guides)
                for guide in guides:
                    self.assertTrue(guide.example, guide.key)
                    self.assertEqual(len(guide.field_rows()), len(guide.fields), guide.key)

    def test_help_finds_matrix_parameters_through_their_actual_editors(self):
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.tool_catalog import normalize

        window = self.window()
        route = ROUTES['estimation','gaussian']
        window.open_tool(route)
        page = window.pages[route]
        context = configured_guide(route,page)
        self.assertEqual(field_in_focus(page, page.panel.design.table, context.operation), 'Diseño A')
        window.open_help()
        library=window.pages['menu','Biblioteca']
        self.assertIn('field:'+normalize('Diseño A'), library.guide_anchors)
        self.assertIn('field:'+normalize('Previa P'), library.guide_anchors)

    def test_workflow_help_covers_all_operations_and_links_to_existing_articles(self):
        from signallab_pc.workflow_help import guides, quick_guide
        from signallab_pc.workflow_operation_catalog import CATALOG

        articles = {item['article_id'] for item in sections()}
        required = ('Qué calcula', 'Relación matemática', 'Parámetros de entrada', 'Cómo usarlo',
                    'Cómo interpretar la salida', 'Ejemplo reproducible', 'Condiciones de validez')
        self.assertEqual(guides().keys(), CATALOG.keys())
        for block, article in guides().items():
            with self.subTest(block=block):
                self.assertIn(article['article_id'], articles)
                self.assertEqual(tuple(title for title, _ in article['blocks']), required)
                summary = quick_guide(block)
                self.assertTrue(article['blocks'][0][1].startswith(summary))
                self.assertIn('Entradas ·', summary)
                self.assertIn('Salida · ' + CATALOG[block].result, summary)
                for port in CATALOG[block].sources:
                    self.assertIn(port, summary)
                self.assertTrue(article['references'])
                self.assertTrue(all(key in articles for key, _ in article['related']))

    def test_following_a_term_returns_to_the_same_block_and_preserves_the_diagram(self):
        from signallab_pc.learning_content import GLOSSARY_ID
        from signallab_pc.workflow_desktop import open_workflow_builder

        window = self.window()
        builder = open_workflow_builder(window)
        builder.insert_operation('communications_signal')
        builder.show_stage_help()
        library = window.pages['menu', 'Biblioteca']
        self.assertEqual(library.selected_article_id, 'workflow-block:communications_signal')
        body = library.text.toHtml()
        self.assertIn('library:article/workflow-block:communications_link', body)
        self.assertIn('library:article/workflow-block:dft', body)
        self.assertIn('library:term/I/Q', body)
        library.text.anchorClicked.emit(QUrl('library:article/workflow-block:communications_link'))
        self.assertEqual(library.selected_article_id, 'workflow-block:communications_link')
        library.text.anchorClicked.emit(QUrl('library:term/BER'))
        self.assertEqual(library.selected_article_id, GLOSSARY_ID)
        self.assertIn('term:BER', library.guide_anchors)
        library.back_button.click()
        self.assertEqual(library.selected_article_id, 'workflow-block:communications_link')
        library.back_button.click()
        self.assertEqual(library.selected_article_id, 'workflow-block:communications_signal')
        self.assertTrue(library.back_button.isHidden())
        library.return_button.click()
        self.assertEqual(builder.selection_name(), 'communications_signal_1')
        builder.discard()

    def test_workflow_help_opens_the_selected_block_guide_and_returns_to_the_same_diagram(self):
        from PySide6.QtWidgets import QLineEdit
        from signallab_pc.theory_panel import TheoryPanel
        from signallab_pc.workflow_desktop import open_workflow_builder

        window = self.window()
        builder = open_workflow_builder(window)
        builder.insert_operation('exp_filter')
        field = next(control for control in builder.findChildren(QLineEdit)
                     if control.property('workflowHelpKey') == 'block_size')
        with (patch.object(builder, 'focusWidget', return_value=field),
              patch.object(TheoryPanel, 'open_chapter', autospec=True) as chapter):
            builder.show_stage_help()
        library = window.pages['menu','Biblioteca']
        self.assertEqual(library.selected_article_id,'workflow-block:exp_filter')
        chapter.assert_called_with(library, 'workflow-field:block_size')
        self.assertIn('workflow-field:block_size', library.guide_anchors)
        body = library.text.toPlainText()
        self.assertIn('Registro con Fs', body)
        self.assertIn('Sistema digital causal', body)
        self.assertIn('Salida · Registro filtrado con estado final', body)
        self.assertIn('Parámetros de entrada',body)
        self.assertIn('Condiciones de validez',body)
        self.assertIn('Cómo interpretar la salida',body)
        self.assertTrue(library.diagram_descriptions)
        self.assertEqual(library.return_button.text(),'Volver al diagrama')
        library.return_button.click()
        self.assertIs(window._workflow_builder,builder)
        self.assertEqual(builder.selection_name(),'exp_filter_1')
        builder.discard()

    def test_live_receiver_field_opens_the_sdr_guide_and_returns_to_the_diagram(self):
        from signallab_pc.workflow_desktop import open_workflow_builder
        from signallab_pc.workflow_live_source import RxBlockEditor

        window = self.window()
        builder = open_workflow_builder(window)
        self.addCleanup(builder.discard)
        builder.add_live_input('virtual')
        builder.focus_block(builder.live_source[0])
        editor = builder.findChild(RxBlockEditor)
        field = editor.widgets['rate']
        self.assertIn('ancho de la banda', field.toolTip())
        with patch.object(builder, 'focusWidget', return_value=field):
            builder.show_stage_help()
        library = window.pages['menu', 'Biblioteca']
        self.assertEqual(library.selected_article_id, 'tool:sdr_capture:0')
        self.assertIn('field:tasa solicitada (muestras/s)', library.guide_anchors)
        library.return_button.click()
        self.assertIs(window._workflow_builder, builder)

    def test_catalog_refreshes_drawn_diagrams_in_every_theme_and_keeps_context(self):
        from signallab_pc import theme_presets
        from signallab_pc.appearance import apply
        from signallab_pc.custom_appearance import contrast
        from signallab_pc.theme_tokens import COLORS

        window = self.window()
        window.resize(1170, 700)
        window.show()
        self.app.processEvents()
        saved = theme_presets.CURRENT
        self.addCleanup(lambda: apply(window, saved, persist=False))
        apply(window, 'navy', persist=False)
        route = ROUTES['systems',6]
        window.open_tool(route)
        window.open_help()
        library = window.pages['menu', 'Biblioteca']
        self.app.processEvents()
        article = library.selected_article_id
        location = QUrl('help-diagram-0')

        def image():
            return library.text.document().resource(QTextDocument.ResourceType.ImageResource, location)

        scrollbar = library.text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        for name in theme_presets.PRESETS:
            with self.subTest(theme=name):
                apply(window, name, persist=False)
                self.assertEqual(library.selected_article_id, article)
                self.assertEqual(library.return_route, route)
                self.assertEqual(image().pixelColor(0, 0), QColor(COLORS['report']))
                self.assertEqual(scrollbar.value(), scrollbar.maximum())
                self.assertGreaterEqual(contrast(COLORS['text'], COLORS['report']), 4.5)
        window.show_home()
        apply(window, 'white', persist=False)
        self.assertTrue(library._theme_dirty)
        window.show_menu('Biblioteca', browse=False)
        self.assertFalse(library._theme_dirty)
        self.assertEqual(image().pixelColor(0, 0), QColor(COLORS['report']))

    def test_find_dft_length_and_zero_padding_in_the_library(self):
        window = self.window()
        window.show_menu('Biblioteca')
        library = window.pages['menu', 'Biblioteca']
        queries = {
            'Cantidad de muestras DFT': 'tool:basic:dft',
            'Longitud DFT': 'tool:basic:dft',
            'Longitud FFT': 'tool:basic:dft',
            'Zero-padding': 'tool:course_tools:fft',
            'Resolución frecuencial': 'tool:course_tools:fft',
        }
        for query, article in queries.items():
            with self.subTest(query=query):
                library.search.setText(query)
                self.assertEqual(library.filtered[0]['article_id'], article)

    def test_dft_help_opens_the_focused_parameter_and_series_help_follows_operation(self):
        from signallab_pc.tool_catalog import normalize

        window = self.window()
        window.resize(1170, 700)
        window.show()
        self.app.processEvents()
        route = ROUTES['basic', 'dft']
        window.open_tool(route)
        page = window.pages[route]
        self.assertIn('Vacío toma N=L.', page.dft_length.toolTip())
        page.dft_length.setFocus()
        self.app.processEvents()
        window.open_help()
        library = window.pages['menu', 'Biblioteca']
        self.assertEqual(library.guide_context.operation.key, 'dft-registro')
        self.assertIn('field:' + normalize(page.dft_length.accessibleName()), library.guide_anchors)
        body = library.text.toPlainText()
        self.assertIn('Elegí L explícitamente antes de comparar varias longitudes N.', body)
        self.assertIn('Conservá L=4 y cambiá N a 8', body)
        self.assertIn('Se evalúa en índices enteros.', page.first.expression.field.toolTip())
        visible = library.text.document().toPlainText()
        self.assertLess(visible.index('Separación entre bins y resolución'), visible.index('La misma DTFT sobre dos rejillas'))
        self.assertLess(visible.index('La misma DTFT sobre dos rejillas'), visible.index('Ventanas y fuga espectral'))
        library.return_to_tool()
        self.assertIs(window.pages[window.current_operation], page)

        for route_key, guide_ids in [(('fourier', 4), ('cfs-analisis', 'cfs-sintesis')),
                                     (('fourier', 5), ('dfs-analisis', 'dfs-sintesis'))]:
            route = ROUTES[route_key]
            window.open_tool(route)
            selector = window.pages[route].series_operation
            for index, guide_id in enumerate(guide_ids):
                with self.subTest(guide=guide_id):
                    selector.setCurrentIndex(index)
                    window.open_help()
                    self.assertEqual(library.guide_context.operation.key, guide_id)
                    library.return_to_tool()

    def test_dft_library_examples_load_the_visible_controls_and_reproduce_the_oracles(self):
        from cmath import exp
        from math import pi
        import numpy as np

        window = self.window()
        window.show_menu('Biblioteca')
        library = window.pages['menu', 'Biblioteca']
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            for identifier, expected in (
                ('dft-cuatro-muestras-dos-rejillas', [0, 2, 0, 2]),
                ('dft-referencia-origen', [exp(-3j*pi*k/4) for k in range(-4,4)]),
                ('idft-tono-complejo-cuatro-muestras', [1, 1j, -1, -1j]),
            ):
                with self.subTest(example=identifier):
                    window.show_menu('Biblioteca')
                    library.follow_reference(QUrl('library:example/'+identifier))
                    self.assertEqual(library.selected_example['id'], identifier)
                    before = window.project.headers()
                    library.open_button.click()
                    self.assertEqual(window.project.headers(), before)
                    window.calculate_active()
                    self.wait_for_calculation(window)
                    page = window.pages[window.current_operation]
                    result = page.basic_result.result
                    values = result[0].values if isinstance(result, tuple) else result.values
                    np.testing.assert_allclose(values, expected, atol=1e-14)
        self.warning.assert_not_called()

    def test_angular_fourier_examples_reproduce_discrete_and_continuous_reference_results(self):
        import numpy as np
        import sympy as sp

        from signallab_pc.symbolic import parse

        window = self.window()
        window.show_menu('Biblioteca')
        library = window.pages['menu', 'Biblioteca']
        for identifier in ('dtft-tono-bilateral', 'dtft-inversa-banda-unitaria', 'dtft-cuadratura-espectro-plano',
                           'fourier-gaussiana-angular', 'fourier-inversa-gaussiana-angular'):
            with self.subTest(example=identifier):
                window.show_menu('Biblioteca')
                library.follow_reference(QUrl('library:example/'+identifier))
                library.open_button.click()
                window.calculate_active()
                self.wait_for_calculation(window)
                panel = window.pages[window.current_operation].panel
                if identifier == 'dtft-cuadratura-espectro-plano':
                    np.testing.assert_array_equal(panel.result.axis, [-1, 0, 1])
                    np.testing.assert_allclose(panel.result.values, [0, 1, 0], atol=1e-14)
                    self.assertEqual(panel.result.metadata['independent_frequencies'], 1024)
                    continue
                _, result = panel.last
                self.assertTrue(result['evaluated'])
                expression = parse(result['result'])
                variable, = expression.free_symbols
                if identifier == 'dtft-tono-bilateral':
                    from signallab_pc.periodic_signals import ImpulseTrain

                    lines = expression.atoms(ImpulseTrain)
                    self.assertEqual({sp.simplify(variable-line.args[0]) for line in lines}, {-sp.pi/4, sp.pi/4})
                    for line in lines:
                        self.assertEqual(sp.simplify(line.args[1]), 2*sp.pi)
                        self.assertEqual(expression.coeff(line), sp.pi)
                elif identifier == 'dtft-inversa-banda-unitaria':
                    self.assertEqual(sp.simplify(expression.subs(variable, 0)), sp.Rational(1,3))
                    self.assertEqual(sp.simplify(expression.subs(variable, -1)), sp.sqrt(3)/(2*sp.pi))
                elif identifier == 'fourier-gaussiana-angular':
                    self.assertEqual(sp.simplify(expression.subs(variable, 2)), sp.sqrt(sp.pi)/sp.E)
                else:
                    self.assertEqual(sp.simplify(expression.subs(variable, -1)), 1/sp.E)
        self.warning.assert_not_called()

    def test_spectral_estimators_keep_their_controls_visible_and_match_help(self):
        from signallab_pc.tool_catalog import normalize

        window = self.window()
        route = ROUTES['fourier', 7]
        window.open_tool(route)
        panel = window.pages[route].panel
        for method, segment, overlap, example in [
                ('bartlett', True, False, 'Los dos bloques'),
                ('cross', True, True, 'En +2 Hz, Sxy=j/4 y la coherencia vale 1.'),
                ('lomb', False, False, 'la curva alcanza 1 en 1 Hz.')]:
            with self.subTest(estimator=method):
                index = panel.estimator.findData(method)
                self.assertGreaterEqual(index, 0)
                panel.estimator.setCurrentIndex(index)
                self.assertEqual(not panel.segment.isHidden(), segment)
                self.assertEqual(not panel.overlap.isHidden(), overlap)
                self.assertEqual(not panel.rate.isHidden(), method != 'lomb')
                window.open_help()
                library = window.pages['menu', 'Biblioteca']
                try:
                    self.assertEqual(library.guide_context.operation.key, 'psd-' + method)
                    self.assertIn(example, library.text.toPlainText())
                    label = 'Un tiempo en segundos por muestra' if method == 'lomb' else 'Muestras por segmento'
                    self.assertIn('field:' + normalize(label), library.guide_anchors)
                finally:
                    library.return_to_tool()

    def test_legacy_operation_guide_uses_its_own_procedure_and_example(self):
        window = self.window()
        route = ROUTES['transform_lab', 'z']
        window.open_tool(route)
        window.pages[route].panel.mode.setCurrentIndex(1)
        window.open_help()
        library = window.pages['menu', 'Biblioteca']
        guide = library.guide_context.operation
        text = library.text.toPlainText()
        self.assertTrue(guide.procedure)
        self.assertTrue(guide.example)
        self.assertIn(guide.procedure, text)
        self.assertIn(guide.example, text)
        self.assertNotIn('Procedimiento', dict(guide.blocks))

    def test_algebraic_transform_guides_load_cases_with_independent_expected_results(self):
        import numpy as np
        import sympy as sp
        from signallab_pc.operation_guides import panel_guide
        from signallab_pc.symbolic import parse

        z, s, t = sp.symbols('z s t')
        examples = (
            ('z-geometrica-roc', 'serie', z/(z-sp.Rational(1, 2)), '1/2 < Abs(z)'),
            ('z-registro-inicio-negativo', 'muestras', 2*z+3, None),
            ('z-inversa-adelanto-retardo', 'exterior', [0, -18, 18, -18, 18], '1 < |z| < oo'),
            ('z-inversa-secuencia-izquierda', 'interior', [-4, -2, 0, 0], '0 ≤ |z| < 1/2'),
            ('z-inversa-dos-polos-anillo', 'anillo', [-.25, -.5, 1, .5, .25], '1/2 < |z| < 2'),
            ('laplace-directa-unilateral-impulso', 'laplace-0-0', 2+1/(s+1), 'Re(s) > -1'),
            ('laplace-directa-bilateral-franja', 'laplace-0-1', 2/(1-s**2), '-1 < Re(s) < 1'),
            ('laplace-inversa-polo-doble', 'laplace-1-0', t*sp.exp(-t)*sp.Heaviside(t)+2*sp.DiracDelta(t), None),
            ('laplace-inversa-franja-dos-polos', 'laplace-1-1', sp.exp(-t)*sp.Heaviside(t)+sp.exp(2*t)*sp.Heaviside(-t),
             '-1 < Re(s) < 2'),
        )
        window = self.window()
        for identifier, guide_id, expected, roc in examples:
            with self.subTest(example=identifier):
                window.show_menu('Biblioteca')
                library = window.pages['menu', 'Biblioteca']
                library.follow_reference(QUrl('library:example/'+identifier))
                with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                    library.open_button.click()
                route = window.current_operation
                panel = window.pages[route].panel
                guide = panel_guide(route[1:3], panel)
                self.assertEqual(guide.key, guide_id)
                self.assertEqual(panel.help_fields['transform_direct'].toolTip(), guide.fields['transform_direct'])
                window.calculate_active()
                self.wait_for_calculation(window)
                self.assertTrue(panel.last['evaluated'])
                if roc is not None:
                    self.assertEqual(panel.last['roc'], roc)
                if isinstance(expected, list):
                    np.testing.assert_allclose(panel.last['numeric_samples'], np.column_stack((expected, np.zeros(len(expected)))))
                else:
                    source = panel.last['result']
                    if guide_id == 'serie':
                        branch, = panel.last['branches']
                        self.assertEqual(branch['condition'], roc)
                        source = branch['expression']
                    calculated = parse(source)
                    calculated = calculated.xreplace({symbol: sp.Symbol(symbol.name) for symbol in calculated.free_symbols})
                    self.assertEqual(sp.simplify(calculated-expected), 0)
        self.warning.assert_not_called()

    def test_numerical_transform_guides_reproduce_plane_values_and_inverse_samples(self):
        import numpy as np

        examples = ('transformar-evaluacion-roc', 'laplace-numerica-exponencial', 'z-numerica-contorno-unitario')
        window = self.window()
        for identifier in examples:
            with self.subTest(example=identifier):
                window.show_menu('Biblioteca')
                library = window.pages['menu', 'Biblioteca']
                library.follow_reference(QUrl('library:example/'+identifier))
                library.open_button.click()
                route = window.current_operation
                panel = window.pages[route].panel
                before = {row['id'] for row in window.project.headers('calculation')}
                window.calculate_active()
                self.wait_for_calculation(window)
                record, = (window.project.get(row['id']) for row in window.project.headers('calculation')
                           if row['id'] not in before)
                result = record['result']
                if route[2] == 0:
                    self.assertEqual(result['inside_roc']['values'], [False, False, True])
                    first, pole, last = result['values']['values']
                    self.assertEqual((first, last), ([-1, 0], [1, 0]))
                    self.assertEqual(pole[0], {'nonfinite': 'NaN'})
                else:
                    signal = window.project.get(panel._result_key)
                    expected = np.exp(-np.array([.5, 1., 1.5])) if route[2] == 'laplace' else [0, 0, 1, .5, .25, .125]
                    np.testing.assert_allclose(signal.values, expected, atol=1e-9)
                    self.assertTrue(all(result['converged']['values']))
        self.warning.assert_not_called()

    def test_sampling_library_examples_cover_methods_and_preserve_the_clock(self):
        import numpy as np

        cases = (
            ('muestreo-origen-del-reloj', [0, -1, 0, 1, 0]),
            ('muestreo-alias-firmado', -30.),
            ('muestreo-diezmar-con-fase', [2, 4]),
            ('muestreo-expandir-ceros', [1, 0, 2, 0, 3, 0, 4]),
            ('muestreo-interpolar-recta', [1, 1.5, 2, 2.5, 3, 3.5, 4]),
            ('muestreo-interpolar-retencion', [1, 1, 2, 2, 3, 3, 4]),
            ('muestreo-interpolar-sinc', [0, 4/np.pi, 2, 4/np.pi, 0]),
            ('muestreo-reconstruccion-intermedio', [0, 1, 4/np.pi]),
            ('cuantizacion-redondeo-y-saturacion', [0, 1, 3, 3]),
            ('cuantizacion-nivel-inferior', [0, 0, 2, 3]),
        )
        window = self.window()
        for identifier, expected in cases:
            with self.subTest(example=identifier):
                window.show_menu('Biblioteca')
                library = window.pages['menu', 'Biblioteca']
                library.follow_reference(QUrl('library:example/'+identifier))
                with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                    library.open_button.click()
                route = window.current_operation
                page = window.pages[route]
                window.calculate_active()
                self.wait_for_calculation(window)
                if route[2] == 3:
                    models = page.panel.run['signals']
                    np.testing.assert_allclose([models[key].values[1] for key in ('zoh','linear','sinc')], expected, atol=1e-14)
                    self.assertTrue(all(model.step == .25 for model in models.values()))
                elif route[2] == 1:
                    self.assertAlmostEqual(page.output.result['signed_alias_hz'], expected)
                else:
                    signal = page.output.result
                    if isinstance(signal, tuple):
                        signal, error = signal
                        np.testing.assert_array_equal(error.values, np.asarray(expected)-[.25, .75, 2.5, 3.75])
                    np.testing.assert_allclose(signal.values, expected, atol=1e-14)
                    if route[2] == 0:
                        self.assertEqual(signal.origin, 0)
                        self.assertEqual(signal.metadata['time_start_s'], .25)
                        self.assertEqual(signal.metadata['sample_rate_hz'], 4.)
        self.warning.assert_not_called()

    def test_signal_transformation_examples_load_both_domains(self):
        import numpy as np

        cases = (
            ('desplazar-discreta', [1, 3], [1, 2]),
            ('reflejar-discreta', [2, 3, 1], [-1, 0, 1]),
            ('amplitud-discreta', [1, 5], [0, 1]),
            ('paridad-discreta', [[1.5, 1, 1.5], [-1.5, 0, 1.5]], [-1, 0, 1]),
            ('desplazar-continua', [1, 3], [.25, .75]),
            ('reflejar-continua', [2, 3, 1], [-.5, 0, .5]),
            ('amplitud-continua', [1, 5], [0, 1]),
            ('paridad-continua', [[1.5, 1, 1.5], [-1.5, 0, 1.5]], [-1, 0, 1]),
            ('afine', [5, 1, -1], [0, .5, 1]),
            ('suma-discreta', [1, 4, 2], [0, 1, 2]),
            ('suma-continua', [1, 4, 2], [0, 1, 2]),
            ('producto-discreta', [0, 1, 3], [0, 1, 2]),
            ('producto-continua', [0, 1, 3], [0, 1, 2]),
        )
        window = self.window()
        for name, values, axis in cases:
            with self.subTest(example=name):
                window.show_menu('Biblioteca')
                library = window.pages['menu', 'Biblioteca']
                library.follow_reference(QUrl('library:example/senales-'+name))
                with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                    library.open_button.click()
                page = window.pages[window.current_operation]
                window.calculate_active()
                self.wait_for_calculation(window)
                result = page.panel.result
                if name.startswith('paridad'):
                    for signal, expected in zip(result, values, strict=True):
                        np.testing.assert_allclose(signal.values, expected)
                        np.testing.assert_allclose(signal.axis, axis)
                else:
                    np.testing.assert_allclose(result.values, values)
                    np.testing.assert_allclose(result.axis, axis)
                if name.endswith(('continua', 'discreta')):
                    signal = result[0] if isinstance(result, tuple) else result
                    self.assertEqual(signal.domain, 'continuous' if name.endswith('continua') else 'discrete')

    def test_generation_measures_and_convolution_library_examples(self):
        import numpy as np
        from signallab_pc.symbolic import parse

        samples = {
            'generar-coseno-discreta': [0, 1, 0, -1, 0],
            'generar-coseno-continua': [1, 2**-.5, 0, -2**-.5, -1],
            'convolucion-ejemplo-convolve': [1, 3, 2],
            'convolucion-ejemplo-circular': [4, 3, 5],
            'convolucion-ejemplo-continuous-convolve': [0, 1, 0],
        }
        measures = {
            'medir-global-discreta': (5/3, 0),
            'medir-global-continua': (1, 0),
            'medir-interval-discreta': (2, 2/3),
            'medir-interval-continua': (8/3, 4/3),
            'medir-periodic-discreta': (float('inf'), .5),
            'medir-periodic-continua': (float('inf'), .5),
        }
        record_measures = {'medir-registro-discreta': (14, 14/3, 2),
                           'medir-registro-continua': (2, 1, 1)}
        algebra = ('convolucion-pulsos-0', 'convolucion-pulsos-1', 'correlacion-ejemplo-0',
                   'correlacion-ejemplo-1', 'correlacion-ejemplo-2')
        window = self.window()
        for identifier in (*samples, *measures, *record_measures, *algebra):
            with self.subTest(example=identifier):
                window.show_menu('Biblioteca')
                library = window.pages['menu', 'Biblioteca']
                library.follow_reference(QUrl('library:example/'+identifier))
                with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                    library.open_button.click()
                page = window.pages[window.current_operation]
                window.calculate_active()
                self.wait_for_calculation(window)
                if identifier in samples:
                    np.testing.assert_allclose(page.basic_result.result.values, samples[identifier], atol=1e-12)
                    if identifier == 'convolucion-ejemplo-convolve':
                        self.assertEqual(page.basic_result.result.origin, 1)
                elif identifier in measures:
                    result = page.panel.last[1]
                    for entry, expected in zip(('energy', 'mean_square'), measures[identifier], strict=True):
                        self.assertAlmostEqual(float(parse(result[entry]['exact'])), expected)
                elif identifier in record_measures:
                    expected = record_measures[identifier]
                    result = page.panel.result
                    self.assertAlmostEqual(result['measures']['energy']['value'], expected[0])
                    self.assertAlmostEqual(result['measures']['power']['value'], expected[1])
                    self.assertAlmostEqual(result['mean'][0], expected[2])
                else:
                    signal = page.panel.result.result
                    if identifier.startswith('convolucion'):
                        axis = np.array([-1., 0., .5, 1., 1.5, 2., 3.])
                        expected = np.maximum(0, 1-np.abs(axis-1))
                    else:
                        axis = np.array([-2., -1., 0., 1., 2.])
                        expected = np.maximum(0, 1-np.abs(axis)) if identifier.endswith('-2') else np.pi*np.cos(axis)
                    np.testing.assert_allclose(np.interp(axis, signal.axis, signal.values.real), expected, atol=2e-4)

    def test_filter_design_examples_match_their_transfer_functions(self):
        import numpy as np

        examples = ('fir-rectangular-tres', 'fir-equiripple', 'fir-least-squares', 'fir-hilbert',
                    'fir-differentiator', 'fir-halfband', 'fir-savitzky', 'iir-biquad', 'iir-notch',
                    'iir-resonator', 'iir-comb-notch', 'iir-comb-peak', 'rc-ejemplo-0', 'rc-ejemplo-1',
                    'rc-ejemplo-2', 'modelo-segundo-orden', 'raices-ejemplo-z', 'raices-ejemplo-s')
        window = self.window()
        for identifier in examples:
            with self.subTest(example=identifier):
                window.show_menu('Biblioteca')
                library = window.pages['menu', 'Biblioteca']
                library.follow_reference(QUrl('library:example/'+identifier))
                with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                    library.open_button.click()
                page = window.pages[window.current_operation]
                window.calculate_active()
                self.wait_for_calculation(window)
                system = page.panel.system
                if identifier == 'fir-rectangular-tres':
                    np.testing.assert_allclose(system.b, [1/np.pi, .5, 1/np.pi])
                elif identifier in ('fir-equiripple', 'fir-least-squares'):
                    np.testing.assert_allclose(system.b, system.b[::-1], atol=1e-12)
                    np.testing.assert_allclose(abs(system.response(np.array([0, np.pi]))), [1, 0], atol=.03)
                elif identifier in ('fir-hilbert', 'fir-differentiator'):
                    np.testing.assert_allclose(system.b, -system.b[::-1], atol=1e-12)
                    response = system.response(np.array([np.pi/2]))[0] * np.exp(1j*np.pi/2*15)
                    expected = -1j if identifier == 'fir-hilbert' else 1j*np.pi/2
                    self.assertLess(abs(response-expected), .04)
                elif identifier == 'fir-halfband':
                    self.assertAlmostEqual(abs(system.response(np.array([np.pi/2]))[0]), .5, places=2)
                elif identifier == 'fir-savitzky':
                    np.testing.assert_allclose(system.b, np.array([-3,12,17,12,-3])/35)
                elif identifier == 'iir-biquad':
                    np.testing.assert_allclose(abs(system.response(np.array([0, np.pi/2]))), [1, 2**-.5])
                elif identifier in ('iir-notch', 'iir-resonator'):
                    self.assertAlmostEqual(abs(system.response(np.array([np.pi/2]))[0]), 0 if identifier == 'iir-notch' else 1)
                elif identifier in ('iir-comb-notch', 'iir-comb-peak'):
                    np.testing.assert_allclose(abs(system.response(np.array([0, np.pi/8, np.pi/4]))), [0, 1, 0], atol=1e-12)
                elif identifier.startswith('rc-ejemplo'):
                    cutoff = 1000 if identifier.endswith('-0') else 2*np.pi*1000
                    self.assertAlmostEqual(abs(system.response(np.array([cutoff]))[0]), 2**-.5)
                elif identifier == 'modelo-segundo-orden':
                    np.testing.assert_allclose(system.b, [12])
                    np.testing.assert_allclose(system.a, [1, 2, 4])
                elif identifier == 'raices-ejemplo-z':
                    np.testing.assert_allclose(system.response(np.array([0., np.pi])), [2., 2/3])
                else:
                    np.testing.assert_allclose(system.response(np.array([0., 2.])), [1., .5-.5j])

    def test_filter_conversion_phase_and_window_examples(self):
        import re
        import numpy as np

        names = ('normalizar-ganancia-s', 'normalizar-ganancia-z',
                 'mapear-bilinear-to-analog', 'mapear-bilinear-to-digital', 'mapear-bilinear-period',
                 'mapear-impulse-to-analog', 'mapear-impulse-to-digital', 'mapear-impulse-period',
                 'muestreo-pasabanda-56', 'muestreo-pasabanda-50', 'muestreo-pasabanda-40',
                 'conversion-racional-impulse', 'conversion-racional-bilinear', 'conversion-racional-inverse',
                 'conversion-racional-impulse-inverse', 'conversion-ideal-bilinear', 'conversion-ideal-impulse',
                 'fase-factor-exterior', 'fase-lineal-fir', 'fase-compensacion-ganancia',
                 'fase-reconstruir-magnitude', 'fase-reconstruir-db', 'fase-reconstruir-phase',
                 'fir-ventana-impulse-estandar', 'fir-ventana-impulse-propia',
                 'fir-ventana-frequency-estandar', 'fir-ventana-frequency-propia')
        window = self.window()
        for name in names:
            with self.subTest(example=name):
                window.show_menu('Biblioteca')
                library = window.pages['menu', 'Biblioteca']
                library.follow_reference(QUrl('library:example/'+name))
                self.assertEqual(library.selected_article_id, 'example:'+name)
                with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                    library.open_button.click()
                panel = window.pages[window.current_operation].panel
                window.calculate_active()
                self.wait_for_calculation(window)
                if name.startswith('normalizar-ganancia'):
                    self.assertAlmostEqual(abs(panel.items[0].response(np.array([0.]))[0]), 2 if name.endswith('-s') else 1)
                elif name.startswith('mapear'):
                    expected = {'mapear-bilinear-to-analog':2,'mapear-bilinear-to-digital':np.pi/2,
                                'mapear-bilinear-period':1,'mapear-impulse-to-analog':3*np.pi/2,
                                'mapear-impulse-to-digital':-np.pi/2,'mapear-impulse-period':1}[name]
                    result = float(re.search(r'Resultado:\s*([-+0-9.eE]+)',panel.report.toPlainText()).group(1))
                    self.assertAlmostEqual(result,expected)
                elif name.startswith('muestreo-pasabanda'):
                    status = panel.bandpass_result['status']
                    self.assertIn({'56':'Admisible con margen','50':'No admisible','40':'borde teórico'}[name[-2:]],status)
                elif name.startswith('conversion-racional'):
                    system = panel.items[0]
                    w = np.array([0.,.4,1.])
                    if name.endswith('-impulse'):
                        expected = 1/(1-np.exp(-1)*np.exp(-1j*w))
                    elif name.endswith('-bilinear'):
                        expected = (1+np.exp(-1j*w))/(3-np.exp(-1j*w))
                    elif name.endswith('-impulse-inverse'):
                        expected = 1/(np.log(2)+1j*w)
                    else:
                        expected = 1/(1+1j*w)
                    np.testing.assert_allclose(system.response(w), expected, atol=1e-12)
                elif name.startswith('conversion-ideal'):
                    expected = [0,0,1,0,0] if name.endswith('bilinear') else [0,1/np.pi,.5,1/np.pi,0]
                    np.testing.assert_allclose(panel.items[0].b,expected,atol=.001)
                elif name == 'fase-factor-exterior':
                    w = np.linspace(0,np.pi,11)
                    minimum,allpass,inverse = panel.items[:3]
                    original = 1-2*np.exp(-1j*w)
                    np.testing.assert_allclose(abs(minimum.response(w)),abs(original))
                    np.testing.assert_allclose(abs(allpass.response(w)),1)
                    np.testing.assert_allclose(original*inverse.response(w),minimum.response(w))
                elif name == 'fase-lineal-fir':
                    np.testing.assert_allclose(panel.items[0].b,[2,5,2])
                elif name == 'fase-compensacion-ganancia':
                    np.testing.assert_allclose(panel.items[0].b,[0,.5,0],atol=1e-12)
                elif name.startswith('fase-reconstruir'):
                    np.testing.assert_allclose(panel.reconstruction_data['response'].values,2,atol=1e-12)
                    if name == 'fase-reconstruir-magnitude':
                        target = self.path / 'reconstruction.csv'
                        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(target), '')):
                            panel.export_compensation()
                        self.assertGreater(len(target.read_text(encoding='utf-8').splitlines()), 1)
                else:
                    expected = {'fir-ventana-impulse-estandar':[1,1,1],
                                'fir-ventana-impulse-propia':[.5,1,.5],
                                'fir-ventana-frequency-estandar':[0,0,1,0,0],
                                'fir-ventana-frequency-propia':[0,1,0]}[name]
                    np.testing.assert_allclose(panel.result.impulse.values,expected,atol=1e-12)
                    self.assertEqual(panel.result.impulse.origin,0)

    def test_system_and_equation_examples_produce_the_documented_results(self):
        import numpy as np
        import sympy as sp
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import example_records, guided_example_records
        from signallab_pc.symbolic import parse

        time = np.array([0., .5, 1.])
        # Scalar reference models, independent of the simulation and design routines.
        step = 1 - np.exp(-time)
        temporal = {
            'escalon-continuo': [step], 'impulso-continuo': [np.exp(-time)],
            'entrada-continuo': [2*step], 'escalon-discreto': [[1, 1.5, 1.75]],
            'impulso-discreto': [[1, .5, .25]], 'entrada-discreto': [[1, 2.5, 1.25]],
            'historial-discreto': [[3, 3.5, 1.75], [1, 2.5, 1.25], [2, 1, .5]],
        }
        retained = np.exp(-.5)
        foh_end = 1 - (1-retained)/.5
        discrete_models = {
            'zoh': [retained, 1-retained, 1, 0],
            'bilinear': [.6, .4, .8, .2],
            'euler': [.5, .5, 1, 0],
            'backward_diff': [2/3, 1/3, 2/3, 1/3],
            'foh': [retained, 1-retained-foh_end+retained*foh_end, 1, foh_end],
        }
        connections = ('cascada', 'paralelo', 'retorno-negativo', 'retorno-positivo')
        domains = ('continuo', 'discreto')
        actions = ('analizar', 'simular', 'frecuencia', 'transferencia')
        names = (
            *(f'temporal-{case}' for case in temporal),
            *(f'conectar-{connection}-{domain}' for domain in domains for connection in connections),
            *(f'estados-{action}-{domain}' for domain in domains for action in actions),
            *(f'estados-discretizar-{method.replace("_", "-")}' for method in discrete_models),
            'cascada-retardo-retencion', 'recurrencia-reposo', 'recurrencia-prehistoria',
            'edo-primer-orden', 'edo-impulso-origen',
        )
        examples = {example['id']: example for example in (*example_records(), *guided_example_records())}
        window = self.window()
        for name in names:
            with self.subTest(example=name):
                apply_example(window, examples[name])
                panel = window.pages[window.current_operation].panel
                window.calculate_active()
                self.wait_for_calculation(window)
                digital = name.endswith('-discreto')
                if name.startswith('temporal-'):
                    result = panel.last_snapshot['outputs']
                    expected = temporal[name.removeprefix('temporal-')]
                    np.testing.assert_allclose([item.values for item in result], expected, atol=1e-12)
                    np.testing.assert_allclose(result[0].axis, np.arange(3) if digital else time)
                elif name.startswith('conectar-'):
                    w = np.array([0., .2, 1.])
                    h = 1/(1-.5*np.exp(-1j*w)) if digital else 2/(1+1j*w)
                    connection = name.removeprefix('conectar-').rsplit('-', 1)[0]
                    expected = {'cascada': h/2, 'paralelo': h+.5,
                                'retorno-negativo': h/(1+h/2), 'retorno-positivo': h/(1-h/4)}
                    np.testing.assert_allclose(panel.system_actions.system.response(w), expected[connection])
                elif name.startswith('estados-analizar-'):
                    diagnostics = panel.diagnostics.data
                    self.assertEqual(diagnostics['controllability_rank'], 1)
                    self.assertEqual(diagnostics['observability_rank'], 1)
                    np.testing.assert_allclose(panel.model_actions.model.A,
                                               np.diag([.5, .25] if digital else [-1, -2]))
                elif name.startswith('estados-simular-'):
                    grid, outputs, states = panel.last_simulation
                    expected = [0, 1, 1.5] if digital else step
                    np.testing.assert_allclose(grid.axis, np.arange(3) if digital else time)
                    np.testing.assert_allclose(outputs[:, 0], expected)
                    np.testing.assert_allclose(states[:, 0], expected)
                elif name.startswith(('estados-frecuencia-', 'estados-transferencia-')):
                    if name.startswith('estados-frecuencia-'):
                        w, (result,), *_ = panel.plot_data
                        np.testing.assert_allclose(w, np.linspace(0, np.pi if digital else 1, 9))
                    else:
                        w = np.array([0., .4, np.pi])
                        result = panel.system_actions.system.response(w)
                    expected = 1/(np.exp(1j*w)-.5) if digital else 1/(1+1j*w)
                    np.testing.assert_allclose(result, expected, atol=1e-12)
                elif name.startswith('estados-discretizar-'):
                    model = panel.model_actions.model
                    method = name.removeprefix('estados-discretizar-').replace('-', '_')
                    np.testing.assert_allclose([getattr(model, key).item() for key in 'ABCD'],
                                               discrete_models[method], atol=1e-12)
                    self.assertEqual(model.dt, .5)
                elif name == 'cascada-retardo-retencion':
                    index = panel.plot_choices.findText('y1 · etapa 2')
                    self.assertGreaterEqual(index, 0)
                    signal, key = panel.plot_choices.itemData(index)
                    np.testing.assert_allclose(signal.values, [0, 0, 2, 2, 4])
                    self.assertEqual(signal.metadata['sample_rate_hz'], 20.)
                    np.testing.assert_array_equal(window.project.get(key).values, signal.values)
                elif name.startswith('recurrencia-'):
                    result = panel.result['result']
                    n = np.arange(len(result['numeric_samples']))
                    expected = 2 + (1 if name.endswith('prehistoria') else -1)*.5**n
                    np.testing.assert_allclose(result['numeric_samples'], np.column_stack((expected, 0*n)))
                    self.assertEqual(result['origin'], 0)
                else:
                    result = panel.result['result']
                    self.assertTrue(result['evaluated'])
                    solution = parse(result['result'])
                    t, = solution.free_symbols
                    expected = (sp.Rational(1, 2)+sp.Rational(5, 2)*sp.exp(-2*t)
                                if name.endswith('primer-orden') else 5*sp.exp(-t))
                    for instant in [sp.Rational(1, 2), 1, 2]:
                        self.assertEqual(sp.simplify((solution-expected).subs(t, instant)), 0)
        self.warning.assert_not_called()

    def test_covariance_examples_distinguish_lags_channels_and_realizations(self):
        import numpy as np
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records
        from signallab_pc.operation_guides import panel_guide

        modes = {'auto':'auto', 'cruzada':'cross', 'matriz':'matrix', 'conjunto':'ensemble'}
        examples = {example['id']:example for example in guided_example_records()}
        window = self.window()
        for name, mode in modes.items():
            with self.subTest(mode=mode):
                apply_example(window, examples['covarianza-'+name])
                panel = window.pages[window.current_operation].panel
                guide = panel_guide(('random_correlation', 0), panel)
                self.assertEqual(guide.key, mode)
                if mode == 'cross':
                    self.assertEqual(panel.help_fields['second_formula'].toolTip(), guide.fields['second_formula'])
                window.calculate_active()
                self.wait_for_calculation(window)
                key, = panel.output.result_ids
                result = window.project.get(key)
                if mode in ('auto', 'cross'):
                    expected = [0, 2/3, 0] if mode == 'auto' else [0, 0, 1/3]
                    np.testing.assert_array_equal(result.axis, [-1, 0, 1])
                    np.testing.assert_allclose(result.values, expected, atol=1e-14)
                elif mode == 'matrix':
                    np.testing.assert_allclose(result['covariance']['real'], [[1,2],[2,4]])
                    np.testing.assert_allclose(result['correlation']['real'], [[1,1],[1,1]])
                    self.assertEqual(result['observations'], 3)
                else:
                    np.testing.assert_allclose(result['means'], [[2,0],[5,0]])
                    np.testing.assert_allclose(result['covariance']['real'], [[1,1.5],[1.5,3]])
                    self.assertAlmostEqual(result['increment_mean'][0]['value'], 3)
                    self.assertAlmostEqual(result['increment_variance']['value'], 1)
                    self.assertEqual(result['replicas'], 3)
        self.warning.assert_not_called()

    def test_record_statistics_examples_cover_every_contrast(self):
        from math import erf, erfc, exp, log, log1p, sqrt
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records
        from signallab_pc.operation_guides import panel_guide
        from signallab_pc.statistical_inference import METHODS

        normal_cdf = [.5*(1+erf(x/sqrt(5))) for x in [-2,-1,0,1,2]]
        ad_statistic = -5-sum((2*i+1)*(log(p)+log1p(-q)) for i,(p,q) in
                              enumerate(zip(normal_cdf, reversed(normal_cdf))))/5
        # The short samples allow direct arithmetic, finite combinatorics or a normal CDF.
        contrasts = {
            'z': (.5, erfc(.5/sqrt(2))), 't': (sqrt(3/5), None), 'variance': (5, None),
            'proportion': (3, 5/16), 'welch': (sqrt(6/5), None), 'f': (4, None),
            'ks': (1/8, 1.), 'ad': (ad_statistic, None), 'shapiro': (1., 1.),
            'ljung_box': (7.5, exp(-7.5/2)), 'mann_whitney': (0., 1/20),
        }
        self.assertEqual(contrasts.keys(), METHODS.keys())
        selected = {'describir', 'referencia', 'ajuste-ml', 'ajuste-momentos',
                    *(method.replace('_','-') for method in contrasts)}
        examples = {example['id'].removeprefix('estadistica-'): example for example in guided_example_records()
                    if example['id'].startswith('estadistica-')}
        window = self.window()
        for name in sorted(selected):
            with self.subTest(example=name):
                before = {header['id'] for header in window.project.headers('calculation')}
                apply_example(window, examples[name])
                panel = window.pages[window.current_operation].panel
                self.assertEqual(panel_guide(('random','statistics'), panel).key, name)
                window.calculate_active()
                self.wait_for_calculation(window)
                key, = {header['id'] for header in window.project.headers('calculation')} - before
                result = window.project.get(key)
                if name == 'describir':
                    self.assertAlmostEqual(result['mean_real'], 2.5)
                    self.assertAlmostEqual(result['variance_N'], 1.25)
                    self.assertAlmostEqual(result['rms'], sqrt(7.5))
                elif name == 'referencia':
                    diagnostics = result['descriptive']
                    self.assertIn('qq', diagnostics)
                    self.assertAlmostEqual(sum(x <= 0 for x in [-1,0,1])/3,
                                           diagnostics['empirical']['cdf'][1])
                elif name == 'ajuste-ml':
                    parameters = result['estimated_distribution']['parameters']
                    self.assertEqual(parameters['mean'], 2.5)
                    self.assertAlmostEqual(parameters['std'], sqrt(1.25))
                    self.assertIn('confidence_intervals', result)
                elif name == 'ajuste-momentos':
                    self.assertEqual(result['estimated_distribution']['parameters'], {'rate':2.})
                else:
                    expected, probability = contrasts[name.replace('-','_')]
                    self.assertAlmostEqual(result['statistic']['value'], expected)
                    if probability is not None:
                        self.assertAlmostEqual(result['p_value'], probability)
        self.warning.assert_not_called()

    def test_precision_examples_preserve_exact_codes_and_filter_outputs(self):
        from fractions import Fraction
        import numpy as np
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records
        from signallab_pc.operation_guides import panel_guide

        examples = {row['id'].removeprefix('precision-'):row for row in guided_example_records()
                    if row['id'].startswith('precision-')}
        codes = {'palabras-q':-2, 'palabras-add':3, 'palabras-subtract':-1, 'palabras-multiply':2,
                 'palabras-divide':2, 'palabras-shift':4, 'palabras-mac':3}
        precisions = {'valor-fixed':2, 'valor-float16':10, 'valor-float32':23, 'valor-float64':52}
        window = self.window()
        for name, example in examples.items():
            with self.subTest(example=name):
                apply_example(window, example)
                panel = window.pages[window.current_operation].panel
                self.assertEqual(panel_guide(('sampling',5),panel).key,name)
                panel.result = None
                window.calculate_active()
                self.wait_for_calculation(window)
                if name in codes:
                    result = panel.result['output']
                    self.assertEqual(int(result['code']),codes[name])
                    self.assertEqual(Fraction(result['value']),Fraction(codes[name],4))
                elif name in precisions:
                    expected = 1+Fraction(1,2**precisions[name])
                    self.assertEqual(Fraction(panel.result['represented_exact']),expected)
                elif name == 'coeficientes':
                    np.testing.assert_allclose(panel.result['system'].b,[.5])
                elif name == 'cuantizacion-registro':
                    result, = panel.quantization_results
                    np.testing.assert_allclose(result.output.values,[.25,.5,-.25])
                    np.testing.assert_allclose(result.error.values,[.05,0,-.05])
                else:
                    np.testing.assert_allclose(panel.output_view.result.values,[.5,.25,-.5])
        self.warning.assert_not_called()

    def test_time_series_help_targets_input_parameters_in_both_panels(self):
        from signallab_pc.guide_context import configured_guide, field_in_focus

        window = self.window()
        for name in ('model','fit'):
            route = ROUTES['random_model',name]
            window.open_tool(route)
            page = window.pages[route]
            panel = page.panel
            if name == 'model':
                panel.kind.setCurrentIndex(2)
                panel.initialization.setCurrentIndex(panel.initialization.findData('manual'))
                widgets = {'initial_state':panel.initial_state, 'mean':panel.mean, 'a':panel.a, 'b':panel.b}
            else:
                panel.family.setCurrentIndex(panel.family.findData('arima'))
                widgets = {'differences':panel.differences, 'formula':panel.source.expression.field,
                           'origin_input':panel.source.origin, 'reserve':panel.reserve}
            guide = configured_guide(route,page).operation
            for key, widget in widgets.items():
                self.assertEqual(widget.toolTip(),guide.fields[key])
                self.assertEqual(field_in_focus(page,widget,guide),guide.field_labels[key])

    def test_clocked_generator_guides_reproduce_every_waveform(self):
        import numpy as np
        from PySide6.QtWidgets import QLineEdit
        from signallab_pc.experimental_generation import GENERATOR_KINDS
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        t = np.arange(8)/8
        carrier = 2*np.cos(2*np.pi*t)
        expected = {
            'tone':carrier, 'exponential':2*np.exp(-2*t),
            'multitone':carrier+np.cos(4*np.pi*t),
            'chirp_linear':2*np.exp(2j*np.pi*(t+t*t/2)),
            'chirp_exponential':2*np.exp(2j*np.pi*(2**t-1)/np.log(2)),
            'chirp_quadratic':2*np.exp(2j*np.pi*(t+t**3/3)),
            'gaussian':2*np.exp(-.5*((t-.5)/.25)**2),
            'pulse_train':[0,2,np.sqrt(2),0,0,2,np.sqrt(2),0],
            'burst':[0,np.sqrt(2),0,0,0,0,0,0],
            # For order 3 and seed 1 the initial bits are 1,0,0. These periods
            # follow b[n+3] = b[n] XOR b[n+tap] for tap 1 and tap 2.
            'prbs':np.tile([2,-2,-2,2,-2,2,2],2),
            'mls':np.tile([2,-2,-2,2,2,2,-2],2),
        }
        self.assertEqual(set(expected), set(GENERATOR_KINDS))
        examples = {row['form']['kind']:row for row in guided_example_records()
                    if row['id'].startswith('generador-experimental-')}
        self.assertEqual(examples.keys(), expected.keys())
        window = self.window()
        for kind, values in expected.items():
            with self.subTest(waveform=kind):
                apply_example(window, examples[kind])
                route = window.current_operation
                page = window.pages[route]
                panel = page.panel
                guide = configured_guide(route, page).operation
                self.assertEqual(guide.key,'generar-registro' if kind=='tone' else kind.replace('_','-'))
                field, = (edit for edit in panel.parameters.findChildren(QLineEdit)
                          if edit.property('workflowHelpKey') == 'sample_rate_hz')
                self.assertEqual(field.toolTip(), guide.fields['sample_rate_hz'])
                self.assertEqual(field_in_focus(page,field,guide),guide.field_labels['sample_rate_hz'])
                window.calculate_active()
                self.wait_for_calculation(window)
                result = panel.view.result
                np.testing.assert_allclose(result.values, values, atol=1e-12)
                np.testing.assert_array_equal(result.axis, np.arange(-3,-3+len(values)))
                self.assertEqual(result.metadata['sample_rate_hz'],8.)
                self.assertEqual(result.metadata['time_start_s'],.125)
                self.assertEqual(result.metadata['amplitude_units'],'V')
        self.warning.assert_not_called()

    def test_link_and_sweep_examples_preserve_symbol_count_and_clock(self):
        from signallab_pc.communications_storage import load_experiment
        from signallab_pc.communications_sweep import load_sweep_run
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        examples = {example['id']:example for example in guided_example_records()}
        window = self.window()
        apply_example(window,examples['comunicaciones-qpsk-sin-ruido'])
        route = window.current_operation
        page = window.pages[route]
        panel = page.panel
        guide = configured_guide(route,page).operation
        for name in ('manual_bits','family','sps','pulse','noise_enabled'):
            control = panel.fields[name]
            self.assertEqual(control.toolTip(),guide.fields[name])
            self.assertEqual(field_in_focus(page,control,guide),guide.field_labels[name])
        window.calculate_active()
        self.wait_for_calculation(window)
        link = load_experiment(window.project,panel.workflow_result_id)
        for name,count in (('ber',8),('ser',4)):
            self.assertEqual(link.report['metrics'][name]['evaluated'],count)
            self.assertEqual(link.report['metrics'][name]['errors'],0)
        self.assertEqual(window.project.get(link.records['tx']).metadata['sample_rate_hz'],48000.)

        apply_example(window,examples['comunicaciones-barrido-rejilla'])
        panel = window.pages[window.current_operation].panel
        panel.fields['directory'].setText(str(self.path/'barrido'))
        window.calculate_active()
        self.wait_for_calculation(window)
        campaign = panel.campaign
        self.assertTrue(campaign.complete)
        self.assertEqual(campaign.planned,4)
        measured_rates = []
        for run in campaign.runs:
            project,key = load_sweep_run(campaign,run['ordinal'])
            link = load_experiment(project,key)
            measured_rates.append(project.get(link.records['tx']).metadata['sample_rate_hz'])
            self.assertEqual(link.report['metrics']['ber']['evaluated'],32)
            self.assertEqual(link.report['metrics']['ber']['errors'],0)
        self.assertCountEqual(measured_rates,[24000.,24000.,48000.,48000.])
        self.warning.assert_not_called()

    def test_converter_examples_check_reconstruction_and_spectral_measurements(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        cases = [example for example in guided_example_records() if example['id'].startswith('convertidor-')]
        self.assertEqual(len(cases),9)
        window = self.window()
        for example in cases:
            with self.subTest(example=example['id']):
                apply_example(window,example)
                route = window.current_operation
                page = window.pages[route]
                panel = page.panel
                guide = configured_guide(route,page).operation
                self.assertEqual(guide.key,example['id'].removeprefix('convertidor-'))
                window.calculate_active()
                self.wait_for_calculation(window)
                computation = panel._result
                outputs = dict(zip(computation.names,computation.outputs,strict=True))
                mode = example['form']['mode']
                if mode == 'adc':
                    explicit = guide.key == 'adc-instantes'
                    expected = np.array([0,1,3] if explicit else [0,1,2,3])
                    np.testing.assert_allclose(outputs['codes'].values,expected)
                    np.testing.assert_allclose(outputs['analog_samples'].values,expected+.5)
                    if explicit:
                        self.assertTrue(outputs['codes'].metadata['irregular_time_grid'])
                        np.testing.assert_allclose(computation.report['nominal_times_s'],[0,.25,.75])
                elif mode == 'dac':
                    levels = np.arange(4)+.5
                    m = np.arange(7)/2
                    expected = {'zoh':levels[np.floor(m).astype(int)], 'linear':m+.5,
                                'sinc':np.sinc(m[:,None]-np.arange(4))@levels}
                    np.testing.assert_allclose(outputs['levels'].values,levels)
                    np.testing.assert_allclose(outputs['waveform'].values,expected[example['form']['reconstruction']])
                    np.testing.assert_allclose(outputs['waveform'].axis,m/16)
                elif mode == 'metrics':
                    report = computation.report
                    scale = report['power_reference_scale']**2
                    self.assertAlmostEqual(report['signal_power_scaled']*scale,.5)
                    self.assertAlmostEqual(report['harmonic_power_scaled']*scale,.02)
                    self.assertAlmostEqual(report['thd']['db'],20*np.log10(.2))
                else:
                    dither = example['form']['oversampling'] == 'dither'
                    expected = np.full(32,.5) if dither else np.tile([1,-1],16)
                    np.testing.assert_allclose(outputs['oversampled'].values,expected)
                    np.testing.assert_allclose(outputs['error'].values,0 if dither else expected)
        self.warning.assert_not_called()

    def test_band_edges_link_to_the_active_shape_and_analog_designs_follow_specs(self):
        import numpy as np
        from signallab_pc.band_specification import EDGE_NAMES, edge_key
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        window = self.window()
        for method in ('fir','iir','analog'):
            route = ROUTES['course_tools',method]
            window.open_tool(route)
            page = window.pages[route]
            editor = page.panel.band_edges
            for shape, labels in EDGE_NAMES.items():
                editor.kind.setCurrentIndex(editor.kind.findData(shape))
                guide = configured_guide(route,page).operation
                for index, name in enumerate(labels):
                    widget = editor.edits[index]
                    key = edge_key(shape,index)
                    self.assertIn(name,widget.accessibleName())
                    self.assertEqual(field_in_focus(page,widget,guide),guide.field_labels[key])
                    self.assertTrue(widget.toolTip().startswith(guide.fields[key]))

        cases = [example for example in guided_example_records() if example['id'].startswith('filtro-analogico-')]
        self.assertEqual(len(cases),8)
        for example in cases:
            with self.subTest(example=example['id']):
                apply_example(window,example)
                page = window.pages[window.current_operation]
                panel = page.panel
                window.calculate_active()
                self.wait_for_calculation(window)
                method = example['form']['method']
                expected = {'compare':4,'compare_rf':5}.get(method,1)
                self.assertEqual(len(panel.items),expected)
                for system in panel.items:
                    if method == 'bessel_prototype':
                        np.testing.assert_allclose(abs(system.response([0,1])),[1,1/np.sqrt(2)])
                    else:
                        passband = abs(system.response(np.linspace(0,1,41)))
                        stopband = abs(system.response(np.geomspace(10,1000,41)))
                        self.assertGreaterEqual(min(passband),.9-1e-10)
                        self.assertLessEqual(max(passband),1.1+1e-10)
                        self.assertLessEqual(max(stopband),.2+1e-10)
        self.warning.assert_not_called()

    def test_spectral_estimator_examples_preserve_power_phase_and_clock(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        window = self.window()
        route = ROUTES['fourier',7]
        cases = [example for example in guided_example_records() if example['id'].startswith('espectral-')]
        self.assertEqual(len(cases),9)
        for example in cases:
            method = example['form']['estimator']
            with self.subTest(estimator=method):
                apply_example(window,example)
                page = window.pages[route]
                panel = page.panel
                operation = configured_guide(route,page).operation
                source = page.example_fields['source']
                for widget, name in ((panel.estimator,'estimator'),(source.samples,'samples'),(source.origin,'origin')):
                    self.assertEqual(field_in_focus(page,widget,operation),operation.field_labels[name])
                if method == 'cross':
                    label = field_in_focus(page,panel.second_spectrum.samples,operation)
                    self.assertEqual(label,operation.field_labels['second_samples'])
                window.calculate_active()
                self.wait_for_calculation(window)
                result = panel.result
                self.assertEqual(result.units,'Hz')
                if method in ('welch','bartlett','periodogram','legacy'):
                    peak = 4 if method=='legacy' else .5
                    np.testing.assert_allclose(result.axis,[-4,-2,0,2])
                    np.testing.assert_allclose(result.values,[0,0,peak,0],atol=1e-12)
                    self.assertEqual(result.metadata['segments_used'],{'welch':3,'bartlett':2}.get(method,1))
                elif method == 'cross':
                    np.testing.assert_allclose(result.axis,[-4,-2,0,2])
                    np.testing.assert_allclose(result.values,[0,-.25j,0,.25j],atol=1e-12)
                    missing,negative,dc,positive = panel.cross_report['values']
                    self.assertIsNone(missing)
                    self.assertIsNone(dc)
                    np.testing.assert_allclose([negative,positive],[1.,1.])
                    self.assertEqual(panel.cross_report['segments_used'],2)
                elif method == 'multitaper':
                    np.testing.assert_allclose(result.axis,np.arange(-4,4))
                    self.assertAlmostEqual(result.values.real.sum()*result.step,1.)
                elif method == 'lomb':
                    index = result.values.real.argmax()
                    self.assertAlmostEqual(result.axis[index],1.)
                    self.assertAlmostEqual(result.values[index].real,1.)
                    self.assertEqual(result.metadata['timestamps_s'],[0,.11,.30,.57,.81,1.06])
                else:
                    np.testing.assert_allclose(result.axis,[-2,-1,0,1])
                    np.testing.assert_allclose(result.values,np.full(4,.25),atol=1e-12)
        self.warning.assert_not_called()

    def test_adaptive_examples_apply_independent_scalar_updates_and_freeze_the_fir(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        window = self.window()
        route = ROUTES['estimation','adaptive']
        cases = [item for item in guided_example_records() if item['id'].startswith('adaptativo-')]
        self.assertEqual(len(cases),21)
        for example in cases:
            with self.subTest(example=example['id']):
                apply_example(window,example)
                page = window.pages[route]
                panel = page.panel
                guide = configured_guide(route,page).operation
                self.assertEqual(guide.key,example['id'])
                fields = {'purpose':panel.purpose,'mode':panel.mode,'drive_samples':panel.drive.samples}
                if example['form']['purpose'] != 'prediction':
                    fields['target_samples'] = panel.target.samples
                if example['form']['mode'] == 'sweep':
                    fields['sweep'] = panel.sweep
                for name, control in fields.items():
                    self.assertEqual(field_in_focus(page,control,guide),guide.field_labels[name])

                window.calculate_active()
                self.wait_for_calculation(window)
                form = example['form']
                purpose, mode = form['purpose'], form['mode']
                self.assertEqual(len(panel.variants), {'one':1,'methods':3,'sweep':2}[mode])
                length, start, training, gain = {
                    'identification':(8,0,6,2), 'cancellation':(8,0,4,2), 'prediction':(5,1,3,1),
                }[purpose]
                matched = (-1.)**np.arange(length) if purpose=='cancellation' else np.ones(length)
                desired = gain*matched
                if purpose == 'cancellation':
                    desired[training:] += 1
                past = np.minimum(np.arange(length),training)
                for result,_ in panel.variants:
                    report = result.report
                    settings = report['settings']
                    method = report['method']
                    if method == 'rls':
                        decay = settings['forgetting']
                        weights = np.array([sum(decay**j for j in range(i)) for i in range(training+1)])
                        coefficients = gain*weights/(settings['ridge']*decay**np.arange(training+1)+weights)
                    else:
                        divisor = 1+settings['floor'] if method=='nlms' else 1
                        ratio = 1-settings['step']/divisor
                        coefficients = gain*(1-ratio**np.arange(training+1))
                    np.testing.assert_allclose(result.estimate.values,coefficients[past]*matched,atol=1e-12)
                    np.testing.assert_allclose(result.error.values,desired-coefficients[past]*matched,atol=1e-12)
                    self.assertEqual(result.error.origin,start)
                    np.testing.assert_allclose(result.system.b,[0]*start+[coefficients[-1]],atol=1e-12)
        self.warning.assert_not_called()

    def test_numerical_ode_examples_follow_analytic_and_discrete_oracles(self):
        from math import factorial
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        window = self.window()
        route = ROUTES['numerical_ode',0]
        cases = [item for item in guided_example_records() if item['id'].startswith('edo-numerica-')]
        self.assertEqual(len(cases),6)
        for example in cases:
            method = example['form']['method']
            with self.subTest(method=method):
                apply_example(window,example)
                page = window.pages[route]
                panel = getattr(page,'panel',page)
                guide = configured_guide(route,page).operation
                self.assertEqual(guide.key,method)
                panel.advanced.setChecked(True)
                for name in ('start','stop','max_steps','max_evaluations'):
                    self.assertEqual(field_in_focus(page,panel.fields[name],guide),guide.field_labels[name])
                if method == 'rk45':
                    self.assertEqual(field_in_focus(page,panel.direction,guide),guide.field_labels['direction'])
                window.calculate_active()
                self.wait_for_calculation(window)
                time,values = panel.formula_times,panel.formula_states[:,0]
                if method == 'rk45':
                    np.testing.assert_allclose(values,time,atol=1e-12)
                    self.assertAlmostEqual(time[-1],2.)
                    self.assertIn('Evento',panel.formula_diagnostic)
                elif method == 'radau':
                    np.testing.assert_allclose(values,np.cos(time),atol=2e-8)
                elif method == 'bdf':
                    np.testing.assert_allclose(time[[0,-1]],[0,1])
                    np.testing.assert_allclose(values,np.exp(1j*(time-1)),atol=2e-7)
                else:
                    order = {'euler':1,'heun':2,'rk4':4}[method]
                    factor = sum((-.25)**k/factorial(k) for k in range(order+1))
                    np.testing.assert_allclose(time,np.arange(5)/4)
                    np.testing.assert_allclose(values,factor**np.arange(5),atol=1e-12)
                    self.assertIn('refinamiento',panel.formula_diagnostic)
        self.warning.assert_not_called()

    def test_field_examples_match_independent_mesh_solutions_and_kept_frames(self):
        import numpy as np
        from signallab_pc.guide_context import configured_guide, field_in_focus
        from signallab_pc.library_actions import apply_example
        from signallab_pc.library_catalog import guided_example_records

        route=ROUTES['numerical_field',0]
        cases=[item for item in guided_example_records() if item['id'].startswith('campo-')]
        self.assertEqual(len(cases),6)
        window=self.window()
        for example in cases:
            with self.subTest(example=example['id']):
                apply_example(window,example)
                page=window.pages[route]
                panel=getattr(page,'panel',page)
                guide=configured_guide(route,page).operation
                self.assertEqual(guide.key,example['guide'])
                self.assertEqual(field_in_focus(page,panel.fields['width'],guide),guide.field_labels['width'])
                previous=getattr(panel,'field',None)
                window.calculate_active()
                self.wait_for_calculation(window)
                field=panel.field
                self.assertIsNot(field,previous)
                form=example['form']
                name=form['equation']
                if name in ('heat','wave'):
                    steps, dt=int(form['steps']),float(form['dt'])
                    frames=np.r_[np.arange(0,steps,3),steps]
                    np.testing.assert_allclose(field.time,frames*dt)
                    x=field.space
                    eigen=4*np.sin(np.pi/40)**2
                    is_neumann=form['boundary']=='neumann'
                    if name=='heat':
                        scale=(1-.1*dt*eigen/.05**2)**frames
                        if is_neumann:
                            reference=2+scale[:,None]*np.cos(np.pi*x)
                            np.testing.assert_allclose(field.mass,2.)
                        else:
                            reference=scale[:,None]*np.sin(np.pi*x)
                    elif is_neumann:
                        reference=np.broadcast_to((2+frames*dt)[:,None],field.values.shape)
                    else:
                        angle=np.arccos(1-.5*(dt/.05)**2*eigen)
                        reference=np.cos(frames*angle)[:,None]*np.sin(np.pi*x)
                    np.testing.assert_allclose(field.values,reference,atol=1e-12)
                else:
                    x,y=np.meshgrid(field.x,field.y)
                    reference=x+2*y
                    if name=='poisson':
                        ratio=2*np.pi**2/(8*np.sin(np.pi/40)**2/.05**2)
                        reference+=ratio*np.sin(np.pi*x)*np.sin(np.pi*y)
                    np.testing.assert_allclose(field.values,reference,atol=1e-12)
        self.warning.assert_not_called()

    def test_general_guide_preserves_nonstandard_chapters_and_display_order(self):
        window = self.window()
        route = ROUTES['time_transform',0]
        window.open_tool(route)
        window.open_help()
        library = window.pages['menu','Biblioteca']
        body = library.text.toPlainText()
        self.assertLess(body.index('Desplazar la amplitud'), body.index('B se suma al final.'))
        self.assertLess(body.index('B se suma al final.'), body.index('Cómo interpretar la salida'))
        self.assertLess(body.index('Cómo interpretar la salida'), body.index('El informe muestra la relación matemática'))
        self.assertLess(body.index('Condiciones de validez'), body.index('Fuera del registro se considera cero.'))
        self.assertEqual(body.count('B se suma al final.'), 1)
        library.return_to_tool()

        window.open_tool(ROUTES['basic','measures'])
        window.open_help()
        body = library.text.toPlainText()
        self.assertIn('Energía y distribución', body)
        self.assertIn('Media y alterna', body)
        self.assertLess(body.index('Cómo preparar el cálculo'), body.index('Cargá una señal discreta o continua'))
        self.assertIn('fields', library.guide_anchors)

    def test_library_runs_rf_and_fourier_with_one_verified_source_and_reuses_the_experiment(self):
        from signallab_pc.communications_storage import load_experiment
        from signallab_pc.workflow_examples import HELP_ARTICLE

        window = self.window()
        window.show_menu('Proyecto')
        menu = next(action.menu() for action in window.menuBar().actions() if action.text() == 'Ayuda')
        help_action = next(action for action in menu.actions() if action.shortcut().toString() == 'F1')
        help_action.trigger()
        library = window.pages['menu','Biblioteca']
        self.assertEqual(library.selected_article_id, HELP_ARTICLE)
        library.follow_reference(QUrl('library:article/study:rf-digital-link'))
        self.assertIn('Atenuador', library.text.toPlainText().title())
        self.assertEqual(library.open_button.text(), 'Elegir entradas y ejecutar…')
        with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Rejected):
            library.open_button.click()
        self.assertFalse(window.project.headers())

        def accept_network(dialog):
            picker, = dialog.findChildren(QComboBox)
            self.assertIn('Touchstone', picker.currentText())
            self.assertFalse(window.project.headers())
            return QDialog.DialogCode.Accepted

        with (patch.object(QDialog, 'exec', accept_network),
              patch.object(QFileDialog, 'getOpenFileName', side_effect=AssertionError('Unexpected file dialog'))):
            library.open_button.click()
            self.wait_for_calculation(window, timeout_ms=12_000)
        rf_root = window.result_browser.active_record['id']
        rf_records = window.project.get(rf_root)['calculated_data']['records']
        experiment = rf_records['digital']['result_id']
        source = rf_records['network']['result_id']
        self.assertIn(source, window.project.dependencies()[rf_root])
        iq = load_experiment(window.project, experiment, verify_sources=True).records['awgn']

        window.show_workflow_help()
        library.follow_reference(QUrl('library:article/study:link-fourier'))

        def select_experiment(dialog):
            picker, = dialog.findChildren(QComboBox)
            self.assertEqual(picker.findData(source), -1)
            picker.setCurrentIndex(picker.findData(experiment))
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, 'exec', select_experiment):
            library.open_button.click()
            self.wait_for_calculation(window, timeout_ms=12_000)
        fourier_root = window.result_browser.active_record['id']
        rows = window.project.get(fourier_root)['calculated_data']['records']
        self.assertEqual(rows['iq']['result_id'], iq)
        comparison = window.project.get(rows['check']['result_id'])
        self.assertEqual(comparison['metrics']['count'], 1097)
        self.assertLess(comparison['metrics']['absolute_max'], 2e-14)

    def test_every_tool_guide_has_a_rendered_diagram_and_a_caption(self):
        guides = [guide for guide in sections() if guide['content_kind'] == 'tool' and guide['route']]
        route_titles = {
            ('sampling',3): 'Núcleos, reloj y aportes',
            ('basic','dft'): 'Muestras de entrada y puntos de la DFT',
            ('course_tools','fft'): 'Muestras de entrada y puntos de la DFT',
            ('basic','measures'): 'Intervalo, distribución y componentes',
            ('systems',6): 'Cargar una raíz exacta',
            ('course_tools','convert'): 'Mapeo y corte efectivo',
            ('course_tools','phase'): 'Diseñar un compensador FIR',
            ('course_tools','bandpass_sampling'): 'Banda de la señal y frecuencia de muestreo',
            ('basic','sum'): 'Sumar en el mismo índice',
            ('fir_window',0): 'Enventanado punto a punto',
            ('transform_lab','z'): 'Cómo elegir la región de convergencia',
            ('transform_lab','laplace'): 'ROC y soporte temporal',
            ('dtft_symbolic',1): 'Un período y sus muestras',
            ('fourier',7): 'Segmentos y potencia integrada',
        }
        visited = set()
        self.assertGreater(len(guides),60)
        for guide in guides:
            route = tuple(guide['route'][1:3])
            with self.subTest(route=route):
                visited.add(route)
                diagrams = diagrams_for(guide)
                self.assertTrue(diagrams)
                if route in route_titles:
                    self.assertIn(route_titles[route],[title for title,_,_ in diagrams])
                for operation in guide.get('operations', ()):
                    self.assertLessEqual(operation.figure_sections.keys(), {title for title, _, _ in diagrams})
                for title,picture,caption in diagrams:
                    self.assertTrue(title.strip())
                    self.assertTrue(caption.strip())
                    self.assertFalse(picture.isNull())
                    self.assertGreater(picture.width(),200)
                    self.assertGreater(picture.height(),100)
                    self.assertTrue(visible_diagram(picture),f'{title}: sin contenido visible distribuido')
        self.assertTrue(route_titles.keys() <= visited)

    def test_context_help_exposes_real_resources_and_preserves_the_return_destination(self):
        window = self.window()
        route = ROUTES['course_tools','bandpass_sampling']
        window.open_tool(route)
        original = window.pages[route]
        window.open_help()
        library = window.pages['menu','Biblioteca']
        document = library.text.document()
        images = []
        block = document.begin()
        while block.isValid():
            iterator = block.begin()
            while not iterator.atEnd():
                fmt = iterator.fragment().charFormat()
                if fmt.isImageFormat():
                    url = QUrl(fmt.toImageFormat().name())
                    images.append(document.resource(QTextDocument.ResourceType.ImageResource,url))
                iterator += 1
            block = block.next()
        self.assertTrue(images)
        self.assertTrue(all(image is not None and not image.isNull() for image in images))
        self.assertIn('Ampliar esquema', document.toPlainText())
        with patch.object(library.text, 'show_diagram') as show_diagram:
            library.follow_reference(QUrl('library:diagram/0'))
            library.follow_reference(QUrl('library:diagram/99999999'))
            show_diagram.assert_called_once_with(0, *library.diagram_descriptions[0])
        self.assertIn('Ωs separa las réplicas',library.text.toPlainText())
        library.follow_reference(QUrl('library:fields'))
        self.assertEqual(library.return_route,route)
        library.follow_reference(QUrl('library:glossary'))
        self.assertIn('Glosario',library.search.text())
        self.assertEqual(library.return_route,route)
        library.return_to_tool()
        self.assertIs(window.pages[window.current_operation],original)
