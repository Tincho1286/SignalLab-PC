from .validation import show_input_error
from .numeric_input import real_field,integer_field
from .report_view import ReportView
from .expression_editor import ExpressionEditor
"""Panel CAS: resultados exactos, supuestos y exportación recuperable."""
import json
from pathlib import Path
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QFormLayout, QComboBox,
    QLineEdit, QPushButton, QPlainTextEdit, QFileDialog, QLabel, QScrollArea)
from .symbolic_process import run_request
from .model import Signal
from .calculation_mode import CalculationMode, resolve
from .calculation_mode_input import method_selector, selected_method
from .resources import ensure_working_set


class SymbolicPanel(QWidget):
    def __init__(self, owner):
        super().__init__(); self.owner=owner; self.result=None
        root=QHBoxLayout(self); controls=QWidget(); form=QFormLayout(controls)
        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(controls); root.addWidget(scroll,1)
        self.operation=QComboBox(); self.operation.addItems(["Laplace directa unilateral", "Laplace inversa causal", "Z del registro finito cargado", "Z inversa racional (rama derecha)", "EDO lineal de coeficientes constantes"])
        form.addRow("Operación",self.operation)
        self.method=method_selector();form.addRow('Método de cálculo',self.method)
        self.final_time=QLineEdit('5');form.addRow('Tiempo final numérico (s)',self.final_time)
        self.points=QLineEdit('201');form.addRow('Puntos numéricos',self.points)
        self.expression=ExpressionEditor("exp(-t)"); self.expression.symbolic=True; form.addRow("Expresión",self.expression)
        self.help_fields = self.expression.guide_controls()
        from .expression_import import install_expression_import
        install_expression_import(self.expression,owner.window if hasattr(owner,'window') and not callable(owner.window) else owner,lambda:[['t','s','n','z','t'][self.operation.currentIndex()]])
        self.count=QLineEdit("64"); form.addRow("Términos de la Z inversa",self.count)
        self.coefficients=QLineEdit("1, 1"); form.addRow("EDO: a0, a1, …, am",self.coefficients)
        self.initial=QLineEdit("0"); form.addRow("EDO: y(0−), y′(0−), …",self.initial)
        help_text=QLabel("EDO: a0·y + a1·y′ + … = f(t).\n\nUse t, s, z, n, pi, i y funciones matemáticas. Ejemplos: exp(-t), 1/(s+1), z/(z-1/2).\n\nLa inversa Z elige soporte acotado por la izquierda; otra región de convergencia puede dar una señal distinta. N controla cuántos términos se muestran, no trunca la definición matemática.")
        help_text.setWordWrap(True); form.addRow(help_text)
        self._button(form,"Calcular",self.calculate)
        self._button(form,"Ver las muestras de Z inversa",self.use_sequence)
        self._button(form,"Guardar resultado y supuestos…",self.save)
        def select_operation(index):
            form.setRowVisible(self.expression,index!=2)
            form.setRowVisible(self.count,index==3)
            form.setRowVisible(self.coefficients,index==4)
            form.setRowVisible(self.method,index==4 and not self.method.property('inWorkflowHeader'))
            numerical=index==4 and selected_method(self.method) is not CalculationMode.ALGEBRAIC
            for field in (self.final_time,self.points):
                form.setRowVisible(field,numerical)
                field.setProperty('calculationInput',numerical)
            self.method.setProperty('calculationInput',index==4)
            form.setRowVisible(self.initial,index==4 and self.ode_order()!=0)
            help_text.setText(["Laplace unilateral: x(t), con t ≥ 0. Ejemplo: exp(-t).",
                "Inversa causal. Ejemplo: 1/(s+1). Revisá los supuestos del resultado.",
                "Se utiliza la secuencia de entrada, con sus índices originales.",
                "Expansión racional alrededor de z=infinito. Ejemplo: z/(z-1/2). Otra ROC puede definir otra señal.",
                "a0·y + a1·y′ + … = f(t). Indicá una condición inicial por derivada."][index])
        self.method.currentIndexChanged.connect(lambda *_:select_operation(self.operation.currentIndex()))
        self.operation.currentIndexChanged.connect(select_operation);self.coefficients.textChanged.connect(lambda *_:select_operation(self.operation.currentIndex()));select_operation(0)
        from PySide6.QtWidgets import QTabWidget
        from .report_view import report_panel
        self.result_tabs=QTabWidget();root.addWidget(self.result_tabs,2);self.report=ReportView();self.report.setReadOnly(True);self.result_tabs.addTab(report_panel(self.report),'Resultado');self.steps=ReportView();self.steps_index=self.result_tabs.addTab(report_panel(self.steps),'Desarrollo');self.result_tabs.setTabVisible(self.steps_index,False)
        self.report.setPlainText("Las operaciones simbólicas se ejecutan por separado. Cancelar detiene ese proceso y conserva el último resultado. Una transformada que el motor deja sin evaluar se informa como pendiente de resolución.")

    def ode_order(self):
        from .coefficient_editor import split_coefficients
        from .scalar_expression import exact_constant
        try:
            coefficients=[exact_constant(v,parameters=True) for v in split_coefficients(self.coefficients.text())]
            while coefficients and coefficients[-1]==0:coefficients.pop()
            return len(coefficients)-1
        except (ValueError,SyntaxError):return None

    def _button(self,form,title,callback):
        button=QPushButton(title)
        if title=="Calcular":button.setObjectName("primary")
        def invoke():
            try:callback()
            except Exception as exc:show_input_error(self,"Operación no aplicada",exc)
        button.clicked.connect(invoke);form.addRow(button)

    def calculate(self):
        operation=["laplace","inverse_laplace","z_finite","inverse_z","ode"][self.operation.currentIndex()]
        request={"operation":operation,"expression":self.expression.text()}
        parents=[]
        if operation=="z_finite":
            source=self.owner.signal
            if source is None or source.domain!="discrete":raise ValueError("Cargá una secuencia discreta con índices enteros.")
            ensure_working_set(int(source.values.size),bytes_per_sample=1024,live_arrays=12)
            request.update(origin=int(source.origin),samples=[[float(v.real),float(v.imag)] for v in source.values])
        if operation=="inverse_z":request["count"]=integer_field(self.count)
        if operation=="ode":
            from .coefficient_editor import split_coefficients
            from .expression_import import expression_context
            request.update(coefficients=split_coefficients(self.coefficients.text()),
                           initial=[] if self.ode_order()==0 else split_coefficients(self.initial.text()))
            parents,conditions=expression_context(self.expression)
            request['input_conditions']=conditions
            if parents:
                from .temporal_domain import validate_forcing
                window=getattr(self.owner,'window',None)
                validate_forcing(window if window is not None and not callable(window) else self.owner,
                                 parents,self.expression,self.expression,0,'t')
        method=selected_method(self.method) if operation=='ode' else CalculationMode.ALGEBRAIC
        numerical_request={**request,'operation':'ode_numerical',
                           'final_time':self.final_time.text(),'points':self.points.text()}
        def accept(outcome):
            result=outcome.value
            if outcome.method is CalculationMode.NUMERIC:
                self.accept_numeric_ode(numerical_request,outcome,parents)
                return
            self.result={"request":request,"result":result}
            if hasattr(self,'numeric_output_tab'):
                self.result_tabs.setTabVisible(self.numeric_output_tab,False)
            remember=getattr(self.owner,"_remember_calculation",None)
            if remember:
                if parents:remember(self.result,input_parents=parents)
                else:remember(self.result)
            lines=[result.get("operation","Resultado")]
            labels={"result":"Resultado", "convergence":"Semiplano de convergencia", "condition":"Condición",
                    "scope":"Alcance", "roc":"Región de convergencia", "roc_finite_plane":"ROC finita",
                    "infinity_included":"Incluye z=infinito", "origin":"Primer índice", "Y(s)":"Y(s)",
                    "forcing_convergence":"Convergencia de la entrada","numeric_notice":"Muestras numéricas"}
            for key,label in labels.items():
                if key in result:lines.append(f"{label}: {result[key]}")
            if "evaluated" in result:
                lines.append("Estado: expresión resuelta por el motor." if result["evaluated"] else "Estado: el motor dejó parte del cálculo sin evaluar; no se declara resuelto.")
            if "coefficients" in result:
                terms=result["coefficients"];origin=result["origin"]
                lines.append("\nTérminos exactos:")
                lines.extend(f"x[{origin+i}] = {value}" for i,value in enumerate(terms[:200]))
                if len(terms)>200:lines.append(f"Se muestran 200 de {len(terms)} términos. Guardar exporta todos; usar muestras conserva la secuencia completa.")
            self.report.setPlainText("\n\n".join(lines))
            if operation=='ode':
                from .equation_checks import ode_summary
                self.report.set_readable(ode_summary(request,result))
            from .transform_steps import summary as steps_summary
            self.steps.set_readable(steps_summary(result.get('derivation',[])));self.result_tabs.setTabVisible(self.steps_index,bool(result.get('derivation')))
        self.owner._run_operation('Resolviendo el cálculo…',
            lambda:resolve(method,lambda check:run_request(request,check=check),lambda:run_request(numerical_request)),accept)

    def accept_numeric_ode(self,request,outcome,parents):
        from .result_summary import Section, Summary
        data=outcome.value
        self.result={'request':request,'result':{**data,'calculation_status':'approximate',
                                                'automatic_fallback':outcome.fallback}}
        summary=Summary('Solución numérica de la EDO',[
            Section('Método de cálculo',paragraphs=[outcome.notice,data['scope']]),
            Section('Registro',rows=[('Tiempo inicial (s)','0'),('Tiempo final (s)',request['final_time']),
                                     ('Puntos',request['points'])]),
        ])
        signal=Signal([complex(*value) for value in data['samples']],0.,data['step'],'s',
            'Solución numérica y(t)','continuous',metadata={'operation':'ode_numerical',
            'calculation_status':'approximate','automatic_fallback':outcome.fallback,
            'source_expression':request['expression'],'scope':data['scope']})
        window=getattr(self.owner,'window',None)
        if window is None or callable(window):
            window=self.owner
        output=getattr(self.owner,'output',None)
        if output is None:
            if not hasattr(self,'numeric_output'):
                from .toolbox import ResultView
                self.numeric_output=ResultView()
                self.numeric_output_tab=self.result_tabs.addTab(self.numeric_output,'Muestras de la EDO')
            output=self.numeric_output
            self.result_tabs.setTabVisible(self.numeric_output_tab,True)
        publish=getattr(window,'publish',None)
        if publish is not None:
            key=publish(signal,operation='Solución numérica de la EDO',parents=parents)
        else:
            self.owner._remember_signal(signal)
            key=None
        if journal:=getattr(window,'_result_journal',None):
            journal.reported(data,outputs_registered=True)
        output.show_result(signal,summary=summary)
        if key is not None:
            output.result_ids=[key]
        self.report.set_readable(summary)
        self.result_tabs.setCurrentIndex(0)
        self.result_tabs.setTabVisible(self.steps_index,False)

    def use_sequence(self):
        if not self.result or self.result['request']['operation']!='inverse_z':
            raise ValueError("Calculá una Z inversa primero.")
        result=self.result["result"]
        values=result.get("numeric_samples")
        if values is None:
            raise ValueError(result.get("numeric_notice") or "No hay muestras numéricas finitas.")
        sequence=Signal([complex(*v) for v in values],result["origin"],1,"n","Z_inversa","discrete","",
                        {"operation":"inverse_z_finite_window","roc":result["roc"],"scope":result["scope"],"source_expression":self.result["request"]["expression"]})
        self.owner._set_signal(sequence)

    def save(self):
        if self.result is None:raise ValueError("Primero calculá un resultado.")
        path,_=QFileDialog.getSaveFileName(self,"Guardar cálculo simbólico","simbolico.json","JSON (*.json)")
        if path:Path(path).write_text(json.dumps(self.result,ensure_ascii=False,indent=2),encoding="utf-8")
