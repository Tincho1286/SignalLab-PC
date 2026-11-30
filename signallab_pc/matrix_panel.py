"""Workbench adapter for one family of numerical matrix operations."""

from PySide6.QtWidgets import QComboBox, QFormLayout, QLineEdit, QPushButton, QToolButton, QVBoxLayout, QWidget

from .matrix_application import MatrixRequest, run_matrix, store_matrix
from .matrix_editor import MatrixEditor
from .numeric_input import real_field
from .numerical_linear import MATRIX_OPERATIONS, RHS_OPERATIONS
from .operation_guides import bind_operation_help
from .jobs import checkpoint
from .project import Project
from .report_view import ReportView, report_panel
from .result_state import ResultState
from .tool_workspace import ToolWorkspace
from .validation import show_input_error


class MatrixPanel(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.matrix_a_id=self.matrix_b_id=None
        inputs, outputs = QWidget(), QWidget()
        self.form = QFormLayout(inputs)
        self.operation = QComboBox()
        for key,label in MATRIX_OPERATIONS.items():
            self.operation.addItem(label,key)
        self.form.addRow('Operación',self.operation)
        self.matrix_a, self.matrix_b = MatrixEditor(), MatrixEditor()
        for editor,attribute in ((self.matrix_a,'matrix_a_id'),(self.matrix_b,'matrix_b_id')):
            editor.model.modelReset.connect(lambda name=attribute:setattr(self,name,None))
            editor.model.dataChanged.connect(lambda *_,name=attribute:setattr(self,name,None))
        self.form.addRow('Matriz A',self.matrix_a)
        self.form.addRow('Lados derechos B',self.matrix_b)
        self.advanced = QToolButton()
        self.advanced.setText('Opciones avanzadas')
        self.advanced.setCheckable(True)
        self.form.addRow(self.advanced)
        self.rcond = QLineEdit()
        self.rcond.setPlaceholderText('Automática')
        self.form.addRow('Tolerancia relativa de rango',self.rcond)
        example = QPushButton('Cargar ejemplo')
        example.clicked.connect(self.load_example)
        self.form.addRow(example)
        self.calculate_button = QPushButton('Calcular')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)
        self.state = ResultState([self.operation,self.matrix_a,self.matrix_b,self.rcond],self.calculate_button)
        self.form.addRow(self.state)
        self.report = ReportView()
        self.report.setReadOnly(True)
        self.report.setPlainText('Elegí una operación y cargá la matriz A.')
        QVBoxLayout(outputs).addWidget(report_panel(self.report))
        self.workspace = ToolWorkspace(inputs,outputs,self,titles=('Matrices y método','Resultado'))
        QVBoxLayout(self).addWidget(self.workspace)
        self.operation.currentIndexChanged.connect(self.update_form)
        self.advanced.toggled.connect(self.update_form)
        self.update_form()
        bind_operation_help(('numerical_matrix', 0), self)

    def update_form(self,*_):
        needs_rhs = self.operation.currentData() in RHS_OPERATIONS
        self.matrix_b.setProperty('calculationInput',needs_rhs)
        self.form.setRowVisible(self.matrix_b,needs_rhs)
        self.form.setRowVisible(self.rcond,self.advanced.isChecked())
        self.state.refresh()

    def load_example(self):
        mode = self.operation.currentData()
        if mode in ('cholesky','eigen'):
            self.matrix_a.setText('4, 2i; -2i, 4')
        elif mode == 'least_squares':
            self.matrix_a.setText('1, 0; 1, 1; 1, 2')
            self.matrix_b.setText('0; 0; 3')
        elif mode == 'solve':
            self.matrix_a.setText('2, 1; 1, 2')
            self.matrix_b.setText('5; 4')
        else:
            self.matrix_a.setText('1, 2, 0; 2, 4, 0')
        self.rcond.clear()

    def load_cas_source(self,value,key,destination):
        from .state_space_panel import matrix_text
        if destination=='matrix_b' and self.operation.currentData() not in RHS_OPERATIONS:
            self.operation.setCurrentIndex(self.operation.findData('solve'))
        editor=getattr(self,destination)
        editor.setText(matrix_text(value))
        setattr(self,destination+'_id',key)
        return editor

    def calculate(self):
        try:
            from .state_space_panel import matrix
            mode = self.operation.currentData()
            rhs = matrix(self.matrix_b.text()) if mode in RHS_OPERATIONS else None
            cutoff = real_field(self.rcond) if self.rcond.text().strip() else None
            request = MatrixRequest(mode,matrix(self.matrix_a.text()),rhs,cutoff)
            draft = self.state.snapshot()
            project = self.window.project
            sources={slot:key for slot,key in (('a',self.matrix_a_id),('b',self.matrix_b_id if rhs is not None else None))
                     if key is not None}
            baseline=project.snapshot() if sources else None
            route = getattr(self.window,'current_operation',None)
            tool = {'title':route[0],'route':list(route)} if route is not None else None

            def work():
                if baseline is None:
                    execution,proof=run_matrix(request),()
                    prepared=Project()
                else:
                    from .cas_numerical import run_cas_matrix
                    execution,proof=run_cas_matrix(baseline,request,sources)
                    prepared=baseline.snapshot()
                key = store_matrix(prepared,execution,tool=tool,source_proofs=proof)
                return execution, prepared, key

            def accept(result):
                execution, prepared, key = result
                journal = getattr(self.window,'_result_journal',None)
                if journal is not None:
                    journal.reported(result,outputs_registered=True)
                if self.window.project is not project:
                    return
                project.publish_prepared(prepared,based_on=baseline,before_commit=checkpoint)
                register = getattr(self.window,'register_publication',None)
                if register is not None:
                    register(key,execution.document)
                study = execution.study
                matrices = {label:value.reshape(1,-1) if value.ndim == 1 else value
                            for label,value in study.arrays.items()}
                matrices.setdefault('Valores singulares de A reescalada',study.singular_values_scaled[None,:])
                self.report.set_matrices(execution.document['report'],matrices)
                self.state.accept(draft)
                self.workspace.show_results()

            self.window._run_operation('Calculando álgebra lineal…',work,accept)
        except Exception as error:
            show_input_error(self,'Revisá las matrices',error)
