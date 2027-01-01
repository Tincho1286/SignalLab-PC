"""Change plot representations from actual detached figures."""
import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QSignalBlocker
from PySide6.QtWidgets import QComboBox, QLabel, QWidget

from signallab_pc.figure_representation import RepresentationButton, register_choices
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.plot_view import FigureWindow, enlarge_plot
from signallab_pc.workspaces import ROUTES
from test_desktop_session import DesktopSessionFixture


class FigureRepresentationContracts(DesktopSessionFixture):
    def test_figure_discloses_reduction_and_restores_full_resolution_on_zoom(self):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure
        from signallab_pc.signal_plot import plot_samples

        parent = QWidget()
        self.addCleanup(parent.deleteLater)
        canvas = FigureCanvasQTAgg(Figure())
        figure = FigureWindow(parent, canvas, 'Registro')
        self.addCleanup(figure.close)
        axis = canvas.figure.add_subplot()
        source = np.arange(100000, dtype=float)
        line, = plot_samples(axis, source, np.sin(source))
        figure.show()
        canvas.draw()
        self.assertFalse(figure.render_notice.isHidden())
        self.assertEqual(len(line._signallab_probe_curve[0]), len(source))
        axis.set_xlim(0, 20)
        canvas.draw()
        self.assertTrue(figure.render_notice.isHidden())

    def test_late_registration_ignores_separators_duplicates_and_deleted_controls(self):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
        from matplotlib.figure import Figure
        from signallab_pc.plot_view import install_enlarge
        parent = QWidget()
        self.addCleanup(parent.deleteLater)
        canvas = FigureCanvasQTAgg(Figure())
        toolbar = NavigationToolbar2QT(canvas,parent)
        from PySide6.QtWidgets import QVBoxLayout
        layout = QVBoxLayout(parent)
        layout.addWidget(toolbar)
        layout.addWidget(canvas)
        install_enlarge(toolbar,standalone=True)
        window = self.figure(canvas,parent)
        self.addCleanup(window.close)
        selector = QComboBox()
        selector.addItem('Original')
        selector.insertSeparator(1)
        register_choices(canvas,('Registro',selector),menu_only=True)
        self.assertTrue(window.representation.isHidden())
        selector.addItem('Filtrado')
        self.app.processEvents()
        self.assertEqual(tuple(self.choices(window)),('Original','Filtrado'))
        register_choices(canvas,('Registro',selector),menu_only=True)
        self.assertEqual(len(canvas._signallab_representation_choices),1)
        self.choices(window)['Filtrado'].trigger()
        self.assertEqual(selector.currentIndex(),2)
        selector.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        register_choices(canvas,('Registro',selector),menu_only=True)
        self.assertTrue(window.representation.isHidden())
        self.assertFalse(canvas._signallab_representation_choices)

    def test_retired_selector_cannot_change_a_replacement_or_break_the_menu(self):
        parent = QWidget()
        self.addCleanup(parent.deleteLater)
        canvas = QWidget(parent)
        combo = QComboBox(parent)
        combo.addItems(['Real', 'Imaginaria'])
        register_choices(canvas, ('Componentes', combo), menu_only=True)
        button = RepresentationButton(canvas, parent)
        button.rebuild()
        old = button.menu().actions()[1]
        combo.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.assertTrue(button.isHidden())
        replacement = QComboBox(parent)
        replacement.addItems(['Módulo', 'Fase'])
        button.bind([('Componentes', replacement, True)])
        old.trigger()
        self.assertEqual(replacement.currentIndex(), 0)
        button.rebuild()
        self.assertEqual([a.text() for a in button.menu().actions()], ['Módulo', 'Fase'])
        button.menu().actions()[1].trigger()
        self.assertEqual(replacement.currentText(), 'Fase')

    def test_compact_header_keeps_plot_height_and_full_accessible_title(self):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure
        parent = QWidget()
        self.addCleanup(parent.deleteLater)
        canvas = FigureCanvasQTAgg(Figure())
        combo = QComboBox(parent)
        combo.addItems(['Módulo y fase', 'Parte real e imaginaria'])
        register_choices(canvas, ('Componentes', combo), menu_only=True)
        figure = FigureWindow(parent, canvas, 'Analizar un sistema · Respuesta al impulso · SignalLab')
        self.addCleanup(figure.hide)
        title = 'Respuesta en frecuencia del sistema en lazo cerrado'
        figure.set_figure_choices([(('one',), title, True), (('two',), 'Otra figura', False)], lambda *_: None)
        figure.show()
        for style in ('', 'QToolButton { padding: 5px 9px; font-size: 16px; }'):
            figure.setStyleSheet(style)
            heights = []
            for width in (683, 549, 550, 390, 960):
                figure.resize(width, 360)
                for _ in range(4):
                    self.app.processEvents()
                heights.append(figure.viewport_area.height())
                self.assertEqual(figure.heading.accessibleName(), title)
                self.assertEqual(figure.heading.toolTip(), title)
                self.assertGreater(figure.heading.width(), 0)
                self.assertTrue(figure.representation.isVisible())
                previous = figure.heading.geometry()
                for button in (figure.alternatives, figure.representation, figure.controls_action, figure.focus_action):
                    if button.isVisible():
                        self.assertGreater(button.x(), previous.right())
                        self.assertGreaterEqual(button.width(), button.sizeHint().width())
                        self.assertTrue(button.parentWidget().rect().contains(button.geometry()))
                        previous = button.geometry()
            self.assertLess(max(heights) - min(heights), 10)

    def figure(self, canvas, owner):
        figure = enlarge_plot(canvas, owner)
        self.app.processEvents()
        self.assertTrue(figure.isVisible())
        return figure

    def choices(self, figure, label=None):
        button = figure.representation
        self.assertTrue(button.isVisible())
        button.rebuild()
        menu = button.menu()
        if label is not None:
            menu = next(action.menu() for action in menu.actions() if action.text()==label)
        return {action.text(): action for action in menu.actions()}

    def test_all_five_dft_outputs_and_component_modes_share_the_figure(self):
        window = self.window()
        route = ROUTES['basic','dft']
        window.open_tool(route)
        page = window.pages[route]
        source = Signal([1, 3, 2j, -2, 4, -1], -2)
        page.first.set_source(source, window.publish(source))
        page.dft_overlay.setChecked(True)
        page.dft_points.setText('25')
        window.calculate_active()
        self.wait_for_calculation(window)
        view = page.basic_result
        page.workspace.results.graph_launcher.open_default()
        figure = view.canvas._signallab_window
        self.assertTrue(figure.isVisible())
        outputs = ('DFT y DTFT','Sólo bins de la DFT','Señal observada','Ventana de análisis','DFT de la ventana')
        before = window.project.headers()
        for label in outputs:
            with self.subTest(output=label):
                choices = self.choices(figure,'Resultado del análisis DFT')
                self.assertEqual(tuple(choices),outputs)
                choices[label].trigger()
                self.assertEqual(page.dft_study.output.currentText(),label)
                self.assertTrue(figure.isVisible())
                self.assertTrue(self.choices(figure,'Resultado del análisis DFT')[label].isChecked())
        self.choices(figure,'Eje horizontal')['Índice k centrado'].trigger()
        self.assertIn('k',view.figure.axes[-1].get_xlabel())
        self.choices(figure,'Componentes')['Parte real e imaginaria'].trigger()
        self.assertEqual(view.figure.axes[0].get_ylabel(),'Parte real')
        self.assertEqual(view.plot_mode.currentIndex(),1)
        self.assertEqual(window.project.headers(),before)

    def test_fourier_components_redraw_with_report_active_and_at_compact_width(self):
        window=self.window()
        route=ROUTES['fourier',0]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        page.context.source.set_source(Signal([1,2j,3],-2))
        panel.nw.setText('25')
        window.calculate_active()
        self.wait_for_calculation(window)
        page.workspace.results.graph_launcher.open_default()
        figure=panel.canvas._signallab_window
        figure.resize(390,370)
        self.app.processEvents()
        expected=('Módulo y fase','Parte real e imaginaria','Análisis ampliado: dB y retardo')
        self.assertEqual(tuple(self.choices(figure)),expected)
        from signallab_pc.plot_scale import set_vertical_range
        set_vertical_range(panel.figure.axes[0], 'manual', (.1, 10.))
        self.choices(figure)[expected[2]].trigger()
        self.assertEqual(len(panel.figure.axes),4)
        self.assertEqual(panel.plot_mode.currentIndex(),2)
        self.assertEqual(panel.figure.axes[0].get_ylim(), (.1, 10.))
        np.testing.assert_allclose(panel.figure.axes[1].get_ylim(), (-20., 20.))
        set_vertical_range(panel.figure.axes[1], 'manual', (-40., 0.))
        self.choices(figure)[expected[0]].trigger()
        np.testing.assert_allclose(panel.figure.axes[0].get_ylim(), (.01, 1.))
        panel.plot_mode.setCurrentIndex(1)
        self.assertTrue(self.choices(figure)[expected[1]].isChecked())
        self.assertEqual(panel.figure.axes[0].get_ylabel(),'Parte real')
        figure.hide()
        self.assertIs(self.figure(panel.canvas,page),figure)
        self.assertTrue(self.choices(figure)[expected[1]].isChecked())

    def test_selected_record_and_plotted_values_follow_the_open_figure(self):
        import numpy as np
        window = self.window()
        window.show()
        for key, group, selection in (
            (('basic','measures'), 'Medida del registro', 'Componente continua (media)'),
            (('sampling',3), 'Reconstrucción', 'ZOH · x'),
            (('converter',0), 'Salida del convertidor', 'Códigos ADC'),
        ):
            with self.subTest(key=key):
                route = ROUTES[key]
                window.open_tool(route)
                page = window.pages[route]
                panel = page.panel
                window.calculate_active()
                self.wait_for_calculation(window)
                self.warning.assert_not_called()
                view = panel.view
                selector = panel._output if key[0]=='converter' else panel.choice
                before = tuple(view.result_ids)
                figure = self.figure(view.canvas,page)
                layout = view.figure.get_layout_engine()
                self.choices(figure,group)[selection].trigger()
                self.app.processEvents()
                self.assertTrue(figure.isVisible())
                self.assertEqual(selector.currentText(), selection)
                self.assertNotEqual(tuple(view.result_ids), before)
                self.assertEqual(len(view.result_ids), 1)
                record = window.project.get(view.result_ids[0])
                np.testing.assert_array_equal(view.displayed_signals()[0].values, record.values)
                self.assertTrue(view.figure.axes)
                self.assertIs(type(view.figure.get_layout_engine()),type(layout))
                selector.setCurrentIndex(0)
                self.assertEqual(tuple(view.result_ids), before)
                self.assertTrue(self.choices(figure,group)[selector.currentText()].isChecked())
                figure.close()

    def test_filter_response_modes_select_the_expected_axes(self):
        window=self.window()
        route=ROUTES['course_tools','fir']
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        window.calculate_active()
        self.wait_for_calculation(window)
        figure=self.figure(panel.view.canvas,page)
        modes=('Módulo, fase y retardo','Módulo (dB)','Retardo de grupo','Módulo |H| · amplitud')
        for label, axes, ylabel in zip(modes, (3,1,1,1), ('dB','dB','Retardo','|H|'),strict=True):
            with self.subTest(mode=label):
                button=figure.representation
                button.rebuild()
                group='Respuesta del sistema' if button.menu().actions()[0].menu() is not None else None
                choices=self.choices(figure,group)
                self.assertEqual(tuple(choices),modes)
                choices[label].trigger()
                self.assertEqual(panel.system_view.currentText(),label)
                self.assertEqual(len(panel.view.figure.axes),axes)
                self.assertIn(ylabel,panel.view.figure.axes[0].get_ylabel())

    def test_five_statistical_diagnostics_come_from_the_current_result(self):
        window=self.window()
        route=ROUTES['random','statistics']
        source=Signal([1,1,2,3,100])
        window.send_signal(source,window.publish(source),route)
        page=window.pages[route]
        panel=page.panel
        panel.diagnostics.setChecked(True)
        panel.reference_normal.setChecked(True)
        window.calculate_active()
        self.wait_for_calculation(window)
        figure=self.figure(panel.canvas,page)
        labels=('Histograma','CDF empírica','CCDF empírica','Diagrama de caja','Gráfico Q–Q')
        self.assertEqual(tuple(self.choices(figure)),labels)
        for label in labels:
            self.choices(figure)[label].trigger()
            self.assertEqual(panel.plot_kind.currentText(),label)
        self.assertEqual(len(panel.figure.axes[0].collections[0].get_offsets()),5)
        panel.diagnostics.setChecked(False)
        panel.reference_normal.setChecked(False)
        window.calculate_active()
        self.wait_for_calculation(window)
        self.app.processEvents()
        self.assertTrue(figure.representation.isHidden())

    def test_spectrogram_window_exposes_its_five_series_from_the_figure(self):
        from signallab_pc.dsp_extensions import time_frequency

        window=self.window()
        route=ROUTES['dsp_extensions','stft']
        window.open_tool(route)
        page=window.pages[route]
        explorer=page.panel.explorer
        explorer.show()
        data=time_frequency(Signal([1,0,2,-1,3,5,2,0]), 4, 2, 8, 'hann')
        explorer.set_data(data,[])
        map_figure=self.figure(explorer.canvas,page)
        self.choices(map_figure,'Escala del mapa')['Amplitud lineal'].trigger()
        self.assertIn('Amplitud lineal',explorer.axis.get_title())
        self.assertTrue(explorer.scale.isHidden())
        self.assertFalse(map_figure.options.findChildren(QComboBox))
        explorer.tabs.setCurrentIndex(explorer.tabs.count()-1)
        view=explorer.frame_view
        view.prepare_plot()
        figure=self.figure(view.canvas,page)
        labels=('Espectro de la ventana','Tramo de entrada','Ventana aplicada',
                'Tramo enventanado','Densidad bilateral de la ventana')
        self.assertEqual(tuple(self.choices(figure,'Vista de la ventana')),labels)
        for index,label in enumerate(labels):
            with self.subTest(mode=label):
                self.choices(figure,'Vista de la ventana')[label].trigger()
                self.assertEqual(explorer.part.currentIndex(),index)
                self.assertEqual(view.result.domain,'frequency' if index in (0,4) else 'discrete')

    def test_sdr_record_switches_between_captures_without_restarting_the_receiver(self):
        window = self.window()
        window.show()
        route = ROUTES['sdr_capture',0]
        window.open_tool(route)
        page = window.pages[route]
        panel = page.panel
        ids = []
        for name, values in [('Primero',[1,2,3]),('Segundo',[3,4,5])]:
            key = window.publish(Signal(values,name=name))
            ids.append(key)
            panel.segments.addItem(name,key)
        panel.tabs.setCurrentIndex(panel.record_index)
        figure = self.figure(panel.record.plot_canvas(),page)
        self.choices(figure,'Segmento de recepción')['Segundo'].trigger()
        self.assertEqual(panel.record.result_ids,[ids[1]])
        self.assertEqual(panel.record.displayed_signals()[0].values.tolist(),[3,4,5])
        self.assertEqual(panel.segments.currentData(),ids[1])
        figure.close()

    def test_sdr_keeps_all_six_modes_in_representation(self):
        from signallab_pc.plot_view import install_enlarge
        from signallab_pc.sdr_view import SdrView

        view=SdrView()
        self.addCleanup(view.deleteLater)
        install_enlarge(view.toolbar,standalone=True,defer_empty=True)
        figure=self.figure(view.canvas,view)
        self.assertTrue(view.mode.isHidden())
        self.assertFalse(figure.options.isAncestorOf(view.mode))
        self.assertTrue(figure.options.isAncestorOf(view.vertical_mode))
        labels=('Espectro y waterfall','Espectro FFT','Densidad promedio','Waterfall','I/Q en el tiempo','Constelación I/Q')
        for index,label in enumerate(labels):
            with self.subTest(mode=label):
                figure.representation.rebuild()
                root = figure.representation.menu()
                group = 'Vista' if root.actions()[0].menu() else None
                lookup = self.choices(figure,group)
                self.assertEqual(tuple(lookup),labels)
                lookup[label].trigger()
                self.assertEqual(view.mode.currentIndex(),index)
        self.assertFalse(view.frequency.isEnabled())

    def test_root_analysis_keeps_a_single_line_label_and_reuses_the_same_choice(self):
        window=self.window()
        window.resize(800,600)
        window.show()
        system=Transfer([1,0],[1,-.5])
        window.open_root_analysis(system,window.publish(system))
        self.wait_for_calculation(window)
        page=window.pages[ROUTES['system_analysis',0]]
        view=page.panel.roots_view
        label=next(label for label in view.findChildren(QLabel) if label.buddy() is view.coordinates)
        self.assertFalse(label.wordWrap())
        self.assertGreaterEqual(label.width(),label.fontMetrics().horizontalAdvance(label.text()))
        controls=view.coordinates.parentWidget()
        compact=max(label.sizeHint().width(),view.coordinates.sizeHint().width())+12
        self.assertLessEqual(controls.minimumSizeHint().width(),compact)
        self.assertGreater(controls.heightForWidth(compact),controls.heightForWidth(compact*2))
        figure=self.figure(view.canvas,page)
        self.assertFalse(figure.isAncestorOf(view.coordinates))
        choices=self.choices(figure)
        choices['Polares · ángulo y módulo'].trigger()
        self.assertEqual(view.figure.axes[0].name,'polar')
        self.assertEqual(view.coordinates.currentIndex(),1)

    def test_lti_uses_one_menu_and_only_shows_magnitude_scale_for_polar_components(self):
        window=self.window()
        route=ROUTES['system_analysis',0]
        window.open_tool(route)
        page=window.pages[route]
        panel=page.panel
        panel.count.setText('31')
        window.calculate_active()
        self.wait_for_calculation(window)
        figure=self.figure(panel.canvas,page)
        from signallab_pc.plot_scale import set_vertical_range
        magnitude, phase, delay = panel.figure.axes
        set_vertical_range(magnitude, 'manual', (.01, 2.))
        set_vertical_range(phase, 'manual', (-1., 1.))
        set_vertical_range(delay, 'manual', (-.2, .5))
        self.choices(figure,'Escala del módulo')['Módulo en dB'].trigger()
        self.assertIn('dB',panel.figure.axes[0].get_ylabel())
        np.testing.assert_allclose(panel.figure.axes[0].get_ylim(), [-40.,20*np.log10(2.)])
        self.assertEqual(panel.figure.axes[1].get_ylim(),(-1.,1.))
        self.assertEqual(panel.figure.axes[2].get_ylim(),(-.2,.5))
        self.choices(figure,'Componentes')['Parte real e imaginaria'].trigger()
        self.assertEqual(panel.figure.axes[0].get_ylabel(),'Parte real')
        self.assertNotEqual(panel.figure.axes[0].get_ylim(),(-40.,20*np.log10(2.)))
        self.assertEqual(tuple(self.choices(figure)),('Módulo y ángulo','Parte real e imaginaria'))
        self.choices(figure)['Módulo y ángulo'].trigger()
        self.assertTrue(self.choices(figure,'Escala del módulo')['Módulo en dB'].isChecked())
        self.choices(figure,'Escala del módulo')['Módulo lineal'].trigger()
        self.assertEqual(panel.figure.axes[0].get_ylim(),(.01,2.))
        set_vertical_range(panel.figure.axes[0], 'auto')
        self.choices(figure,'Escala del módulo')['Módulo en dB'].trigger()
        self.assertTrue(panel.figure.axes[0].get_autoscaley_on())
        self.assertTrue(panel.magnitude_scale.isHidden())
        self.assertTrue(panel.response_components.isHidden())

    def test_result_rebuilds_do_not_select_removed_or_disabled_entries(self):
        parent=QWidget()
        self.addCleanup(parent.deleteLater)
        control=QComboBox(parent)
        control.addItems(['Primera','Segunda','Tercera'])
        control.model().item(2).setEnabled(False)
        canvas=QWidget(parent)
        register_choices(canvas,('Vista',control))
        menu=RepresentationButton(canvas,parent)
        menu.rebuild()
        first,stale,disabled=menu.menu().actions()
        self.assertTrue(first.isChecked())
        self.assertFalse(disabled.isEnabled())
        with QSignalBlocker(control):
            control.clear()
            control.addItems(['Nueva A','Nueva B'])
        stale.trigger()
        self.assertEqual(control.currentIndex(),0)
        menu.rebuild()
        action=menu.menu().actions()[-1]
        action.trigger()
        self.assertEqual(control.currentText(),'Nueva B')
        control.hide()
        self.app.processEvents()
        self.assertTrue(menu.isHidden())
