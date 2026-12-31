"""Interaction contracts for the refreshed shared desktop, without math reruns."""
import os,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QPushButton,QScrollArea,QComboBox
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from signallab_pc.tool_workspace import ToolWorkspace
from signallab_pc.result_toolbar import ResultActionBar,ORDER,attach
from signallab_pc.active_stack import ActiveTabs


class Frontend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):self.widgets=[]
    def tearDown(self):
        for widget in self.widgets:widget.close();widget.deleteLater()
        self.app.processEvents()
    def settle(self):self.app.processEvents();QTest.qWait(20);self.app.processEvents()

    def test_custom_theme_preview_rejection_and_persistence_are_isolated(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from PySide6.QtCore import QSettings, QTimer
        from PySide6.QtGui import QColor, QImage
        from PySide6.QtWidgets import QColorDialog, QFileDialog, QMenu, QMessageBox
        from signallab_pc import appearance, custom_appearance, theme_presets, wallpaper
        from signallab_pc.theme_custom_dialog import CustomThemeDialog

        host = QWidget()
        self.widgets.append(host)
        self.enterContext(patch.object(theme_presets, 'CUSTOM', dict(custom_appearance.DEFAULT)))
        self.enterContext(patch.object(theme_presets, 'PRESETS', dict(theme_presets.PRESETS)))
        self.enterContext(patch.object(theme_presets, 'HAS_CUSTOM', False))
        self.enterContext(patch.object(theme_presets, 'CURRENT', 'navy'))
        self.enterContext(patch.object(wallpaper, '_cache', {}))
        folder = Path(self.enterContext(TemporaryDirectory()))
        settings = QSettings(str(folder / 'test.ini'), QSettings.Format.IniFormat)
        self.enterContext(patch('signallab_pc.desktop_settings.desktop_settings', return_value=settings))
        self.enterContext(patch.object(custom_appearance, 'desktop_settings', return_value=settings))
        self.enterContext(patch.object(wallpaper, 'appearance_folder', return_value=folder / 'images'))
        warning = self.enterContext(patch.object(QMessageBox, 'warning'))
        apply = self.enterContext(patch.object(appearance, 'apply',
                                  side_effect=lambda owner, key, **kw: setattr(theme_presets, 'CURRENT', key)))
        menu = QMenu(host)
        appearance.install_menu(host, menu)
        QTimer.singleShot(0, lambda: QApplication.activeModalWidget().reject())
        host.theme_actions['custom'].trigger()
        self.assertTrue(host.theme_actions['navy'].isChecked())
        self.assertFalse(settings.contains('appearance/theme'))

        dialog = CustomThemeDialog(host)
        dialog.show()
        original = dict(theme_presets.CUSTOM)
        for mode, expected in ((2, 0), (1, 70), (0, 100)):
            dialog.surface_mode.activated.emit(mode)
            self.assertEqual(dialog.surface_opacity.value(), expected)
        dialog.surface_opacity.setValue(30)
        dialog.surface_mode.activated.emit(1)
        self.assertEqual(dialog.surface_opacity.value(), 30)
        with patch.object(QColorDialog, 'getColor', side_effect=[QColor(), QColor('#228833')]):
            dialog.accent.click()
            self.assertEqual(dialog.config['accent'], '')
            dialog.accent.click()
            self.assertEqual(dialog.config['accent'], '#228833')

        photo = folder / 'photo.png'
        image = QImage(24, 12, QImage.Format.Format_RGB32)
        image.fill(QColor('white'))
        self.assertTrue(image.save(str(photo)))
        with patch.object(QFileDialog, 'getOpenFileName', side_effect=[
                ('', ''), (str(folder / 'invalid.png'), ''), (str(photo), ''), (str(photo), '')]):
            dialog.choose_photo()
            dialog.choose_photo()
            warning.assert_called_once()
            dialog.choose_photo()
            self.assertEqual(dialog.photo_label.text(), photo.name)
            dialog.remove_photo()
            self.assertEqual(dialog.config['photo'], '')
            dialog.choose_photo()
        dialog.opacity.setValue(100)
        dialog.surface_opacity.setValue(0)
        dialog.fit.setCurrentIndex(1)
        self.assertFalse(dialog.preview.grab().isNull())
        self.assertEqual(theme_presets.CUSTOM, original)
        self.assertFalse(settings.contains('appearance/custom'))

        with patch('signallab_pc.theme_custom_dialog.save', side_effect=OSError('Disco lleno')):
            dialog.accept()
        self.assertTrue(dialog.isVisible())
        self.assertEqual(theme_presets.CUSTOM, original)
        self.assertEqual(theme_presets.CURRENT, 'navy')
        self.assertEqual(apply.call_args.args[1], 'navy')
        dialog.accept()
        self.assertEqual(settings.value('appearance/theme'), 'custom')
        saved, available = custom_appearance.load()
        self.assertTrue(available)
        self.assertEqual(saved, theme_presets.CUSTOM)
        self.assertEqual(saved['fit'], 'contain')
        self.assertEqual(saved['surface_opacity'], 0)
        self.assertTrue(Path(saved['photo']).parent.samefile(folder / 'images'))
        self.assertEqual(Path(saved['photo']).read_bytes(), photo.read_bytes())
        self.assertTrue(photo.exists())

        replacement = CustomThemeDialog(host)
        replacement.remove_photo()
        replacement.accept()
        self.assertFalse(Path(saved['photo']).exists())
        self.assertTrue(photo.exists())
        self.assertEqual(custom_appearance.load()[0]['photo'], '')

    def test_formula_and_matrix_exports_restore_their_own_assets_and_notes(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import numpy as np
        from PySide6.QtWidgets import QFileDialog
        from signallab_pc.report_view import ReportView
        from signallab_pc.result_summary import Summary,Section,Formula
        report=ReportView()
        self.widgets.append(report)
        notes=[dict(expression='sin(t)/t',variable='t',point='0',value='1',latex=r'\lim_{t\to0}\frac{\sin(t)}{t}=1')]
        summary=Summary('Límite',[Section('Paso',formulas=[Formula('x', 'x',lines=['x=1','y=2'])])])
        report.set_readable(summary,defer=True)
        report.set_calculation_notes(notes)
        report.refresh_theme({})
        self.assertEqual(report.document().toPlainText(),'')
        self.assertIn('sin(t)/t',report.toPlainText())
        report.toHtml()
        self.assertIn('Valores completados',report.document().toPlainText())
        report.set_calculation_notes(notes)
        self.assertEqual(report.toPlainText().count('sin(t)/t'),1)
        report.set_calculation_notes([])
        self.assertNotIn('sin(t)/t',report.toPlainText())
        report.set_matrices('Matrices',{'A':np.array([[2j,1]]),'B':np.empty((1,0))})
        self.assertIn('Matriz vacía',report.document().toPlainText())
        self.assertIn('2i',report.document().toPlainText())
        with TemporaryDirectory() as folder,patch.object(QFileDialog,'getSaveFileName',return_value=('', '')) as save:
            report.export_document()
            self.assertEqual(list(Path(folder).iterdir()),[])
            path=Path(folder)/'matrix'
            save.return_value=(str(path),'')
            report.export_document()
            self.assertIn('data:image/png;base64,',path.with_suffix('.html').read_text(encoding='utf8'))
            report.export_document(formatted=False)
            self.assertEqual(path.with_suffix('.txt').read_text(encoding='utf8'),report.toPlainText())
        with self.assertRaisesRegex(ValueError,'dimensiones'):
            report.set_matrices('Datos',{'A':np.array([1,2])})

    def test_narrow_scroll_area_stacks_nested_actions_and_restores_previous_policies(self):
        from PySide6.QtWidgets import QHBoxLayout,QSplitter
        from signallab_pc.responsive_tools import install_tool_columns
        view=QScrollArea()
        self.widgets.append(view)
        view.setWidgetResizable(True)
        page=QWidget()
        layout=QHBoxLayout(page)
        view.setWidget(page)
        split=QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(split)
        inputs=QScrollArea()
        inputs.setMinimumHeight(100)
        inputs.setWidgetResizable(True)
        inputs.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        split.addWidget(inputs)
        form=QWidget()
        inputs.setWidget(form)
        fields=QVBoxLayout(form)
        actions=QHBoxLayout()
        fields.addLayout(actions)
        for name in ('Calcular','Exportar'):
            actions.addWidget(QPushButton(name))
        split.addWidget(QPushButton('Resultados'))
        view.resize(1050,520)
        view.show()
        install_tool_columns(view)
        self.settle()
        self.assertEqual(split.orientation(),Qt.Orientation.Horizontal)
        self.assertEqual(inputs.minimumHeight(),100)
        view.resize(690,520)
        self.settle()
        self.assertEqual(split.orientation(),Qt.Orientation.Vertical)
        self.assertEqual(actions.direction(),QHBoxLayout.Direction.TopToBottom)
        self.assertEqual(inputs.verticalScrollBarPolicy(),Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.assertGreaterEqual(inputs.minimumHeight(),260)
        previous=view._tool_columns
        install_tool_columns(view)
        self.assertIs(view._tool_columns,previous)
        fields.addWidget(QPushButton('Recalcular'))
        install_tool_columns(view)
        self.settle()
        self.assertIsNot(view._tool_columns,previous)
        view.resize(1100,520)
        self.settle()
        self.assertEqual(actions.direction(),QHBoxLayout.Direction.LeftToRight)
        self.assertEqual(split.orientation(),Qt.Orientation.Horizontal)
        self.assertEqual(inputs.minimumHeight(),100)
        self.assertEqual(inputs.verticalScrollBarPolicy(),Qt.ScrollBarPolicy.ScrollBarAsNeeded)

    def test_deferred_report_can_export_formatted_math_before_opening(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from PySide6.QtWidgets import QFileDialog
        from signallab_pc.report_view import ReportView
        from signallab_pc.result_summary import Formula, Section, Summary

        report = ReportView()
        self.widgets.append(report)
        report.set_readable(Summary('Desarrollo de prueba', [Section('Paso', formulas=[Formula('s^2', 's^2')])]),
                            defer=True)
        self.assertIn('s^2', report.toPlainText())
        self.assertEqual(report.document().toPlainText(), '')
        with TemporaryDirectory() as directory:
            target = Path(directory) / 'report.html'
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(target), 'Documento HTML')):
                report.export_document(formatted=True)
            exported = target.read_text(encoding='utf-8')
        self.assertIn('Desarrollo de prueba', exported)
        self.assertIn('data:image/svg+xml;base64,', exported)

    def test_hidden_metadata_is_formatted_only_on_demand_and_uses_the_latest_value(self):
        from unittest.mock import patch
        from signallab_pc.report_view import ReportView

        report=ReportView();self.widgets.append(report)
        with patch.object(report,'_render_formula',wraps=report._render_formula) as render:
            report.setPlainText('{"expresión":"1/s"}',defer=True)
            report.setPlainText('{"expresión":"3/s^2"}',defer=True)
            self.assertEqual(report.toPlainText(),'{"expresión":"3/s^2"}')
            self.assertEqual(report.document().toPlainText(),'')
            revision=report._report_revision
            report.set_calculation_notes([])
            self.assertEqual(report._report_revision,revision)
            render.assert_not_called()
            formatted=report.toHtml()
            self.assertIn('3/s^2',formatted)
            self.assertNotIn('1/s',formatted)
            self.assertTrue(report._math_resources)
            self.assertGreater(render.call_count,0)
            revision=report._report_revision
            report.set_calculation_notes([])
            self.assertEqual(report._report_revision,revision)

    def test_vector_formula_preserves_reference_glyphs_and_fraction_rules(self):
        from io import BytesIO
        import numpy as np
        from matplotlib import rc_context
        from matplotlib.mathtext import math_to_image
        from matplotlib.font_manager import FontProperties
        from PySide6.QtCore import QByteArray,QRectF
        from PySide6.QtGui import QImage,QPainter
        from PySide6.QtSvg import QSvgRenderer
        from signallab_pc.vector_math import render_latex,retint_formula

        expressions=(r'\frac{1}{1-e^{-\mathrm{i}\omega}}',
                     r'\sum_{m=0}^{63}v[m]\delta[n-m]',
                     r'\int_{-\infty}^{\infty}f(t)e^{-jt\omega}\,dt',r'\sqrt{1+\frac{x^2}{4}}')
        for expression in expressions:
            with self.subTest(expression=expression):
                actual=render_latex(expression);reference=BytesIO()
                with rc_context({'mathtext.fontset':'stix','svg.fonttype':'path','savefig.transparent':True,'savefig.facecolor':'none','figure.facecolor':'none'}):
                    math_to_image('$'+expression+'$',reference,format='svg',dpi=100,color='#e1e7ee',prop=FontProperties(family='STIXGeneral',size=15))
                original=QSvgRenderer(QByteArray(reference.getvalue()))
                self.assertEqual((actual.width,actual.height),(round(original.viewBoxF().width()*100/72),round(original.viewBoxF().height()*100/72)))
                def raster(svg):
                    renderer=QSvgRenderer(QByteArray(svg));self.assertTrue(renderer.isValid())
                    image=QImage(actual.width*3,actual.height*3,QImage.Format.Format_ARGB32_Premultiplied);image.fill(Qt.GlobalColor.transparent)
                    painter=QPainter(image);painter.setRenderHint(QPainter.RenderHint.Antialiasing);renderer.render(painter,QRectF(0,0,image.width(),image.height()));painter.end()
                    return np.frombuffer(image.bits(),dtype=np.uint8).reshape(image.height(),image.width(),4).copy()
                expected=raster(reference.getvalue());new=raster(actual.svg)
                self.assertGreater(np.count_nonzero(new[:,:,3]),100)
                self.assertLess(np.mean(np.abs(expected.astype(float)-new)),.3)
                np.testing.assert_array_equal(raster(retint_formula(actual,'#010203').svg)[:,:,3],new[:,:,3])

    def test_origin_notice_keeps_its_actions_and_close_inside_a_narrow_cas_form(self):
        from PySide6.QtWidgets import QLabel,QToolButton
        from signallab_pc.input_handoff import InputHandoff
        from signallab_pc.desktop_theme import desktop_style

        actions=[]
        form=QWidget();self.widgets.append(form)
        form.setStyleSheet(desktop_style())
        box=QVBoxLayout(form)
        card=InputHandoff('Interpolación y ajuste está disponible en CAS como r1',
                          'Interpolación',lambda:actions.append('back'),lambda:actions.append('results'))
        box.addWidget(card)
        following=QPushButton('Comandos…');box.addWidget(following);box.addStretch()
        form.show()
        label=card.findChild(QLabel,'inputHandoffMessage')
        close=card.findChild(QToolButton,'inputHandoffDismiss')
        buttons=card.findChildren(QPushButton)
        for width in (270,375,500):
            with self.subTest(width=width):
                form.resize(width,400);self.settle()
                self.assertFalse(label.geometry().intersects(close.geometry()))
                occupied=[child.rect().translated(child.mapTo(card,child.rect().topLeft())) for child in buttons]
                self.assertTrue(all(card.rect().contains(rect) for rect in occupied))
                self.assertFalse(occupied[0].intersects(occupied[1]))
                self.assertLess(card.geometry().bottom(),following.geometry().top())
        for button in buttons:button.click()
        self.assertEqual(actions,['back','results'])
        close.click();self.assertTrue(card.isHidden())

    def test_navigation_fits_every_label_and_reaches_rf_on_a_short_window(self):
        from types import SimpleNamespace
        from signallab_pc.desktop_navigation import DesktopNavigation
        from signallab_pc.desktop_theme import desktop_style

        selected = []
        rail = DesktopNavigation(SimpleNamespace(show_area=selected.append,
                                                open_flow_builder=lambda: selected.append('workflows')))
        self.widgets.append(rail)
        rail.setStyleSheet(desktop_style())
        rail.setViewportMargins(4, 0, 8, 0)
        rail.adapt(1200, 800)
        rail.resize(rail.width(), 700)
        rail.show()
        self.settle()
        button, _ = rail.buttons['rf']
        self.assertEqual(button.text(), 'RF y microondas')
        self.assertEqual(button.toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.assertEqual(button.accessibleName(), 'RF y microondas')
        self.assertIn('RF y microondas', button.toolTip())
        self.assertEqual(rail.horizontalScrollBar().maximum(), 0)
        self.assertTrue(all(item.geometry().right() < rail.viewport().width() for item, _ in rail.buttons.values()))

        rail.adapt(900, 450)
        rail.resize(rail.width(), 280)
        self.settle()
        self.assertEqual(button.toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.assertGreater(rail.verticalScrollBar().maximum(), 0)
        self.assertEqual(rail.horizontalScrollBar().maximum(), 0)
        flows, _ = rail.buttons['workflows']
        self.assertEqual(flows.text(), 'Flujos')
        self.assertFalse(flows.visibleRegion().isEmpty())
        flows.click()
        rail.ensureWidgetVisible(button)
        self.assertTrue(rail.viewport().rect().contains(button.mapTo(rail.viewport(), button.rect().center())))
        button.click()
        self.assertEqual(selected, ['workflows', 'rf'])
        previous_width = rail.width()
        rail.adapt(650, 450)
        self.settle()
        self.assertLessEqual(rail.width(), previous_width)
        self.assertEqual(flows.toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.assertEqual(flows.accessibleName(), 'Constructor de flujos')

    def test_action_slots_do_not_move_when_an_action_is_unavailable(self):
        bar=ResultActionBar();self.widgets.append(bar)
        for role in ('export','cas','reuse','graph'):
            button=QPushButton(role);bar.add_action(button,role)
        bar.resize(800,100);bar.show();self.settle();positions=[bar.grid.getItemPosition(bar.grid.indexOf(bar.slots[role]))[:2] for role in ORDER];self.assertEqual(positions,[(0,0),(0,1),(0,2),(0,3)])
        bar.slots['reuse'].hide();self.settle();self.assertTrue(bar.placeholders['reuse'].isVisible());self.assertEqual(bar.grid.getItemPosition(bar.grid.indexOf(bar.slots['cas']))[:2],(0,2))
    def test_compact_action_grid_preserves_order_and_connections(self):
        bar=ResultActionBar();self.widgets.append(bar);clicked=[]
        labels = ('Abrir gráfico', 'Usar señal en otra herramienta…', 'Enviar a CAS', 'Exportar resultado…')
        for role, label in zip(ORDER, labels):
            button=QPushButton(label);button.clicked.connect(lambda checked=False,r=role:clicked.append(r));bar.add_action(button,role)
        bar.show();self.settle()
        for button in bar.slots.values():button.ensurePolished()
        graph,reuse,cas,export=(bar.slots[role].sizeHint().width() for role in ORDER)
        # Use the actual font and Qt style from this host, including its menu/icon widths.
        fit_two=max(graph,cas)+max(reuse,export)+bar.grid.spacing()
        bar.resize(fit_two,160);self.settle()
        positions=lambda:[bar.grid.getItemPosition(bar.grid.indexOf(bar.slots[role]))[:2] for role in ORDER]
        self.assertEqual(positions(),[(0,0),(0,1),(1,0),(1,1)])
        bar.resize(fit_two-1,240);self.settle()
        self.assertEqual(positions(),[(0,0),(1,0),(2,0),(3,0)])
        bar.slots['cas'].click();self.assertEqual(clicked,['cas'])
    def test_workspace_keeps_controls_and_result_when_changing_size(self):
        inputs=QWidget();form=QVBoxLayout(inputs);button=QPushButton('dato');form.addWidget(button);result=QWidget();space=ToolWorkspace(inputs,result);self.widgets.append(space);space.resize(1200,700);space.show();self.settle();self.assertFalse(space.compact);space.resize(700,600);self.settle();self.assertTrue(space.compact);space.show_results();self.assertEqual(space.tabs.currentIndex(),1);space.tabs.setCurrentIndex(0);self.assertTrue(button.isVisible());space.resize(1200,700);self.settle();self.assertFalse(space.compact);self.assertTrue(space.inputs.content.widget().isAncestorOf(inputs));self.assertIs(space.results.content,result)

    def test_input_error_reveals_field_and_keeps_result_in_compact_mode(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from PySide6.QtWidgets import QLineEdit, QMainWindow, QMessageBox
        from signallab_pc.numeric_input import integer_field
        from signallab_pc.validation import FieldError, show_input_error

        window = QMainWindow()
        self.widgets.append(window)
        panel = QWidget()
        panel.window = window  # Legacy tool panels store the host under this name.
        form = QWidget()
        field = QLineEdit('0')
        field.setToolTip('Cantidad de muestras')
        QVBoxLayout(form).addWidget(field)
        result = QWidget()
        workspace = ToolWorkspace(form, result)
        QVBoxLayout(panel).addWidget(workspace)
        window.setCentralWidget(panel)
        window.desktop_keys = SimpleNamespace(workspace=lambda: workspace, active_page=lambda: panel)
        window.resize(710, 600)
        window.show()
        self.settle()
        workspace.set_output_expanded(True)
        try:
            integer_field(field, minimum=1)
        except FieldError as error:
            with patch.object(QMessageBox, 'warning') as modal:
                show_input_error(panel, 'Revisá los datos', error)
                modal.assert_not_called()
        self.settle()
        self.assertFalse(workspace.output_expanded)
        self.assertEqual(workspace.tabs.currentIndex(), 0)
        self.assertIs(workspace.input_issue.field(), field)
        self.assertEqual(field.selectedText(), '0')
        self.assertTrue(field.property('inputError'))
        self.assertIs(workspace.results.content, result)
        field.setText('8')
        self.assertTrue(workspace.input_issue.isHidden())
        self.assertFalse(field.property('inputError'))
        self.assertEqual(field.toolTip(), 'Cantidad de muestras')

    def test_invalid_form_row_keeps_the_whole_label_inside_the_amber_border(self):
        from PySide6.QtWidgets import QFormLayout, QLineEdit
        from signallab_pc.desktop_theme import desktop_style
        from signallab_pc.numeric_input import integer_field
        from signallab_pc.validation import FieldError

        panel = QWidget()
        self.widgets.append(panel)
        panel.setStyleSheet(desktop_style())
        form = QFormLayout(panel)
        field = QLineEdit('0')
        form.addRow('Cantidad de muestras', field)
        label = form.labelForField(field)
        panel.show()
        self.settle()
        with self.assertRaises(FieldError):
            integer_field(field, minimum=1)
        self.settle()
        self.assertTrue(label.property('inputError'))
        self.assertGreater(label.contentsRect().left(), 4)
        self.assertGreaterEqual(label.contentsRect().width(), label.fontMetrics().horizontalAdvance(label.text()))
        field.setText('8')
        self.settle()
        self.assertFalse(label.property('inputError'))
        self.assertFalse(field.property('inputError'))

    def test_stacked_parameter_rows_span_the_editor_in_every_theme(self):
        from PySide6.QtWidgets import QFormLayout, QLineEdit
        from signallab_pc import theme_presets
        from signallab_pc.desktop_metrics import configure_parameter_form
        from signallab_pc.desktop_theme import desktop_style
        from signallab_pc.validation import mark_field

        previous = theme_presets.CURRENT
        self.addCleanup(theme_presets.select, previous)
        panel = QWidget()
        self.widgets.append(panel)
        form = QFormLayout(panel)
        form.setProperty('stackFields', True)
        field = QLineEdit('a')
        form.addRow('Frecuencia de muestreo Fs (muestras/s)', field)
        form.addRow('Tiempo de la primera muestra (s)', QLineEdit('0'))
        configure_parameter_form(form)
        label = form.labelForField(field)
        panel.show()
        for theme in theme_presets.PRESETS:
            theme_presets.select(theme)
            panel.setStyleSheet(desktop_style())
            field.setText('a')
            mark_field(field, 'Ingresá una frecuencia positiva.')
            for width in (350, 220, 420):
                with self.subTest(theme=theme, width=width):
                    panel.resize(width, 260)
                    self.settle()
                    self.assertEqual((label.x(), label.width()), (field.x(), field.width()))
                    self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
                    self.assertLess(label.geometry().bottom(), field.y())
                    self.assertTrue(label.property('inputError'))
            field.setText('48000')
            self.settle()
            self.assertFalse(label.property('inputError'))
            self.assertEqual(label.width(), field.width())

        # A larger desktop font can require a third line at the narrow width.
        panel.setStyleSheet(desktop_style() + 'QLabel {font-size: 16px;}')
        field.setText('a')
        mark_field(field, 'Ingresá una frecuencia positiva.')
        heights = []
        for width in (420, 220, 420):
            panel.resize(width, 300)
            self.settle()
            heights.append(label.height())
            self.assertLess(label.geometry().bottom(), field.y())
            self.assertEqual(label.width(), field.width())
        self.assertGreater(heights[1], heights[0])
        self.assertEqual(heights[0], heights[2])

    def test_wrapping_document_header_does_not_force_the_preferred_workspace_height(self):
        from PySide6.QtWidgets import QLabel
        from signallab_pc.problem_document import ProblemDocument
        document=ProblemDocument({});header=QLabel('Opciones del cálculo');header.setWordWrap(True);document.layout().insertWidget(0,header);page=QWidget();page.tool_item=('Prueba','test',0,None);root=QVBoxLayout(page);root.setContentsMargins(0,0,0,0);space=ToolWorkspace(QWidget(),QWidget());root.addWidget(space);document.select_page(page);view=QScrollArea();view.setWidgetResizable(True);view.setWidget(document);self.widgets.append(view);view.resize(650,400);view.show();self.settle();self.assertEqual(view.verticalScrollBar().maximum(),0);self.assertLess(space.height(),600);self.assertTrue(space.inputs.isVisibleTo(view));self.assertTrue(space.tabs.isVisibleTo(view))
    def test_expanded_output_preserves_the_same_result_across_resize(self):
        result = QWidget()
        space = ToolWorkspace(QWidget(), result)
        self.widgets.append(space)
        space.resize(1200, 700)
        space.show()
        self.settle()
        initial = space.split.sizes()
        space.set_output_expanded(True)
        self.assertTrue(space.inputs.isHidden())
        self.assertTrue(result.isVisible())
        space.resize(680, 500)
        self.settle()
        self.assertIs(space.tabs.currentWidget(), space.results)
        self.assertTrue(space.tabs.tabBar().isHidden())
        space.resize(1200, 700)
        self.settle()
        space.show_inputs()
        self.settle()
        self.assertFalse(space.output_expanded)
        self.assertEqual(space.split.sizes(), initial)
        self.assertIs(space.results.content, result)
        space.resize(680, 500)
        self.settle()
        self.assertTrue(space.tabs.tabBar().isVisible())
    def test_graph_moves_with_the_active_result_action_set(self):
        result=QWidget();layout=QVBoxLayout(result);home=ResultActionBar();system=ResultActionBar();system.setProperty('systemResultActions',True);layout.addWidget(home);layout.addWidget(system);graph=QPushButton('graph');home.add_action(graph,'graph');system.hide();space=ToolWorkspace(QWidget(),result);self.widgets.append(space);space.resize(1200,700);space.show();self.settle();self.assertIs(graph.parentWidget(),home);home.hide();system.show();self.settle();self.assertIs(graph.parentWidget(),system);system.hide();home.show();self.settle();self.assertIs(graph.parentWidget(),home)
    def test_long_visible_choices_wrap_without_changing_the_selected_value(self):
        from signallab_pc.choice_buttons import ChoiceButtons
        combo=QComboBox();combo.addItems(['Una opción con un título extenso','Una segunda opción']);choices=ChoiceButtons(combo);self.widgets.append(choices);choices.resize(260,120);choices.show();self.settle();self.assertGreater(choices.buttons[1].y(),choices.buttons[0].y());choices.buttons[1].click();self.assertEqual(combo.currentIndex(),1);choices.resize(900,120);self.settle();self.assertEqual(choices.buttons[1].y(),choices.buttons[0].y())
    def test_nested_controls_use_one_scroll_container(self):
        content=QWidget();layout=QVBoxLayout(content);inner=QScrollArea();body=QWidget();inner.setWidget(body);layout.addWidget(inner);space=ToolWorkspace(content,QWidget());self.widgets.append(space);space.show();self.settle();self.assertEqual(len(space.inputs.findChildren(QScrollArea)),1);self.assertIs(body.parentWidget(),content)

    def test_wrapped_controls_reserve_all_rows_in_a_short_scroll_view(self):
        from signallab_pc.wrapping_row import WrappingRow
        scroll = QScrollArea()
        self.widgets.append(scroll)
        scroll.setWidgetResizable(True)
        body = QWidget()
        layout = QVBoxLayout(body)
        choices = WrappingRow()
        layout.addWidget(choices)
        buttons = [QPushButton('Una opción amplia ' + str(index)) for index in range(5)]
        for button in buttons:
            choices.flow.addWidget(button)
        last = QPushButton('Último control')
        layout.addWidget(last)
        scroll.setWidget(body)
        scroll.resize(320, 125)
        scroll.show()
        self.settle()
        self.assertGreater(buttons[-1].y(), buttons[0].y())
        self.assertTrue(choices.rect().contains(buttons[-1].geometry()))
        self.assertLess(choices.geometry().bottom(), last.geometry().top())
        scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
        self.assertTrue(scroll.viewport().rect().contains(last.mapTo(scroll.viewport(), last.rect().center())))

    def test_short_figure_keeps_vertical_axis_titles(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        from signallab_pc.plot_view import fit_axis_labels
        figure = Figure(figsize=(5.6, 3.1))
        canvas = FigureCanvasAgg(figure)
        axes = figure.subplots(3, 1, sharex=True)
        expected = ('Módulo (dB)', 'Fase continua (rad)', 'Retardo (muestras)')
        for axis, label in zip(axes, expected):
            axis.set_ylabel(label)
        fit_axis_labels(canvas)
        self.assertEqual(tuple(axis.get_ylabel() for axis in axes), expected)
        self.assertTrue(all(axis.yaxis.label.get_rotation() == 90 for axis in axes))
    def test_result_choices_expose_complete_labels_and_keep_existing_callbacks(self):
        from signallab_pc.result_selector import install
        parent=QWidget();layout=QVBoxLayout(parent);bar=ResultActionBar();layout.addWidget(bar);tabs=ActiveTabs();layout.addWidget(tabs);self.widgets.append(parent);clicked=[];tabs.tabBar().tabBarClicked.connect(clicked.append)
        titles = ['Resumen', 'Respuesta en frecuencia', 'Una función de transferencia con título largo']
        for title in titles:
            tabs.addTab(QWidget(), title)
        attach(tabs,bar);install(tabs);parent.show();self.settle()
        selector = tabs.result_selector
        margins=layout.contentsMargins()
        wide=selector.row.flow.sizeHint().width()+margins.left()+margins.right()+40
        parent.resize(wide,500);self.settle()
        self.assertTrue(tabs.tabBar().isHidden())
        self.assertTrue(selector.row.isVisible())
        self.assertEqual([button.text() for button in selector.buttons.values()], titles)
        selector.buttons[2].click()
        self.assertEqual(tabs.currentIndex(), 2)
        self.assertEqual(clicked, [2])
        tabs.setTabVisible(1, False)
        self.assertEqual([button.text() for button in selector.buttons.values()], [titles[0], titles[2]])
        tabs.setTabVisible(1, True)
        parent.resize(340, 500)
        self.settle()
        self.assertTrue(selector.row.isVisible())
        self.assertEqual([button.text() for button in selector.buttons.values()],titles)
        self.assertGreater(selector.buttons[2].y(),selector.buttons[0].y())
        self.assertLessEqual(max(button.geometry().bottom() for button in selector.buttons.values()),selector.row.rect().bottom())
        selector.buttons[1].click()
        self.assertEqual(tabs.currentIndex(), 1)
        self.assertEqual(clicked, [2, 1])
        tabs.hide();self.settle();self.assertTrue(selector.row.isHidden())
        tabs.show();parent.resize(wide,500);self.settle();self.assertTrue(selector.row.isVisible())
        selected=selector.buttons[0];parent.activateWindow();selected.setFocus();QTest.keyClick(selected,Qt.Key.Key_Space);self.settle();self.assertIs(selector.buttons[0],selected);self.assertIs(self.app.focusWidget(),selected)
    def test_action_dock_tracks_the_selected_result_without_losing_commands(self):
        from signallab_pc.result_action_dock import install
        tabs=ActiveTabs();bars=[];clicked=[]
        for i in range(2):
            page=QWidget();layout=QVBoxLayout(page);bar=ResultActionBar();button=QPushButton('usar');button.clicked.connect(lambda checked=False,index=i:clicked.append(index));bar.add_action(button,'reuse');layout.addWidget(bar);tabs.addTab(page,str(i));bars.append(bar)
        space=ToolWorkspace(QWidget(),tabs);self.widgets.append(space);space.resize(1200,700);dock=install(space.results);wrappers={bar:wrapper for bar,_,wrapper in dock.entries};space.show();self.settle();self.assertTrue(wrappers[bars[0]].isVisible());self.assertFalse(wrappers[bars[1]].isVisible());tabs.setCurrentIndex(1);self.settle();self.assertFalse(wrappers[bars[0]].isVisible());self.assertTrue(wrappers[bars[1]].isVisible());bars[1].slots['reuse'].click();self.assertEqual(clicked,[1]);bars[1].hide();self.settle();self.assertTrue(dock.isHidden())
    def test_last_graph_stays_available_when_the_design_commands_are_disabled(self):
        from signallab_pc.result_action_dock import install
        result=QWidget();layout=QVBoxLayout(result);bar=ResultActionBar();layout.addWidget(bar);space=ToolWorkspace(QWidget(),result);self.widgets.append(space);space.resize(1200,700);dock=install(space.results);graph=QPushButton('graph');clicked=[];graph.clicked.connect(lambda:clicked.append(True));dock.set_graph(graph);space.show();self.settle();self.assertIs(graph.parentWidget(),bar);bar.setEnabled(False);self.settle();self.assertIs(graph.parentWidget(),dock.fallback);self.assertTrue(graph.isEnabled());graph.click();self.assertEqual(clicked,[True]);bar.setEnabled(True);self.settle();self.assertIs(graph.parentWidget(),bar)
    def test_task_search_accepts_keyboard_selection_and_filters_the_cas(self):
        from signallab_pc.command_palette import TaskSearch, TARGET
        from signallab_pc.project import Project
        from PySide6.QtWidgets import QTabBar
        from PySide6.QtCore import Qt
        parent = QWidget()
        parent.documents = QTabBar(parent)
        parent.favorite_tools = parent.recent_tools = []
        parent.project = Project()
        dialog = TaskSearch(parent)
        self.widgets.extend([parent, dialog])
        dialog.show()
        self.settle()
        first = dialog.list.currentRow()
        QTest.keyClick(dialog.query, Qt.Key.Key_Down)
        self.assertGreater(dialog.list.currentRow(), first)
        self.assertIsNotNone(dialog.list.currentItem().data(TARGET))
        dialog.query.setText('CAS')
        self.assertEqual(dialog.list.currentItem().data(TARGET), ('command', 'cas'))
        QTest.keyClick(dialog.query, Qt.Key.Key_Return)
        self.assertEqual(dialog.selection, ('command', 'cas'))

    def test_search_distinguishes_transform_and_response_entry_points(self):
        from signallab_pc.tool_search import find_tools

        cases = (
            ('¿Cómo saco la Z inversa con muestras?', ('transform_lab','z'), {'mode': 1}),
            ('Laplace inversa bilateral', ('transform_lab','laplace'), {'interpretation': 1, 'mode': 1}),
            ('respuesta al escalón discreta', ('systems',9), {'domain': 1, 'stimulus': 0}),
            ('Bode de H(s)', ('system_analysis',0), {'domain': 0}),
            ('DFT vs. DTFT', ('fourier',0), {}),
            ('Chirp-Z', ('rf','spectral'), {}),
            ('CZT', ('rf','spectral'), {}),
            ('enventanar h[n]', ('fir_window',0), {}),
        )
        for query, key, settings in cases:
            with self.subTest(query=query):
                hit = find_tools(query)[0]
                self.assertEqual(hit.key, key)
                self.assertEqual(dict(hit.settings), settings)
                self.assertEqual(find_tools(query, area=hit.area)[0], hit)
        self.assertEqual([hit.key for hit in find_tools('Z')], [('transform_lab','z')])
        self.assertFalse(find_tools('Laplace inversa', area='filters'))

    def test_multiple_outputs_share_one_toolbar_with_an_explicit_target(self):
        from signallab_pc.result_action_dock import install
        result=QWidget();layout=QVBoxLayout(result);bars=[];clicked=[]
        for i in range(2):
            bar=ResultActionBar();button=QPushButton('Usar señal en…');button.clicked.connect(lambda checked=False,index=i:clicked.append(index));bar.add_action(button,'reuse');layout.addWidget(bar);bars.append(bar)
        bars[1].setProperty('systemResultActions',True);space=ToolWorkspace(QWidget(),result);self.widgets.append(space);space.resize(1200,700);dock=install(space.results);space.show();self.settle();self.assertTrue(dock.target_row.isVisible());self.assertIs(dock.chosen,bars[1]);dock.target.setCurrentIndex(dock.choices.index(bars[0]));self.settle();self.assertIs(dock.chosen,bars[0]);self.assertEqual(sum(wrapper.isVisible() for _,_,wrapper in dock.entries),1);bars[0].slots['reuse'].click();self.assertEqual(clicked,[0])
    def test_legacy_signal_result_is_ready_for_reuse_without_an_extra_plot(self):
        from signallab_pc.toolbox import ResultView,LocalContext
        from signallab_pc.model import Signal
        class Host(QWidget):
            def publish(self,value,**options):return 'captured-signal'
            def send_signal(self,*args):pass
            def open_cas(self):pass
        host=Host();self.widgets.append(host);layout=QVBoxLayout(host);view=ResultView();layout.addWidget(view);context=LocalContext(host,None,view);value=Signal([1,2]);before=len(view.figure.axes);context._remember_signal(value);self.assertIs(view.result,value);self.assertEqual(view.result_ids,['captured-signal']);self.assertTrue(view.send.isEnabled());self.assertTrue(view.cas_button.isEnabled());self.assertTrue(view.save.isEnabled());self.assertEqual(len(view.figure.axes),before);view.clear_result();self.assertFalse(any(button.isEnabled() for button in (view.send,view.cas_button,view.save)))
    def test_saved_results_keep_selection_and_disable_commands_for_an_empty_filter(self):
        from signallab_pc.results_browser import ResultsBrowser
        from signallab_pc.toolbox import ToolboxWindow
        from signallab_pc.project import Project
        from signallab_pc.model import Signal
        class Host(QWidget):
            refresh_project=ToolboxWindow.refresh_project
            show_record=ToolboxWindow.show_record
            def open_selected_signal(self):pass
            def prepare_selected_reuse(self):pass
            def export_selected(self):pass
            def save_project(self):pass
            def import_project(self):pass
        host=Host();host.project=Project();key=host.project.add(Signal([0,1,0],-1,name='Pulso'));self.widgets.append(host);layout=QVBoxLayout(host);browser=ResultsBrowser(host);layout.addWidget(browser);host.resize(1200,720);host.show();self.settle();self.assertEqual(host.visible_records[0]['id'],key);self.assertTrue(host.cas_selection.isEnabled());self.assertEqual(set(browser.actions.slots),set(ORDER));host.result_search.setText('no existe');self.settle();self.assertFalse(host.cas_selection.isEnabled());self.assertFalse(host.reuse_selection.isEnabled());host.result_search.clear();host.resize(700,620);self.settle();self.assertEqual([browser.workspace.tabs.tabText(i) for i in range(2)],['Resultados','Detalle']);self.assertTrue(host.cas_selection.isEnabled());self.assertEqual(host.visible_records[0]['id'],key)
        output = host.project.add(Signal([0,2,0],-1,name='Pulso escalado'), parents=[key])
        host.refresh_project()
        host.result_search.setText('escalado')
        self.assertEqual(browser.active_record['id'], output)
        browser.detail_tabs.setCurrentIndex(browser.links_index)
        browser.follow_record(key)
        self.assertEqual(browser.active_record['id'], key)
        self.assertEqual(host.result_search.text(), 'escalado')
        self.assertIn('1 vinculado', host.result_count.text())
        browser.follow_back()
        self.assertEqual(browser.active_record['id'], output)
        self.assertEqual(browser.detail_tabs.currentIndex(), browser.links_index)
        self.assertEqual([record['id'] for record in host.visible_records], [output])
    def test_theme_icon_refresh_handles_widgets_with_a_result_actions_attribute(self):
        from PySide6.QtGui import QAction
        from signallab_pc.design import refresh_icons,icon
        parent=QWidget();self.widgets.append(parent);parent.actions=ResultActionBar(parent);button=QPushButton(parent);button.setIcon(icon('signal'));action=QAction(parent);action.setIcon(icon('book'));parent.addAction(action);before=action.icon().cacheKey();refresh_icons(self.app);self.assertFalse(button.icon().isNull());self.assertNotEqual(action.icon().cacheKey(),before)
    def test_export_menu_keeps_original_callbacks_and_tracks_new_result_availability(self):
        from signallab_pc.result_action_dock import install
        from signallab_pc.result_exports import mark_export
        result=QWidget();layout=QVBoxLayout(result);bar=ResultActionBar();layout.addWidget(bar);saved=[];original=QPushButton('Exportar señal');original.clicked.connect(lambda:saved.append('signal'));original.setEnabled(False);bar.add_action(original,'export');table=mark_export(QPushButton('Exportar tabla'));table.clicked.connect(lambda:saved.append('table'));table.setEnabled(False);layout.addWidget(table)
        space=ToolWorkspace(QWidget(),result);self.widgets.append(space);space.resize(1200,700);dock=install(space.results);space.show();self.settle();hub=space.results.result_exports;proxy=bar.slots['export'];self.assertFalse(proxy.isEnabled());original.setEnabled(True);table.setEnabled(True);self.settle();self.assertTrue(proxy.isEnabled());self.assertTrue(original.isHidden());self.assertTrue(table.isHidden());hub.prepare(bar)
        for action in proxy.menu().actions():
            if not action.isSeparator():action.trigger()
        self.assertEqual(saved,['signal','table']);table.show();self.settle();self.assertTrue(table.isHidden());original.setEnabled(False);table.setEnabled(False);self.settle();self.assertFalse(proxy.isEnabled())
    def test_report_exports_follow_available_result_tabs_without_duplicate_formats(self):
        from unittest.mock import patch
        from signallab_pc.result_action_dock import install
        from signallab_pc.report_view import ReportView,report_panel
        result=QWidget();layout=QVBoxLayout(result);bar=ResultActionBar();layout.addWidget(bar);tabs=ActiveTabs();report=ReportView();report.setPlainText('Informe disponible');tabs.addTab(report_panel(report),'Informe');other=QPushButton('otra vista');tabs.addTab(other,'Valores');layout.addWidget(tabs);bar.use_report(report);space=ToolWorkspace(QWidget(),result);self.widgets.append(space);space.resize(1200,700);install(space.results);space.show();self.settle();hub=space.results.result_exports;hub.prepare(bar);actions=[a for a in bar.slots['export'].menu().actions() if not a.isSeparator()];self.assertEqual(len(actions),3);calls=[]
        with patch.object(report,'export_document',side_effect=calls.append):
            for action in actions:action.trigger()
        self.assertEqual(calls,[True,False]);self.assertEqual(self.app.clipboard().text(),'Informe disponible');tabs.setCurrentIndex(1);self.settle();hub.prepare(bar);self.assertEqual(len([a for a in bar.slots['export'].menu().actions() if not a.isSeparator()]),3);tabs.setTabVisible(0,False);self.settle();hub.prepare(bar);self.assertFalse(any(a.isEnabled() for a in bar.slots['export'].menu().actions()))
    def test_replaced_result_commands_cannot_reappear_over_their_replacement(self):
        bar=ResultActionBar();self.widgets.append(bar);old=QPushButton('Usar señal');bar.add_action(old,'reuse');new=QPushButton('Usar tasa en muestreo');bar.replace_action('reuse',new);bar.show();self.settle();old.show();self.settle();self.assertTrue(old.isHidden());self.assertTrue(new.isVisible());self.assertIs(bar.slots['reuse'],new)
    def test_diagram_commands_share_the_figure_launcher_and_original_handler(self):
        from signallab_pc.result_action_dock import install
        result=QWidget();layout=QVBoxLayout(result);bar=ResultActionBar();layout.addWidget(bar);tabs=ActiveTabs();page=QWidget();inside=QVBoxLayout(page);button=QPushButton('Abrir diagrama');button.setProperty('resultGraphAction','Diagrama');button.setEnabled(False);called=[];button.clicked.connect(lambda:called.append(True));inside.addWidget(button);tabs.addTab(page,'Realización');tabs.addTab(QWidget(),'Informe');layout.addWidget(tabs);space=ToolWorkspace(QWidget(),result);self.widgets.append(space);space.resize(1200,700);dock=install(space.results);space.show();self.settle();self.assertTrue(button.isHidden());self.assertFalse(dock.graph.isEnabled());button.setEnabled(True);self.settle();self.assertTrue(dock.graph.isEnabled());tabs.setCurrentIndex(1);self.settle();self.assertEqual(len(dock.graph.available()),1);dock.graph.open_default();self.assertEqual(called,[True]);tabs.setTabVisible(0,False);self.settle();dock.graph.refresh();self.assertFalse(dock.graph.isEnabled())
    def test_contextual_model_destinations_join_the_primary_reuse_menu(self):
        from PySide6.QtWidgets import QMenu
        from signallab_pc.result_action_dock import install
        result=QWidget();layout=QVBoxLayout(result);bar=ResultActionBar();bar.setProperty('systemResultActions',True);reuse=QPushButton('Usar sistema en…');menu=QMenu(reuse);reuse.setMenu(menu)
        def rebuild():menu.clear();menu.addAction('Destino habitual')
        menu.aboutToShow.connect(rebuild);bar.add_action(reuse,'reuse');layout.addWidget(bar);source=QPushButton('Usar modelo');source.setProperty('resultReuseMenu','Modelo de la realización');model=QMenu(source);source.setMenu(model);called=[];model.addAction('Simular',lambda:called.append(True));layout.addWidget(source);space=ToolWorkspace(QWidget(),result);self.widgets.append(space);space.resize(1200,700);install(space.results);space.show();self.settle();self.assertTrue(source.isHidden());menu.aboutToShow.emit();self.assertEqual(menu.actions()[-1].text(),'Modelo de la realización');menu.actions()[-1].menu().actions()[0].trigger();self.assertEqual(called,[True]);menu.aboutToShow.emit();self.assertEqual(len(menu.actions()),3)
    def test_file_and_saved_result_views_keep_distinct_sources_and_matching_controls(self):
        from signallab_pc.toolbox import LocalInput
        from signallab_pc.model import Signal
        field=LocalInput('Entrada');self.widgets.append(field);field.show();file=Signal([1,2],name='Archivo');saved=Signal([7,8],name='Resultado');field.set_source(file);field.entry_modes.select(3);self.settle();self.assertIsNone(field.loaded);self.assertNotIn('MATLAB',field.file_note.text());load=next(b for b in field.findChildren(QPushButton) if b.text()=='Elegir archivo…');self.assertTrue(load.isHidden())
        with self.assertRaisesRegex(ValueError,'Resultados'):field.read()
        field.set_source(saved,'saved-id');field.entry_modes.select(2);self.settle();self.assertIs(field.loaded,file);self.assertFalse(load.isHidden());field.entry_modes.select(3);self.assertIs(field.loaded,saved);self.assertEqual(field.loaded_reference_id,'saved-id');field.clear_source();field.entry_modes.select(2);self.assertIs(field.loaded,file)
    def test_swapping_drafts_keeps_both_external_sources_and_empty_source_views(self):
        from signallab_pc.toolbox import LocalInput
        from signallab_pc.model import Signal
        from signallab_pc.input_drafts import swap
        from signallab_pc.workflow_inputs import copy_local_input
        first=LocalInput('x');second=LocalInput('w');self.widgets.extend((first,second));a=Signal([1]);b=Signal([2]);c=Signal([3]);first.set_source(a);first.set_source(b,'result-b');second.set_source(c);second.entry_modes.select(0);swap(first,second);first.entry_modes.select(2);self.assertEqual(first.read().values[0],3);first.entry_modes.select(3);self.assertIsNone(first.loaded);second.entry_modes.select(3);self.assertEqual(second.loaded_reference_id,'result-b');second.entry_modes.select(2);self.assertEqual(second.read().values[0],1);copy_local_input(first,second);self.assertEqual(second.entry_modes.view,3);self.assertIsNone(second.loaded)
    def test_live_band_hints_do_not_select_partial_expressions_but_calculation_still_validates(self):
        from signallab_pc.band_edges import BandEdgesEditor
        editor=BandEdgesEditor();self.widgets.append(editor);editor.show();field=editor.edits[0];field.setFocus();field.selectAll();QTest.keyClicks(field,'0.2*pi');self.settle();self.assertEqual(field.text(),'0.2*pi');self.assertFalse(field.property('inputError'));field.setText('incompleto');self.assertFalse(field.property('inputError'))
        with self.assertRaises(ValueError):editor.frequencies()
        self.assertTrue(field.property('inputError'));self.assertTrue(field.hasSelectedText())
    def test_coefficient_order_is_visible_for_both_domains_without_parsing_the_values(self):
        from signallab_pc.coefficient_editor import CoefficientEditor
        editor=CoefficientEditor('pi, 0, 10^(-3)');self.widgets.append(editor);self.assertIn('s², s, 1',editor.order_note.text());editor.set_domain(True);self.assertIn('1, z⁻¹, z⁻²',editor.order_note.text());self.assertEqual(editor.text(),'pi, 0, 10^(-3)')
    def test_resize_keeps_the_focused_surface_and_splitter_proportions(self):
        from PySide6.QtWidgets import QLineEdit
        inputs=QWidget();left=QVBoxLayout(inputs);entry=QLineEdit('dato');left.addWidget(entry);result=QWidget();right=QVBoxLayout(result);output=QLineEdit('salida');right.addWidget(output);space=ToolWorkspace(inputs,result);self.widgets.append(space);space.resize(1200,700);space.show();space.activateWindow();self.settle();space.split.moveSplitter(450,1);before=space.split.sizes();space.show_results();entry.setFocus();space.resize(700,600);self.settle();self.assertEqual(space.tabs.currentIndex(),0);self.assertIs(self.app.focusWidget(),entry);space.resize(1200,700);self.settle();after=space.split.sizes();self.assertAlmostEqual(after[0]/sum(after),before[0]/sum(before),places=2);output.setFocus();space.resize(700,600);self.settle();self.assertEqual(space.tabs.currentIndex(),1);self.assertIs(self.app.focusWidget(),output)
    def test_result_freshness_stays_with_the_output_and_keeps_its_input_tracking(self):
        from PySide6.QtWidgets import QLineEdit,QFormLayout,QHBoxLayout
        from signallab_pc.result_state import ResultState
        from signallab_pc.tool_workspace import install
        page=QWidget();self.widgets.append(page);root=QHBoxLayout(page);inputs=QWidget();form=QFormLayout(inputs);field=QLineEdit('1');button=QPushButton('Calcular');state=ResultState([field],button);form.addRow(state);form.addRow('Entrada',field);form.addRow(button);output=QWidget();QVBoxLayout(output);root.addWidget(inputs);root.addWidget(output);space=install(page);self.assertIs(state.parentWidget(),space.results);self.assertTrue(state.isHidden());state.accept(state.snapshot());self.assertFalse(state.isHidden());field.setText('2');self.assertTrue(state.property('resultStale'));self.assertEqual(button.text(),'Recalcular');state.accept(state.snapshot());self.assertFalse(state.property('resultStale'));self.assertEqual(button.text(),'Calcular')
    def test_desktop_shortcuts_route_to_the_active_workspace_and_leave_dialogs_alone(self):
        from PySide6.QtWidgets import QMainWindow,QLineEdit,QTabBar,QStackedWidget,QDialog,QMenu
        from PySide6.QtCore import Qt
        from signallab_pc.desktop_keys import DesktopKeys
        from signallab_pc.result_action_dock import install
        class Host(QMainWindow):
            def calculate_active(self):self.calls.append('calculate')
            def close_document(self,index):self.calls.append('close');self.documents.removeTab(index)
        host=Host();host.calls=[];self.widgets.append(host);root=QWidget();layout=QVBoxLayout(root);host.setCentralWidget(root);host.documents=QTabBar();host.documents.addTab('Primero');host.documents.addTab('Segundo');layout.addWidget(host.documents);host.stack=QStackedWidget();layout.addWidget(host.stack);page=QWidget();body=QVBoxLayout(page);inputs=QWidget();left=QVBoxLayout(inputs);entry=QLineEdit('entrada');left.addWidget(entry);result=QWidget();right=QVBoxLayout(result);bar=ResultActionBar();graph=QPushButton('Abrir gráfico');graph.clicked.connect(lambda:host.calls.append('graph'));bar.add_action(graph,'graph');export=QPushButton('Exportar datos');export.clicked.connect(lambda:host.calls.append('export'));bar.add_action(export,'export');right.addWidget(bar);output=QLineEdit('resultado');right.addWidget(output);page.workspace=ToolWorkspace(inputs,result);body.addWidget(page.workspace);host.stack.addWidget(page);install(page.workspace.results);keys=DesktopKeys(host);host.resize(1200,760);host.show();host.activateWindow();entry.setFocus();self.settle()
        QTest.keyClick(entry,Qt.Key.Key_Return,Qt.KeyboardModifier.ControlModifier);QTest.keyClick(entry,Qt.Key.Key_Enter,Qt.KeyboardModifier.ControlModifier);self.assertEqual(host.calls,['calculate','calculate']);output.setFocus();QTest.keyClick(output,Qt.Key.Key_1,Qt.KeyboardModifier.AltModifier);self.settle();self.assertIs(self.app.focusWidget(),entry);QTest.keyClick(entry,Qt.Key.Key_2,Qt.KeyboardModifier.AltModifier);self.settle();self.assertIs(self.app.focusWidget(),output);QTest.keyClick(output,Qt.Key.Key_G,Qt.KeyboardModifier.AltModifier);self.assertEqual(host.calls[-1],'graph');QTest.keyClick(graph,Qt.Key.Key_E,Qt.KeyboardModifier.AltModifier);self.settle();menu=bar.slots['export'].menu();self.assertIs(self.app.activePopupWidget(),menu);next(action for action in menu.actions() if not action.isSeparator()).trigger();menu.hide();self.assertEqual(host.calls[-1],'export');QTest.keyClick(graph,Qt.Key.Key_Tab,Qt.KeyboardModifier.ControlModifier);self.assertEqual(host.documents.currentIndex(),1);QTest.keyClick(graph,Qt.Key.Key_W,Qt.KeyboardModifier.ControlModifier);self.assertEqual(host.documents.count(),1)
        from signallab_pc.plot_actions import PlotLauncher
        launcher=PlotLauncher(bar);diagram=QPushButton('Diagrama',result);diagram.clicked.connect(lambda:host.calls.append('diagram'));launcher.register(diagram,[],'Diagrama');bar.replace_action('graph',launcher);self.settle();QTest.keyClick(output,Qt.Key.Key_G,Qt.KeyboardModifier.AltModifier);self.assertEqual(host.calls[-1],'diagram')
        dialog=QDialog(host);self.widgets.append(dialog);dialog.show();dialog.activateWindow();self.settle();before=list(host.calls);keys.commands['calculate'].trigger();self.assertEqual(host.calls,before)
        from PySide6.QtCore import QCoreApplication,QEvent
        host.stack.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);self.assertIsNone(keys.active_page());keys.remember_focus(None,dialog)
    def test_theme_change_updates_existing_axes_and_legends_without_changing_data_or_view(self):
        import numpy as np
        from numpy.testing import assert_array_equal
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.colors import to_hex
        from signallab_pc.appearance import apply
        from signallab_pc import theme_presets
        from signallab_pc.theme_tokens import COLORS as C
        old=theme_presets.CURRENT;host=QWidget();self.widgets.append(host);layout=QVBoxLayout(host);figure=Figure(facecolor=C['report']);canvas=FigureCanvasQTAgg(figure);layout.addWidget(canvas);axis=figure.subplots();axis.set_facecolor(C['panel']);axis.set_xlabel('ω',color=C['text']);axis.set_ylabel('|H|',color=C['text']);line=axis.plot([0,1,2],[0,1,0],color=C['blue'],label='Curva')[0];axis.scatter([1],[1],color=C['green'],label='Muestra');legend=axis.legend(facecolor=C['report'],edgecolor=C['border']);figure.legend([line],['Curva']);axis.set_xlim(.2,1.8);limits=axis.get_xlim();values=line.get_ydata().copy();canvas.draw();host.hide()
        try:
            apply(host,'light',persist=False);self.assertEqual(to_hex(axis.get_facecolor()),C['panel']);self.assertEqual(to_hex(figure.get_facecolor()),C['report']);self.assertEqual(to_hex(axis.xaxis.label.get_color()),C['text']);self.assertEqual(to_hex(legend.legend_handles[1].get_facecolors()[0]),C['green']);self.assertEqual(to_hex(figure.legends[0].legend_handles[0].get_color()),C['blue']);self.assertEqual(axis.get_xlim(),limits);assert_array_equal(line.get_ydata(),values);self.assertFalse(host.isVisible())
        finally:apply(host,old,persist=False)
    def test_transparent_photo_keeps_reading_surfaces_and_restores_normal_viewports(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QLabel
        from signallab_pc import wallpaper,theme_presets
        from signallab_pc.theme_tokens import COLORS as C
        host=QWidget();self.widgets.append(host);layout=QVBoxLayout(host);label=QLabel('Datos de entrada');layout.addWidget(label);area=QScrollArea();area.setWidget(QWidget());layout.addWidget(area);before=area.viewport().autoFillBackground();config=dict(photo='local-photo.png',opacity=100,surface_opacity=0)
        with patch.object(theme_presets,'CURRENT','custom'),patch.object(theme_presets,'CUSTOM',config):
            wallpaper.refresh(host)
            self.assertTrue(label.property('photoReading'))
            self.assertEqual(wallpaper.panel_color(C['panel'],0).alpha(),0)
            opacity = wallpaper.reading_opacity(config)
            self.assertTrue(0 < opacity < 100)
            self.assertIn('photoReading',wallpaper.stylesheet())
            self.assertFalse(area.viewport().autoFillBackground())
        wallpaper.refresh(host);self.assertFalse(label.property('photoReading'));self.assertEqual(area.viewport().autoFillBackground(),before)


if __name__=='__main__':unittest.main()
