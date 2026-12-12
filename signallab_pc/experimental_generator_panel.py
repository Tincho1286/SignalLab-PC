"""Generate clocked test signals with the same settings as the workflow builder."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QPushButton, QVBoxLayout, QWidget

from .experimental_generation import generate_signal
from .experimental_workflow import generation_plan
from .resources import ResourceLimitError
from .result_summary import Section, Summary, number
from .tool_workspace import ToolWorkspace
from .workflow_fields import FIELDS, initial
from .workflow_parameter_editor import parameter_editor


class ExperimentalGeneratorPanel(QWidget):
    calculation_title = 'Generar registro experimental'

    def __init__(self, window):
        super().__init__()
        self.window = window
        inputs = QWidget()
        self.form = QVBoxLayout(inputs)
        self.parameters = None
        self.set_parameters(initial(FIELDS['exp_generate']))
        self.calculate_button = QPushButton('Generar señal')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addWidget(self.calculate_button)

        from .toolbox import ResultView
        self.view = ResultView(physical_samples=True)
        self.view.canvas._signallab_explicit_plot = True
        self.report = self.view.text
        self.workspace = ToolWorkspace(inputs, self.view, self, titles=('Generador y reloj', 'Registro e informe'))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.workspace)

    def set_parameters(self, values):
        from .workflow_help import settings_help

        guidance = settings_help()['exp_generate']
        editor, reader = parameter_editor(FIELDS['exp_generate'], values, guidance=guidance)
        if self.parameters is None:
            self.form.addWidget(editor)
        else:
            previous = self.parameters
            self.form.replaceWidget(previous, editor)
            previous.hide()
            previous.deleteLater()
        self.parameters, self.read_parameters = editor, reader
        self.kind = editor.findChild(QComboBox, options=Qt.FindChildOption.FindDirectChildrenOnly)

    def load_example_form(self, values):
        generation_plan(values)
        self.set_parameters(values)

    def calculate(self):
        if self.window._workers:
            return
        try:
            plan = generation_plan(self.read_parameters())
        except (ValueError, ResourceLimitError) as error:
            self.workspace.show_input_issue(str(error))
            return
        self.window._run_operation('Generando señal experimental…', lambda: generate_signal(plan),
                                   lambda result: self.accept(result, plan))

    def accept(self, result, plan):
        clock = plan.context.clock
        labels = FIELDS['exp_generate'].choices.labels
        report = Summary('Registro experimental', [
            Section('Generador', rows=[('Tipo', labels[plan.kind]),
                                      ('Representación', 'I/Q' if plan.representation == 'iq' else 'Real'),
                                      ('Unidad de amplitud', plan.units),
                                      *([('Frecuencia central (Hz)', number(plan.center_hz))] if plan.center_hz is not None else [])]),
            Section('Reloj', rows=[('Frecuencia de muestreo (Hz)', number(clock.sample_rate_hz)),
                                  ('Muestras', plan.samples), ('Primer índice', plan.first_index),
                                  ('Tiempo de la primera muestra (s)', number(clock.anchor_time_s)),
                                  ('Tiempo de la última muestra (s)', number(clock.time_at(plan.first_index+plan.samples-1)))]),
        ])
        key = self.window.publish(result, operation='Generar registro experimental')
        self.view.show_result(result, summary=report)
        self.view.result_ids = [key]
