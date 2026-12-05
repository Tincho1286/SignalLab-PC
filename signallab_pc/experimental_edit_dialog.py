"""Finite clocked operations within the ordinary sample editor."""

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout, QWidget,
)

from .execution import ExecutionContext
from .experimental_editing import EDIT_TITLES, edit_clocked_record
from .experimental_generation import MAX_RECORD_SAMPLES
from .experimental_signal import SampleBlock
from .numeric_input import integer_field, real_field
from .operation_provenance import content_digest
from .result_summary import Section, Summary, number


_HINTS = {
    'concatenate': 'Continuidad verifica índices consecutivos, reloj, escala y referencia RF. Anexar ubica el segundo registro después del primero en una rejilla sintética.',
    'repeat': 'Indica cuántas copias habrá en total. La salida empieza en el primer índice original y conserva Fs.',
    'delay': 'Un retardo positivo desplaza hacia índices mayores. Para la fracción se usa una sinc con ventana Kaiser. Los extremos se extienden con ceros.',
    'gain': 'Multiplica cada muestra por A·exp(jφ). Con φ = π se invierte su signo.',
    'envelope': 'Cargá una ganancia adimensional por índice. La envolvente debe empezar en el mismo índice y tener la misma cantidad de muestras.',
    'normalize': 'El objetivo se interpreta según el criterio. La salida es adimensional y conserva el reloj de entrada.',
}


class EditRecordDialog(QDialog):
    def __init__(self, editor, source):
        super().__init__(editor)
        self.editor, self.source = editor, source
        self.setWindowTitle('Operar registro con reloj')
        self.resize(530, 465)
        layout = QVBoxLayout(self)
        rate = SampleBlock.from_signal(source, stop=1).context.clock.sample_rate_hz
        title = QLabel(f'{len(source.values):,} muestras · n₀ = {source.origin} · Fs = {number(rate)} Hz')
        title.setWordWrap(True)
        layout.addWidget(title)
        scroll = QScrollArea();scroll.setWidgetResizable(True);layout.addWidget(scroll,1)
        form_widget = QWidget();scroll.setWidget(form_widget)
        self.form = QFormLayout(form_widget)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.operation = self.choice('Operación', [(title, key) for key,title in EDIT_TITLES.items()])
        self.hint = QLabel();self.hint.setWordWrap(True);self.form.addRow(self.hint)
        self.placement = self.choice('Cómo unir los registros', [('Continuidad del reloj','contiguous'),('Anexar en índices nuevos','append')])
        self.repetitions = self.field('Cantidad total de copias','2')
        self.delay = self.field('Retardo (muestras)','0')
        self.half_length = self.field('Semilongitud FIR (muestras)','32')
        self.beta = self.field('Kaiser · β','8.6')
        self.amplitude = self.field('Factor de amplitud A','1')
        self.phase = self.field('Fase φ (rad)','0')
        self.norm_mode = self.choice('Criterio', [('Amplitud pico','peak'),('Energía discreta','energy'),('Potencia media','power')])
        self.target = self.field('Valor objetivo','1')
        from .toolbox import LocalInput
        self.other = LocalInput('Segundo registro', 'discrete')
        self.other.bind_project(editor.window)
        self.other.entry_modes.select(3)
        self.other.origin.setText(str(source.origin))
        self.other.count.setText(str(len(source.values)))
        self.form.addRow(self.other)
        self.issue = QLabel();self.issue.setWordWrap(True);self.issue.hide();layout.addWidget(self.issue)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Calcular')
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName('primary')
        buttons.accepted.connect(self.submit);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
        self.operation.currentIndexChanged.connect(self.update_fields)
        self.update_fields()

    def choice(self, label, choices):
        widget = QComboBox();widget.setAccessibleName(label)
        for title, value in choices:
            widget.addItem(title, value)
        self.form.addRow(label, widget)
        return widget

    def field(self, label, default):
        widget = QLineEdit();widget.setAccessibleName(label);widget.setPlaceholderText(default)
        self.form.addRow(label, widget)
        return widget

    def update_fields(self):
        operation = self.operation.currentData()
        sections = {'concatenate': (self.placement, self.other), 'repeat': (self.repetitions,),
                    'delay': (self.delay,self.half_length,self.beta), 'gain': (self.amplitude,self.phase),
                    'envelope': (self.other,), 'normalize': (self.norm_mode,self.target)}
        for widget in set(field for group in sections.values() for field in group):
            self.form.setRowVisible(widget, widget in sections[operation])
        self.other.setTitle('Ganancia por índice' if operation=='envelope' else 'Segundo registro')
        self.hint.setText(_HINTS[operation]);self.issue.hide()

    def options(self, operation):
        if operation=='concatenate':
            return {'placement': self.placement.currentData()}
        if operation=='repeat':
            return {'repetitions': integer_field(self.repetitions,minimum=1,maximum=MAX_RECORD_SAMPLES,default=2)}
        if operation=='delay':
            return {'delay_samples':real_field(self.delay,default=0.),
                    'half_length':integer_field(self.half_length,minimum=4,maximum=2048,default=32),
                    'beta':real_field(self.beta,minimum=0,maximum=30,default=8.6)}
        if operation=='gain':
            return {'amplitude':real_field(self.amplitude,minimum=0,default=1.), 'phase_rad':real_field(self.phase,default=0.)}
        if operation=='normalize':
            return {'mode':self.norm_mode.currentData(),'target':real_field(self.target,minimum=0,strict=True,default=1.)}
        return {}

    def submit(self):
        operation = self.operation.currentData()
        try:
            options = self.options(operation)
            other = None
            parent, ancestors = None, ()
            if operation in ('concatenate','envelope'):
                other = self.other.read(register=False)
                parent, _, ancestors = self.other.input_registration(other)
        except (ValueError, OSError, MemoryError) as error:
            self.issue.setText(str(error));self.issue.show()
            return
        start_record_edit(self.editor, self.source, operation, options, other=other, other_id=parent, other_ancestors=ancestors)
        self.accept()


def start_record_edit(editor, source, operation, options, *, other=None, other_id=None, other_ancestors=()):
    """Commit the result together with the exact inputs used by the worker."""
    window, origin, current = editor.window, editor.parent_id, editor.current
    project = window.project
    title = EDIT_TITLES[operation]
    inputs = ((source, origin, ()),) if other is None else ((source, origin, ()), (other, other_id, other_ancestors))

    def calculate():
        context = ExecutionContext()
        result = edit_clocked_record(operation, source, other=other, execution=context, **options)
        result.name = title + ' · ' + source.name
        output_digest = content_digest(result, context.checkpoint)
        input_digests = tuple(content_digest(value, context.checkpoint) for value, _, _ in inputs)
        return result, output_digest, input_digests

    def accept(receipt):
        journal = getattr(window,'_result_journal',None)
        if journal is not None:
            journal.reported(receipt, outputs_registered=True)
        if window.project is not project:
            return
        result, output_digest, input_digests = receipt
        context = ExecutionContext()
        route = getattr(window,'current_operation',None)
        tool = journal.origin if journal else {'title':route[0], 'route':list(route)} if route else None
        with project.stage_records(before_commit=context.checkpoint) as stage:
            parents = {}
            for (value, key, inherited), digest in zip(inputs, input_digests, strict=True):
                if key is None or stage.record_digest(key, context.checkpoint) != digest:
                    key = stage.add(value, operation='Entrada de '+title.lower(),
                                    parents=(key,) if key else inherited, tool=tool)
                parents[key] = digest
            key = stage.add(result, operation=title, parents=parents, tool=tool,
                            verification=(output_digest, tuple(parents.values()), context.checkpoint))
        window.register_publication(key, result)
        if journal is None:
            window.refresh_project()
        if editor.current is current:
            report = _edit_summary(result,title)
            editor.output.show_result(result, summary=report)
            editor.output.bind_action_result(result, [key])
            editor.tabs.setTabVisible(editor.result_tab,True);editor.tabs.setCurrentIndex(editor.result_tab)
            editor.status.setText('Resultado calculado sobre la versión de la tabla que abriste en el diálogo.')

    window._run_operation('Calculando · '+title, calculate, accept)


def _edit_summary(result,title):
    metadata = result.metadata
    rows = [('Cantidad de muestras',len(result.values)),('Primer índice',result.origin),
            ('Último índice',result.origin+len(result.values)-1),('Fs (Hz)',number(metadata['sample_rate_hz'])),
            ('Unidad de amplitud',metadata.get('amplitude_units','arbitrary'))]
    if metadata.get('time_start_s') is not None:
        rows.append(('Primer instante (s)',number(metadata['time_start_s'])))
    detail = metadata.get('experimental_edit',{})
    if 'delay_samples' in detail:
        delay = detail['delay_samples']
        rows.extend([('Retardo solicitado (muestras)',number(delay)),('Retardo (s)',number(delay/metadata['sample_rate_hz'])),
                     ('Desplazamiento entero',detail['integer_shift']),('Parte fraccionaria',number(detail['sinc_offset']))])
    return Summary(title,[Section('Registro de salida',rows=rows)])
