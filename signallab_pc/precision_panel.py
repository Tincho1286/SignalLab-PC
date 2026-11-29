"""One representation problem for numbers and digital filter coefficients."""
from pathlib import Path
from dataclasses import replace
import csv
from PySide6.QtCore import Qt,QAbstractTableModel
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QScrollArea,QComboBox,QLineEdit,QLabel,QPushButton,QFileDialog,QMessageBox,QTableView,QCheckBox,QInputDialog
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from .validation import show_input_error
from .precision import Encoding,binary_point,represent,quantize_coefficients,precision_summary
from .numeric_input import integer_field
from .coefficient_editor import CoefficientEditor,TransferPreview
from .transfer_input import install_formula_editor,remember_system,read_system
from .report_view import report_panel
from .transfer_report import TransferResultReport
from .active_stack import ActiveTabs
from .result_state import ResultState
from .system_result_actions import SystemResultActions
from .filter_arithmetic import simulate,simulation_summary
from .fixed_application import parse_rational, run_fixed, store_fixed
from .fixed_controls import FixedControls
from .fixed_filter import execute_filter, store_fixed_filter_sweep, sweep_accumulator
from .fixed_filter_controls import FixedFilterControls, STRUCTURE_LABELS
from .fixed_quantization import MAX_PROFILES, MAX_VECTOR_WORD_BITS, QuantizationSpec, quantify, store_quantization
from .result_summary import Section, Summary


class CoefficientTable(QAbstractTableModel):
    columns=[('coefficient','Coeficiente'),('component','Componente'),('original','Original'),('stored','Representado'),('error','Error salida − entrada'),('classification','Clase'),('word','Palabra binaria')]
    def __init__(self,parent=None):super().__init__(parent);self.rows=[];self.encoding=None
    def set_rows(self,rows,encoding=None):
        self.beginResetModel();self.rows=rows;self.encoding=encoding;self.endResetModel()
    def rowCount(self,parent=None):return len(self.rows)
    def columnCount(self,parent=None):return len(self.columns)
    def data(self,index,role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role not in (Qt.ItemDataRole.DisplayRole,Qt.ItemDataRole.ToolTipRole):return None
        key=self.columns[index.column()][0]
        value=self.rows[index.row()][key]
        if key=='word' and self.encoding is not None and self.encoding.kind=='fixed':
            return binary_point(value,self.encoding.integer_bits)
        if isinstance(value,float):return format(value,'.17g')
        if isinstance(value,str) and len(value)>128 and role==Qt.ItemDataRole.DisplayRole:return value[:48]+'…'+value[-48:]+' (vista abreviada)'
        return str(value)
    def headerData(self,section,orientation,role=Qt.ItemDataRole.DisplayRole):
        if role!=Qt.ItemDataRole.DisplayRole:return None
        return self.columns[section][1] if orientation==Qt.Orientation.Horizontal else str(section+1)


class PrecisionPanel(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.result=None;self.result_id=None;self.parent_id=None
        root=QHBoxLayout(self);controls=QWidget();form=QFormLayout(controls);form.setProperty('stackFields',True);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.study=QComboBox();self.study.addItems(['Representar un número','Coeficientes de un filtro','Filtrar con precisión finita','Aritmética de punto fijo','Cuantizar y comparar señales']);form.addRow('Estudio',self.study)
        self.format=QComboBox()
        for title,key in [('Punto fijo con signo · IQ','fixed'),('IEEE 754 · binary16','float16'),('IEEE 754 · binary32','float32'),('IEEE 754 · binary64','float64')]:self.format.addItem(title,key)
        form.addRow('Formato de almacenamiento',self.format)
        self.integer_bits=QLineEdit('2');self.fractional_bits=QLineEdit('14');self.rounding=QComboBox()
        for label,key in [('Redondeo · empates alejando de cero','round'),('Truncamiento hacia cero','truncate'),
                          ('Al más próximo · empate al par','nearest_even'),('Al más próximo · empate hacia +∞','nearest_up'),
                          ('Hacia −∞','floor'),('Hacia +∞','ceil')]:self.rounding.addItem(label,key)
        form.addRow('Bits enteros',self.integer_bits);form.addRow('Bits fraccionarios',self.fractional_bits);form.addRow('Conversión en punto fijo',self.rounding)
        self.integer_bits.setToolTip('En IQ se incluye el bit de signo. En UIQ se admiten cero bits enteros.')
        self.quantization_unsigned=QCheckBox('Palabra sin signo · UIQ');form.addRow(self.quantization_unsigned)
        self.value=QLineEdit('0.7');form.addRow('Valor o expresión constante',self.value)
        self.system_box=QWidget();sf=QFormLayout(self.system_box);sf.setProperty('stackFields',True);sf.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.domain=QComboBox();self.domain.addItems(['Continuo','Discreto']);self.domain.setCurrentIndex(1);self.domain.hide()
        self.b=CoefficientEditor('1');self.a=CoefficientEditor('1, -0.9');self.b.set_domain(True);self.a.set_domain(True);self.preview=TransferPreview(self.b,self.a)
        sf.addRow(self.preview);sf.addRow('Numerador b',self.b);sf.addRow('Denominador a',self.a);install_formula_editor(self,sf)
        copy=QPushButton('Copiar un filtro anterior…');copy.clicked.connect(self.choose);sf.addRow(copy)
        from .system_import import install_system_import
        self.system_import=install_system_import(copy,window,self.set_system,self.choose,domains=['digital'],allow_advance=False)
        self.system_form=sf
        self.structure=QComboBox();self.structure.addItems(['Conservar secciones si existen','Polinomios directos']);sf.addRow('Representación de H(z)',self.structure)
        self.scope=QLabel();self.scope.setWordWrap(True);sf.addRow(self.scope);form.addRow(self.system_box)
        from .toolbox import LocalInput,ResultView
        self.simulation_box=QWidget();af=QFormLayout(self.simulation_box);af.setProperty('stackFields',True);af.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.input=LocalInput('Entrada x[n]','discrete');self.input.bind_project(window);self.input.expression.setText('impulse(n)');af.addRow(self.input)
        self.operation_rounding=QComboBox();self.operation_rounding.addItems(['Productos, sumas, salida y memorias','Sólo salida y memorias','Realización con formatos por etapa']);af.addRow('Cálculo y redondeo',self.operation_rounding)
        self.guard_bits=QLineEdit('4');af.addRow('Bits enteros extra en las sumas',self.guard_bits)
        self.overflow=QComboBox();self.overflow.addItems(['Saturación','Complemento a dos cíclico']);af.addRow('Desborde durante la ejecución',self.overflow)
        self.initial=QLineEdit('0');self.initial.setToolTip('Un valor inicial para todas las memorias o una lista d[0], d[1], … . En SOS: las dos memorias de la sección 1, las de la sección 2, etc. Se admiten pi, fracciones y complejos.');af.addRow('Memoria inicial · un valor o lista',self.initial)
        self.tail=QLineEdit('64');af.addRow('Ceros agregados al final',self.tail)
        self.fixed_filter_controls=FixedFilterControls();af.addRow(self.fixed_filter_controls)
        form.addRow(self.simulation_box)
        self.exact_controls=FixedControls();form.addRow(self.exact_controls)
        self.fields={f'fixed_{name}': widget for name,widget in self.exact_controls.fields.items()}
        self.fields.update({f'filter_{name}': widget for name,widget in self.fixed_filter_controls.fields.items()})
        self.quantization_box=QWidget();qf=QFormLayout(self.quantization_box);qf.setProperty('stackFields',True);qf.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.quantization_input=LocalInput('Señal real x[n]','discrete');self.quantization_input.bind_project(window);qf.addRow(self.quantization_input)
        self.quantization_overflow=QComboBox()
        for label,key in [('Saturar en el límite','saturate'),('Volver al otro extremo','wrap'),('Detener si desborda','error')]:
            self.quantization_overflow.addItem(label,key)
        qf.addRow('Política de desborde',self.quantization_overflow)
        self.quantization_amplitude=QLineEdit('1');qf.addRow('Multiplicar la entrada por',self.quantization_amplitude)
        self.quantization_float=QComboBox()
        for label,key in [('IEEE 754 · binary32','float32'),('IEEE 754 · binary16','float16'),
                          ('IEEE 754 · binary64','float64'),('Sin referencia flotante',None)]:self.quantization_float.addItem(label,key)
        qf.addRow('Comparar con',self.quantization_float)
        self.quantization_sweep=QComboBox()
        for label,key in [('Sin barrido','none'),('Longitud total','width'),('Bits fraccionarios','fraction'),
                          ('Escala de entrada','amplitude'),('Todos los redondeos','rounding'),
                          ('Saturación y wraparound','overflow')]:self.quantization_sweep.addItem(label,key)
        qf.addRow('Variar',self.quantization_sweep)
        self.quantization_values=QLineEdit();qf.addRow('Valores separados por coma',self.quantization_values)
        self.quantization_sweep.currentIndexChanged.connect(self.update_quantization_fields)
        self.update_quantization_fields();form.addRow(self.quantization_box)
        self.calculate_button=QPushButton('Calcular precisión');self.calculate_button.setObjectName('primary');self.calculate_button.clicked.connect(self.calculate);form.insertRow(0,self.calculate_button)
        self.result_state=ResultState([self.study,self.format,self.integer_bits,self.fractional_bits,self.rounding,self.value,self.b,self.a,self.definition_mode,self.transfer_formula,self.structure,self.operation_rounding,self.guard_bits,self.overflow,self.initial,self.tail,*self.fields.values(),self.quantization_unsigned,self.quantization_overflow,self.quantization_amplitude,self.quantization_float,self.quantization_sweep,self.quantization_values],self.calculate_button,[self.input,self.quantization_input]);form.insertRow(1,self.result_state)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);root.addWidget(scroll,1)
        right=QWidget();out=QVBoxLayout(right);root.addWidget(right,2)
        self._quantization_selection=QComboBox();self._quantization_selection.setAccessibleName('Perfil de cuantización mostrado')
        self._quantization_selection.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._quantization_selection.setMinimumContentsLength(16)
        self._quantization_selection.hide()
        self._quantization_selection.currentIndexChanged.connect(self.show_quantization);out.addWidget(self._quantization_selection)
        self.tabs=ActiveTabs();out.addWidget(self.tabs,1)
        self.report=TransferResultReport();self.tabs.addTab(report_panel(self.report),'Informe')
        plot=QWidget();pl=QVBoxLayout(plot);self.figure=Figure(figsize=(7,5));self.canvas=FigureCanvasQTAgg(self.figure);self.toolbar=NavigationToolbar2QT(self.canvas,self);pl.addWidget(self.toolbar);pl.addWidget(self.canvas,1);self.tabs.addTab(plot,'Comparación')
        self.table=QTableView();self.table_model=CoefficientTable(self.table);self.table.setModel(self.table_model);self.table.setAlternatingRowColors(True);self.tabs.addTab(self.table,'Coeficientes')
        self.output_view=ResultView(details=False);self.output_index=self.tabs.addTab(self.output_view,'Salida y');self.tabs.setTabVisible(self.output_index,False)
        self.actions=SystemResultActions(window);self.actions.reuse_excluded.add(('sampling',5));out.addWidget(self.actions);self.actions.hide()
        self.export=QPushButton('Exportar representación JSON…');self.export.clicked.connect(self.export_result);out.addWidget(self.export);self.export.setEnabled(False)
        self.export.setProperty('resultExport',True)
        self.embedded_export=QPushButton('Exportar vectores embebidos…');self.embedded_export.setProperty('resultExport',True)
        self.embedded_export.clicked.connect(self.export_embedded_result);out.addWidget(self.embedded_export);self.embedded_export.hide()
        for field in (self.b,self.a):field.textChanged.connect(self.update_structure)
        self.definition_mode.currentIndexChanged.connect(self.update_structure)
        self.study.currentIndexChanged.connect(self.update_fields);self.format.currentIndexChanged.connect(self.update_fields);self.operation_rounding.currentIndexChanged.connect(self.update_fields);self.update_fields()
        self.update_structure();self.tabs.setTabVisible(1,False);self.tabs.setTabVisible(2,False);self.report.setPlainText('Elegí un formato y completá el número o H(z). El resultado indicará qué valores se pueden almacenar y qué cambios produce la conversión.')
        from .operation_guides import bind_operation_help
        bind_operation_help(('sampling',5),self)
    def update_fields(self,*_):
        form=self.integer_bits.parentWidget().layout();study=self.study.currentIndex()
        exact=study==3;quantization=study==4;system=study in (1,2);simulation=study==2
        fixed=(self.format.currentData()=='fixed' or quantization) and not exact
        form.setRowVisible(self.format,not (exact or quantization))
        for widget in (self.integer_bits,self.fractional_bits,self.rounding):form.setRowVisible(widget,fixed)
        form.setRowVisible(self.value,study==0);self.system_box.setVisible(system)
        form.setRowVisible(self.exact_controls,exact)
        form.setRowVisible(self.quantization_unsigned,quantization);form.setRowVisible(self.quantization_box,quantization)
        self.simulation_box.setVisible(simulation);self.simulation_box.layout().setRowVisible(self.guard_bits,fixed and self.operation_rounding.currentIndex()==0);self.simulation_box.layout().setRowVisible(self.overflow,fixed)
        self.operation_rounding.model().item(2).setEnabled(fixed)
        if not fixed and self.operation_rounding.currentIndex()==2:self.operation_rounding.setCurrentIndex(0)
        advanced=fixed and self.operation_rounding.currentIndex()==2
        self.simulation_box.layout().setRowVisible(self.fixed_filter_controls,advanced)
        self.simulation_box.layout().setRowVisible(self.overflow,fixed and not advanced)
        self.fixed_filter_controls.setProperty('calculationInput',advanced and simulation)
        self.scope.setText('Elegí dónde aplicar el redondeo al filtrar.' if simulation else 'Este estudio mide el efecto de redondear los coeficientes.')
    def update_structure(self,*_):
        source=getattr(self,'_preserved_system',None)
        has_sections=source is not None and source.sos is not None and self.definition_mode.currentIndex()==0 and (self.b.text(),self.a.text(),self.domain.currentIndex())==getattr(self,'_preserved_definition',None)
        self.system_form.setRowVisible(self.structure,has_sections)
    def update_quantization_fields(self,*_):
        sweep=self.quantization_sweep.currentData()
        self.quantization_box.layout().setRowVisible(self.quantization_values,sweep in ('width','fraction','amplitude'))
        self.quantization_values.setPlaceholderText('1/2, 1, 2' if sweep=='amplitude' else
                                                    '8, 12, 16' if sweep=='width' else '4, 8, 12')

    def quantization_profiles(self):
        from .precision import FIXED_ROUNDING
        from .validation import invalid

        signed=not self.quantization_unsigned.isChecked()
        integer=integer_field(self.integer_bits,minimum=int(signed),maximum=MAX_VECTOR_WORD_BITS)
        fraction=integer_field(self.fractional_bits,minimum=0,maximum=MAX_VECTOR_WORD_BITS)
        if not 1 <= integer+fraction <= MAX_VECTOR_WORD_BITS:
            invalid(self.fractional_bits,'la longitud total está fuera de rango.',
                    f'La suma de ambos campos debe quedar entre 1 y {MAX_VECTOR_WORD_BITS} bits.')
        encoding=Encoding('fixed',integer,fraction,self.rounding.currentData(),signed)
        try:
            amplitude=parse_rational(self.quantization_amplitude.text().strip())
            base=QuantizationSpec(encoding,self.quantization_overflow.currentData(),amplitude,self.quantization_float.currentData())
        except ValueError as exc:
            invalid(self.quantization_amplitude,str(exc))
        sweep=self.quantization_sweep.currentData()
        if sweep=='none':return [base]
        if sweep=='rounding':return [replace(base,encoding=replace(encoding,rounding=mode)) for mode in FIXED_ROUNDING]
        if sweep=='overflow':return [replace(base,overflow=policy) for policy in ('saturate','wrap')]
        values=self.quantization_values.text().split(',')
        if len(values)>MAX_PROFILES:
            invalid(self.quantization_values,f'ingresá hasta {MAX_PROFILES} perfiles.')
        profiles=[]
        try:
            for value in values:
                exact=parse_rational(value)
                if sweep=='amplitude':profile=replace(base,amplitude=exact)
                else:
                    if exact.denominator!=1 or not 0<=exact<=MAX_VECTOR_WORD_BITS:
                        raise ValueError('Ingresá longitudes enteras no negativas dentro del máximo de bits.')
                    bits=int(exact)
                    if sweep=='width':
                        if bits-fraction<int(signed):
                            raise ValueError('Cada longitud debe dejar espacio para los bits fraccionarios y el signo elegido.')
                        profile=replace(base,encoding=replace(encoding,integer_bits=bits-fraction))
                    else:profile=replace(base,encoding=replace(encoding,fractional_bits=bits))
                if profile not in profiles:profiles.append(profile)
        except ValueError as exc:
            invalid(self.quantization_values,str(exc))
        return profiles

    def calculate_quantization(self,snapshot):
        profiles=self.quantization_profiles()
        input_view=self.quantization_input
        source=input_view.read(register=False)
        source_id,signature,parents=input_view.input_registration(source)
        revision=input_view.source_revision
        project=self.window.project
        route=getattr(self.window,'current_operation',None)
        tool={'title':route[0],'route':list(route)} if route else None

        def accept(results):
            if project is not self.window.project:return
            receipt=store_quantization(project,source,results,source_id=source_id,source_parents=parents,tool=tool)
            if input_view.source_revision==revision and self.result_state.snapshot()==snapshot:
                input_view.remember_registration(receipt['source_id'],signature)
            self.quantization_results=results
            self.quantization_receipts=receipt['profiles']
            self.quantization_source=source
            self._quantization_selection.blockSignals(True)
            self._quantization_selection.clear()
            for result in results:
                spec=result.specification
                rounding=self.rounding.itemText(self.rounding.findData(spec.encoding.rounding))
                policy=self.quantization_overflow.itemText(self.quantization_overflow.findData(spec.overflow))
                self._quantization_selection.addItem(f'{spec.encoding.name} · {rounding} · {policy} · ×{spec.amplitude}')
            self._quantization_selection.blockSignals(False)
            self._quantization_selection.setVisible(len(results)>1)
            self.actions.hide()
            self.table_model.set_rows([])
            self.tabs.setTabVisible(1,True)
            self.tabs.setTabVisible(2,False)
            self.tabs.setTabVisible(self.output_index,True)
            self.tabs.setTabText(self.output_index,'Señal y error')
            self.tabs.setCurrentIndex(0)
            self.window.refresh_project()
            self.show_quantization(0)
            self.result_state.accept(snapshot)

        self.window._run_operation('Comparando perfiles de cuantización…',lambda:quantify(source,profiles),accept)

    def show_quantization(self,index):
        if not 0<=index<len(getattr(self,'quantization_results',())):return
        record=self.quantization_results[index]
        keys=self.quantization_receipts[index]
        self.result_id=keys['result_id']
        self.result=record.document()
        metrics=self.result['metrics']
        def snr(values):
            return (f"{values['db']:.6g} dB" if values['status']=='finite' else
                    {'plus_infinity':'+∞', 'minus_infinity':'−∞','overflow':'Desborde'}.get(values['status'],'Indefinida'))
        sections=[Section('Resultado',rows=[
            ('Muestras',metrics['count']),('Resolución',metrics['resolution_exact']),
            ('Rango de amplitud',' a '.join(metrics['range_exact'])),('Desbordes',metrics['overflow_count']),
            ('SNR medida',snr(metrics['snr'])),('Sesgo',metrics['bias_exact']),
            ('Error cuadrático medio',metrics['mean_squared_error_exact']),
            ('Máximo |error|',metrics['max_absolute_error_exact']),
            ('Mayor error relativo',metrics['max_relative_error_exact'] or 'Sin referencias distintas de cero'),
        ],paragraphs=['Se mide sobre la entrada escalada y las muestras de este registro. Los ceros de la entrada se excluyen del error relativo.'])]
        if 'float_comparison' in metrics:
            comp=metrics['float_comparison']
            sections.append(Section('Referencia de coma flotante',rows=[('Formato',comp['format']),('Desbordes',comp['overflow_count']),
                    ('SNR',snr(comp['snr'])),('Error cuadrático medio',comp['mse_exact'] or 'Indefinido')]))
        if len(self.quantization_results)>1:
            sections.append(Section('Comparación de perfiles',rows=[
                (self._quantization_selection.itemText(i),snr(other.metrics['snr'])+f" · {other.metrics['overflow_count']} desbordes")
                for i,other in enumerate(self.quantization_results)]))
        self.report.set_readable(Summary('Cuantización de señales',sections))
        signals=(record.output,record.error) if record.error is not None else (record.output,)
        self.output_view.show_content()
        self.output_view.bind_action_result(signals,[keys['signal_id'],keys['error_id']] if record.error is not None else [keys['signal_id']])
        self.output_view.table_view.set_signals(signals);self.output_view.dft_axis.hide()
        self.output_view.label.setText(f'{metrics["count"]:,} muestras')
        self.output_view.views.setTabVisible(0,False)
        self.output_view.views.setTabVisible(self.output_view.table_index,True)
        self.output_view.views.setCurrentIndex(self.output_view.table_index)
        self.export.setText('Exportar códigos exactos JSON…');self.export.setEnabled(True)
        self.embedded_export.show()
        self.draw_quantization(record,metrics)

    def draw_quantization(self,record,metrics):
        import numpy as np
        from .signal_plot import configure_axis,plot_samples
        from .theme_tokens import COLORS as C

        source=self.quantization_source
        self.figure.clear();axes=self.figure.subplots(3,1)
        indices=record.output.axis
        stride=max(1,int(np.ceil(len(indices)/4096)))
        view=slice(None,None,stride)
        with np.errstate(over='ignore'):
            original=source.values.real[view]*float(record.specification.amplitude)
        if np.isfinite(original).all():
            plot_samples(axes[0],indices[view],original,discrete=True,label='Original escalada',color=C['muted'])
        plot_samples(axes[0],indices[view],record.output.values.real[view],discrete=True,label='Cuantizada',color=C['blue'])
        axes[0].legend()
        if record.error is not None:
            plot_samples(axes[1],indices[view],record.error.values.real[view],discrete=True,color=C['amber'])
        else:
            axes[1].text(.5,.5,'Error fuera del rango de la gráfica. Consultá el informe exacto.',
                         ha='center',va='center',transform=axes[1].transAxes,wrap=True)
        for axis,label in zip(axes[:2],('Amplitud','Error')):
            axis.set_ylabel(label);configure_axis(axis,discrete_index=True,label='Índice n (muestras)')
        distribution=metrics.get('distribution')
        if distribution is not None:
            axes[2].stairs(distribution['bin_counts'],distribution['bin_edges'],color=C['blue'],fill=True,alpha=.6)
        axes[2].set(xlabel='Error / máximo |error|',ylabel='Muestras')
        if stride>1:self.figure.suptitle(f'Vista temporal · una de cada {stride} muestras')
        self.figure.set_layout_engine('constrained');self.canvas._signallab_has_plot_result=True;self.canvas.draw_idle()
        refresh=getattr(self.canvas,'_signallab_plot_action_refresh',None)
        if refresh:refresh()
    def set_system(self,system,key=None):
        if system.domain!='digital':raise ValueError('Esta herramienta requiere H(z).')
        from .systems_panel import list_text
        if self.study.currentIndex()!=2:self.study.setCurrentIndex(1)
        self.b.setText(list_text(system.b));self.a.setText(list_text(system.a));self.parent_id=key;remember_system(self,system);self.structure.setCurrentIndex(0);self.update_structure()
    def choose(self):
        key=self.window.choose_record('system',domains=['digital'])
        if key:self.set_system(self.window.project.get(key),key)
    def calculate(self):
        try:
            study=self.study.currentIndex();snapshot=self.result_state.snapshot()
            if study==3:
                self.calculate_exact(snapshot)
                return
            if study==4:
                self.calculate_quantization(snapshot)
                return
            fixed=self.format.currentData()=='fixed';encoding=Encoding(self.format.currentData(),integer_field(self.integer_bits) if fixed else 2,integer_field(self.fractional_bits) if fixed else 14,self.rounding.currentData() if fixed else 'round')
            if study:
                system=read_system(self);preserve=self.structure.currentIndex()==0;parent=self.parent_id
                if study==2:
                    if fixed and self.operation_rounding.currentIndex()==2:
                        self.calculate_fixed_filter(system,encoding,preserve,snapshot)
                        return
                    from .systems_panel import parse_list
                    source=self.input.read();input_parent=self.input.reference_id;initial=parse_list(self.initial.text());tail=integer_field(self.tail);guard=integer_field(self.guard_bits) if fixed and self.operation_rounding.currentIndex()==0 else 0;overflow='saturate' if self.overflow.currentIndex()==0 or not fixed else 'wrap';operations=self.operation_rounding.currentIndex()==0
                    job=lambda:simulate(system,source,encoding,preserve_sections=preserve,initial=initial,tail=tail,guard_bits=guard,overflow=overflow,operations=operations)
                else:job=lambda:quantize_coefficients(system,encoding,preserve)
            else:
                source=self.value.text();parent=None;job=lambda:represent(source,encoding)
            def accept(result):
                simulation=result.get('simulation',False)
                self.embedded_export.hide()
                self._quantization_selection.hide();self.tabs.setTabText(self.output_index,'Salida y')
                self.result=result;self.report.set_readable(simulation_summary(result) if simulation else precision_summary(result));self.tabs.setCurrentIndex(0);self.tabs.setTabVisible(self.output_index,simulation)
                is_system='system' in result;self.tabs.setTabVisible(1,is_system);self.tabs.setTabVisible(2,is_system);self.actions.setVisible(is_system)
                if is_system:
                    original_key=self.window.publish(result['source'],operation='Entrada para precisión de coeficientes',parents=[parent] if parent else [])
                    self.result_id=self.window.publish(result['system'],operation='Cuantización de coeficientes',parents=[original_key]);self.actions.set_result(result['system'],self.result_id);self.table_model.set_rows(result['rows'],result['encoding']);figure_window=getattr(self.canvas,'_signallab_window',None)
                    if figure_window is not None:figure_window.setWindowTitle('Precisión de coeficientes · SignalLab')
                    self.draw()
                    if simulation:
                        source_key=self.window.publish(result['source_signal'],operation='Entrada de precisión finita',parents=[input_parent] if input_parent else [])
                        self.window.publish(result['output'],operation='Ejecución con precisión finita',parents=[original_key,self.result_id,source_key]);self.output_view.show_result(result['output'])
                        if figure_window is not None:figure_window.setWindowTitle('Ejecución con precisión finita · SignalLab')
                    self.window.publish({'format':result['encoding'].name,'metrics':result['metrics'],'report':self.report.toPlainText()},title='Ejecución con precisión finita' if simulation else 'Precisión de coeficientes',operation='Comparación de ejecución' if simulation else 'Comparación de almacenamiento',parents=[original_key,self.result_id])
                else:self.result_id=self.window.publish(result,title='Representación '+result['format'],operation='Representación numérica');self.table_model.set_rows([])
                self.export.setText('Exportar comparación CSV…' if simulation else 'Exportar coeficientes CSV…' if is_system else 'Exportar representación JSON…');self.export.setEnabled(True);self.result_state.accept(snapshot)
            self.window._run_operation('Calculando efectos de precisión…',job,accept)
        except Exception as exc:show_input_error(self,'Revisá el formato o la entrada',exc)
    def calculate_fixed_filter(self,system,base,preserve,snapshot):
        from .operation_provenance import content_digest

        request=self.fixed_filter_controls.request(base,self.initial,integer_field(self.tail,minimum=0),preserve)
        widths=self.fixed_filter_controls.sweep_widths()
        source=self.input.read(register=False)
        source_id,signature,source_parents=self.input.input_registration(source)
        revision=self.input.source_revision
        project=self.window.project
        parent=self.parent_id
        route=getattr(self.window,'current_operation',None)
        tool={'title':route[0],'route':list(route)} if route else None

        def accept(results):
            if project is not self.window.project:return
            system_id=parent
            system_parents=()
            result=results[0]
            if parent and content_digest(project.get(parent),lambda:None)!=result.source_hashes[0]:
                system_id=None
                system_parents=(parent,)
            captures=store_fixed_filter_sweep(project,system,source,results,system_id=system_id,source_id=source_id,
                                              system_parents=system_parents,source_parents=source_parents,tool=tool)
            ids=captures[0]
            if self.input.source_revision==revision and self.result_state.snapshot()==snapshot:
                self.input.remember_registration(ids['source_ids'][1],signature)
            self.result_id=ids['result_id']
            self.result=result.document()
            self._show_fixed_filter(result,ids,results if len(results)>1 else ())
            self.window.refresh_project()
            self.result_state.accept(snapshot)

        job=(lambda:sweep_accumulator(system,source,request,widths)) if widths else (lambda:(execute_filter(system,source,request),))
        self.window._run_operation('Ejecutando la realización en punto fijo…',job,accept)

    def _show_fixed_filter(self,result,ids,sweep=()):
        import numpy as np
        from .result_summary import number
        from .signal_plot import configure_axis,plot_samples
        from .theme_tokens import COLORS as C

        self._quantization_selection.hide()
        self.tabs.setCurrentIndex(0)
        self.tabs.setTabVisible(1,True);self.tabs.setTabVisible(2,False)
        self.tabs.setTabVisible(self.output_index,True);self.tabs.setTabText(self.output_index,'Valores de salida')
        self.actions.set_result(result.quantized_system,ids['system_id']);self.actions.show()
        self.output_view.show_content()
        self.output_view.bind_action_result(result.output,[ids['signal_id']])
        self.output_view.table_view.set_signals((result.output,));self.output_view.dft_axis.hide()
        self.output_view.label.setText(f'{len(result.output.values):,} muestras')
        self.output_view.views.setTabVisible(0,False);self.output_view.views.setTabVisible(self.output_view.table_index,True)
        self.output_view.views.setCurrentIndex(self.output_view.table_index)
        self.export.setText('Exportar códigos y estados JSON…');self.export.setEnabled(True)
        self.embedded_export.show()
        document=self.result
        cycle=document['cycle']
        if cycle and cycle['nonzero_state']:
            cycle_text=f"Ciclo confirmado de {cycle['period']} muestras a partir de una entrada nula desde n={cycle['zero_input_since']}."
        elif cycle:
            cycle_text='Los estados llegaron a cero con entrada nula.'
        else:
            cycle_text='El registro calculado no contiene una repetición de estado con entrada nula.'
        metrics=[]
        for name,title in [('total_error','Error total'),('arithmetic_error','Error por redondear durante la ejecución')]:
            row=document[name]
            metrics.append((title,f"{number(row['rms_error_over_scale'])} sobre escala {number(row['scale'])}" if row['compared'] else 'Sin referencia finita'))
        sections=[Section('Realización',rows=[('Estructura',STRUCTURE_LABELS[result.request.structure]),
                        ('Muestras',len(result.output.values)),('Estados',len(document['state_names'])),*metrics],
                        paragraphs=[cycle_text]),
                  Section('Conversión de coeficientes',paragraphs=[
                      'La estabilidad que se informa corresponde a los polos de cada sección lineal. La repetición de estados se observa en la ejecución con los cuantizadores activos.'],
                      rows=[(f"Sección {row['section']}",row['original_stability']+' → '+row['quantized_stability'])
                            for row in document['linearized']['sections']])]
        translated={'input':'Entrada','coefficient':'Coeficiente','product':'Producto','accumulator':'Acumulador',
                    'state':'Estado','output':'Salida'}
        affected=[row for row in document['conversions'] if row['overflows']]
        sections.append(Section('Desbordes',rows=[
            (f"S{row['section']} · {translated[row['boundary']]} {row['label']}".rstrip(),
             f"{row['overflows']}"+(f" · primero en n={row['first_overflow']}" if row['first_overflow'] is not None else ' · al inicializar'))
            for row in affected],paragraphs=[] if affected else ['Ningún desborde en el registro calculado.']))
        if sweep:
            rows=[]
            for run in sweep:
                values=run.document()
                metrics=values['arithmetic_error']
                error=number(metrics['rms_error_over_scale']) if metrics['compared'] else 'Indefinido'
                overflow=sum(row['overflows'] for row in values['conversions'] if row['boundary']=='accumulator')
                rows.append((run.request.formats.accumulator.name,f'{overflow} desbordes de suma · RMS/S {error}'))
            sections.append(Section('Barrido de acumuladores',rows=rows,paragraphs=[
                'La figura muestra el primer formato. Todas las salidas y sus códigos quedan disponibles en Resultados.']))
        self.report.set_readable(Summary('Realización en punto fijo',sections))
        self.figure.clear();axes=self.figure.subplots(2,1,sharex=True)
        indices=result.output.axis
        stride=max(1,int(np.ceil(len(indices)/4096)));view=slice(None,None,stride)
        for values,label,color in ((result.reference,'Referencia original',C['muted']),
                                   (result.storage_reference,'Coeficientes y datos cuantizados',C['green']),
                                   (result.output.values.real,'Realización',C['blue'])):
            data=values[view];valid=np.isfinite(data)
            if valid.any():plot_samples(axes[0],indices[view][valid],data[valid],discrete=True,label=label,color=color)
        error_metric=document['arithmetic_error']
        if error_metric['compared']:
            data=result.storage_reference[view];valid=np.isfinite(data);scale=error_metric['scale']
            plot_samples(axes[1],indices[view][valid],result.output.values.real[view][valid]/scale-data[valid]/scale,
                         discrete=True,color=C['amber'])
        axes[0].set_ylabel('Salida');axes[0].legend()
        axes[1].set_ylabel('Error aritmético / S')
        configure_axis(axes[1],discrete_index=True,label='Índice n (muestras)')
        if stride>1:self.figure.suptitle(f'Vista temporal · una de cada {stride} muestras')
        self.figure.set_layout_engine('constrained');self.canvas._signallab_has_plot_result=True;self.canvas.draw_idle()
        refresh=getattr(self.canvas,'_signallab_plot_action_refresh',None)
        if refresh:refresh()
    def calculate_exact(self,snapshot):
        request=self.exact_controls.request()
        project=self.window.project
        route=getattr(self.window,'current_operation',None)
        tool={'title':route[0],'route':list(route)} if route else None

        def shown(text):
            return text if len(text)<=96 else text[:40]+'…'+text[-40:]+' (completo en JSON)'

        def accept(result):
            if project is not self.window.project:return
            self._quantization_selection.hide()
            self.result_id=store_fixed(project,result,tool=tool)
            self.result=result.document()
            sections=[]
            for label,title in (('output','Resultado'),('product','Producto intermedio'),('accumulator','Acumulador')):
                item=getattr(result,label)
                if item is None:continue
                row=self.result[label]
                sections.append(Section(title,rows=[('Formato',item.word.encoding.name),('Valor exacto',shown(row['value'])),
                    ('Código entero',shown(row['code'])),('Código antes del ajuste',shown(row['raw_code'])),
                    ('Binario',binary_point(row['binary'],item.word.encoding.integer_bits,limit=96)),('Hexadecimal',shown(row['pattern'])),
                    ('Desbordó','Sí' if item.overflow else 'No')]))
            self.report.set_readable(Summary('Aritmética de punto fijo',sections))
            self.tabs.setCurrentIndex(0)
            for index in (1,2,self.output_index):self.tabs.setTabVisible(index,False)
            self.actions.hide()
            self.table_model.set_rows([])
            self.export.setText('Exportar aritmética JSON…')
            self.export.setEnabled(True)
            self.embedded_export.show()
            self.window.refresh_project()
            self.result_state.accept(snapshot)

        self.window._run_operation('Calculando aritmética exacta…',lambda:run_fixed(request),accept)
    def draw(self):
        import numpy as np
        from .theme_tokens import COLORS as C
        from .signal_plot import configure_axis,plot_samples
        if self.result.get('simulation'):
            self.draw_simulation();return
        data=self.result;self.figure.clear();axes=self.figure.subplots(3,1,sharex=True);w=data['omega']
        for system,h,label,color in [(data['source'],data['original_response'],'Original',C['muted']),(data['system'],data['stored_response'],'Coeficientes cuantizados',C['blue'])]:
            finite=np.isfinite(h);scale=max(1,float(np.max(abs(h.real[finite]),initial=0)),float(np.max(abs(h.imag[finite]),initial=0)));amplitude=abs(h/scale);valid=np.isfinite(h)&(amplitude>0)
            db=np.full(len(w),np.nan);db[valid]=20*np.log10(scale)+20*np.log10(amplitude[valid]);phase=np.full(len(w),np.nan);phase[valid]=np.angle(h[valid]);delay=system.group_delay(w)
            axes[0].plot(w,db,label=label,color=color);plot_samples(axes[1],w,phase,color=color,phase=True);axes[2].plot(w,delay,color=color)
        for axis,label in zip(axes,('Módulo (dB)','Fase principal (rad)','Retardo (muestras)')):axis.set_ylabel(label);axis.set_xlim(0,np.pi);axis.grid(alpha=.2)
        axes[0].legend();configure_axis(axes[2],units='rad/muestra',label='ω (rad/muestra)');self.figure.set_layout_engine('constrained');self.canvas.draw_idle()
    def draw_simulation(self):
        import numpy as np
        from .theme_tokens import COLORS as C
        from .signal_plot import configure_axis,plot_samples
        data=self.result;self.figure.clear();axes=self.figure.subplots(3,1,sharex=True);x=data['output'].axis
        for values,label,color in [(data['original_reference'],'Referencia original',C['muted']),(data['storage_reference'],'Sólo almacenamiento',C['green']),(data['output'].values,'Ejecución finita',C['blue'])]:
            plot_samples(axes[0],x,values.real,discrete=True,label=label,color=color);plot_samples(axes[1],x,values.imag,discrete=True,color=color)
        scale=data['arithmetic_metrics']['scale'];error=np.abs(data['output'].values/scale-data['storage_reference']/scale)
        plot_samples(axes[2],x,error,discrete=True,color=C['amber'])
        for axis,label in zip(axes,('Salida · parte real','Salida · parte imaginaria','|Error aritmético| / S')):
            axis.set_ylabel(label);configure_axis(axis,discrete_index=True,label='Índice n (muestras)');axis.grid(alpha=.2)
        axes[0].legend();self.figure.set_layout_engine('constrained');self.canvas.draw_idle()
    def export_result(self):
        if self.result is None:return
        system='system' in self.result
        path,_=QFileDialog.getSaveFileName(self,'Exportar último resultado','coeficientes.csv' if system else 'representacion.json','Tabla CSV (*.csv)' if system else 'Documento JSON (*.json)')
        if not path:return
        if not Path(path).suffix:path+='.csv' if system else '.json'
        try:
            from .atomic_file import atomic_text_file,write_json
            if system:
                if self.result.get('simulation'):
                    from .atomic_file import atomic_text_file
                    import numpy as np
                    with atomic_text_file(path,newline='') as stream:
                        writer=csv.writer(stream);writer.writerow(['n','entrada_q_real','entrada_q_imag','salida_real','salida_imag','referencia_original_real','referencia_original_imag','referencia_almacenada_real','referencia_almacenada_imag'])
                        for index,n in enumerate(self.result['output'].axis):
                            row=[int(n)]
                            for array in (self.result['input'],self.result['output'].values,self.result['original_reference'],self.result['storage_reference']):
                                value=array[index];row.extend((float(value.real),float(value.imag)) if np.isfinite(value) else ('',''))
                            writer.writerow(row)
                    return
                rows=self.result['rows']
                with atomic_text_file(path,newline='') as stream:
                    writer=csv.DictWriter(stream,fieldnames=list(rows[0]) if rows else ['coefficient']);writer.writeheader();writer.writerows(rows)
            else:write_json(path,self.result)
        except Exception as exc:QMessageBox.warning(self,'No se pudo exportar',str(exc))

    def export_embedded_result(self):
        from .embedded_exchange import bundle_from_calculation,export_embedded
        formats={'Binario SignalLab (*.bin)':'.bin','Encabezado C (*.h)':'.h','Tabla CSV (*.csv)':'.csv',
                 'Documento JSON (*.json)':'.json','Memoria hexadecimal (*.hex)':'.hex'}
        path,chosen=QFileDialog.getSaveFileName(self,'Exportar vectores embebidos','vectores.bin',';;'.join(formats))
        if not path:return
        if not Path(path).suffix:path+=formats.get(chosen,'.bin')
        suffix=Path(path).suffix.lower()
        ordering='little'
        if suffix in ('.bin','.h'):
            value,accepted=QInputDialog.getItem(self,'Orden de bytes','Guardar cada palabra en',
                                               ['Little-endian','Big-endian'],0,False)
            if not accepted:return
            ordering='big' if value=='Big-endian' else 'little'
        try:
            bundle=bundle_from_calculation(self.result,byte_order=ordering)
            if suffix=='.hex' and len(bundle.vectors)>1:
                name,accepted=QInputDialog.getItem(self,'Vector de memoria','Seleccioná el vector',
                                                  [vector.name for vector in bundle.vectors],0,False)
                if not accepted:return
                bundle=bundle.select(name)
            self.window._run_operation('Exportando las palabras exactas…',lambda:export_embedded(path,bundle),lambda result:None)
        except Exception as exc:
            QMessageBox.warning(self,'No se pudieron exportar los vectores',str(exc))
