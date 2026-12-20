"""Show observation, DFT resolution and comparison in the same calculation."""

from math import pi

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QGroupBox, QLabel, QLineEdit, QPushButton

from .dft_study import analyze, observation_dimensions, publish
from .fourier_phase import DFT_REFERENCES, dft_reference
from .form_options import AdvancedOptions, automatic_entry
from .input_grid import entry_count
from .numeric_input import integer_field, real_field
from .validation import invalid, passive_fields
from .wrapping_row import WrappingRow


WINDOWS = (
    ('Rectangular', 'boxcar'), ('Hann', 'hann'), ('Hamming', 'hamming'), ('Blackman', 'blackman'),
    ('Bartlett', 'bartlett'), ('Kaiser', 'kaiser'),
)


class DFTStudyPanel(QGroupBox):
    def __init__(self, page, source):
        super().__init__('Observación y resolución', page)
        self.page = page
        self.source = source
        form = QFormLayout(self)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        fields = {}

        def add(name, label, widget):
            form.addRow(label, widget)
            widget.setAccessibleName(label)
            fields[name] = widget
            setattr(page, 'dft_' + name, widget)
            return widget

        self.observed = add('observed', 'Muestras observadas L', QLineEdit())
        self.observed.setPlaceholderText('Automática')
        self.observed.setToolTip('Cantidad de muestras iniciales a observar. Con L automático, N puede recortar el registro.')
        self.length = add('length', 'Longitud de la DFT N (puntos)', QLineEdit())
        self.length.setPlaceholderText('Igual a L')
        self.length.setToolTip('Un N mayor que L agrega ceros y acerca los bins.')
        self.window_choice = add('window', 'Ventana de análisis', QComboBox())
        for name, value in WINDOWS:
            self.window_choice.addItem(name, value)
        self.beta = add('beta', 'β de Kaiser', automatic_entry('se usa β = 5.'))
        self.phase = add('phase_reference', 'Referencia de fase', QComboBox())
        for value, name in DFT_REFERENCES.items():
            self.phase.addItem(name, value)
        self.overlay = QCheckBox('Superponer DTFT')
        self.overlay.setProperty('calculationInput', True)
        form.addRow(self.overlay)
        page.dft_overlay = fields['overlay'] = self.overlay
        self.points = add('points', 'Evaluaciones de la DTFT', automatic_entry('se evalúa la DTFT en 2049 frecuencias.'))
        self.spacing = QLabel()
        self.spacing.setObjectName('muted')
        self.spacing.setWordWrap(True)
        form.addRow(self.spacing)
        self.advanced = AdvancedOptions(form, (self.beta, self.phase, self.points))
        self.fields = tuple(fields.values())
        self.window_choice.currentIndexChanged.connect(self.refresh)
        self.overlay.toggled.connect(self.refresh)
        self.observed.textChanged.connect(self.refresh)
        self.length.textChanged.connect(self.refresh)
        source.input_grid.timer.timeout.connect(self.refresh)
        source.sourceChanged.connect(self.refresh)
        source.mode.currentIndexChanged.connect(self.refresh)
        self.refresh()
        self.reference = None
        self.analysis = None

    @passive_fields()
    def refresh(self, *_):
        kaiser = self.window_choice.currentData() == 'kaiser'
        for field, visible in ((self.beta, kaiser), (self.points, self.overlay.isChecked())):
            self.advanced.set_relevant(field, visible)
        try:
            observed = integer_field(self.observed, minimum=1) if self.observed.text().strip() else None
            size = integer_field(self.length, minimum=1) if self.length.text().strip() else None
            available=entry_count(self.source)
            loaded = self.source.loaded if self.source.mode.currentIndex() == 2 else None
            outcome=None
            if available is not None:
                count,size=observation_dimensions(available,observed,size)
                outcome=f'Se observan {count} de {available} muestras · N = {size}'
                if size>count:
                    outcome+=f' · {size-count} ceros al final'
                elif count<available:
                    outcome+=' · sólo el inicio del registro'
            elif size is None:
                size=observed
            spacing = f'{2*pi/size:.6g} rad/muestra' if size else '2π/N rad/muestra'
            from .system_clock import spectrum_clock
            rate = spectrum_clock(loaded)['input_clock'].get('sample_rate_hz') if loaded is not None else None
            if rate and size:
                spacing += f' · {rate/size:.6g} Hz'
        except (ValueError, OverflowError) as exc:
            self.spacing.setText(str(exc).split(' Detalle:',1)[0])
            return
        self.spacing.setText('\n'.join(filter(None,(outcome,'Separación entre bins · '+spacing,
                             'La duración observada y la ventana determinan qué tonos se pueden separar.'))))

    def attach_result(self, view):
        self.view = view
        row = WrappingRow()
        label = QLabel('Ver')
        self.output = QComboBox()
        self.output.setAccessibleName('Resultado del análisis DFT')
        from .figure_representation import register_choices
        register_choices(view.canvas, ('Resultado del análisis DFT', self.output))
        label.setBuddy(self.output)
        pin = QPushButton('Fijar DFT de referencia')
        adjust = QPushButton('Ajustar resolución')
        adjust.clicked.connect(self.show_resolution)
        self.remove = QPushButton('Quitar referencia')
        self.remove.setEnabled(False)
        for widget in (label, self.output, adjust, pin, self.remove):
            row.flow.addWidget(widget)
        self.result_choices = row
        view.layout().insertWidget(1, row)
        row.hide()
        self.output.currentIndexChanged.connect(self.show_selected)
        pin.clicked.connect(self.pin)
        self.remove.clicked.connect(self.clear_reference)

    def show_resolution(self):
        from .validation import reveal_field
        workspace = getattr(self.page, 'workspace', None)
        if workspace is not None:
            workspace.show_inputs()
        reveal_field(self.length)

    def calculate(self, window):
        page, source_field = self.page, self.source
        observed = integer_field(self.observed, minimum=1) if self.observed.text().strip() else None
        length = integer_field(self.length, minimum=1) if self.length.text().strip() else observed
        source = source_field.read(register=False)
        if observed is not None and observed > source.values.size:
            invalid(self.observed, 'L debe ser menor o igual que la cantidad de muestras de la señal.')
        if observed is not None and length < observed:
            invalid(self.length, 'N debe ser mayor o igual que las muestras observadas L.')
        window_name, window_key = self.window_choice.currentText(), self.window_choice.currentData()
        beta = real_field(self.beta, minimum=0, default=5) if window_key == 'kaiser' else 0.
        points = integer_field(self.points, minimum=2, default=2049) if self.overlay.isChecked() else None
        phase = self.phase.currentData()
        source_id, signature, parents = source_field.input_registration(source)
        inputs = page.result_state.snapshot()
        project = window.project

        def accept(study):
            journal = getattr(window, '_result_journal', None)
            if journal:
                journal.reported(study, outputs_registered=True)
            if window.project is not project:
                return
            tool = journal.origin if journal else {'title':page.tool_item[0], 'route':list(page.tool_item)}
            input_id, records = publish(project, study, source, source_id, parents,
                                        'Entrada: ' + source_field.title(), 'DFT', tool)
            if source_id is None:
                window.register_publication(input_id, source)
            if page.result_state.snapshot() == inputs:
                source_field.remember_registration(input_id, signature)
            for key, value in records:
                window.register_publication(key, value)
            if self.reference is not None and self.reference[0] is not project:
                self.reference = None
                self.remove.setEnabled(False)
            self.project, self.analysis = project, study
            self.summary = study.summary(source, window_name)
            self.update_results()
            page.result_state.accept(inputs)

        window._run_operation('Calculando DFT…',
                              lambda: analyze(source, observed, length, window_key, beta, phase, points), accept)

    def update_results(self):
        study = self.analysis
        selection = self.output.currentData()
        with QSignalBlocker(self.output):
            self.output.clear()
            self.output.addItem('DFT y DTFT' if study.curve is not None else 'DFT', 'spectrum')
            if study.curve is not None:
                self.output.addItem('Sólo bins de la DFT', 'bins')
            if study.window is not None:
                self.output.addItem('Señal observada', 'observed')
                self.output.addItem('Ventana de análisis', 'window')
                self.output.addItem('DFT de la ventana', 'window_spectrum')
            self.output.setCurrentIndex(max(0, self.output.findData(selection)))
        self.result_choices.show()
        self.show_selected()

    def show_selected(self, *_):
        study = self.analysis
        selected = self.output.currentData()
        if study is None or selected is None:
            return
        self.view.plot_labels = {}
        if selected in ('spectrum', 'bins'):
            spectrum = study.transform.spectrum
            signals = [spectrum]
            if selected == 'spectrum' and study.curve is not None:
                signals.append(study.curve)
            if (self.reference is not None
                    and self.reference[1] is not spectrum
                    and dft_reference(self.reference[1]) == dft_reference(spectrum)):
                reference = self.reference[1]
                signals.append(reference)
                self.view.plot_labels[id(reference)] = f'DFT de referencia · N={reference.values.size}'
                self.view.plot_labels[id(spectrum)] = f'DFT actual · N={spectrum.values.size}'
            result = signals[0] if len(signals) == 1 else tuple(signals)
        else:
            result = getattr(study, selected)
        from .result_summary import Summary, signal_summary
        details = signal_summary(result)
        summary = Summary(self.summary.title, [*self.summary.sections, *details.sections])
        self.view.show_result(result, operation='dft', summary=summary)

    def pin(self):
        if self.analysis is not None:
            self.reference = (self.project, self.analysis.transform.spectrum)
            self.remove.setEnabled(True)
            self.output.setCurrentIndex(0)
            self.show_selected()

    def clear_reference(self):
        self.reference = None
        self.remove.setEnabled(False)
        self.show_selected()
