"""State feedback design attached to the analyzed state model."""

import numpy as np
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget

from .matrix_editor import MatrixEditor
from .report_view import ReportView, report_panel
from .result_state import ResultState
from .result_summary import number
from .state_application import StateRequest, run_state, store_state
from .state_control import MAX_PLACEMENT_STATES, LQRDesign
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
        self.method=QComboBox()
        self.method.setAccessibleName('Diseño sobre el modelo de estados')
        self.method.addItem('Regulador LQR','lqr')
        self.method.addItem('Asignar polos por realimentación','place')
        self.method.addItem('Diseñar observador de estados','observer')
        layout.addWidget(self.method)
        self.costs = QTabWidget()
        self.q = MatrixEditor(editable_dimensions=False, hint='Q fija el peso de los estados. Debe ser hermítica y semidefinida positiva.')
        self.r = MatrixEditor(editable_dimensions=False, hint='R fija el peso de las entradas. Debe ser hermítica y definida positiva.')
        self.costs.addTab(self.q, 'Coste del estado Q')
        self.costs.addTab(self.r, 'Coste de la entrada R')
        layout.addWidget(self.costs)
        self.poles=QLineEdit()
        self.poles.setAccessibleName('Polos objetivo')
        self.poles.setPlaceholderText('Polos objetivo separados por comas')
        self.poles.setToolTip('Cargá un polo por estado. Para polos complejos incluí los dos conjugados, por ejemplo -1+2i, -1-2i.')
        layout.addWidget(self.poles)
        self.button = QPushButton('Calcular diseño')
        self.button.setObjectName('primary')
        self.button.clicked.connect(self.calculate)
        layout.addWidget(self.button)
        self.state = ResultState([self.method,self.q,self.r,self.poles], self.button)
        layout.addWidget(self.state)
        self.report = ReportView()
        self.report.setReadOnly(True)
        layout.addWidget(report_panel(self.report), 1)
        self.actions = StateModelResultActions(window, 'control')
        layout.addWidget(self.actions)
        self.method.currentIndexChanged.connect(self.update_fields)
        self.set_model(None)

    def set_model(self, model, key=None):
        from .state_space_panel import matrix_text

        self.model, self.model_id = model, key
        available = model is not None and 1 <= model.states <= MAX_PBH_STATES and model.inputs <= MAX_PBH_STATES
        self.q.setText(matrix_text(np.eye(model.states)) if available else '')
        self.r.setText(matrix_text(np.eye(model.inputs)) if available else '')
        self.poles.clear()
        self.actions.set_result(None)
        self.state.completed = None
        self.report.setPlainText('El informe muestra las ganancias y los polos del diseño calculado.')
        self.update_fields()

    def update_fields(self,*_):
        method=self.method.currentData()
        model=self.model
        limit=MAX_PBH_STATES if method=='lqr' else MAX_PLACEMENT_STATES
        available=model is not None and 1<=model.states<=limit and model.inputs<=MAX_PBH_STATES
        if method!='lqr' and model is not None:
            available=available and model.outputs<=MAX_PBH_STATES
        messages={'lqr':'Q y R empiezan como matrices identidad. Revisá qué estados y entradas querés penalizar.',
                  'place':'Cargá un polo por estado para la matriz A − BK. La entrada del modelo resultante es v, con u = v − Kx.',
                  'observer':'Cargá los polos del error A − LC. El observador recibe la entrada aplicada u y la salida medida y, y entrega el estado estimado.'}
        self.note.setText(messages[method] if available else f'Analizá un modelo dinámico de hasta {limit} estados y con canales dentro del perfil de diseño.')
        self.costs.setVisible(available and method=='lqr')
        self.costs.setProperty('calculationInput',method=='lqr')
        self.poles.setVisible(available and method!='lqr')
        self.poles.setProperty('calculationInput',method!='lqr')
        self.button.setEnabled(available)
        self.state.refresh()

    def calculate(self):
        if not self.button.isEnabled() or getattr(self.window, '_workers', []):
            return
        try:
            from .state_space_panel import matrix
            from .systems_panel import parse_list

            source, parent = self.model, self.model_id
            project=self.window.project
            method=self.method.currentData()
            request=(StateRequest('lqr',q=matrix(self.q.text()),r=matrix(self.r.text())) if method=='lqr'
                     else StateRequest(method,poles=tuple(parse_list(self.poles.text()))))
            fields = self.state.snapshot()

            def accept(execution):
                if self.window.project is not project:return
                journal = getattr(self.window, '_result_journal', None)
                result = execution.result
                saved = store_state(project, execution, model_id=parent,
                                    tool=journal.origin if journal is not None else None)
                model=result.closed_loop if isinstance(result,LQRDesign) else result.realization
                register = getattr(self.window, 'register_publication', None)
                if register is not None:
                    register(saved['result_id'], model)
                if journal is not None:
                    journal.reported(execution, outputs_registered=True)
                if source is not self.model:
                    return
                if isinstance(result,LQRDesign):self.report.set_matrices(
                    'Regulador LQR · horizonte infinito\n\n'
                    'Realimentación u = v − Kx. La entrada v permite excitar el lazo cerrado.\n'
                    f'Residuo normalizado de Riccati · {number(result.riccati_residual)}\n'
                    f'Distancia de los polos a la frontera de estabilidad · {number(result.stability_margin)}\n'
                    'Polos · ' + ', '.join(map(number, result.poles)),
                    {'Ganancia K': result.gain, 'Matriz de coste P': result.cost_to_go},
                )
                else:
                    title='Observador de orden completo' if result.observer else 'Realimentación por asignación de polos'
                    rule=('Entradas: primero u, después y. Las salidas son los estados estimados. Se descuenta D·u de la medición.' if result.observer
                          else 'Realimentación u = v − Kx. La entrada v excita el lazo cerrado.')
                    design='Ackermann' if result.method=='ackermann' else 'Yang–Tits'
                    self.report.set_matrices('\n\n'.join((title,rule,'Método · '+design,
                        'Polos objetivo · '+', '.join(map(number,result.requested_poles)),
                        'Polos obtenidos · '+', '.join(map(number,result.poles)),
                        'Error máximo de polo normalizado · '+number(result.pole_residual),
                        'Relación singular del ensayo de rango · '+number(result.rank_ratio),
                        'Margen firmado respecto de la frontera de estabilidad · '+number(result.stability_margin))),
                        {'Ganancia L' if result.observer else 'Ganancia K':result.gain})
                self.actions.set_result(model, saved['result_id'])
                self.state.accept(fields)

            self.window._run_operation('Diseñando sobre el modelo de estados…',
                                       lambda: run_state(source, request), accept)
        except Exception as error:
            show_input_error(self, 'Revisá los parámetros del diseño', error)
