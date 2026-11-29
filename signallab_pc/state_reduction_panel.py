"""Model reduction attached to state analysis, with reusable typed output."""

from PySide6.QtWidgets import QFormLayout,QLineEdit,QPushButton,QVBoxLayout,QWidget

from .numeric_input import integer_field
from .report_view import ReportView,report_panel
from .result_state import ResultState
from .result_summary import number
from .state_application import StateRequest,run_state,store_state
from .state_reduction import MAX_BALANCED_STATES
from .state_result_actions import StateModelResultActions
from .validation import show_input_error


class StateReductionPanel(QWidget):
    def __init__(self,window):
        super().__init__()
        self.setProperty('keepLocalAction',True)
        self.window=window
        layout=QVBoxLayout(self)
        form=QFormLayout()
        self.order=QLineEdit('1')
        form.addRow('Orden reducido',self.order)
        layout.addLayout(form)
        self.calculate_button=QPushButton('Reducir modelo')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        layout.addWidget(self.calculate_button)
        self.state=ResultState([self.order],self.calculate_button)
        layout.addWidget(self.state)
        self.report=ReportView()
        layout.addWidget(report_panel(self.report),1)
        self.actions=StateModelResultActions(window,'reduce')
        layout.addWidget(self.actions)
        self.set_model(None)

    def set_model(self,model,key=None):
        self.model,self.key=model,key
        usable=model is not None and 2<=model.states<=MAX_BALANCED_STATES and max(model.inputs,model.outputs)<=64
        self.calculate_button.setEnabled(usable)
        self.actions.set_result(None)
        self.state.completed=None
        self.state.refresh()
        self.report.setPlainText('Usá un orden menor al total de estados. La reducción balanceada requiere estabilidad interna, una realización mínima y un corte entre valores de Hankel distinguibles.' if usable
                                 else f'Analizá un modelo de 2 a {MAX_BALANCED_STATES} estados para usar esta herramienta.')

    def calculate(self):
        if not self.calculate_button.isEnabled() or getattr(self.window,'_workers',()):return
        try:
            source,key,project=self.model,self.key,self.window.project
            request=StateRequest('reduce',order=integer_field(self.order,minimum=1,maximum=source.states-1))
            draft=self.state.snapshot()

            def accept(execution):
                if self.window.project is not project or self.model is not source:return
                result=execution.result
                journal=getattr(self.window,'_result_journal',None)
                receipt=store_state(project,execution,model_id=key,tool=journal.origin if journal is not None else None)
                if journal is not None:journal.reported(execution,outputs_registered=True)
                self.report.set_matrices(
                    f'Truncamiento balanceado · orden {source.states} → {result.reduced.states}\n\n'
                    'Cota teórica de error de entrada a salida desde reposo · '+number(result.theoretical_error_bound)+'\n'
                    'Residuos de Lyapunov · '+', '.join(map(number,result.lyapunov_residuals))+'\n'
                    'Residuo de la proyección · '+number(result.projection_residual),
                    {'Valores singulares de Hankel':result.hankel_values[None,:]})
                self.actions.set_result(result.reduced,receipt['result_id'])
                self.state.accept(draft)

            self.window._run_operation('Calculando la reducción balanceada…',lambda:run_state(source,request),accept)
        except Exception as error:show_input_error(self,'Revisá el orden y las propiedades del modelo',error)
