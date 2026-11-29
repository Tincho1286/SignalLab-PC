"""State feedback design attached to the analyzed state model."""

import numpy as np
from PySide6.QtWidgets import QLabel, QPushButton, QTabWidget, QVBoxLayout, QWidget

from .matrix_editor import MatrixEditor
from .report_view import ReportView, report_panel
from .result_state import ResultState
from .result_summary import number
from .state_application import StateRequest, run_state, store_state
from .state_modes import MAX_PBH_STATES
from .state_result_actions import StateModelResultActions
from .validation import show_input_error


class StateControlPanel(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setProperty('keepLocalAction', True)
        layout = QVBoxLayout(self)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.costs = QTabWidget()
        self.q = MatrixEditor(editable_dimensions=False, hint='Q fija el peso de los estados. Debe ser hermítica y semidefinida positiva.')
        self.r = MatrixEditor(editable_dimensions=False, hint='R fija el peso de las entradas. Debe ser hermítica y definida positiva.')
        self.costs.addTab(self.q, 'Coste del estado Q')
        self.costs.addTab(self.r, 'Coste de la entrada R')
        layout.addWidget(self.costs)
        self.button = QPushButton('Diseñar regulador LQR')
        self.button.setObjectName('primary')
        self.button.clicked.connect(self.calculate)
        layout.addWidget(self.button)
        self.state = ResultState([self.q, self.r], self.button)
        layout.addWidget(self.state)
        self.report = ReportView()
        self.report.setReadOnly(True)
        layout.addWidget(report_panel(self.report), 1)
        self.actions = StateModelResultActions(window, 'control')
        layout.addWidget(self.actions)
        self.set_model(None)

    def set_model(self, model, key=None):
        from .state_space_panel import matrix_text

        self.model, self.model_id = model, key
        available = model is not None and 1 <= model.states <= MAX_PBH_STATES and model.inputs <= MAX_PBH_STATES
        self.q.setText(matrix_text(np.eye(model.states)) if available else '')
        self.r.setText(matrix_text(np.eye(model.inputs)) if available else '')
        self.note.setText(
            'Diseñá una realimentación de estados sobre el último modelo analizado. '
            'Q y R empiezan como matrices identidad.' if available else
            'Analizá un modelo dinámico de hasta 64 estados y 64 entradas para diseñar el regulador.'
        )
        self.costs.setVisible(available)
        self.button.setEnabled(available)
        self.actions.set_result(None)
        self.state.completed = None
        self.state.refresh()
        self.report.setPlainText('El informe muestra la ganancia K, el coste, los polos y el residuo de Riccati.')

    def calculate(self):
        if not self.button.isEnabled() or getattr(self.window, '_workers', []):
            return
        try:
            from .state_space_panel import matrix

            source, parent = self.model, self.model_id
            request = StateRequest('lqr', q=matrix(self.q.text()), r=matrix(self.r.text()))
            fields = self.state.snapshot()

            def accept(execution):
                journal = getattr(self.window, '_result_journal', None)
                result = execution.result
                saved = store_state(self.window.project, execution, model_id=parent,
                                    tool=journal.origin if journal is not None else None)
                register = getattr(self.window, 'register_publication', None)
                if register is not None:
                    register(saved['result_id'], result.closed_loop)
                if journal is not None:
                    journal.reported(execution, outputs_registered=True)
                if source is not self.model:
                    return
                self.report.set_matrices(
                    'Regulador LQR · horizonte infinito\n\n'
                    'Realimentación u = v − Kx. La entrada v permite excitar el lazo cerrado.\n'
                    f'Residuo normalizado de Riccati · {number(result.riccati_residual)}\n'
                    f'Distancia de los polos a la frontera de estabilidad · {number(result.stability_margin)}\n'
                    'Polos · ' + ', '.join(map(number, result.poles)),
                    {'Ganancia K': result.gain, 'Matriz de coste P': result.cost_to_go},
                )
                self.actions.set_result(result.closed_loop, saved['result_id'])
                self.state.accept(fields)

            self.window._run_operation('Diseñando la realimentación de estados…',
                                       lambda: run_state(source, request), accept)
        except Exception as error:
            show_input_error(self, 'Revisá el coste del regulador', error)
