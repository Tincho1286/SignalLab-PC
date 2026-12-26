from .numeric_input import real_field,integer_field,constant_value
from .validation import invalid, passive_fields, show_input_error
"""Menús de calculadoras independientes, con entradas y resultados locales."""
from dataclasses import asdict
import json
import hashlib
import weakref
import numpy as np
from PySide6.QtCore import Qt, QThreadPool, Signal as QtSignal
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,
    QLabel,QPushButton,QLineEdit,QComboBox,QGroupBox,QFormLayout,QScrollArea,
    QStackedWidget,QTabWidget,QPlainTextEdit,QFileDialog,QMessageBox,QButtonGroup,QInputDialog,QListWidget,QSplitter,QTabBar,QMenu,QCheckBox)
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from .ui import SignalLabWindow
from .design import configure_theme,STYLE,icon,action_title
from .engine import sequence_from_expression,sequence_from_values,evaluate_expression
from .model import Signal
from .storage import load_json,save_signal_file
from .atomic_file import write_json
from . import operations as ops
from . import continuous
from .systems_panel import SystemsPanel,parse_list
from .filters import Transfer
from .sampling_panel import SamplingPanel
from .fourier_panel import FourierPanel
from .symbolic_panel import SymbolicPanel
from .theory_panel import TheoryPanel
from .project import Project,encode
from .state_space import StateModel

from .navigation import MENUS
from . import __version__


def _available_signal_input(field, page):
    if field.isVisibleTo(page):
        return True
    stack = field.parentWidget()
    tabs = stack.parentWidget() if isinstance(stack,QStackedWidget) else None
    if not isinstance(tabs,QTabWidget) or not tabs.isVisibleTo(page):
        return False
    index = tabs.indexOf(field)
    return index >= 0 and tabs.isTabVisible(index) and tabs.isTabEnabled(index)
from .tool_descriptions import describe_tool
from .report_view import ReportView,report_panel
from .expression_editor import ExpressionEditor
from .result_summary import operation_label
from .signal_plot import validate_overlay

def signal_destinations(value,items):
    kind=value.data_kind
    if kind=='spectral_measurement':return []
    if kind=='harmonics':
        operation=value.metadata.get('operation')
        keys={('fourier',5)} if operation=='discrete_fourier_series' else {('fourier',4),('course_tools','lines')}
        if operation in ('continuous_fourier_series','discrete_fourier_series'):keys.add(('course_tools','band'))
        return [item for item in items if item[1:3] in keys]
    if kind=='dft_bins':return [item for item in items if item[1:3] in (('basic','idft'),('course_tools','band'))]
    if kind in {'density','spectral_lines'}:
        from .spectral_measurements import power_lines
        items=[item for item in items if item[1:3] not in (('inverse_dtft',0),('fourier',3),('fourier',6)) and (item[1:3]!=('course_tools','band') or kind=='density' or power_lines(value))]
    if value.domain=='frequency' and (kind not in {'spectrum','frequency_values'} or value.units not in {'rad/s','rad/muestra'}):
        items=[item for item in items if item[1:3]!=('fourier',6)]
    if value.domain=='frequency' and kind not in {'frequency_response','frequency_values'}:
        items=[item for item in items if item[1]!='frequency_filter']
    converters=[item for item in items if item[1:3] in (('converter',0),('experimental_wavelet',0))
                and kind=='temporal' and value.domain in ('continuous','discrete')]
    return converters+[item for item in items if (item[1:3]==('basic','idft') and ops.is_centered_dft(value)) or (item[1:3]==('transform_lab','z') and value.domain=='discrete') or (item[1]=='basic' and item[2] in ('generate','measures') and value.domain in {'continuous','discrete'}) or (item[1]=='dsp_extensions' and item[2] in ('hilbert','stft') and value.domain in {'continuous','discrete'}) or (item[1]=='frequency_filter' and value.domain in {'discrete','continuous','frequency'} and (value.domain!='frequency' or value.units in {'rad/s','rad/muestra'})) or item[3] in ({'discrete','pair'} if value.domain=='discrete' else {'continuous','continuous_pair'} if value.domain=='continuous' else set()) or (item[1]=='systems' and item[2]==9 and value.domain in {'discrete','continuous'}) or (item[1]=='course_tools' and item[2]=='band' and value.domain=='frequency' and value.units in {'rad/s','rad/muestra','Hz'}) or (item[1]=='correlation' and value.domain==('continuous' if item[2] else 'discrete')) or (item[1]=='signal_editor' and value.domain in {'discrete','continuous'}) or (item[1]=='rational_resampling' and value.domain=='discrete') or (item[1:3]==('sampling',5) and value.domain=='discrete') or (item[1:3]==('fourier',6) and value.domain in {'discrete','continuous','frequency'}) or (item[1]=='fourier' and item[2] in (3,6) and value.domain=='frequency' and (item[2]!=3 or value.units=='rad/s')) or (item[1]=='inverse_dtft' and value.domain=='frequency' and value.units=='rad/muestra') or ((item[1]=='signal_product' or item[1:3]==('basic','sum')) and value.domain in {'discrete','continuous'}) or (item[1:3]==('state_space','simulation') and value.domain in {'discrete','continuous'})]

def populate_signal_menu(menu,window,value,key):
    from .result_reuse import populate_destinations
    candidates=signal_destinations(value,[item for items in MENUS.values() for item in items])
    preferred = (('basic','idft'),) if ops.is_centered_dft(value) else ()
    groups, _ = populate_destinations(menu, candidates, lambda target: window.send_signal(value,key,target),
                                      preferred=preferred)
    if key is not None and hasattr(window,'focus_result'):
        from .workflow_desktop import add_workflow_actions
        add_workflow_actions(menu, window, key)
        menu.addAction('Ver en Resultados',lambda:window.focus_result(key))
    return groups


def system_destinations(value,items):
    keys={('system_analysis',0),('interconnection',0),('systems',9),('systems',6),('course_tools','convert'),('course_tools','gain')}
    if value.domain=='digital':keys|={('course_tools','phase'),('course_tools','inverse_z'),('sampling',5),('random_model','model')}
    if value.advance:keys={('system_analysis',0),('systems',6),('course_tools','inverse_z'),('course_tools','gain'),('course_tools','convert'),('interconnection',0)}
    return [item for item in items if item[1:3] in keys]


class LocalInput(QGroupBox):
    sourceChanged=QtSignal()
    def __init__(self,title,kind='discrete'):
        super().__init__(title);self.kind=kind;self.loaded=None;self.project_window=None;self.reference_id=None;self.loaded_reference_id=None;self.fingerprint=None;self._external_sources={};self._source_view=None;self._restoring_source=False
        self.source_revision=0
        form=QFormLayout(self);form.setProperty('stackFields',True);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.mode=QComboBox();self.mode.addItems(['Definir una fórmula','Ingresar muestras','Usar archivo o resultado anterior'])
        self.expression=ExpressionEditor('exp(-w^2)' if kind=='frequency' else 'cos(2*pi*t)' if kind=='continuous' else 'cos(pi*n/4)');self.expression.setProperty('variableHint','w' if kind=='frequency' else 't' if kind=='continuous' else 'n')
        self.samples=QLineEdit('1, 2, 1');self.samples.setToolTip('Pegá valores separados por coma, punto y coma o salto de línea. Se admiten pi, fracciones, 10^(-3) y complejos.');self.origin=QLineEdit('0');self.count=QLineEdit('64');self.step=QLineEdit('0.01')
        from .source_selector import SourceSelector
        self.entry_modes=SourceSelector(self.mode);form.addRow(self.entry_modes);form.addRow('X(ω), usar w como variable' if kind=='frequency' else 'x(t)' if kind=='continuous' else 'x[n]',self.expression);form.addRow('Valores separados por coma',self.samples)
        self.paste_button=QPushButton('Pegar datos…');self.paste_button.setToolTip('Revisar columnas, eje y valores antes de cargar el portapapeles.');self.paste_button.clicked.connect(self.paste_samples);form.addRow(self.paste_button)
        interval=QWidget();self.interval=interval;row=QHBoxLayout(interval);row.setContentsMargins(0,0,0,0);row.setSpacing(8)
        fields=[('Frecuencia inicial ω₀' if kind=='frequency' else 'Tiempo inicial t₀ (s)' if kind=='continuous' else 'Índice inicial n₀',self.origin),('Puntos N' if kind in ('continuous','frequency') else 'Muestras N',self.count)]
        if kind in ('continuous','frequency'):fields.append(('Paso Δω' if kind=='frequency' else 'Paso Δt (s)',self.step))
        axis_widgets={};self.coordinate_labels={}
        for title,field in fields:
            field.setAccessibleName(title)
            container=QWidget();column=QVBoxLayout(container);column.setContentsMargins(0,0,0,0);column.setSpacing(4)
            visible_title = {'Tiempo inicial t₀ (s)':'Inicio t₀ (s)', 'Frecuencia inicial ω₀':'Inicio ω₀'}.get(title,title)
            coordinate_label=QLabel(visible_title);coordinate_label.setWordWrap(True);coordinate_label.setToolTip(title)
            coordinate_label.setMinimumHeight(coordinate_label.fontMetrics().height()*(2 if len(fields)>2 else 1))
            self.coordinate_labels[field]=coordinate_label;column.addWidget(coordinate_label);field.setMaximumWidth(180);column.addWidget(field);row.addWidget(container);axis_widgets[field]=container
        form.addRow(interval)
        self.range_note=QLabel();self.range_note.setObjectName('inputGridPreview');self.range_note.setWordWrap(True);self.range_note.setToolTip('Última coordenada = inicio + (cantidad−1)·paso.');form.addRow(self.range_note)
        if kind=='frequency':
            self.frequency_units=QComboBox();self.frequency_units.addItems(['rad/s','rad/muestra']);form.addRow('Unidad del eje de frecuencia',self.frequency_units)
        if kind=='continuous':self.expression.setToolTip('Usá t en segundos. DiracDelta(t-a), dirac(t-a) e impulse(t-a) conservan posición y peso, incluso entre puntos. La última coordenada es inicio+(cantidad−1)·paso; los impulsos fuera de ese intervalo se informan aparte.')
        self.origin.setToolTip('Primer índice o coordenada del registro; no es la cantidad de valores.')
        self.count.setToolTip('Cantidad entera positiva. Última coordenada = inicio + (cantidad−1)·paso.')
        self.step.setToolTip('Separación positiva entre puntos. No es la frecuencia de muestreo.')
        self.file_note=QLabel();self.file_note.setTextFormat(Qt.TextFormat.PlainText);self.file_note.setWordWrap(True);form.addRow(self.file_note)
        from .wrapping_row import WrappingRow
        self.external_actions=WrappingRow()
        inspect=QPushButton('Revisar datos…');inspect.clicked.connect(self.inspect_loaded)
        clear=QPushButton('Quitar');clear.setToolTip('Quitar la entrada de este formulario.');clear.clicked.connect(lambda:self.clear_source())
        for button in (inspect,clear):self.external_actions.flow.addWidget(button)
        form.addRow(self.external_actions)
        load=QPushButton('Elegir archivo…');load.clicked.connect(self.open_file);form.addRow(load);self.file_button=load
        def update(index):
            self.change_source_view(self.entry_modes.view)
            form.setRowVisible(self.expression,index==0);form.setRowVisible(self.samples,index==1);form.setRowVisible(self.paste_button,index==1)
            form.setRowVisible(interval,index!=2);form.setRowVisible(self.range_note,index!=2 and not (index==0 and getattr(self,'series_analysis',False)));form.setRowVisible(self.file_note,index==2)
            if hasattr(self,'frequency_units'):
                form.setRowVisible(self.frequency_units,index!=2 and not self.frequency_units.property('fromDomain'))
            axis_widgets[self.count].setVisible((index==0 and not getattr(self,'series_analysis',False)) or index==1 and hasattr(self,'repeat_period') and self.repeat_period.isChecked());form.setRowVisible(load,index==2 and self.entry_modes.view==2)
            if hasattr(self,'recent'):form.setRowVisible(self.recent,index==2 and self.entry_modes.view==3);form.setRowVisible(self.browse_results,index==2 and self.entry_modes.view==3)
        self.entry_modes.viewChanged.connect(lambda:update(self.mode.currentIndex()))
        initial_mode=2 if kind=='import' else 0
        if initial_mode!=self.mode.currentIndex():self.mode.setCurrentIndex(initial_mode)
        else:update(initial_mode)
        from .input_grid import InputGrid
        self.input_grid=InputGrid(self)
    def enable_periodic_definition(self):
        form=self.layout()
        self.repeat_period=QCheckBox('Repetir un período en todo el eje')
        self.period=QLineEdit()
        self.period_origin=QLineEdit('0')
        index,_=form.getWidgetPosition(self.expression)
        form.insertRow(index+1,self.repeat_period)
        form.insertRow(index+2,'Período N (muestras)' if self.kind=='discrete' else 'Período T (s)',self.period)
        form.insertRow(index+3,'Inicio del período',self.period_origin)
        from .period_input import PeriodInput
        self.repeat_length=PeriodInput.for_formula(self.period,self.expression.text,lambda:self.kind,
                                                  self.expression.textChanged,active=False)
        self.repeat_period.setToolTip('La fórmula o las muestras describen un período. Inicio y cantidad del gráfico determinan la ventana visible.')
        def refresh(*_):
            formula=self.mode.currentIndex()==0
            available=self.mode.currentIndex() in (0,1)
            enabled=available and self.repeat_period.isChecked()
            self.repeat_length.set_active(formula and enabled)
            form.setRowVisible(self.repeat_period,available)
            form.setRowVisible(self.period,formula and enabled)
            choose_start=enabled and (not formula or self.repeat_length.suggestion is None)
            form.setRowVisible(self.period_origin,choose_start)
            self.period.setProperty('calculationInput',formula and enabled)
            self.period_origin.setProperty('calculationInput',choose_start)
            self.count.parentWidget().setVisible(formula or enabled)
        self.repeat_period.toggled.connect(refresh);self.repeat_period.toggled.connect(self.input_grid.schedule);self.mode.currentIndexChanged.connect(refresh);self.period.textChanged.connect(refresh);refresh()
        return [self.repeat_period,self.period,self.period_origin]
    def enable_discrete_series_period(self):
        from .period_input import PeriodInput

        self.series_analysis=True
        field=QLineEdit()
        form=self.layout()
        row,_=form.getWidgetPosition(self.interval)
        form.insertRow(row+1,'Período N (muestras)',field)
        def formula():
            if self.mode.currentIndex()==0:
                return self.expression.text()
            if self.mode.currentIndex()==2 and self.loaded is not None:
                return self.loaded.full_definition
            return None
        self.series_length=PeriodInput.for_formula(field,formula,lambda:'discrete',self.expression.textChanged,
                                                 self.mode.currentIndexChanged,self.sourceChanged,series=True)
        self.origin.setPlaceholderText('Automático · 0')
        self.origin.setToolTip('Si no indicás un inicio, se usa n=0. Para muestras importadas se conserva su índice original.')
        def refresh(*_):
            use_period=self.series_analysis and formula() is not None
            form.setRowVisible(field,use_period)
            field.setProperty('calculationInput',use_period)
            self.count.setProperty('calculationInput',not self.series_analysis and self.mode.currentIndex()==0)
            form.setRowVisible(self.range_note,self.mode.currentIndex()==1)
            self.count.parentWidget().setVisible(self.mode.currentIndex()==0 and not self.series_analysis)
        self.mode.currentIndexChanged.connect(refresh);self.sourceChanged.connect(refresh)
        self.refresh_series_fields=refresh
        refresh()
    def remember_external_source(self):
        if self._source_view in (2,3):self._external_sources[self._source_view]=(self.loaded,self.loaded_reference_id,self.reference_id,self.fingerprint)
    def change_source_view(self,view):
        if self._restoring_source:return
        changed=view!=self._source_view
        if changed:
            self.remember_external_source();self._source_view=view
            if view in (2,3):
                self.loaded,self.loaded_reference_id,self.reference_id,self.fingerprint=self._external_sources.get(view,(None,None,None,None));self.source_revision=getattr(self,'source_revision',0)+1;self.sourceChanged.emit()
        self.refresh_source_note()
        if hasattr(self,'recent'):self.refresh_recent()
    def refresh_source_note(self):
        if not hasattr(self,'file_note'):return
        if self.loaded is None:
            self.file_note.setText('Sólo se ofrecen registros compatibles con esta entrada.' if self.entry_modes.view==3 else 'Formatos de entrada: CSV, JSON y MATLAB (.mat o .m).');name='muted'
        else:
            from .result_summary import signal_record_rows
            value=self.loaded;origin='Resultado' if self.entry_modes.view==3 else 'Archivo'
            rows=signal_record_rows(value)
            domain,count,axis=(row[1] for row in rows[:3])
            self.file_note.setText(f'{value.name}\n{origin} · {domain}\n{rows[2][0]} {axis} · {count} valores');name='loadedSignal'
        self.file_note.setObjectName(name);self.file_note.style().unpolish(self.file_note);self.file_note.style().polish(self.file_note)
        self.layout().setRowVisible(self.external_actions,self.entry_modes.view in (2,3) and self.loaded is not None)

    def inspect_loaded(self):
        if self.loaded is not None and self.entry_modes.view in (2,3):
            from .signal_inspector import inspect_signal
            provenance='Resultados de la sesión' if self.entry_modes.view==3 else 'Archivo cargado'
            inspect_signal(self,self.loaded,provenance)
    def clear_source(self,view=None):
        self.entry_modes.select(view if view is not None else self.entry_modes.view if self.entry_modes.view in (2,3) else 2);self.loaded=None;self.loaded_reference_id=None;self.reference_id=None;self.fingerprint=None;self.remember_external_source();self.refresh_source_note();self.refresh_recent();self.source_revision=getattr(self,'source_revision',0)+1;self.sourceChanged.emit()
    def paste_samples(self):
        from PySide6.QtWidgets import QApplication
        from .sample_paste_dialog import PasteSignalDialog
        dialog=PasteSignalDialog(QApplication.clipboard().text(),self.kind if self.kind!='import' else 'discrete',self.origin.text(),self.step.text(),self.frequency_units.currentText() if hasattr(self,'frequency_units') else None,self)
        if dialog.exec():self.apply_pasted_signal(dialog.result_signal)

    def apply_pasted_signal(self,value):
        from .sample_paste import values_text
        self.validate_data_kind(value)
        if self.kind!='import' and value.domain!=self.kind:raise ValueError('El dominio de los datos no coincide con esta entrada.')
        self.samples.setText(values_text(value.values));self.origin.setText(str(value.origin));self.step.setText(str(value.step));self.count.setText(str(value.values.size));self.entry_modes.select(1)
        self.reference_id=None;self.fingerprint=None;self.source_revision=getattr(self,'source_revision',0)+1;self.sourceChanged.emit()

    def data_kinds(self):
        if hasattr(self,'accepted_kinds'):return self.accepted_kinds
        role=getattr(self,'role',None)
        if role=='frequency_response':return {'frequency_response','frequency_values'}
        if role=='series_coefficients':return {'harmonics','temporal'}
        if getattr(self,'dft_input',False):return {'temporal','dft_bins','spectrum'}
        if self.kind in ('continuous','discrete'):return {'temporal'}
        return None

    def set_role(self,role):
        self.role=role
        if hasattr(self,'recent'):self.refresh_recent()
        if self.kind=='frequency':self.layout().labelForField(self.expression).setText(('H(ω)' if role=='frequency_response' else 'X(ω)')+' · usar w como variable')
        if self.kind!='discrete':return
        coefficients=role=='series_coefficients'
        self.layout().labelForField(self.expression).setText('c[k]' if coefficients else 'x[n]')
        self.layout().labelForField(self.samples).setText('c[k₀], c[k₀+1], …' if coefficients else 'Valores separados por coma')
        self.coordinate_labels[self.origin].setText('Primer armónico k₀' if coefficients else 'Índice inicial n₀')
        self.coordinate_labels[self.count].setText('Coeficientes' if coefficients else 'Muestras N')
        self.input_grid.schedule()
    def open_file(self):
        try:
            from .data_import import load_signal
            value=load_signal(self,self.kind)
            if value is not None:self.set_source(value)
        except Exception as exc:QMessageBox.warning(self,'No se pudo importar',str(exc))
    def validate_data_kind(self,source):
        allowed=self.data_kinds()
        if allowed is not None and source.data_kind not in allowed:
            from .signal_semantics import require_frequency_response,require_temporal
            if getattr(self,'role',None)=='frequency_response':require_frequency_response(source)
            if allowed=={'temporal'}:require_temporal(source)
            raise ValueError('Los datos cargados no corresponden a esta operación.')

    def validate_source(self,source):
        self.validate_data_kind(source)
        accepts_centered = (getattr(self, 'dft_input', False) and ops.is_centered_dft(source)) or source.data_kind in getattr(self,'cross_domain_kinds',())
        if self.kind in ('continuous','discrete','frequency') and source.domain!=self.kind and not accepts_centered:
            raise ValueError('Esta entrada requiere '+('un espectro.' if self.kind=='frequency' else 'una señal continua.' if self.kind=='continuous' else 'una secuencia discreta.'))
        units=getattr(self,'accepted_units',None)
        if units is not None and source.units not in units:
            raise ValueError('La unidad del eje debe ser '+ ' o '.join(sorted(units))+'.')

    def set_source(self,source,reference_id=None,*,view=None):
        self.validate_source(source)
        self.entry_modes.select(view if view is not None else 3 if reference_id is not None else 2);self.mode.setCurrentIndex(2)
        self.reference_id=reference_id;self.loaded_reference_id=reference_id;self.fingerprint=None;self.loaded=source;self.remember_external_source();self.refresh_source_note();self.refresh_recent()
        self.source_revision=getattr(self,'source_revision',0)+1
        self.sourceChanged.emit()

    def load_expression(self, text, reference_id, *, conditions=(), frequency_condition='True', start=None):
        """Load a definition as given, with its own context and no draft repetition."""
        if hasattr(self, 'repeat_period'):
            self.repeat_period.setChecked(False)
        self.entry_modes.select(0)
        self.expression.setText(text)
        self._expression_origin = (self.expression.text(), reference_id)
        self._expression_conditions = tuple(conditions)
        self._expression_frequency_condition = frequency_condition
        if start is not None:
            self.origin.setText(str(start))
        self.fingerprint = None
        self.source_revision += 1
        self.sourceChanged.emit()

    def bind_project(self,window):
        self.project_window=window
        self.recent=QComboBox();self.recent.setAccessibleName('Señales recientes compatibles');self.recent.activated.connect(self.use_recent);self.layout().addRow('Reutilizar señal',self.recent)
        button=QPushButton('Explorar resultados…');self.browse_results=button;button.clicked.connect(self.choose_project);self.layout().addRow(button)
        self.layout().setRowVisible(self.recent,self.mode.currentIndex()==2 and self.entry_modes.view==3);self.layout().setRowVisible(button,self.mode.currentIndex()==2 and self.entry_modes.view==3)
        self.refresh_recent()

    def guide_controls(self):
        """Named widgets of this source editor for operation-specific help."""
        controls = {
            **dict(zip(('source_formula', 'source_samples', 'source_file', 'source_results'),
                       self.entry_modes.buttons)),
            **self.expression.guide_controls(),
            'samples': self.samples,
            'origin': self.origin,
            'count': self.count,
            'step': self.step,
        }
        if hasattr(self,'recent'):
            controls['recent']=self.recent
        if hasattr(self,'frequency_units'):
            controls['frequency_units']=self.frequency_units
        if hasattr(self,'series_length'):
            controls['series_length']=self.series_length.field
        return controls

    def refresh_recent(self):
        if not hasattr(self,'recent'):return
        from .reuse_sources import compatible
        constraints=self.source_constraints()
        self.recent.blockSignals(True);self.recent.clear();self.recent.addItem('Elegir una señal reciente…',None)
        records=reversed(self.project_window.project.headers('signal',include_archived=False))
        for record in records:
            info=self.project_window.project.describe(record['id'])
            if not compatible(info,**constraints):continue
            self.recent.addItem(f"{record['title']} · {info['count']:,} valores",record['id'])
            self.recent.setItemData(self.recent.count()-1,record['operation'],Qt.ItemDataRole.ToolTipRole)
            if self.recent.count()>20:break
        current=self.recent.findData(self.loaded_reference_id) if self.loaded is not None and self.entry_modes.view==3 else 0
        if current<0 and self.loaded_reference_id and any(record['id']==self.loaded_reference_id for record in self.project_window.project.headers('signal')):self.recent.addItem('Cargado · '+self.loaded.name,self.loaded_reference_id);current=self.recent.count()-1
        self.recent.setCurrentIndex(max(0,current));self.recent.setEnabled(self.recent.count()>1);self.recent.blockSignals(False)
    def use_recent(self,index):
        self._load_record(self.recent.itemData(index))

    def _load_record(self,key):
        if not key:return
        try:
            value=self.project_window.project.get(key)
            if not isinstance(value,Signal):raise ValueError('El registro seleccionado no es una señal.')
            self.set_source(value,key)
        except (KeyError,ValueError) as exc:
            self.refresh_recent()
            message='El resultado ya no está disponible. Elegí otra señal.' if isinstance(exc,KeyError) else str(exc)
            QMessageBox.warning(self,'No se pudo cargar la señal',message)

    def source_constraints(self):
        dft=bool(getattr(self,'dft_input',False))
        domains=['discrete','frequency'] if dft else [self.kind] if self.kind in ('continuous','discrete','frequency') else None
        return dict(domains=domains,dft_input=dft,data_kinds=self.data_kinds(),cross_domain_kinds=getattr(self,'cross_domain_kinds',()),
                    units=getattr(self,'accepted_units',None))

    def choose_project(self):
        key=self.project_window.choose_record('signal',**self.source_constraints())
        self._load_record(key)
    def read(self, *, register=True):
        value=self._read()
        origin=getattr(self,'_expression_origin',None)
        if self.mode.currentIndex()==0 and origin and origin[0]==self.expression.text():
            if getattr(self,'_expression_conditions',()):
                value.metadata['source_conditions']=list(self._expression_conditions)
            condition=getattr(self,'_expression_frequency_condition','True')
            if condition!='True':
                value.metadata['source_frequency_condition']=condition
        if register and self.project_window:
            key, signature, parents = self.input_registration(value)
            if key is None:
                key = self.project_window.publish(value, operation='Entrada: '+self.title(), parents=parents)
            self.remember_registration(key, signature, value=value)
        return value

    def input_registration(self, value):
        loaded = self.mode.currentIndex() == 2
        derived = self._regenerated_period(value)
        if loaded and self.loaded_reference_id and not derived:
            return self.loaded_reference_id, self.fingerprint, ()
        header=json.dumps(dict(origin=value.origin,step=value.step,units=value.units,name=value.name,domain=value.domain,expression=value.expression,metadata=value.metadata),sort_keys=True,allow_nan=False)
        signature = (header, hashlib.sha256(memoryview(value.values)).digest())
        if signature == self.fingerprint:
            return self.reference_id, signature, ()
        origin = getattr(self, '_expression_origin', None)
        if derived and self.loaded_reference_id:
            parents = (self.loaded_reference_id,)
        else:
            parents = (origin[1],) if self.mode.currentIndex()==0 and origin and origin[1] and origin[0]==self.expression.text() else ()
        return None, signature, parents

    def capture_input(self):
        """Read a draft now and register it only on successful calculation."""
        value = self.read(register=False)
        if self.project_window is None:
            return value, lambda: None
        key, signature, parents = self.input_registration(value)
        operation = 'Entrada: ' + self.title()
        view = self.entry_modes.view
        revision = getattr(self, 'source_revision', 0)
        publish = getattr(self.project_window, 'publish_input', self.project_window.publish)

        def register():
            recorded = key if key is not None else publish(value, operation=operation, parents=parents)
            if self.entry_modes.view == view and getattr(self, 'source_revision', 0) == revision:
                self.remember_registration(recorded, signature, value=value)
            return recorded

        return value, register

    def _regenerated_period(self, value):
        return (self.mode.currentIndex() == 2 and getattr(self, 'series_analysis', False)
                and self.loaded is not None and self.loaded.full_definition and value is not self.loaded)

    def remember_registration(self, key, signature, *, value=None):
        self.reference_id, self.fingerprint = key, signature
        if self.mode.currentIndex()==2 and (value is None or not self._regenerated_period(value)):
            self.loaded_reference_id = key
    def _read(self):
        mode=self.mode.currentIndex()
        if mode==2:
            if self.loaded is None:raise ValueError('Elegí una señal compatible en Resultados.' if self.entry_modes.view==3 else 'Elegí un archivo de señal antes de calcular.')
            self.validate_data_kind(self.loaded)
            if getattr(self,'series_analysis',False) and self.loaded.full_definition:
                from .system_clock import complex_baseband_clock, reindex_clock
                self.series_length.text()
                count=integer_field(self.series_length.field,minimum=1)
                source = self.loaded
                metadata = reindex_clock(source.metadata, 0, count)
                metadata.update(complex_baseband_clock(source.metadata, metadata.get('sample_rate_hz')))
                for key in ('amplitude_units', 'periodic_definition', 'full_axis_definition'):
                    if key in source.metadata:
                        metadata[key] = source.metadata[key]
                if 'source_conditions' in source.metadata:
                    metadata['source_conditions'] = list(source.metadata['source_conditions'])
                period = sequence_from_expression(source.full_definition,source.origin,count,name=source.name)
                period.units = source.units
                period.metadata.update(metadata)
                return period
            return self.loaded
        expression=self.expression.text()
        periodic=hasattr(self,'repeat_period') and self.repeat_period.isChecked()
        if mode == 0 and not expression.strip():
            invalid(self.expression, 'ingresá la fórmula de un período.' if periodic else 'ingresá la fórmula de la señal.')
        if mode == 1 and not self.samples.text().strip():
            invalid(self.samples, 'ingresá al menos una muestra.')
        definition_key='periodic_definition' if periodic else None
        if periodic:
            variable='n' if self.kind=='discrete' else 't'
            if mode==0:
                period=self.repeat_length.text()
                if self.repeat_length.suggestion is None:
                    expression=f'Repeat(({expression}), {variable}, ({period}), ({self.period_origin.text()}))'
            else:
                from .engine import sequence_parts
                samples=', '.join('('+value+')' for value in sequence_parts(self.samples.text()))
                spacing=f', ({self.step.text()})' if variable=='t' else ''
                expression=f'RepeatSamples({variable}, ({self.period_origin.text()}), ({samples},){spacing})'
        elif mode==0 and self.kind in ('continuous','discrete'):
            from .periodic_signals import waveform_definition_key
            definition_key=waveform_definition_key(expression,self.kind)
        if self.kind in ('continuous','frequency'):
            origin=real_field(self.origin);step=real_field(self.step,minimum=0,strict=True)
            if mode==0 or periodic:
                count=integer_field(self.count,minimum=1)
                from .resources import ensure_working_set
                ensure_working_set(count)
                from .continuous_expression import sample_continuous,has_dirac
                if self.kind=='continuous':
                    if mode==0:
                        from .temporal_domain import validate_start
                        validate_start(self,repeated=periodic and self.repeat_length.suggestion is None)
                    result=sample_continuous(expression,origin,step,count)
                    if definition_key:result.metadata[definition_key]=expression
                    return result
                if has_dirac(self.expression.text()):raise ValueError('Un impulso en frecuencia es una distribución. Usá Fourier algebraica o sus series; esta entrada numérica requiere valores ordinarios de X(ω).')
                values=evaluate_expression(self.expression.text(),origin+step*np.arange(count))
            else:values=sequence_from_values(self.samples.text(),0).values
            return Signal(values,origin,step,self.frequency_units.currentText() if self.kind=='frequency' else 's','X(ω)' if self.kind=='frequency' else 'x(t)',self.kind,self.expression.text() if mode==0 else '')
        count_field=self.count
        if mode==0 and getattr(self,'series_analysis',False):
            self.series_length.text()
            count_field=self.series_length.field
        series=hasattr(self,'series_length')
        origin=integer_field(self.origin,default=0 if series else None)
        if mode==0:
            from .temporal_domain import validate_start
            validate_start(self,repeated=periodic and self.repeat_length.suggestion is None,default=0 if series else None)
        result=(sequence_from_expression(expression,origin,integer_field(count_field,minimum=1)) if mode==0 or periodic else sequence_from_values(self.samples.text(),origin))
        if definition_key:result.metadata[definition_key]=expression
        return result

class ResultView(QWidget):
    def __init__(self,details=True,*,physical_samples=False,defer_plot=True):
        super().__init__();self.result=None;self.result_ids=[];self.expression_key=None;self.details=details;self.show_action_bar=True;layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);root=layout
        self.physical_samples=physical_samples
        self.record_tab=None
        self.defer_plot=defer_plot;self._plot_pending=False
        from .active_stack import ActiveTabs
        self.views=ActiveTabs();layout.addWidget(self.views,1);plot=QWidget();layout=QVBoxLayout(plot);self.views.addTab(plot,'Gráfico')
        from .result_toolbar import ResultActionBar,attach
        self.actions=ResultActionBar();self.actions.result_view=self;bar=self.actions.layout()
        self.label=QLabel('El resultado aparecerá aquí.');self.label.setWordWrap(True);root.insertWidget(0,self.label)
        self.send=QPushButton('Usar señal en…');self.send.setProperty('actionRole','reuse');self.send.setEnabled(False);self.send_menu=QMenu(self.send);self.send.setMenu(self.send_menu);self.send_menu.aboutToShow.connect(self.prepare_send);bar.addWidget(self.send)
        self.cas_button=QPushButton('Enviar a CAS');self.cas_button.setProperty('actionRole','cas');self.cas_button.setEnabled(False)
        self.cas_menu=QMenu(self.cas_button);self.cas_button.setMenu(self.cas_menu)
        self.cas_menu.aboutToShow.connect(self.prepare_cas);bar.addWidget(self.cas_button)
        self.save=QPushButton('Exportar datos…');self.save.setEnabled(False);self.save.clicked.connect(self.export);bar.addWidget(self.save);bar.addStretch();root.insertWidget(0,self.actions);attach(self.views,self.actions)
        self.plot_mode=QComboBox();self.plot_mode.addItems(['Módulo y fase','Parte real e imaginaria']);self.plot_mode.setAccessibleName('Representación del resultado');self.plot_mode.currentIndexChanged.connect(self.draw_signal);layout.addWidget(self.plot_mode)
        self.dft_axis=QComboBox()
        self.dft_axis.addItems(['Frecuencia ω (rad/muestra)','Índice k centrado'])
        self.dft_axis.setAccessibleName('Eje horizontal de la DFT')
        self.dft_axis.setToolTip('Elegí la unidad del gráfico y de la tabla de valores.')
        self.dft_axis.hide()
        self.dft_axis.currentIndexChanged.connect(self.update_dft_axis)
        root.insertWidget(1,self.dft_axis)
        self.figure=Figure(figsize=(7,3));self.canvas=FigureCanvasQTAgg(self.figure);self.canvas.setMinimumHeight(260);layout.addWidget(NavigationToolbar2QT(self.canvas,self));layout.addWidget(self.canvas,1)
        from .figure_representation import register_choices
        register_choices(self.canvas, ('Componentes', self.plot_mode), ('Eje horizontal', self.dft_axis))
        self.text=ReportView();self.views.addTab(report_panel(self.text),'Informe');self.views.setTabVisible(1,details)
        from .result_table import ResultTable
        self.table_view=ResultTable();self.table_view.link_figure(self.canvas,prepare=self.plot_canvas);self.table_index=self.views.addTab(self.table_view,'Valores');self.views.setTabVisible(self.table_index,False)
        self.details_view=ReportView();self.details_index=self.views.addTab(report_panel(self.details_view),'Datos del cálculo');self.views.setTabVisible(self.details_index,False)
        if not details:self.views.tabBar().hide()
        from PySide6.QtWidgets import QSizePolicy
        self.empty=QLabel('Los resultados aparecen al calcular.');self.empty.setObjectName('resultEmpty');self.empty.setWordWrap(True);self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter);self.empty.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding);root.insertWidget(2,self.empty,1);self.views.hide();self.actions.setVisible(self.show_action_bar);self.label.hide()
        self.development=ReportView();self.development_index=self.views.addTab(report_panel(self.development),'Desarrollo');self.views.setTabVisible(self.development_index,False)
        if details:self.views.setCurrentIndex(1)
    @property
    def expression_key(self):
        return self.formula_keys[0][1] if self.formula_keys else None

    @expression_key.setter
    def expression_key(self, key):
        self.formula_keys = [('Fórmula del resultado', key)] if key is not None else []

    def show_content(self):
        self.empty.hide();self.views.show();self.label.show();self.actions.setVisible(self.show_action_bar)
    def install_record_tab(self,tabs,canvas,prepare):
        from .result_table import ResultTable
        table=ResultTable()
        table.link_figure(canvas,prepare=prepare)
        index=tabs.addTab(table,'Registro numérico')
        self.record_tab=(tabs,index,table)
        tabs.setTabVisible(index,False)

    def refresh_record_tab(self,result):
        if self.record_tab is None:return
        tabs,index,table=self.record_tab
        sources=result if isinstance(result,tuple) else (result,)
        records=tuple(source for source in sources if isinstance(source,Signal))
        table.set_signals(records)
        tabs.setTabVisible(index,bool(records))

    def bind_action_result(self,result,keys=(),*,exportable=True):
        """Bind captured output to commands without rebuilding its plot or report."""
        from .cas_transfer import can_send
        from .result_expressions import expression_result
        if result is not self.result:self.cancel_pending_plot()
        self.result=result;self.result_ids=list(keys);self.expression_key=None;values=result if isinstance(result,tuple) else (result,);numeric=all(isinstance(value,Signal) for value in values);window=self.window();formula=expression_result(result)
        if formula is not None and keys:self.expression_key=keys[0]
        reusable=(numeric and hasattr(window,'send_signal')) or self.expression_key is not None
        self.send.setText('Usar expresión en…' if self.expression_key else 'Usar filtro en…' if numeric and values[0].data_kind=='frequency_response' else 'Usar señal en…' if numeric and values[0].data_kind=='temporal' else 'Usar resultado en…');self.send.setEnabled(reusable);self.send.setVisible(reusable)
        cas=hasattr(window,'open_cas') and can_send(result);self.cas_button.setEnabled(cas);self.cas_button.setVisible(cas);self.save.setEnabled(exportable);self.actions.setVisible(self.show_action_bar)
        self.refresh_record_tab(result)
    def clear_result(self,message='El resultado aparecerá después de calcular.'):
        self.cancel_pending_plot()
        self.result=None;self.result_ids=[];self.expression_key=None
        self.refresh_record_tab(None)
        for button in (self.send,self.cas_button,self.save):button.setEnabled(False)
        self.figure.clear();self.canvas._signallab_has_plot_result=False;self.canvas.draw_idle()
        refresh=getattr(self.canvas,'_signallab_plot_action_refresh',None)
        if refresh is not None:refresh()
        self.table_view.set_signals(());self.dft_axis.hide();self.views.hide();self.actions.setVisible(self.show_action_bar);self.empty.setText(message);self.empty.show();self.label.hide()
    def show_result(self,result,*,source=None,operation=None,summary=None):
        self.operation=operation
        candidates=result if isinstance(result,tuple) else (result,)
        if all(isinstance(value,Signal) for value in candidates):validate_overlay(candidates)
        self.cancel_pending_plot()
        self.show_content();self.result=result;self.expression_key=None;self.save.setEnabled(True);self.figure.clear()
        signals=result if isinstance(result,tuple) else (result,)
        numeric=all(isinstance(value,Signal) for value in signals)
        self.dft_axis.setVisible(numeric and all(ops.is_centered_dft(value) for value in signals))
        self.table_view.set_signals(self.displayed_signals() if numeric else ())
        self.refresh_record_tab(result)
        self.views.setTabVisible(self.table_index,numeric)
        self.views.setTabVisible(0,numeric);self.views.setTabVisible(1,self.details or not numeric);self.views.setTabVisible(self.details_index,self.details and numeric and any(signal.metadata for signal in signals));self.views.tabBar().show()
        window=self.window();self.result_ids=[window.published_signal_id(value) if isinstance(value,Signal) and hasattr(window,'published_signal_id') else None for value in signals]
        from .cas_transfer import can_send
        reusable=isinstance(signals[0],Signal) and hasattr(window,'send_signal')
        self.send.setText('Usar filtro en…' if numeric and signals[0].data_kind=='frequency_response' else
                          'Usar señal en…' if numeric and signals[0].data_kind=='temporal' else 'Usar resultado en…')
        self.send.setEnabled(reusable);self.send.setVisible(reusable)
        cas=hasattr(window,'open_cas') and can_send(result)
        self.cas_button.setEnabled(cas);self.cas_button.setVisible(cas)
        if isinstance(signals[0],Signal):
            domain=signals[0].domain
            if getattr(self,'_shown_domain',None)!=domain:
                self.plot_mode.blockSignals(True);self.plot_mode.setCurrentIndex(0 if domain=='frequency' else 1);self.plot_mode.blockSignals(False)
            self._shown_domain=domain
            self.request_plot()
            self.label.setText(f'Resultado · {signals[0].values.size:,} valores')
            from .result_summary import signal_summary
            self.text.set_readable(summary or signal_summary(result,operation),defer=True)
            self.details_view.setPlainText('\n\n'.join(f'{x.name}\n'+json.dumps(
                {key:value for key,value in x.metadata.items() if key!='calculated_formula'},ensure_ascii=False,indent=2) for x in signals),defer=True)
        else:
            from dataclasses import is_dataclass
            from .result_summary import measurement_summary,calculation_summary
            payload=asdict(result) if is_dataclass(result) else result
            if summary is None:
                structured=measurement_summary(payload,source) or calculation_summary(payload)
                document=json.dumps(payload,ensure_ascii=False,indent=2)
                if structured is not None:self.text.set_readable(structured,defer=True)
                else:self.text.setPlainText(document)
                self.details_view.setPlainText(document,defer=True)
            else:
                self.text.set_readable(summary,defer=True)
                self.details_view.clear()
            self.label.setText('Resultado del cálculo');self.views.setCurrentIndex(1)
        steps=[step for value in signals if isinstance(value,Signal) for step in value.metadata.get('derivation',[]) if value.metadata.get('derivation_operation',value.metadata.get('operation'))==value.metadata.get('operation')]
        if isinstance(result,dict) and result.get('procedure'):
            from .procedure import views
            steps+=views(result['procedure'])
        if steps:
            from .transform_steps import summary as steps_summary
            self.set_development(steps_summary(steps))
        else:
            self.set_development(None)
        if numeric and self.details and self.views.currentIndex()==0:self.views.setCurrentIndex(1)
        self.canvas.draw_idle()

    def set_development(self, summary):
        if summary is not None:
            self.development.set_readable(summary, defer=True)
        self.views.setTabVisible(self.development_index, summary is not None)

    def present_report(self):
        """Select the report after a synchronous calculation publishes a result."""
        if self.views.isTabVisible(1) and self.views.isTabEnabled(1):
            self.views.setCurrentIndex(1)

    def set_procedure(self,records):
        from .procedure import views
        from .transform_steps import summary
        self.set_development(summary(views(records)) if records else None)
    def displayed_signals(self):
        signals=self.result if isinstance(self.result,tuple) else (self.result,)
        if self.physical_samples and all(isinstance(signal, Signal) for signal in signals):
            from .signal_figure import clock_time_view
            return tuple(clock_time_view(signal) for signal in signals)
        if self.dft_axis.currentIndex()!=1 or not all(ops.is_centered_dft(signal) for signal in signals):
            return signals
        # Share the calculated coefficients. Only the view uses integer coordinates.
        from .signal_figure import centered_bins_view
        return tuple(centered_bins_view(signal) for signal in signals)

    def update_dft_axis(self,*_):
        if not self.dft_axis.isHidden():
            self.table_view.set_signals(self.displayed_signals(),preserve_position=True)
            self.request_plot()

    def cancel_pending_plot(self):
        if self._plot_pending:
            self._plot_pending=False
            self.canvas._signallab_prepare_plot=None

    def request_plot(self):
        """For detached figures keep the data ready, without creating hidden axes."""
        window=getattr(self.canvas,'_signallab_window',None)
        if (self.defer_plot and getattr(self.canvas,'_signallab_explicit_plot',False)
                and callable(getattr(self.canvas,'_signallab_build_window',None))
                and (window is None or not window.isVisible())):
            self.figure.clear()
            self._plot_pending=True
            self.canvas._signallab_has_plot_result=False
            self.canvas._signallab_prepare_plot=self.prepare_plot
            refresh=getattr(self.canvas,'_signallab_plot_action_refresh',None)
            if refresh is not None:refresh()
        else:
            self.draw_signal()

    def prepare_plot(self,present=None):
        if self._plot_pending:
            self.cancel_pending_plot()
            self.draw_signal()
        if present is not None:present()

    def plot_canvas(self):
        self.prepare_plot()
        return self.canvas

    def draw_signal(self,*_):
        if self.result is None:return
        result=self.result if isinstance(self.result,tuple) else (self.result,)
        if not isinstance(result[0],Signal):return
        self.cancel_pending_plot()
        from .signal_figure import draw_signal_figure, polar_label
        signals=self.displayed_signals()
        self.plot_mode.setItemText(0,polar_label(signals))
        labels = getattr(self, 'plot_labels', {})
        if labels:
            from copy import copy
            plotted = []
            original = self.result if isinstance(self.result, tuple) else (self.result,)
            for signal, owner in zip(signals, original, strict=True):
                if id(owner) in labels:
                    signal = copy(signal)
                    signal.name = labels[id(owner)]
                plotted.append(signal)
            signals = plotted
        draw_signal_figure(self.figure,signals,polar=self.plot_mode.currentIndex()==0,
                           select_indices=SignalLabWindow._plot_indices,sampled_time=self.physical_samples)
        # Detached figures compute their final constrained layout at the real
        # viewport size. A preliminary tight layout at the placeholder size
        # would render text twice and can shrink scientific labels needlessly.
        if self.figure.get_layout_engine() is None and not getattr(self.canvas,'_signallab_layout',False):self.figure.tight_layout()
        self.canvas.draw_idle()
    def prepare_cas(self):
        self.cas_menu.clear();window=self.window()
        from .cas_transfer import send_to_cas,can_send
        for label, key in self.formula_keys:
            self.cas_menu.addAction(label,lambda checked=False,k=key:send_to_cas(window,k))
        values=self.result if isinstance(self.result,tuple) else (self.result,)
        for index,value in enumerate(values):
            if not can_send(value):continue
            key=self.result_ids[index] if index<len(self.result_ids) else None
            label=value.name if isinstance(value,Signal) and len(values)>1 else 'Muestras del resultado' if isinstance(value,Signal) else 'Resultado calculado'
            self.cas_menu.addAction(label,lambda checked=False,k=key,v=value:send_to_cas(window,k,value=v))

    def prepare_send(self):
        self.send_menu.clear();self.send_menu_refs=[];self.send_action_refs=[];window=self.window()
        signals=self.result if isinstance(self.result,tuple) else (self.result,)
        if self.formula_keys:
            from .result_expressions import populate_reuse_menu
            for label, key in self.formula_keys:
                formula=self.send_menu.addMenu(label)
                populate_reuse_menu(formula,window,key)
                self.send_menu_refs.append(formula)
        if not all(isinstance(value,Signal) for value in signals):return
        for index,value in enumerate(signals):
            if not isinstance(value,Signal):continue
            root=self.send_menu.addMenu(value.name) if len(signals)>1 else self.send_menu
            self.send_menu_refs.append(root)
            self.send_menu_refs.extend(populate_signal_menu(root,window,value,self.result_ids[index]))
            self.send_action_refs.extend(root.actions())
        self.send_action_refs.extend(self.send_menu.actions())
    def export(self):
        from .data_import import SIGNAL_EXPORTS, signal_export_path, confirm_export_target
        result=self.result
        operation=getattr(self,'operation',None)
        path,selected_filter=QFileDialog.getSaveFileName(self,'Exportar este resultado','resultado',SIGNAL_EXPORTS if isinstance(result,(Signal,tuple)) else 'JSON (*.json)')
        if not path:return
        try:
            chosen=path
            path=signal_export_path(path,selected_filter)
            if not isinstance(result,tuple) and not confirm_export_target(self,chosen,path):return
            if isinstance(result,Signal):save_signal_file(result,path)
            else:
                if isinstance(result,tuple):
                    labels=['par','impar'] if operation=='parity' and len(result)==2 else [str(i+1) for i in range(len(result))]
                    from .batch_export import export_batch
                    targets = export_batch(path, labels, result, save_signal_file, self._export_conflicts)
                    if targets:
                        self._show_export_paths(targets)
                else:
                    from dataclasses import is_dataclass
                    write_json(path,asdict(result) if is_dataclass(result) else result)
        except Exception as exc:QMessageBox.warning(self,'No se pudo guardar',str(exc))

    def _export_conflicts(self, conflicts):
        dialog = QMessageBox(self)
        dialog.setWindowTitle('Exportar señales')
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText('Ya existen estos destinos:\n' + '\n'.join(p.name for p in conflicts))
        rename = dialog.addButton('Renombrar todo el lote', QMessageBox.ButtonRole.AcceptRole)
        replace = dialog.addButton('Reemplazar archivos', QMessageBox.ButtonRole.DestructiveRole)
        dialog.addButton(QMessageBox.StandardButton.Cancel)
        dialog.setDefaultButton(rename)
        try:
            dialog.exec()
            if dialog.clickedButton() is replace:
                return 'replace'
            if dialog.clickedButton() is rename:
                return 'rename'
            return 'cancel'
        finally:
            dialog.deleteLater()

    def _show_export_paths(self, targets):
        window = self.window()
        if isinstance(window, QMainWindow):
            window.statusBar().showMessage('Archivos guardados · ' + ', '.join(p.name for p in targets))

class LocalContext:
    def __init__(self,window,source,output):
        self.window=window;self.source=source;self.output=output;self.result=None;self.saved=[];self.tool_title="";self.parents=[];self.ready=False;self.system_id=None
        self.tabs=self;self.sampling_tab=0;self.prepare_system=lambda panel:None
    @property
    def signal(self):return self.source.read() if self.source else None
    def capture_signal(self):
        return self.source.capture_input() if self.source else (None, None)
    def setCurrentIndex(self,index):pass  # Los paneles antiguos no cambian la navegación del menú.
    def _run_operation(self,message,function,callback,*,register_source=None):
        parents=[self.source.reference_id] if register_source is None and self.source and self.source.reference_id else []
        if self.system_id:parents.append(self.system_id)
        state=getattr(self,'result_state',None);snapshot=state.snapshot() if state is not None else None
        def accept(result):
            if register_source is not None:
                parent = register_source()
                if parent is not None:
                    parents.insert(0,parent)
            self.parents=parents;self._receiving=True
            try:callback(result)
            finally:self._receiving=False
            if state is not None:state.accept(snapshot)
        return self.window._run_operation(message,function,accept)
    def _persist_signal(self,result):
        self.saved.append(result)
        return self.window.publish(result,operation=self.tool_title,parents=self.parents)
    def _remember_signal(self,result):
        self.result=result
        key=self._persist_signal(result);self.output.bind_action_result(result,[key])
        from .finite_formula import publish
        self.output.expression_key=publish(self.window,result,parent=key,operation=self.tool_title)
    def _remember_system(self,system):
        if self.ready:
            self.system_id=self.window.publish(system,operation=self.tool_title,parents=self.parents)
            self.last_system=system;self.last_system_id=self.system_id
    def _remember_fir_design(self,design):
        from .dsp_application import store_fir_design
        self.system_id,_=store_fir_design(self.window.project,design)
        self.last_system=design.transfer;self.last_system_id=self.system_id
        self.window.refresh_project()
    def _remember_calculation(self,result,*,input_parents=()):
        if hasattr(self,'result_state') and not getattr(self,'_receiving',False):self.result_state.accept(self.result_state.snapshot())
        parents=tuple(dict.fromkeys((*self.parents,*input_parents)))
        key=self.window.publish(result,title=self.tool_title,operation=self.tool_title,parents=parents);self.output.bind_action_result(result,[key],exportable=False)
        for button in getattr(self,'result_export_actions',()):button.setEnabled(True)
    def _set_signal(self,result,*,additional=()):
        self._remember_signal(result)
        formula_key=self.output.expression_key
        for signal in additional:self._persist_signal(signal)
        self.output.show_result((result,*additional) if additional else result)
        self.output.expression_key=formula_key
        self.output.show()
        if hasattr(self,'on_result'):self.on_result()
    _plot_indices=staticmethod(SignalLabWindow._plot_indices)

class ToolPage(QWidget):
    def __init__(self,window,item,*,parent=None):
        super().__init__(parent);self.tool_item=item;title,kind,index,input_kind=item;self.context=None
        root=QVBoxLayout(self);root.setContentsMargins(0,0,0,0)
        help_button=QPushButton("Ayuda de esta herramienta");help_button.setIcon(icon("book"));help_button.clicked.connect(lambda:window.show_tool_help(item));help_button.hide()
        if kind=='tool_group':
            from .grouped_tool import GroupedTool
            self.panel=GroupedTool(window,index);root.addWidget(self.panel);return
        if kind=='filter_lab':
            from .filter_lab import FilterLab
            self.panel=FilterLab(window);root.addWidget(self.panel);return
        if kind=='transform_lab':
            from .transform_lab import TransformLab
            self.panel=TransformLab(window,index);root.addWidget(self.panel);return
        if kind=='dsp_extensions':
            from .dsp_extensions_panel import DspExtensionsPanel
            self.panel=DspExtensionsPanel(window,index);root.addWidget(self.panel);return
        if kind=='inverse_dtft':
            from .inverse_dtft_panel import InverseDtftPanel
            self.panel=InverseDtftPanel(window);root.addWidget(self.panel);return
        if kind=='fourier' and index==6:
            from .energy_density_panel import EnergyDensityPanel
            self.panel=EnergyDensityPanel(window);root.addWidget(self.panel);return
        if kind=='frequency_filter':
            from .frequency_filter_panel import FrequencyFilterPanel
            self.panel=FrequencyFilterPanel(window);root.addWidget(self.panel);return
        if kind=='course_tools' and index=='band':
            from .spectral_measurements_panel import SpectralMeasurePanel
            self.panel=SpectralMeasurePanel(window);root.addWidget(self.panel);return
        if kind=='course_tools':
            from .course_tools_panel import CourseToolsPanel
            self.panel=CourseToolsPanel(window,index);root.addWidget(self.panel);return
        if kind=='interconnection':
            from .interconnection_panel import InterconnectionPanel
            self.panel=InterconnectionPanel(window);root.addWidget(self.panel);return
        if kind=='basic' and index in ('shift','reverse','scale','parity'):
            from .signal_transform_panel import SignalTransformPanel
            self.panel=SignalTransformPanel(window,'discrete',index);root.addWidget(self.panel);return
        if kind=='basic' and index=='sum':
            from .signal_product_panel import SignalProductPanel
            self.panel=SignalProductPanel(window,'sum');root.addWidget(self.panel);return
        if kind=='basic' and index=='measures':
            from .record_measurements_panel import RecordMeasurePanel
            self.panel=RecordMeasurePanel(window);root.addWidget(self.panel);return
        if kind=='sampling' and index==3:
            from .reconstruction_panel import ReconstructionPanel
            self.panel=ReconstructionPanel(window);root.addWidget(self.panel);return
        if kind=='signal_product':
            from .signal_product_panel import SignalProductPanel
            self.panel=SignalProductPanel(window);root.addWidget(self.panel);return
        if kind=='fir_window':
            from .fir_window_panel import FirWindowPanel
            self.panel=FirWindowPanel(window);root.addWidget(self.panel);return
        if kind=='time_transform':
            from .time_transform_panel import TimeTransformPanel
            self.panel=TimeTransformPanel(window,index);root.addWidget(self.panel);return
        if kind=='window_signal':
            from .window_signal_panel import WindowSignalPanel
            self.panel=WindowSignalPanel(window);root.addWidget(self.panel);return
        if kind=='difference_equation':
            from .difference_panel import DifferencePanel
            self.panel=DifferencePanel(window);root.addWidget(self.panel);return
        if kind=='random_model':
            if index=='fit':
                from .ar_estimation_panel import ARFitPanel
                self.panel=ARFitPanel(window)
            else:
                from .random_model_panel import RandomModelPanel
                self.panel=RandomModelPanel(window,index)
            root.addWidget(self.panel);return
        if kind=='random_correlation':
            from .random_correlation_panel import RandomCorrelationPanel
            self.panel=RandomCorrelationPanel(window);root.addWidget(self.panel);return
        if kind=='random':
            from .random_panel import RandomPanel
            self.panel=RandomPanel(window,index);root.addWidget(self.panel);return
        if kind=='estimation':
            if index=='kalman':
                from .kalman_panel import KalmanPanel
                self.panel=KalmanPanel(window)
            elif index=='adaptive':
                from .adaptive_panel import AdaptivePanel
                self.panel=AdaptivePanel(window)
            else:
                from .estimation_panel import EstimationPanel
                self.panel=EstimationPanel(window,index)
            root.addWidget(self.panel);return
        if kind=='statistical_experiment':
            from .monte_carlo_panel import MonteCarloPanel
            self.panel=MonteCarloPanel(window,index);root.addWidget(self.panel);return
        if kind=='communications':
            from .communications_panel import CommunicationsPanel
            self.panel=CommunicationsPanel(window,index);root.addWidget(self.panel);return
        if kind=='rf':
            from .rf_panel import RFPanel
            self.panel=RFPanel(window,index);root.addWidget(self.panel);return
        if kind=='sdr_capture':
            from .sdr_panel import SdrPanel
            self.panel=SdrPanel(window);root.addWidget(self.panel);return
        if kind=='instrument_scope':
            from .instrument_panel import InstrumentPanel
            self.panel=InstrumentPanel(window);root.addWidget(self.panel);return
        if kind=='experimental_generate':
            from .experimental_generator_panel import ExperimentalGeneratorPanel
            self.panel=ExperimentalGeneratorPanel(window);root.addWidget(self.panel);return
        if kind=='experimental_wavelet':
            from .wavelet_panel import WaveletPanel
            self.panel=WaveletPanel(window);root.addWidget(self.panel);return
        if kind=='systems' and index==9:
            from .temporal_panel import TemporalPanel
            self.panel=TemporalPanel(window);root.addWidget(self.panel);return
        if kind=='expression_measures':
            from .expression_measures_panel import ExpressionMeasuresPanel
            self.panel=ExpressionMeasuresPanel(window,index);root.addWidget(self.panel);return
        if kind=='state_space':
            from .state_space_panel import StateSpacePanel
            self.panel=StateSpacePanel(window,index);root.addWidget(self.panel);return
        if kind=='multirate_cascade':
            from .multirate_panel import CascadePanel
            self.panel=CascadePanel(window);root.addWidget(self.panel);return
        if kind=='numerical_matrix':
            from .matrix_panel import MatrixPanel
            self.panel=MatrixPanel(window);root.addWidget(self.panel);return
        if kind=='numerical_ode':
            from .ode_panel import OdePanel
            self.panel=OdePanel(window);root.addWidget(self.panel);return
        if kind=='numerical_methods':
            from .numerical_methods_panel import NumericalMethodsPanel
            self.panel=NumericalMethodsPanel(window,index);root.addWidget(self.panel);return
        if kind=='numerical_field':
            from .pde_panel import FieldPanel
            self.panel=FieldPanel(window);root.addWidget(self.panel);return
        if kind=='numerical_interpolation':
            from .interpolation_panel import InterpolationPanel
            self.panel=InterpolationPanel(window);root.addWidget(self.panel);return
        if kind=='numerical_optimization':
            from .optimization_panel import OptimizationPanel
            self.panel=OptimizationPanel(window);root.addWidget(self.panel);return
        if kind=='transform_numeric':
            from .transform_numeric_panel import TransformNumericPanel
            self.panel=TransformNumericPanel(window,index);root.addWidget(self.panel);return
        if kind=='signal_editor':
            from .signal_editor_panel import SignalEditorPanel
            self.panel=SignalEditorPanel(window);root.addWidget(self.panel);return
        if kind=='correlation':
            from .correlation_panel import CorrelationPanel
            self.panel=CorrelationPanel(window,temporal=bool(index));root.addWidget(self.panel);return
        if kind in ('fourier_symbolic','dtft_symbolic'):
            from .symbolic_fourier_panel import SymbolicFourierPanel
            self.panel=SymbolicFourierPanel(window,inverse=bool(index),discrete=kind=="dtft_symbolic");root.addWidget(self.panel);return
        if kind=='sampling' and index==5:
            from .precision_panel import PrecisionPanel
            self.panel=PrecisionPanel(window);root.addWidget(self.panel);return
        if kind=='rational_resampling':
            from .rational_resampling_panel import RationalResamplingPanel
            self.panel=RationalResamplingPanel(window);root.addWidget(self.panel);return
        if kind=='converter':
            from .converter_panel import ConverterPanel
            self.panel=ConverterPanel(window);root.addWidget(self.panel);return
        if kind in ('convolution_algebra','correlation_algebra'):
            from .convolution_algebra_panel import ConvolutionAlgebraPanel
            self.panel=ConvolutionAlgebraPanel(window,correlation=kind=="correlation_algebra");root.addWidget(self.panel);return
        if kind=='system_analysis':
            from .system_analysis_panel import SystemAnalysisPanel
            self.panel=SystemAnalysisPanel(window);root.addWidget(self.panel);return
        if kind=='basic':self.build_basic(window,root,index,input_kind);return
        self.output=ResultView(details=False);self.output.hide()
        # Entradas locales y controles se desplazan juntos para ventanas pequeñas.
        body=QWidget();box=QVBoxLayout(body);box.setContentsMargins(0,0,0,0)
        if kind=='fourier' and index in (3,6):input_kind='frequency'
        if kind=='fourier' and index==4:input_kind='discrete'
        source=LocalInput('Espectro de entrada' if input_kind=='frequency' else 'Datos de entrada de esta herramienta',input_kind) if input_kind else None
        if source:source.bind_project(window)
        self.context=LocalContext(window,source,self.output);self.context.tool_title=title
        cls={'fourier':FourierPanel,'sampling':SamplingPanel,'systems':SystemsPanel,'symbolic':SymbolicPanel}[kind]
        self.panel=cls(self.context);self.panel.setParent(self);self.panel.hide()
        selector=self.panel.operation if kind=='symbolic' else self.panel.task_selector
        selector.setCurrentIndex(index);form=selector.parentWidget().layout();form.setRowVisible(selector,False)
        if source:
            if kind=='fourier' and index==4:
                source.setTitle('Coeficientes c[k] para síntesis');source.mode.setCurrentIndex(1);source.samples.setText('0.5, 0, 0.5');source.origin.setText('-1')
            form.insertRow(0,source)
        # Guardado disponible junto al cálculo de cada herramienta.
        for button in self.panel.findChildren(QPushButton):
            if button.text().startswith(('Guardar','Exportar')) and form.getWidgetPosition(button)[0]>=0:
                form.setRowVisible(button,True)
        if kind=='systems' and index in (4,5,7,9,10,11):
            form.setRowVisible(self.panel.transfer_preview,True)
            for field in (self.panel.domain,self.panel.b,self.panel.a):form.setRowVisible(field,True)
            if index in (7,9,10,11):self.panel._accept_system(Transfer([1],[1,1],'analog'))
            for field in reversed((self.panel.domain,self.panel.b,self.panel.a)):
                taken=form.takeRow(field)
                label=taken.labelItem.widget() if taken.labelItem else QLabel('')
                form.insertRow(0,label,field)
            def prepare_system(panel):
                from .transfer_input import read_system
                system=read_system(panel)
                old=self.context.system_id
                if old is None or encode(window.project.get(old))!=encode(system):
                    self.context.system_id=window.publish(system,operation='Entrada: '+title,parents=[old] if old else [])
                panel.system=system
            self.context.prepare_system=prepare_system
        if kind=='systems' and index in (4,5,7,10,11):
            allowed_domains=['digital'] if index==5 else ['analog'] if index==7 else None
            if allowed_domains:
                self.panel.domain.setCurrentIndex(0 if index==5 else 1)
                self.panel.domain.setEnabled(False)
                self.panel.domain.setToolTip('Esta operación requiere un sistema '+('discreto.' if index==5 else 'continuo.'))
            button=QPushButton('Copiar un sistema anterior (opcional)…')
            def choose_system():
                key=window.choose_record('system',domains=allowed_domains)
                if key:
                    self.context.ready=False
                    self.panel._accept_system(window.project.get(key))
                    self.context.ready=True;self.context.system_id=key
            button.clicked.connect(choose_system);form.insertRow(0,button)
        if kind=='systems' and index in (0,1,2):
            fields=self.panel.fields
            if index in (0,1):
                guidance=QLabel('Frecuencia angular en rad/muestra: ω = 2πf/Fs. Nyquist corresponde a π. Podés escribir pi/4 o 0.25*pi.');guidance.setWordWrap(True);form.insertRow(0,guidance)
            if index==0:
                def update_fir_fields(*_):
                    panel=self.panel;method=panel.fir_method.currentData();windowed=method=='window';band=panel.kind.currentIndex()>=2
                    for widget,visible in (
                        (panel.kind,windowed),(fields['f1'],windowed),(fields['f2'],windowed and band),
                        (panel.window,windowed),(fields['beta'],windowed and panel.window.currentIndex()==4),
                        (panel.fir_band_editor,not windowed and method not in ('halfband','savitzky')),
                        (panel.fir_halfband_edge,method=='halfband'),(panel.savitzky_degree,method=='savitzky'),
                        (panel.savitzky_derivative,method=='savitzky'),
                        (panel.fir_hint,not windowed),
                    ):
                        form.setRowVisible(widget,visible);widget.setProperty('calculationInput',visible)
                    panel.fir_band_editor.set_mode(method)
                    panel.fir_hint.setText({
                        'equiripple':'Ajusta el mayor error ponderado de las bandas. Definí la ganancia objetivo y el peso de cada una.',
                        'least_squares':'Usá una longitud impar. La ganancia puede variar linealmente entre los extremos de cada banda.',
                        'hilbert':'La ganancia se aplica a −j para frecuencias positivas, una vez retirado el retardo.',
                        'differentiator':'La ganancia indica la pendiente G. El objetivo es j·G·ω en cada banda.',
                        'halfband':'Usá una longitud impar y un fin de paso menor que π/2. El comienzo de rechazo queda en π menos el fin de paso.',
                        'savitzky':'Ajusta un polinomio por ventana. Usá una longitud impar y orden de derivada cero para suavizar.',
                    }.get(method,''))
                    form.labelForField(fields['f1']).setText('Frecuencia inferior (rad/muestra)' if band else 'Frecuencia de corte (rad/muestra)')
                    form.labelForField(fields['f2']).setText('Frecuencia superior (rad/muestra)')
                self.panel.kind.currentIndexChanged.connect(update_fir_fields);self.panel.window.currentIndexChanged.connect(update_fir_fields)
                self.panel.fir_method.currentIndexChanged.connect(update_fir_fields);update_fir_fields()
            elif index==1:
                form.labelForField(fields['q']).setText('Factor de calidad Q (> 0)')
                def update_iir_profile(*_):
                    profile=self.panel.iir_profile.currentData()
                    form.setRowVisible(self.panel.kind,profile=='biquad')
                    self.panel.kind.setProperty('calculationInput',profile=='biquad')
                    form.labelForField(fields['f1']).setText('Separación 2π/P (rad/muestra)' if profile.startswith('comb')
                                                           else 'Frecuencia angular ω₀ (rad/muestra)')
                    fields['q'].setToolTip('Para un peine se requiere Q > 0.5. En un biquad pasabanda la ganancia de pico es Q.')
                self.panel.iir_profile.currentIndexChanged.connect(update_iir_profile);update_iir_profile()
            else:
                self.panel.kind.removeItem(3);self.panel.kind.removeItem(2)
                task_note=form.parentWidget().findChild(QLabel,'taskDescription')
                if task_note is not None:form.setRowVisible(task_note,False)
                rc_mode=QComboBox();self.panel.rc_mode=rc_mode;rc_mode.addItems(['Conozco R y C','Desde la frecuencia de corte']);rc_mode.setToolTip('Elegí si vas a analizar valores R y C conocidos o calcular un componente desde la frecuencia de corte.');form.insertRow(0,'Cómo definir el circuito',rc_mode)
                rc_note=QLabel();rc_note.setWordWrap(True);form.insertRow(1,rc_note)
                rc_buttons=self.panel.findChildren(QPushButton)
                def update_rc_fields(*_):
                    solve=rc_mode.currentIndex()==1;known_r=self.panel.known.currentIndex()==0
                    form.setRowVisible(fields['r'],not solve or known_r);form.setRowVisible(fields['c'],not solve or not known_r)
                    form.setRowVisible(fields['fc'],solve);form.setRowVisible(self.panel.known,solve);form.setRowVisible(fields['stages'],not solve)
                    for field,used in ((fields['r'],not solve or known_r),(fields['c'],not solve or not known_r),(fields['fc'],solve),(self.panel.known,solve),(fields['stages'],not solve)):
                        field.setProperty('calculationInput',used)
                    for button in rc_buttons:
                        if action_title(button)=='Diseñar RC':form.setRowVisible(button,not solve);button.setProperty('primaryAction',not solve)
                        elif action_title(button)=='Calcular componente RC desde fc':form.setRowVisible(button,solve);button.setProperty('primaryAction',solve)
                    rc_note.setText('Calculá el componente faltante para una etapa RC. fc = 1 / (2πRC). Capacitancia en faradios; 1 µF = 0,000001 F.' if solve else 'Definí resistencia y capacitancia. Varias etapas representan la cascada ideal sin carga entre ellas. Capacitancia en faradios; 1 µF = 0,000001 F.')
                rc_mode.currentIndexChanged.connect(update_rc_fields);self.panel.known.currentIndexChanged.connect(update_rc_fields);update_rc_fields()
        if kind=='systems' and index==8:
            self.help_fields = self.panel.control_fields
        if kind=='fourier' and index in (4,5):
            if index==5:source.enable_discrete_series_period()
            operation=QComboBox();self.series_operation=operation;operation.addItems(['Obtener coeficientes de una señal','Reconstruir desde coeficientes']);form.insertRow(0,'Operación',operation)
            series_buttons=self.panel.findChildren(QPushButton)
            def series_mode(mode):
                synthesis=mode==1
                if index==4:
                    numeric=self.panel.series_method.currentIndex()==1
                    form.setRowVisible(source,synthesis);form.setRowVisible(self.panel.expression,not synthesis);form.setRowVisible(self.panel.harmonics,not synthesis);form.setRowVisible(self.panel.t1,synthesis)
                    form.setRowVisible(self.panel.period,not synthesis);form.setRowVisible(self.panel.synthesis_period,synthesis)
                    form.setRowVisible(self.panel.series_method,not synthesis and not self.panel.series_method.property('inWorkflowHeader'))
                    form.setRowVisible(self.panel.nt,synthesis or numeric)
                    form.labelForField(self.panel.t0).setText('Tiempo inicial de reconstrucción t₀ (s)' if synthesis else 'Inicio del período t₀ (s) · opcional')
                    self.panel.t0.setPlaceholderText('Automático · 0')
                    self.panel.t0.setToolTip('Si está vacío, se usa t=0. Para una señal periódica cualquier intervalo completo da los mismos coeficientes referidos a t=0.')
                    form.labelForField(self.panel.nt).setText('Puntos de reconstrucción' if synthesis else 'Celdas por período')
                    self.panel.period.setProperty('calculationInput',not synthesis)
                    self.panel.synthesis_period.setProperty('calculationInput',synthesis)
                    self.panel.series_method.setProperty('calculationInput',not synthesis)
                    self.panel.nt.setProperty('calculationInput',synthesis or numeric)
                else:
                    source.series_analysis=not synthesis
                    source.refresh_series_fields()
                    form.setRowVisible(self.panel.series_method,not synthesis and not self.panel.series_method.property('inWorkflowHeader'))
                    self.panel.series_method.setProperty('calculationInput',not synthesis)
                source.setTitle('Coeficientes c[k]' if synthesis else 'Un período de la señal');source.set_role('series_coefficients' if synthesis else 'time')
                if index==5:
                    source.coordinate_labels[source.origin].setText('Primer armónico k₀' if synthesis else 'Inicio n₀ · opcional')
                for button in series_buttons:
                    direct='Serie continua de la expresión' if index==4 else 'Serie discreta: registro = un periodo'
                    inverse='Reconstruir serie continua cargada' if index==4 else 'Reconstruir serie discreta cargada'
                    if action_title(button)==direct:form.setRowVisible(button,not synthesis);button.setProperty('primaryAction',not synthesis)
                    elif action_title(button)==inverse:form.setRowVisible(button,synthesis);button.setProperty('primaryAction',synthesis)
                    elif action_title(button) in ('Serie continua de la expresión','Serie discreta: registro = un periodo','Reconstruir serie continua cargada','Reconstruir serie discreta cargada'):form.setRowVisible(button,False);button.setProperty('primaryAction',False)
            operation.currentIndexChanged.connect(series_mode);series_mode(0)
            if index==4:self.panel.series_method.currentIndexChanged.connect(lambda:series_mode(operation.currentIndex()))
        if kind=='fourier' and source is not None and index in (0,1,3,4,5):
            self.example_fields={'source':source}
            self.help_fields={'source_'+name:control for name,control in source.guide_controls().items()}
            if index==4:
                self.help_fields.update({'series_'+name:control for name,control in self.panel.expression.guide_controls().items()})
        self.context.ready=True
        if kind=='symbolic':
            if index==1:self.panel.expression.setText('1/(s+1)')
            if index==3:self.panel.expression.setText('z/(z-1/2)')
        if kind=='fourier' and source:
            use=QPushButton('Reutilizar último resultado');use.setToolTip('Usar el último resultado como entrada.');use.clicked.connect(lambda:self.reuse(source));form.insertRow(1,use)
        # Sólo los controles desplazan; los resultados ocupan el alto disponible.
        controls=next(scroll for scroll in self.panel.findChildren(QScrollArea) if scroll.widget() is selector.parentWidget())
        split=QSplitter(Qt.Orientation.Horizontal);split.setChildrenCollapsible(False);split.addWidget(controls);controls.setMinimumWidth(300)
        results=QWidget();results_layout=QVBoxLayout(results);results_layout.setContentsMargins(0,0,0,0)
        results_layout.addWidget(self.output.actions)
        self.result_tabs=QTabWidget();results_layout.addWidget(self.result_tabs,1);split.addWidget(results);split.setStretchFactor(1,1);split.setSizes([350,740]);root.addWidget(split,1)
        report=self.panel.report;report.setMaximumHeight(16777215)
        if hasattr(self.panel,'canvas'):
            plot=QWidget();plot_box=QVBoxLayout(plot);plot_box.setContentsMargins(0,0,0,0)
            toolbar=self.panel.findChild(NavigationToolbar2QT)
            if kind=='fourier':plot_box.addWidget(self.panel.plot_mode)
            if toolbar:plot_box.addWidget(toolbar)
            self.panel.canvas.setMinimumHeight(420 if kind=='systems' else 320);plot_box.addWidget(self.panel.canvas,1)
            self.result_tabs.addTab(plot,'Gráfico');self.result_tabs.addTab(report_panel(report),'Informe')
            if kind=='fourier':
                self.output.install_record_tab(self.result_tabs,self.panel.canvas,self.panel.draw_result)
            signal_tab=self.result_tabs.addTab(self.output,'Señal de salida');self.result_tabs.setTabVisible(signal_tab,False)
            def reveal():self.result_tabs.setTabVisible(signal_tab,True);self.result_tabs.setCurrentIndex(signal_tab)
        else:
            self.result_tabs.addTab(self.output,'Gráfico');self.result_tabs.addTab(report_panel(report),'Informe');self.output.show()
            def reveal():self.result_tabs.setCurrentIndex(0)
            if kind=='symbolic' or kind=='sampling' and index in (1,5):self.result_tabs.setCurrentIndex(1)
        self.context.on_result=reveal
        if kind=='sampling' and index==1:
            from .alias_view import AliasView
            alias_view=AliasView();self.result_tabs.removeTab(0)
            time_index=self.result_tabs.insertTab(0,alias_view,'Coincidencia temporal')
            spectrum_index=self.result_tabs.insertTab(1,alias_view.spectrum,'Banda de Nyquist')
            self.result_tabs.setTabVisible(time_index,False)
            self.result_tabs.setTabVisible(spectrum_index,False)
            def show_alias(value):
                self.result_tabs.setTabVisible(time_index,True)
                self.result_tabs.setTabVisible(spectrum_index,True)
                alias_view.show_alias(value)
            self.context.on_alias=show_alias
        if kind=='systems' and index in (0,1,2,3,6,7,8,10):
            for legacy_button in form.parentWidget().findChildren(QPushButton):
                if form.getWidgetPosition(legacy_button)[0]>=0 and action_title(legacy_button).strip().rstrip('.…') in ('Guardar filtro','Cargar filtro','Exportar respuesta CSV'):
                    form.setRowVisible(legacy_button,False)
            from .coefficient_editor import CoefficientRows
            from PySide6.QtWidgets import QTableView,QAbstractItemView,QHeaderView
            result_bar=QHBoxLayout();result_bar.setProperty('resultActionsRow',True);result_note=QLabel('Completá el diseño para ver el resultado y sus coeficientes.');result_note.setWordWrap(True);result_note.hide();result_bar.addWidget(result_note,1)
            from .system_result_actions import SystemResultActions
            self.system_actions=SystemResultActions(window);result_bar.addWidget(self.system_actions);self.system_actions.hide()
            if index!=6:
                export_button=self.system_actions.export_button;export_button.clicked.disconnect();export_button.setText('Exportar…')
                export_menu=QMenu(export_button);export_button.setMenu(export_menu);self.design_export_menu=export_menu
                export_menu.addAction('Filtro JSON…',lambda:window.export_transfer(self.system_actions.system) if self.system_actions.system is not None else None)
                self.design_response_export=export_menu.addAction('Respuesta en frecuencia CSV…',self.panel.export_response);self.design_response_export.setEnabled(False)
            send_filter=self.system_actions.reuse;export_filter=self.system_actions.export_button
            root.insertLayout(0,result_bar)
            coefficient_tabs=QTabWidget();self.design_rows={}
            for name,title in [('b','Numerador b'),('a','Denominador a')]:
                model=CoefficientRows(self);model.values=[];self.design_rows[name]=model
                table=QTableView();table.setModel(model);table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
                table.setAccessibleName(title+' del filtro diseñado');coefficient_tabs.addTab(table,title)
            self.result_tabs.addTab(coefficient_tabs,'Coeficientes')
            def designed(system,show_plot=True):
                from .systems_panel import list_text
                for name,model in self.design_rows.items():
                    model.beginResetModel();model.digital=system.domain=='digital';model.values=[list_text([v]) for v in getattr(system,name)];model.endResetModel()
                result_note.show()
                if index!=6:self.design_response_export.setEnabled(self.panel.last_response is not None)
                result_note.setText(f'{system.name} listo · {len(system.b)} coeficientes b · {len(system.a)} coeficientes a')
                self.system_actions.set_result(system,getattr(self.context,'last_system_id',None));self.system_actions.show();send_filter.setEnabled(True);export_filter.setEnabled(True);self.result_tabs.setCurrentIndex(1 if show_plot else self.result_tabs.count()-1)
            self.context.on_design_dirty=lambda: (self.system_actions.setEnabled(False),send_filter.setEnabled(False),export_filter.setEnabled(False),result_note.setText('Diseño modificado: actualizá el sistema para reutilizarlo.'))
            self.context.on_system_designed=designed
            self.context.on_system_loaded=lambda system:designed(system,False)
            if index==6:
                import_button=QPushButton('Cargar sistema…');form.insertRow(0,import_button)
                from .system_import import install_system_import
                from .workspaces import ROUTES
                def receive_design(value,key=None):
                    self.context.parents=[key] if key else [];window.send_system(value,key,ROUTES['systems',6])
                def choose_design():
                    key=window.choose_record('system')
                    if key:receive_design(window.project.get(key),key)
                self.system_import=install_system_import(import_button,window,receive_design,choose_design)
                for button in controls.findChildren(QPushButton):
                    if button.text().strip().rstrip('.…') in ('Guardar filtro','Exportar respuesta CSV','Plano de polos y ceros'):
                        form.removeWidget(button);button.hide();button.setParent(self.panel)
                from .pole_zero_editor import PoleZeroEditor
                from .design_frequency import DesignFrequency
                self.design_frequency=DesignFrequency(window,'digital' if self.panel.domain.currentIndex()==0 else 'analog');self.panel.design_frequency=self.design_frequency
                self.system_actions.reuse_excluded.add(('systems',6))
                frequency_tab=self.result_tabs.addTab(self.design_frequency,'Respuesta en frecuencia');self.result_tabs.setTabText(0,'Plano de diseño')
                self.result_tabs.currentChanged.connect(lambda index:self.design_frequency.open_plot() if index==frequency_tab else None)
                self.pole_editor=PoleZeroEditor(self.panel,self.context);plot_box.insertWidget(0,self.pole_editor)
                from .root_entry import RootEntry
                self.root_entry=RootEntry(self.pole_editor);self.panel.root_entry=self.root_entry
                self.help_fields = {**{'root_'+name: getattr(self.root_entry,name)
                                       for name in ('kind','representation','real','imag','radius','angle','pairs','table')},
                                    'root_add': self.root_entry.add_button,
                                    'root_remove': self.root_entry.remove_button,
                                    'root_plot_mode': self.pole_editor.mode,
                                    'root_plot_coordinates': self.pole_editor.coordinates,
                                    'root_plot_pairs': self.pole_editor.pairs}
                entry_row,_=form.getWidgetPosition(self.panel.fields['zeros'])
                form.insertRow(entry_row,self.root_entry)
                for key in ('zeros','poles'):form.setRowVisible(self.panel.fields[key],False)
                def ready_roots(system):
                    selected=self.result_tabs.currentWidget();designed(system);self.result_tabs.setCurrentWidget(selected);self.pole_editor.redraw()
                def dirty_roots():
                    self.system_actions.setEnabled(False);send_filter.setEnabled(False);export_filter.setEnabled(False);result_note.setText('Diseño editado: calculá para usar la nueva definición.')
                    self.design_frequency.mark_dirty()
                def loaded_roots(system):
                    selected=self.result_tabs.currentWidget();designed(system,False);self.result_tabs.setCurrentWidget(selected);self.design_frequency.clear_result(system)
                self.context.on_system_loaded=loaded_roots
                self.context.on_system_designed=ready_roots;self.context.on_design_dirty=dirty_roots
        if kind=='sampling':
            from .tool_guide import ToolGuide
            self.help_fields = (source.guide_controls() if source is not None else self.panel.expression.guide_controls())
            if source is not None:
                self.example_fields = {'source': source}
            if index==4:
                from .form_options import AdvancedOptions
                self.panel.advanced=AdvancedOptions(form,(self.panel.zero,self.panel.first,self.panel.last))
                form.insertRow(0,ToolGuide('Definí los niveles de amplitud con los bits, el mínimo y el máximo. Los valores exteriores se saturan. La SNR usa todo el registro salvo que elijas un intervalo.'))
            if index==0:
                form.labelForField(self.panel.rate).setText('Frecuencia de muestreo Fs (muestras/s)')
                timing=QLabel();timing.setWordWrap(True);form.addRow(timing)
                @passive_fields()
                def update_timing(*_):
                    try:
                        rate=real_field(self.panel.rate);count=integer_field(self.panel.count);start=real_field(self.panel.start)
                        if rate<=0 or count<1 or not np.isfinite([rate,start]).all():raise ValueError()
                        end=start+(count-1)/rate
                        if not np.isfinite([end,1/rate]).all():raise ValueError()
                        timing.setText(f'Intervalo entre muestras: {1/rate:.6g} s.\nPrimera muestra: {start:.6g} s · última: {end:.6g} s.')
                    except (ValueError,OverflowError):timing.setText('Ingresá Fs positiva, un inicio finito y una cantidad entera de muestras mayor que cero.')
                for field in (self.panel.rate,self.panel.count,self.panel.start):field.textChanged.connect(update_timing)
                update_timing()
            elif index==1:
                form.labelForField(self.panel.rate).setText('Frecuencia de muestreo Fs (muestras/s)')
                limit=QLabel();limit.setObjectName('muted');limit.setWordWrap(True);form.addRow(limit)
                @passive_fields()
                def update_nyquist(*_):
                    try:
                        rate=real_field(self.panel.rate,minimum=0,strict=True)
                        bound=np.pi*rate
                        limit.setText(f'Banda principal desde −{bound:.6g} hasta {bound:.6g} rad/s.' if np.isfinite(bound) else 'Ajustá Fs para que el límite de Nyquist sea finito.')
                    except ValueError:
                        limit.setText('Ingresá una frecuencia de muestreo positiva.')
                self.panel.rate.textChanged.connect(update_nyquist);update_nyquist()
            elif index==2:
                from .form_options import AdvancedOptions
                self.panel.advanced=AdvancedOptions(form,(self.panel.phase,))
                rate_note=QLabel();rate_note.setWordWrap(True);form.addRow(rate_note)
                def update_rate_method(*_):
                    down=self.panel.rate_method.currentIndex()==0
                    self.panel.advanced.set_relevant(self.panel.phase,down)
                    form.labelForField(self.panel.factor).setText('Factor de reducción M' if down else 'Factor de expansión L')
                    rate_note.setText('Se conserva una muestra de cada M, desde la primera del registro. Podés cambiar la fila inicial en Opciones avanzadas. Para reducir aliasing, usá la conversión con antialias.' if down else 'La tasa aumenta por L. Expandir con ceros inserta valores nulos. Los métodos de interpolación estiman los valores intermedios.')
                self.panel.rate_method.currentIndexChanged.connect(update_rate_method);update_rate_method()
            elif index==3:
                form.labelForField(self.panel.factor).setText('Puntos por intervalo entre muestras (L)')
                for position,title in enumerate(['Mantener cada valor (ZOH)','Unir con rectas (lineal)','Interpolación SINC']):self.panel.reconstruction.setItemText(position,title)
        if kind=='sampling' and index==0:
            for button in controls.findChildren(QPushButton):
                if button.text().startswith('Leer Fs'):form.setRowVisible(button,False)

        if kind=='sampling' and index==3:
            from .input_clock import bind_clock
            form.insertRow(0,bind_clock(source,self.panel.rate,self.panel.start,self.panel.clock_override))
        if kind=='fourier' and index==7:
            from .input_clock import bind_clock
            self.example_fields = {'source': source}
            self.help_fields = {
                **source.guide_controls(),
                **{f'second_{name}': editor for name, editor in self.panel.second_spectrum.guide_controls().items()},
            }
            clock_note = bind_clock(source,self.panel.rate)
            form.insertRow(0,clock_note)
            def update_clock_note(*_):
                form.setRowVisible(clock_note,self.panel.estimator.currentData()!='lomb')
            self.panel.estimator.currentIndexChanged.connect(update_clock_note)
            update_clock_note()
        from .result_state import ResultState
        source_widgets=set(source.findChildren(QWidget)) if source is not None else set()
        tracked=[]
        for field in controls.findChildren(QWidget):
            if field in source_widgets:continue
            if isinstance(field,(QLineEdit,QComboBox,QCheckBox)) or (hasattr(field,'textChanged') and callable(getattr(field,'text',None))):tracked.append(field)
        if kind=='systems' and index==6:tracked=[self.panel.domain,*[self.panel.fields[key] for key in ('zeros','poles','gain')]]
        if kind=='systems' and index==0:tracked.append(self.panel.fir_band_editor)
        for action in controls.findChildren(QPushButton):action.setProperty('actionTitle',action.property('actionTitle') or action.text())
        button=next((action for action in controls.findChildren(QPushButton) if action.objectName()=='primary' or action.property('primaryAction')),None)
        if button is not None:
            self.result_state=ResultState(tracked,button,[source] if source is not None else []);self.context.result_state=self.result_state;form.insertRow(0,self.result_state)

    def reuse(self,source):
        result=self.context.result
        if result is None:QMessageBox.information(self,'Sin resultado','Calculá un resultado en esta herramienta o abrí un archivo de entrada.');return
        if result.data_kind=='harmonics' and hasattr(self,'series_operation'):
            self.series_operation.setCurrentIndex(1)
        source.set_source(result)
    def build_basic(self,window,root,operation,input_kind):
        body=QWidget();layout=QHBoxLayout(body);controls=QWidget();box=QVBoxLayout(controls);layout.addWidget(controls,1)
        continuous_input=input_kind in ('continuous','continuous_pair')
        self.first=LocalInput('Entrada x(t)' if continuous_input else 'Entrada x[n]','continuous' if continuous_input else 'discrete' if input_kind=='pair' else input_kind);box.addWidget(self.first)
        if continuous_input:
            note=QLabel('Modelo numérico: interpolación lineal entre puntos y cero fuera del intervalo. Ambas entradas deben tener el mismo paso en segundos.');note.setWordWrap(True);box.insertWidget(0,note)
        self.second=None
        if input_kind in ('pair','continuous_pair'):
            self.second=LocalInput('Entrada h(t)' if continuous_input else 'Entrada h[n]','continuous' if continuous_input else 'discrete');self.second.mode.setCurrentIndex(1);box.addWidget(self.second)
        if operation == 'dft':
            from .dft_study_panel import DFTStudyPanel

            self.first.coordinate_labels[self.first.count].setText('Muestras de la señal')
            self.first.count.setAccessibleName('Muestras de la señal')
            self.dft_study = DFTStudyPanel(self, self.first)
            box.addWidget(self.dft_study)
        if operation=='idft':
            self.first.dft_input=True
            self.first.setTitle('Coeficientes del espectro X[k]')
            self.first.samples.setText('1, 1, 1, 1');self.first.mode.setCurrentIndex(1)
            self.first.layout().labelForField(self.first.expression).setText('X[k] · usar n como índice k')
            self.first.layout().labelForField(self.first.samples).setText('X[0], X[1], …, X[N−1]')
            self.first.coordinate_labels[self.first.count].setText('Coeficientes N')
            self.first.count.setAccessibleName('Coeficientes N')
            self.first.origin.setText('0');self.first.origin.parentWidget().hide()
            self.restore_dft_origin=QCheckBox('Restaurar el índice inicial')
            self.restore_dft_origin.setToolTip('Recuperar el índice de la primera muestra de la señal original, si quedó guardado con la DFT.')
            self.restore_dft_origin.setChecked(True);box.addWidget(self.restore_dft_origin)
            guidance=QLabel();guidance.setWordWrap(True);box.addWidget(guidance)
            def refresh_inverse_source(*_):
                from .fourier_phase import DFT_REFERENCES,dft_reference
                value=self.first.loaded if self.first.mode.currentIndex()==2 else None
                metadata=value.metadata if value is not None else {}
                saved=metadata.get('operation')=='DFT'
                origin=metadata.get('input_origin',metadata.get('source_origin')) if saved else None
                has_origin=type(origin) is int and origin!=0
                self.restore_dft_origin.setVisible(has_origin)
                self.restore_dft_origin.setProperty('calculationInput',has_origin)
                if saved:
                    phase=DFT_REFERENCES.get(dft_reference(value),'Revisá la referencia de fase del registro')
                    text=f'{value.values.size} bins · {phase}.'
                    if has_origin:
                        output_origin=origin if self.restore_dft_origin.isChecked() else 0
                        text+=f' Primera muestra de salida en n = {output_origin}.'
                elif self.first.mode.currentIndex()==2 and value is None:
                    text='Elegí un espectro DFT completo para recuperar su referencia de fase y su reloj.'
                elif value is not None and value.units=='bin k':
                    text=f'{value.values.size} bins desde k = {value.origin}. La primera muestra de salida queda en n=0.'
                else:
                    text='Ingresá o cargá los coeficientes en orden desde k=0. La primera muestra de salida queda en n=0.'
                guidance.setText(text+' La inversa aplica 1/N.')
            self.first.sourceChanged.connect(refresh_inverse_source)
            self.first.mode.currentIndexChanged.connect(refresh_inverse_source)
            self.restore_dft_origin.toggled.connect(refresh_inverse_source)
            refresh_inverse_source()
        self.first.bind_project(window)
        if operation in ('generate','measures'):
            from .choice_buttons import ChoiceButtons
            self.discrete_source=self.first;self.continuous_source=LocalInput('Entrada x(t)','continuous');self.continuous_source.bind_project(window);box.addWidget(self.continuous_source);self.continuous_source.hide()
            self.source_domain=QComboBox();self.source_domain.addItems(['Discreta · x[n]','Continua · x(t)']);self.source_domains=ChoiceButtons(self.source_domain);box.insertWidget(0,self.source_domains)
            def change_source(index):
                self.first=self.discrete_source if index==0 else self.continuous_source
                self.discrete_source.setVisible(index==0);self.continuous_source.setVisible(index==1)
                if operation=='generate':
                    self.help_fields = {**self.first.guide_controls(),
                                        'discrete_domain': self.source_domains.buttons[0],
                                        'continuous_domain': self.source_domains.buttons[1],
                                        'repeat_period': self.first.repeat_period,
                                        'period': self.first.period,
                                        'period_origin': self.first.period_origin}
            self.source_domain.currentIndexChanged.connect(change_source)
        if self.second:self.second.bind_project(window)
        self.parameter=QLineEdit('2' if operation=='scale' else '1')
        if operation in ('scale','shift'):box.addWidget(QLabel('Factor de amplitud' if operation=='scale' else 'Desplazamiento k'));box.addWidget(self.parameter)
        button=QPushButton('Calcular');button.setObjectName('primary');box.insertWidget(0,button);box.addStretch()
        result=ResultView();layout.addWidget(result,2)
        self.basic_result=result
        if operation in ('dft', 'idft'):
            self.help_fields = {**self.first.guide_controls(), 'result_components': result.plot_mode,
                                'result_axis': result.dft_axis}
        elif operation in ('convolve', 'circular', 'continuous_convolve'):
            self.help_fields = {prefix+name: control
                                for prefix, source in (('first_', self.first), ('second_', self.second))
                                for name, control in source.guide_controls().items()}
        if operation == 'dft':
            self.dft_study.attach_result(result)
            self.help_fields['dft_result'] = self.dft_study.output
        if operation=='convolve':
            from .convolution_inspector import ConvolutionInspector
            self.convolution_inspector=ConvolutionInspector();self.convolution_step_index=result.views.addTab(self.convolution_inspector,'Paso a paso');result.views.setTabVisible(self.convolution_step_index,False)
        from .result_state import ResultState
        tracked=[self.parameter] if operation in ('scale','shift') else []
        sources=[field for field in (self.first,self.second,getattr(self,'continuous_source',None)) if field is not None]
        if operation=='generate':
            for field in sources:tracked.extend(field.enable_periodic_definition())
            change_source(self.source_domain.currentIndex())
        if hasattr(self,'source_domain'):tracked.append(self.source_domain)
        if operation=='dft':tracked.extend(self.dft_study.fields)
        if operation=='idft':tracked.append(self.restore_dft_origin)
        self.result_state=ResultState(tracked,button,sources);box.insertWidget(1,self.result_state)
        def calculate():
            try:
                if operation == 'dft':
                    self.dft_study.calculate(window)
                    return
                x, register_x = self.first.capture_input()
                h, register_h = self.second.capture_input() if self.second else (None, None)
                parameter=constant_value(self.parameter.text()) if operation=='scale' else integer_field(self.parameter) if operation=='shift' else None
                restore_origin=operation=='idft' and self.restore_dft_origin.isChecked()
                from .dsp_application import IDFTRequest, calculate_idft
                functions = {
                    'generate': lambda: x,
                    'measures': lambda: ops.finite_measures(x),
                    'shift': lambda: ops.shift(x, parameter),
                    'scale': lambda: ops.scale_amplitude(x, parameter),
                    'reverse': lambda: ops.reverse(x),
                    'parity': lambda: ops.even_odd_parts(x),
                    'sum': lambda: ops.add_sequences(x, h),
                    'convolve': lambda: ops.linear_convolution(x, h),
                    'correlate': lambda: ops.linear_correlation(x, h),
                    'circular': lambda: ops.circular_convolution(x, h),
                    'idft': lambda: calculate_idft(IDFTRequest(x, restore_origin)),
                    'continuous_convolve': lambda: continuous.convolution(x, h),
                    'continuous_correlate': lambda: continuous.correlation(x, h),
                    'continuous_normalized': lambda: continuous.correlation(x, h, normalized=True),
                    'continuous_auto': lambda: continuous.correlation(x),
                }
                calculated_inputs=self.result_state.snapshot()
                def accept(value):
                    inputs = (register_x, register_h) if register_h else (register_x,)
                    parents = [key for register in inputs if (key := register()) is not None]
                    if operation=='convolve':
                        value,trace,error=value
                        self.convolution_inspector.set_trace(trace,error);result.views.setTabVisible(self.convolution_step_index,True)
                    for part in value if isinstance(value,tuple) else (value,):
                        window.publish(part if isinstance(part,Signal) else asdict(part),title=operation_label(operation) if not isinstance(part,Signal) else None,operation=operation_label(operation),parents=parents)
                    result.show_result(value,source=x,operation=operation);self.result_state.accept(calculated_inputs)
                    if isinstance(value,Signal) and result.result_ids and result.result_ids[0] is not None:
                        from .finite_formula import publish as publish_formula
                        result.expression_key=publish_formula(window,value,parent=result.result_ids[0],operation=operation_label(operation))
                    if operation=='generate' and x.full_definition:
                        from .result_expressions import publish_signal_definition
                        recorded=[key for key in result.result_ids if key is not None]
                        result.expression_key=publish_signal_definition(window,x,operation='Crear una señal',parents=recorded or parents)
                calculate_value=functions[operation]
                if operation=='convolve':
                    from .convolution_steps import calculate as convolution_with_steps
                    calculate_value=lambda:convolution_with_steps(x,h)
                if operation in ('continuous_convolve','continuous_correlate','continuous_auto','continuous_normalized'):
                    from .continuous_result_formula import attach
                    calculate_value=lambda:attach(functions[operation](),x,h)
                window._run_operation('Calculando…',calculate_value,accept)
            except Exception as exc:show_input_error(self,'Revisá los datos',exc)
        button.clicked.connect(calculate)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(controls);scroll.setMinimumWidth(300)
        split=QSplitter(Qt.Orientation.Horizontal);split.setChildrenCollapsible(False);split.addWidget(scroll);split.addWidget(result);split.setSizes([350,740]);split.setStretchFactor(1,1);root.addWidget(split,1)

class ToolboxWindow(SignalLabWindow):
    def __init__(self):
        QMainWindow.__init__(self);self.setWindowTitle('SignalLab PC · Herramientas');self.resize(1380,850);self.setMinimumSize(1000,650)
        self.project=Project();self._published_signals={};self._workers=[];self._thread_pool=QThreadPool(self);self._thread_pool.setMaxThreadCount(1);self.pages={};self.category='Inicio'
        configure_theme();root=QWidget();root.setObjectName('appRoot');layout=QHBoxLayout(root);layout.setContentsMargins(0,0,0,0)
        sidebar=QWidget();sidebar.setObjectName('sidebar');sidebar.setFixedWidth(185);nav=QVBoxLayout(sidebar);nav.setContentsMargins(10,14,10,12)
        brand=QLabel('SignalLab.');brand.setObjectName('brand');brand.setStyleSheet('font-size:16pt');brand_row=QHBoxLayout();logo=QLabel();logo.setPixmap(icon('wave','#53cbb6').pixmap(30,30));logo.setAccessibleName('SignalLab');brand_row.addWidget(logo);brand_row.addWidget(brand);nav.addLayout(brand_row);note=QLabel('LABORATORIO');note.setObjectName('eyebrow');nav.addWidget(note);nav.addSpacing(12)
        self.nav=QButtonGroup(self);self.nav.setExclusive(True)
        for category in ['Inicio',*MENUS,'Proyecto','Biblioteca']:
            button=QPushButton(category);button.setIcon(icon({'Inicio':'wave','Señales':'wave','Operaciones':'math','Fourier':'fourier','Filtros y sistemas':'filter','Control':'filter','Muestreo':'sample','Transformadas':'math','Proyecto':'folder','Biblioteca':'book'}.get(category,'wave')));button.setObjectName('navButton');button.setCheckable(True);self.nav.addButton(button);button.setProperty('route',category);button.setText('Resultados' if category=='Proyecto' else category);nav.addWidget(button)
            button.clicked.connect(lambda checked=False,c=category:self.show_menu(c))
            if category=='Inicio':button.setChecked(True)
        nav.addStretch();note=QLabel('Elegí qué querés calcular.\nCada herramienta tiene sus datos.');note.setWordWrap(True);note.setObjectName('muted');nav.addWidget(note);nav.addWidget(QLabel('SignalLab PC · '+__version__.replace('.0.dev0',' dev')));layout.addWidget(sidebar)
        work=QWidget();work.setObjectName('workspace');box=QVBoxLayout(work);box.setContentsMargins(14,12,14,10)
        self.back=QPushButton('← Volver al menú');self.back.clicked.connect(lambda:self.show_menu(self.category));box.addWidget(self.back,0,Qt.AlignmentFlag.AlignLeft)
        self.title=QLabel();self.title.setObjectName('pageTitle');box.addWidget(self.title)
        self.subtitle=QLabel();self.subtitle.setObjectName('muted');self.subtitle.setWordWrap(True);box.addWidget(self.subtitle)
        self.documents=QTabBar();self.documents.setExpanding(False);self.documents.setUsesScrollButtons(True);self.documents.setDocumentMode(True);self.documents.setTabsClosable(True);self.documents.tabCloseRequested.connect(self.close_document);self.documents.currentChanged.connect(self.activate_document);self.documents.tabBarClicked.connect(self.activate_document);box.addWidget(self.documents)
        self.stack=QStackedWidget();box.addWidget(self.stack,1);layout.addWidget(work,1);self.setCentralWidget(root)
        self.cancel_button=QPushButton('Cancelar cálculo');self.cancel_button.clicked.connect(self._cancel_operations);self.cancel_button.hide();self.statusBar().addPermanentWidget(self.cancel_button)
        self.setStyleSheet(STYLE)
        self.tool_menus={}
        start=self.menuBar().addMenu('Inicio');self.tool_menus['Inicio']=start
        start.addAction('Ver todas las herramientas',lambda:self.show_menu('Inicio'))
        find_tool=start.addAction('Buscar herramienta',self.focus_tool_search);find_tool.setShortcut('Ctrl+K')
        for category,items in MENUS.items():
            menu=self.menuBar().addMenu(category);self.tool_menus[category]=menu
            for item in items:
                menu.addAction(item[0],lambda checked=False,it=item:self.open_tool(it))
        self.menu_actions=self.menuBar().actions()
        self.show_menu('Inicio')
    def show_menu(self,category):
        self.category=category
        for button in self.nav.buttons():button.setChecked(button.property('route')==category)
        self.title.setText('Resultados anteriores' if category=='Proyecto' else category);self.subtitle.setText('Elegí una herramienta. Ingresás los datos y obtenés el resultado en su propia pantalla.');self.back.hide()
        key=('menu',category)
        if key not in self.pages:
            if category=='Inicio':page=self.build_home_page()
            elif category=='Proyecto':page=self.build_project_page()
            elif category=='Biblioteca':page=TheoryPanel(self.open_tool)
            else:
                content=QWidget();grid=QGridLayout(content);grid.setContentsMargins(0,20,0,0);grid.setSpacing(16)
                for i,item in enumerate(MENUS[category]):
                    button=QPushButton(item[0]+'  →');button.setObjectName('toolTile');button.setMinimumHeight(48)
                    button.clicked.connect(lambda checked=False,it=item:self.open_tool(it));grid.addWidget(button,2*i,0)
                    description=QLabel(describe_tool(item));description.setWordWrap(True);description.setObjectName('muted');grid.addWidget(description,2*i+1,0)
                grid.setRowStretch(2*len(MENUS[category]),1)
                page=QScrollArea();page.setWidgetResizable(True);page.setWidget(content)
            self.pages[key]=page;self.stack.addWidget(page)
        self.stack.setCurrentWidget(self.pages[key]);self.statusBar().showMessage('Elegí una herramienta para empezar · guardar la sesión es opcional')
    def build_home_page(self):
        page=QWidget();layout=QVBoxLayout(page);layout.setContentsMargins(0,16,0,0)
        heading=QLabel('¿Qué querés hacer?');heading.setObjectName('cardTitle');layout.addWidget(heading)
        search=QLineEdit();self.tool_search=search;search.setPlaceholderText('Buscar herramienta · Ctrl+K · FFT, respuesta temporal, condiciones iniciales…');search.setClearButtonEnabled(True);layout.addWidget(search)
        content=QWidget();grid=QGridLayout(content);grid.setContentsMargins(0,12,0,0);grid.setSpacing(12)
        descriptions={
            'Señales':'Graficar, editar muestras y medir energía',
            'Señales aleatorias':'Generar ruido, medir estadísticas e histogramas',
            'Operaciones':'Convolución, correlación y suma',
            'Fourier':'Espectros, series, DFT y PSD',
            'Filtros y sistemas':'Diseñar filtros y analizar transferencias',
            'Control':'Respuestas, realimentación y espacio de estados',
            'Muestreo':'Muestrear, reconstruir y cuantizar',
            'Transformadas':'Laplace, Z y ecuaciones diferenciales',
        }
        quick_title=QLabel('Accesos directos');quick_title.setObjectName('cardTitle');grid.addWidget(quick_title,0,0,1,2)
        routes=[('systems',9),('course_tools','fft'),('course_tools','fir'),('course_tools','iir'),('systems',6),('correlation',0)]
        for index,route in enumerate(routes):
            item=next(item for items in MENUS.values() for item in items if item[1:3]==route)
            button=QPushButton(item[0]);button.setObjectName('toolTile');button.setMinimumHeight(46);button.setToolTip(describe_tool(item));button.clicked.connect(lambda checked=False,it=item:self.open_tool(it));grid.addWidget(button,1+index//2,index%2)
        categories=QLabel('Todas las áreas');categories.setObjectName('cardTitle');grid.addWidget(categories,4,0,1,2)
        self.home_cards=[]
        for index,(category,description) in enumerate(descriptions.items()):
            button=QPushButton(category+'\n'+description);button.setObjectName('toolTile');button.setMinimumHeight(64)
            button.clicked.connect(lambda checked=False,c=category:self.show_menu(c));grid.addWidget(button,5+index//2,index%2);self.home_cards.append(button)
        grid.setRowStretch(9,1)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(content);layout.addWidget(scroll,1)
        matches=QListWidget();matches.setAccessibleName('Herramientas encontradas');matches.hide();layout.addWidget(matches,1)
        import unicodedata
        def normalized(text):return ''.join(c for c in unicodedata.normalize('NFD',text.casefold()) if not unicodedata.combining(c))
        aliases={('systems',9):'entrada propia condiciones iniciales estado cero entrada cero impulso escalon respuesta natural forzada',('course_tools','fft'):'zero padding relleno con ceros resolucion espectral enventanado fuga leakage kaiser',('course_tools','fir'):'kaiser orden longitud tolerancias ventanas pasabajos pasaaltos pasabanda rechazabanda',('course_tools','iir'):'butterworth tolerancias orden invarianza impulso bilineal',('course_tools','inverse_z'):'roc causal anticausal bilateral estable',('systems',6):'plano z raices diseno mouse raton',('course_tools','gain'):'normalizar amplitud ganancia referencia',('course_tools','phase'):'fase minima paso todo allpass retardo grupo simetria',('interconnection',0):'cascada serie paralelo realimentacion bloques'}
        search_entries=[(category,item,normalized(category+' '+item[0]+' '+describe_tool(item)+' '+aliases.get(item[1:3],''))) for category,items in MENUS.items() for item in items]
        def filter_tools(query):
            query=normalized(query.strip());matches.clear();scroll.setVisible(not query);matches.setVisible(bool(query))
            for category,item,searchable in search_entries:
                if query and all(word in searchable for word in query.split()):
                    matches.addItem(item[0]+'  ·  '+category);matches.item(matches.count()-1).setData(Qt.ItemDataRole.UserRole,item)
            if query and not matches.count():
                matches.addItem('No hay coincidencias. Probá con otro nombre.');matches.item(0).setFlags(Qt.ItemFlag.NoItemFlags)
        def activate(item):
            tool=item.data(Qt.ItemDataRole.UserRole)
            if tool:self.open_tool(tuple(tool))
        search.textChanged.connect(filter_tools);matches.itemClicked.connect(activate);matches.itemActivated.connect(activate)
        search.returnPressed.connect(lambda:activate(matches.item(0)) if matches.count()==1 else matches.setFocus())
        return page

    def focus_tool_search(self):
        self.show_menu('Inicio');self.tool_search.setFocus();self.tool_search.selectAll()

    def close_document(self,index):
        key=self.documents.tabData(index)
        active=key is not None and self.stack.currentWidget() is self.pages.get(tuple(key))
        self.documents.blockSignals(True);self.documents.removeTab(index);self.documents.blockSignals(False)
        if active:
            if self.documents.count():self.activate_document(self.documents.currentIndex())
            else:self.show_menu(self.category)
        self.statusBar().showMessage('Pestaña cerrada. Sus entradas y resultados se conservan en esta sesión.')

    def show_tool_help(self,item):
        self.show_menu("Biblioteca");self.pages[("menu","Biblioteca")].select_tool(item)

    def activate_document(self,index):
        item=self.documents.tabData(index)
        if item:self.open_tool(tuple(item))
    def open_tool(self,item):
        key=tuple(item)
        if key not in self.pages:
            page=ToolPage(self,item);self.pages[key]=page;self.stack.addWidget(page)
            self._configure_readable_layouts()
        self.category=next((category for category,items in MENUS.items() if item in items),self.category)
        for button in self.nav.buttons():button.setChecked(button.property('route')==self.category)
        if not any(self.documents.tabData(i)==tuple(item) for i in range(self.documents.count())):
            self.documents.blockSignals(True);tab=self.documents.addTab(item[0]);self.documents.setTabData(tab,tuple(item));self.documents.blockSignals(False)
        self.documents.blockSignals(True)
        self.documents.setCurrentIndex(next(i for i in range(self.documents.count()) if self.documents.tabData(i)==tuple(item)))
        self.documents.blockSignals(False)
        self.title.setText(item[0]);self.subtitle.setText(describe_tool(item));self.back.setText('← Volver al menú');self.back.show();self.stack.setCurrentWidget(self.pages[key])

    def publish_input(self, value, *, operation, parents):
        """Record an accepted input with its original metadata."""
        return self.publish(value, operation=operation, parents=parents, input_record=True)

    def publish(self,value,*,title=None,operation='',parents=(),input_record=False):
        journal=getattr(self,'_result_journal',None)
        if journal and not input_record:
            if title is None:
                from .result_journal import generated_title
                title = generated_title(value)
            value=journal.enrich(value)
            if isinstance(value,dict) and 'calculated_data' in value:parents=list(dict.fromkeys([*parents,*journal.references,*journal.records]))
        route=getattr(self,'current_operation',None)
        tool=journal.origin if journal else {'title':route[0],'route':list(route)} if route else None
        key=self.project.add(value,title=title,operation=operation,parents=parents,tool=tool)
        self.register_publication(key, value)
        return key

    def register_publication(self, key, value):
        journal = getattr(self, '_result_journal', None)
        if journal:journal.published(key,value)
        if isinstance(value,(Signal,Transfer,StateModel)):
            objects=getattr(self,'_published_values',{})
            self._published_values={identity:entry for identity,entry in objects.items() if entry[0]() is not None}
            self._published_values[id(value)]=(weakref.ref(value),key)
        if isinstance(value,Signal):
            self._published_signals={identity:entry for identity,entry in self._published_signals.items() if entry[0]() is not None}
            self._published_signals[id(value)]=(weakref.ref(value),key)
        if journal is None:self.refresh_project()
    def published_value_id(self,value):
        entry=getattr(self,'_published_values',{}).get(id(value))
        return entry[1] if entry and entry[0]() is value else None
    def published_signal_id(self,value):
        entry=self._published_signals.get(id(value))
        return entry[1] if entry and entry[0]() is value else None
    def send_signal(self,value,key,item):
        self.open_tool(item)
        page=self.pages.get(tuple(item),self.stack.currentWidget())
        page=getattr(page,'active_page',page)
        if value.data_kind=='harmonics' and item[1:3] in (('fourier',4),('fourier',5)):
            page.series_operation.setCurrentIndex(1)
            page.context.source.set_source(value,key);return page.context.source
        if item[1:3] in (('transform_lab','z'),('symbolic',2)):
            if value.domain!='discrete':raise ValueError('La Z finita requiere una secuencia discreta.')
            panel=page.panel;panel.use_finite_input()
            if key is None:key=self.publish(value,operation='Secuencia enviada a Z finita')
            panel.source.set_source(self.project.get(key),key)
            self.statusBar().showMessage('Secuencia cargada en Z directa, conservando todos sus índices.');return panel.source
        if item[1:3]==('fourier',6):
            if key is None:key=self.publish(value,operation='Resultado enviado a densidad de energía')
            target=page.panel.receive(self.project.get(key),key)
            self.statusBar().showMessage('Entrada cargada en Densidad de energía.')
            return target
        if item[1:3]==('estimation','wiener'):
            page.panel.mode.setCurrentIndex(0)
        if item[1:3] in (('dsp_extensions','hilbert'),('dsp_extensions','stft'),('experimental_wavelet',0)):
            panel=page.panel
            if key is None:key=self.publish(value,operation='Resultado enviado a '+item[0])
            target=panel.receive(self.project.get(key),key)
            self.statusBar().showMessage('Entrada cargada en '+item[0]+'.')
            return target
        if item[1]=='signal_editor':
            if key is None:key=self.publish(value,operation='Resultado enviado al editor de muestras')
            page.panel.receive(self.project.get(key),key)
            return page.panel
        if item[1]=='frequency_filter':
            panel=page.panel
            if value.domain=='frequency':panel.receive_response(value,key);return panel.h
            else:
                panel.domain.setCurrentIndex(0 if value.domain=='discrete' else 1);panel.operation.setCurrentIndex(1)
                target=panel.xd if value.domain=='discrete' else panel.xc
                target.set_source(value,key);return target
        if item[1:3]==('sampling',5):
            panel=page.panel
            if panel.study.currentIndex()!=4:panel.study.setCurrentIndex(2)
        if item[1]=='systems' and item[2]==9:
            panel=page.panel
            panel.domain.setCurrentIndex(1 if value.domain=='discrete' else 0)
            panel.stimulus.setCurrentIndex(2)
        pair = item[1]=='signal_product' or item[1:3]==('basic','sum')
        if pair:
            # The target domain can be hidden. Keep the current draft visible until acceptance.
            fields = page.panel.inputs[('discrete','continuous').index(value.domain)]
        else:
            fields=[field for field in page.findChildren(LocalInput)
                    if _available_signal_input(field,page) and (
                        field.kind in ('import',value.domain)
                        or (getattr(field,'dft_input',False) and ops.is_centered_dft(value))
                        or value.data_kind in getattr(field,'cross_domain_kinds',()))]
        if not fields:return
        target=fields[0]
        if len(fields)>1:
            choices=[field.title() for field in fields]
            chosen,accepted=QInputDialog.getItem(self,'Destino de la señal','Usar como entrada',choices,0,False)
            if not accepted:return
            target=fields[choices.index(chosen)]
        if key is None:key=self.publish(value,operation='Resultado enviado a otra herramienta')
        target.set_source(self.project.get(key),key)
        if pair:page.panel.show_source(target)
        self.statusBar().showMessage('Señal cargada en '+target.title()+'. Revisá los parámetros y calculá.')
        return target
    def export_transfer(self,value):
        from .data_import import confirm_export_target,signal_export_path
        path,_=QFileDialog.getSaveFileName(self,'Exportar sistema calculado','sistema.json','Sistema SignalLab (*.json)')
        if not path:return
        try:
            target=signal_export_path(path,'Sistema SignalLab (*.json)')
            if not confirm_export_target(self,path,target):return
            path=str(target)
            write_json(path,value.to_document())
            self.statusBar().showMessage('Sistema calculado exportado: '+path)
        except Exception as exc:QMessageBox.warning(self,'No se pudo exportar',str(exc))

    def send_model(self,value,key,item):
        kalman = item[1:3] == ('estimation','kalman')
        cascade=item[1:3]==('multirate_cascade',0)
        if not isinstance(value,StateModel) or not (item[1]=='state_space' or kalman or cascade):raise ValueError('El destino requiere un modelo de estados.')
        if kalman and value.dt is None:raise ValueError('Kalman requiere un modelo discreto.')
        if cascade and value.dt is None:raise ValueError('La cascada multitasa requiere modelos discretos.')
        if item[2]=='discretize' and value.dt is not None:raise ValueError('Discretizar requiere un modelo continuo.')
        self.open_tool(item);page=self.pages.get(tuple(item),self.stack.currentWidget());panel=page.panel
        if key is None:key=self.publish(value,operation='Modelo enviado a otro estudio')
        panel.set_model(self.project.get(key),key)
        self.statusBar().showMessage('Modelo cargado con su dominio y período. Revisá los datos y calculá en el destino.')
        return panel
    def send_system(self,value,key,item):
        from .systems_panel import list_text
        self.open_tool(item);page=self.stack.currentWidget();panel=page.panel
        if item[1] in ('course_tools','random_model') or item[1:3]==('sampling',5):
            panel.set_system(value,key)
            self.statusBar().showMessage('Sistema copiado. Revisá los parámetros y calculá.');return panel
        if item[1]=='interconnection':
            options=['H₁ · Primer bloque / camino directo','H₂ · Segundo bloque / retorno']
            choice,accepted=QInputDialog.getItem(self,'Conectar sistemas','Usar el sistema como',options,0,False)
            if not accepted:return
            if panel.receive(value,key,options.index(choice)):
                self.statusBar().showMessage('Sistema copiado. Completá la conexión y calculá.')
                return panel
            return
        if item[1:3]==('sampling',5):self.stack.currentWidget().panel.study.setCurrentIndex(2)
        if item[1]=='systems' and item[2]==9:
            panel.set_system(value,key)
        else:
            page.context.ready=False
            try:panel._accept_system(value)
            finally:page.context.ready=True
            page.context.system_id=key
        self.statusBar().showMessage('Filtro copiado a '+item[0]+'. Revisá las entradas y calculá.')
        return panel

    def choose_record(self,kind,domains=None,**constraints):
        from .project_picker import ProjectPicker
        picker=ProjectPicker(self,kind,domains,**constraints)
        return picker.selected_id if picker.exec() else None
    def build_project_page(self):
        from .results_browser import ResultsBrowser
        return ResultsBrowser(self)
    def refresh_project(self, *, inputs=None, refresh_catalog=True, changed_record=None):
        if inputs is None:
            inputs = self.findChildren(LocalInput)
        for field in inputs:field.refresh_recent()
        if refresh_catalog and hasattr(self,'result_browser'):self.result_browser.refresh()

    def show_record(self,index):
        records=self.visible_records
        available=0<=index<len(records);self.export_selection_button.setEnabled(available)
        if hasattr(self,'cas_selection'):self.cas_selection.setEnabled(False)
        self.view_selection.setEnabled(available)
        self.reuse_selection.setEnabled(False)
        if not available:
            self.result_browser.set_record(None)
            self.result_origin.clear()
            self.project_details.setPlainText('No hay resultados que coincidan con los filtros.' if self.result_browser.records else 'Los resultados aparecerán acá al calcular en una herramienta.');return
        record=records[index]
        cached = self.result_browser.set_record(record)
        details={'Nombre':record['title'],'Operación':record['operation'],'Herramienta':(record.get('tool') or {}).get('title','No registrada')}
        details['entradas']=[self.result_browser.by_id[p]['title'] for p in record['parents'] if p in self.result_browser.by_id]
        value=cached if cached is not None else self.project.get(record['id'])
        self.result_browser.set_value(value)
        from .cas_transfer import can_send
        from .project_catalog import replay_action
        from .rf_storage import is_rf_data
        transferable=can_send(value)
        workflow=hasattr(self,'_run_view_operation') and replay_action(value,verified='verified_provenance' in record) is not None
        if hasattr(self,'cas_selection'):self.cas_selection.setEnabled(transferable)
        info=self.result_browser.record_info[record['id']]
        from .stft_storage import is_stft
        self.reuse_selection.setEnabled(workflow or transferable or is_rf_data(value) or is_stft(value) or isinstance(value,(Signal,Transfer,StateModel)) or info.get('expression',False) or info.get('data_kind')=='sigmf_recording')
        if cached is not None:return
        if is_rf_data(value):
            from .result_summary import Summary,Section
            self.project_details.set_readable(Summary(record['title'],[Section('Red RF',rows=[
                ('Representación',str(value.get('representation',''))),('Puertos',str(value.get('ports',''))),
                ('Frecuencias en Hz',str(value.get('frequencies',''))),('Huella de matrices',str(value.get('data_sha256','')))])]))
            return
        if isinstance(value,dict) and 'cas_answer' in value:
            from .library_result_view import show_cas_result
            show_cas_result(self.project_details,value);return
        if isinstance(value,Signal):
            from .result_summary import signal_summary
            self.project_details.set_readable(signal_summary(value,record['operation']));return
        elif isinstance(value,Transfer):
            from .result_summary import transfer_summary
            self.project_details.set_readable(transfer_summary(value));return
        elif isinstance(value,StateModel):
            self.project_details.set_matrices(record['title']+'\n\nOperación: '+record['operation']+'\nDominio: '+('Continuo' if value.dt is None else 'Discreto · T = '+str(value.dt)+' s'),{name:getattr(value,name) for name in ('A','B','C','D')});return
        elif isinstance(value,dict) and isinstance(value.get('report'),str):
            self.project_details.setPlainText(record['title']+'\n\n'+value['report']);return
        else:
            from .result_summary import calculation_summary
            summary=calculation_summary(value)
            if summary is not None:self.project_details.set_readable(summary);return
            details['objeto']=value
        self.project_details.setPlainText(json.dumps(details,ensure_ascii=False,indent=2))
    def open_selected_signal(self):
        row=self.project_list.currentRow()
        if not 0<=row<len(self.visible_records):return
        record=self.visible_records[row]
        if record['kind'] not in ('signal','system','state_space','calculation'):return
        key=('saved_signal_view',record['id'])
        if key not in self.pages:
            source=self.project.get(record['id']);page=QWidget();layout=QVBoxLayout(page);layout.setContentsMargins(0,0,0,0)
            note=QLabel('Resultado conservado · '+record['operation']);note.setWordWrap(True);note.setObjectName('muted');layout.addWidget(note)
            self.pages[key]=page;self.stack.addWidget(page)
            if isinstance(source,Signal):
                viewer=ResultView();layout.addWidget(viewer,1);viewer.show_result(source);viewer.result_ids=[record['id']]
            else:
                report=ReportView();layout.addWidget(report_panel(report),1)
                from .result_summary import calculation_summary
                from .rf_storage import is_rf_data
                if isinstance(source,Transfer):
                    from .result_summary import transfer_summary
                    report.set_readable(transfer_summary(source))
                elif isinstance(source,StateModel):report.set_matrices(source.name,{name:getattr(source,name) for name in ('A','B','C','D')})
                elif isinstance(source,dict) and 'cas_answer' in source:
                    from .library_result_view import show_cas_result
                    show_cas_result(report,source)
                elif is_rf_data(source):
                    from .result_summary import Summary,Section
                    report.set_readable(Summary(record['title'],[Section('Red RF',rows=[
                        ('Representación',str(source.get('representation',''))),('Puertos',str(source.get('ports',''))),
                        ('Frecuencias en Hz',str(source.get('frequencies','')))])]))
                else:
                    summary=calculation_summary(source)
                    if summary is not None:report.set_readable(summary)
                    else:
                        content=source['report'] if isinstance(source,dict) and isinstance(source.get('report'),str) else json.dumps(source,ensure_ascii=False,indent=2) if isinstance(source,dict) else ''
                        report.setPlainText(record['title']+'\n\n'+content)
        self.category='Proyecto';self.title.setText(record['title']);self.subtitle.setText('Consultá el resultado guardado sin repetir el cálculo. Las señales pueden exportarse y reutilizarse; los informes pueden copiarse o guardarse con formato.')
        self.back.setText('← Volver a Resultados');self.back.show();self.stack.setCurrentWidget(self.pages[key])
        self.statusBar().showMessage('Vista del resultado almacenado; no se generó un cálculo nuevo.')

    def reopen_stft(self, key):
        from .stft_storage import restore
        from .workspaces import ROUTES
        project = self.project
        source_id = project.get(key)['calculated_data']['source']['result_id']

        def accept(result):
            if project is not self.project:
                return
            route = ROUTES['dsp_extensions', 'stft']
            self.open_tool(route)
            page = self.pages[route]
            page.panel.restore_stft(result, source_id, key)
            if getattr(page, 'workspace', None) is not None:
                page.workspace.show_results()

        self._run_view_operation('Recuperando coeficientes STFT…', lambda: restore(project, key), accept)

    def prepare_selected_reuse(self):
        self.reuse_menu.clear();self.reuse_groups=[];self.reuse_actions=[]
        row=self.project_list.currentRow()
        if not 0<=row<len(self.visible_records):return
        record=self.visible_records[row];key=record['id']
        try:value=self.project.get(key)
        except KeyError:
            self.statusBar().showMessage('El resultado ya no está en el proyecto. Volvé a seleccionarlo.')
            return
        from .stft_storage import is_stft
        if is_stft(value):
            action = self.reuse_menu.addAction('Abrir en STFT y espectrograma', lambda: self.reopen_stft(key))
            action.setToolTip('Recuperá la matriz guardada para inspeccionar ventanas o calcular la inversa.')
            self.reuse_actions.append(action)
            return
        if self.project.describe(key).get('data_kind')=='sigmf_recording':
            self.reuse_actions.append(self.reuse_menu.addAction('Abrir en Recepción SDR…',lambda:self.send_sigmf_reference(key)))
            return
        from .project_catalog import replay_action
        action=replay_action(value,verified='verified_provenance' in record) if hasattr(self,'_run_view_operation') else None
        if action=='workflow':
            from .workflow_desktop import open_workflow, open_workflow_builder
            self.reuse_actions.append(self.reuse_menu.addAction('Repetir flujo…',lambda:open_workflow(self,key)))
            self.reuse_actions.append(self.reuse_menu.addAction('Editar flujo…',lambda:open_workflow_builder(self,key)))
            return
        if action=='campaign':
            from .campaign_desktop import open_campaign
            self.reuse_actions.append(self.reuse_menu.addAction('Reanudar campaña…',lambda:open_campaign(self,key)))
            return
        from .workflow_desktop import add_workflow_actions
        self.reuse_actions.extend(add_workflow_actions(self.reuse_menu, self, key))
        from .rf_storage import is_rf_data
        if is_rf_data(value):
            from .rf_panel import MODES
            submenu=self.reuse_menu.addMenu('Redes multipuerto')
            for label,operation in MODES['network']:
                if operation=='define':continue
                self.reuse_actions.append(submenu.addAction(label,
                    lambda checked=False,operation=operation:self.send_rf_network(key,operation)))
            return
        items=[item for entries in MENUS.values() for item in entries]
        from .result_expressions import numerical_cas_destinations
        targets=numerical_cas_destinations(value.get('cas_answer')) if isinstance(value,dict) else ()
        if targets and hasattr(self,'_run_view_operation'):
            from .cas_numerical_desktop import open_numeric_source
            for label,destination in targets:
                self.reuse_actions.append(self.reuse_menu.addAction(label,
                    lambda checked=False,target=destination:open_numeric_source(self,key,target)))
        expression=self.project.expression(key)
        if expression is not None:
            from .result_expressions import expression_destinations,send_expression
            for label,destination in expression_destinations(expression):
                def send_expression_action(checked=False,destination=destination):
                    try:send_expression(self,key,destination)
                    except Exception as exc:QMessageBox.warning(self,'No se pudo cargar la expresión',str(exc))
                self.reuse_actions.append(self.reuse_menu.addAction(label,send_expression_action))
            return
        from .cas_transfer import can_send,send_to_cas
        if can_send(value):
            self.reuse_actions.append(self.reuse_menu.addAction('Calculadora CAS',lambda checked=False:send_to_cas(self,key)))
            self.reuse_menu.addSeparator()
        if isinstance(value,Signal):candidates=signal_destinations(value,items)
        elif isinstance(value,Transfer):candidates=system_destinations(value,items)
        elif isinstance(value,StateModel):
            candidates=[item for item in items if item[1]=='state_space' and (item[2]!='discretize' or value.dt is None)
                        or item[1:3]==('estimation','kalman') and value.dt is not None]
        else:candidates=[]
        if not candidates:
            return
        from .result_reuse import populate_destinations
        sender = self.send_signal if isinstance(value, Signal) else (
            self.send_system if isinstance(value, Transfer) else self.send_model)
        preferred = (('basic','idft'),) if isinstance(value, Signal) and ops.is_centered_dft(value) else ()
        groups, actions = populate_destinations(self.reuse_menu, candidates,
                                               lambda route: sender(value, key, route), preferred=preferred)
        self.reuse_groups.extend(groups)
        self.reuse_actions.extend(actions)

    def send_rf_network(self,key,operation='analyze'):
        from .workspaces import ROUTES
        item=ROUTES['rf','network']
        self.open_tool(item)
        panel=self.pages[item].panel
        panel.mode.setCurrentIndex(panel.mode.findData(operation))
        panel._set_input(0,self.project.get(key).get('name') or 'Red RF',key)
        self.statusBar().showMessage('Red RF cargada. Revisá la operación y calculá.')
        return panel

    def send_sigmf_reference(self,key):
        from .workspaces import ROUTES
        item=ROUTES['sdr_capture',0]
        self.open_tool(item)
        panel=self.pages[item].panel
        panel.source_mode.setCurrentIndex(panel.source_mode.findData('replay'))
        panel.choose_reference(key)
        return panel

    def export_selected(self):
        from pathlib import Path
        from .data_import import SIGNAL_EXPORTS, signal_export_path, confirm_export_target
        from .embedded_desktop import FORMATS,export_from_desktop
        records=self.visible_records;index=self.project_list.currentRow()
        if not 0<=index<len(records):return
        record=records[index]
        bundle = 'Resultado con dependencias (*.json)'
        report = 'Informe científico (*.html)'
        if record['kind']=='signal':
            formats = SIGNAL_EXPORTS + ';;' + bundle + ';;' + report
        elif record['kind']=='system':
            formats = 'Sistema SignalLab (*.json);;' + bundle + ';;' + report
        else:
            formats = bundle + ';;' + report
        snapshot=self.project.snapshot()
        try:details=snapshot.describe(record['id'])
        except KeyError:
            self.statusBar().showMessage('El resultado ya no está en el proyecto. Volvé a seleccionarlo.')
            return
        if details.get('embedded_codes'):
            formats+=';;'+';;'.join(FORMATS)
        path,selected=QFileDialog.getSaveFileName(self,'Exportar resultado seleccionado','resultado',formats)
        if not path:return
        if selected in FORMATS:
            from .embedded_exchange import bundle_from_project
            return export_from_desktop(self,lambda context:bundle_from_project(snapshot,record['id'],context=context),
                                       path=path,chosen=selected)
        if selected==report:
            from .project_reporting import export_report
            if Path(path).suffix.lower()!='.html':
                if not confirm_export_target(self,path,path+'.html'):return
                path+='.html'
            runner=getattr(self,'_run_view_operation',self._run_operation)
            return runner('Preparando informe científico…',
                          lambda:export_report(snapshot,record['id'],path),
                          lambda _:self.statusBar().showMessage('Informe exportado a '+path))
        try:
            target=signal_export_path(path,selected)
            if not confirm_export_target(self,path,target):return
            path=str(target)
            if selected == bundle:
                snapshot.export_record(record['id'],path)
            elif record['kind']=='signal':
                save_signal_file(snapshot.get(record['id']),path)
            elif record['kind']=='system':
                write_json(path,snapshot.get(record['id']).to_document())
            else:
                snapshot.export_record(record['id'],path)
            self.statusBar().showMessage('Resultado exportado: '+path)
        except Exception as exc:QMessageBox.warning(self,'No se pudo exportar',str(exc))
    def save_project(self):
        from .data_import import confirm_export_target,signal_export_path
        path,_=QFileDialog.getSaveFileName(self,'Guardar resultados de la sesión','sesion.signallab.json','Sesión SignalLab (*.json)')
        if not path:return False
        try:
            target=signal_export_path(path,'Sesión SignalLab (*.json)')
            if not confirm_export_target(self,path,target):return False
            path=str(target)
            from .signal_editor_panel import SignalEditorPanel
            for editor in self.findChildren(SignalEditorPanel):
                if editor.pending:editor.commit()
            self.project.save(path)
            self.statusBar().showMessage('Resultados de la sesión guardados: '+path)
            return True
        except Exception as exc:
            QMessageBox.warning(self,'No se pudo guardar',str(exc))
            return False
    def import_project(self):
        path,_=QFileDialog.getOpenFileName(self,'Incorporar resultados a la biblioteca','','Resultados SignalLab (*.json *.slproj)')
        if path:
            try:
                count=self.project.merge(path);self.refresh_project();self.statusBar().showMessage(f'{count} elementos incorporados a esta sesión.')
            except Exception as exc:QMessageBox.warning(self,'No se pudo abrir',str(exc))
    def session_has_changes(self):
        from .signal_editor_panel import SignalEditorPanel
        return self.project.dirty or any(editor.pending for editor in self.findChildren(SignalEditorPanel))

    def closeEvent(self,event):
        if self._workers:
            QMessageBox.information(self,'Cálculo en curso','Cancelá el cálculo y esperá a que termine antes de cerrar.')
            event.ignore();return
        if self.session_has_changes():
            answer=QMessageBox.question(self,'Guardar antes de salir','Hay cambios sin guardar. ¿Querés guardarlos antes de salir?',QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Save)
            if answer==QMessageBox.StandardButton.Cancel:
                event.ignore();return
            if answer==QMessageBox.StandardButton.Save:
                if not self.save_project():
                    event.ignore();return
        event.accept()
