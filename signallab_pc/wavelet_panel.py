"""One workspace for CWT, multiresolution synthesis and denoising."""

from dataclasses import asdict
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget

from .execution import ExecutionContext
from .form_options import AdvancedOptions
from .numeric_input import integer_field, real_field
from .report_view import ReportView, report_panel
from .resources import ResourceLimitError
from .result_summary import Section, Summary, number
from .tool_workspace import ToolWorkspace
from .wavelet_study import WaveletRequest, save_scalogram, study_scalogram, study_wavelet
from .wavelet_view import WaveletMap


class WaveletPanel(QWidget):
    calculation_title = 'Analizar con wavelets'

    def __init__(self, window):
        super().__init__()
        self.window = window
        from .toolbox import LocalInput, ResultView

        inputs = QWidget()
        self.form = QFormLayout(inputs)
        self.form.setProperty('stackFields', True)
        self.operation = self.choice('Estudio', (
            ('Escalograma CWT','cwt'), ('Reconstrucción DWT','reconstruct'), ('Reducción de ruido','denoise')))
        self.domain = self.choice('Tipo de entrada', (('Secuencia discreta','discrete'), ('Registro continuo','continuous')))
        self.sources = {}
        self.references = {}
        self.clean = QCheckBox('Comparar con una referencia limpia')
        for kind,text in (('discrete','x[n]'),('continuous','x(t)')):
            self.sources[kind] = LocalInput('Entrada '+text, kind)
            self.references[kind] = LocalInput('Referencia limpia', kind)
            self.sources[kind].bind_project(window)
            self.references[kind].bind_project(window)
            self.form.addRow(self.sources[kind])
        self.example_fields={f'{kind}_input':source for kind,source in self.sources.items()}
        self.example_fields.update({f'{kind}_reference':source for kind,source in self.references.items()})
        named_sources=[(kind,source) for kind,source in self.sources.items()]
        named_sources.extend((f'{kind}_reference',source) for kind,source in self.references.items())
        self.help_fields={f'{prefix}_{name}':control for prefix,source in named_sources
                          for name,control in source.guide_controls().items()}
        self.form.addRow(self.clean)
        for reference in self.references.values():
            self.form.addRow(reference)
        self.cwt_family = self.choice('Wavelet madre', (
            ('Morlet compleja','cmor1.5-1.0'), ('Morlet real','morl'), ('Sombrero mexicano','mexh')))
        self.dwt_family = self.choice('Familia wavelet', (
            ('Daubechies 4','db4'), ('Haar','haar'), ('Daubechies 2','db2'), ('Symlet 4','sym4'), ('Coiflet 1','coif1')))
        self.selection = self.choice('Reconstruir', (('Todas las bandas','all'), ('Solo aproximación','approximation'),
                                                      ('Solo un detalle','detail')))
        self.threshold_mode = self.choice('Clase de umbral', (('Suave','soft'),('Duro','hard')))
        self.threshold_scope = self.choice('Aplicar a', (('Todos los detalles','all'),('Solo un detalle','detail')))
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.form.addRow(self.note)
        self.low = self.field('Primera escala','2')
        self.high = self.field('Última escala','32')
        self.count = self.field('Cantidad de escalas','32')
        self.extension = self.choice('Extensión de bordes', (
            ('Simétrica','symmetric'),('Periódica','periodization'),('Ceros','zero'),('Reflexión','reflect')))
        self.level = self.field('Niveles de análisis','Automático')
        self.detail = self.field('Número de detalle · 1 es el más fino','1')
        self.threshold = self.field('Umbral en coeficientes','Automático')
        self.advanced = AdvancedOptions(self.form,(self.low,self.high,self.count,self.extension,self.level,self.threshold))
        self.calculate_button = QPushButton('Calcular')
        self.calculate_button.setObjectName('primary')
        self.calculate_button.clicked.connect(self.calculate)
        self.form.addRow(self.calculate_button)

        self.tabs = QTabWidget()
        self.report = ReportView()
        self.map = WaveletMap()
        self.view = ResultView()
        self.view.canvas._signallab_explicit_plot = True
        self.cwt_source = None
        self.export = QPushButton('Exportar escalograma…')
        self.export.clicked.connect(self.export_scalogram)
        self.export.hide()
        report = QWidget()
        report_layout = QVBoxLayout(report)
        report_layout.setContentsMargins(0,0,0,0)
        report_layout.addWidget(report_panel(self.report),1)
        report_layout.addWidget(self.export)
        self.tabs.addTab(report, 'Informe')
        self.tabs.addTab(self.map, 'Escalograma')
        self.tabs.addTab(self.view, 'Señales')
        self.tabs.setTabVisible(1,False)
        self.tabs.setTabVisible(2,False)
        self.workspace = ToolWorkspace(inputs,self.tabs,self,titles=('Señal y wavelet','Análisis wavelet'))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.addWidget(self.workspace)
        for selector in (self.operation,self.domain,self.selection,self.threshold_scope):
            selector.currentIndexChanged.connect(self.refresh)
        self.clean.toggled.connect(self.refresh)
        self.refresh()

    def choice(self, label, entries):
        widget = QComboBox()
        widget.setAccessibleName(label)
        for text, value in entries:
            widget.addItem(text,value)
        self.form.addRow(label,widget)
        return widget

    def field(self, label, placeholder):
        widget = QLineEdit()
        widget.setAccessibleName(label)
        widget.setPlaceholderText(placeholder)
        self.form.addRow(label,widget)
        return widget

    def refresh(self):
        mode, kind = self.operation.currentData(), self.domain.currentData()
        for domain, widget in self.sources.items():
            self.form.setRowVisible(widget,domain==kind)
        for domain, widget in self.references.items():
            self.form.setRowVisible(widget,domain==kind and mode=='denoise' and self.clean.isChecked())
        rows = ((self.cwt_family,mode=='cwt'),(self.dwt_family,mode!='cwt'),(self.selection,mode=='reconstruct'),
                (self.threshold_mode,mode=='denoise'),(self.threshold_scope,mode=='denoise'),(self.clean,mode=='denoise'),
                (self.low,mode=='cwt'),(self.high,mode=='cwt'),(self.count,mode=='cwt'),
                (self.extension,mode!='cwt'),(self.level,mode!='cwt'),(self.threshold,mode=='denoise'),
                (self.detail,mode=='reconstruct' and self.selection.currentData()=='detail'
                 or mode=='denoise' and self.threshold_scope.currentData()=='detail'))
        for widget, visible in rows:
            self.advanced.set_relevant(widget,visible)
        notes = {'cwt':'El mapa muestra |CWT|² en dB. Las zonas claras dependen de la extensión en los extremos.',
                 'reconstruct':'Elegí todas las bandas para reconstruir la entrada o aislar una componente.',
                 'denoise':'Con umbral automático, el detalle más fino estima el nivel de ruido. La referencia limpia es opcional.'}
        self.note.setText(notes[mode])

    def receive(self, source, key=None):
        self.domain.setCurrentIndex(self.domain.findData(source.domain))
        entry = self.sources[source.domain]
        entry.set_source(source,key)
        return entry

    def calculate(self):
        if self.window._workers:
            return
        mode,kind = self.operation.currentData(),self.domain.currentData()
        try:
            source, store = self.sources[kind].capture_input()
            if mode == 'cwt':
                settings = dict(wavelet=self.cwt_family.currentData(), low=real_field(self.low, default=2.),
                                high=real_field(self.high, default=32.),
                                count=integer_field(self.count,minimum=1,maximum=512,default=32))
                job = lambda: study_scalogram(source, **settings)
                accept = lambda result: self.accept_cwt(result, store(), settings)
            else:
                denoise = mode=='denoise'
                options = self.threshold_scope if denoise else self.selection
                selection = options.currentData()
                request = WaveletRequest(mode,self.dwt_family.currentData(),self.extension.currentData(),
                    integer_field(self.level,minimum=1,maximum=22) if self.level.text().strip() else None,
                    selection, integer_field(self.detail,minimum=1,maximum=22,default=1) if selection=='detail' else 1,
                    self.threshold_mode.currentData() if denoise else 'soft',
                    real_field(self.threshold,minimum=0) if denoise and self.threshold.text().strip() else None)
                reference, store_ref = (self.references[kind].capture_input() if denoise and self.clean.isChecked()
                                        else (None, lambda: None))
                job = lambda: study_wavelet(source,request,reference=reference)
                accept = lambda result: self.accept_dwt(result,source,store(),reference,store_ref(),request)
        except (OSError, ValueError, ResourceLimitError) as error:
            self.workspace.show_input_issue(str(error))
            return
        def run():
            try:
                return job()
            except (ResourceLimitError, FloatingPointError, ImportError) as error:
                raise ValueError(str(error)) from error
        self.window._run_operation('Calculando análisis wavelet…',run,accept)

    def present_report(self, execution, summary, settings, parents, output=None):
        self.report.set_readable(summary)
        stored = {'report':summary.plain_text(),'settings':settings,'calculated_data':{'signal':{'result_id':output}} if output else {}}
        self.window.publish(stored,title=summary.title,operation=summary.title,parents=parents)
        journal = getattr(self.window,'_result_journal',None)
        if journal is not None:
            journal.reported(execution,outputs_registered=True)
        self.tabs.setCurrentIndex(0)

    def accept_cwt(self,result,source_id,settings):
        surface,_ = result
        self.map.set_surface(result)
        self.cwt_source = source_id
        self.export.show()
        self.view.clear_result()
        self.tabs.setTabVisible(1,True)
        self.tabs.setTabVisible(2,False)
        rows = [('Wavelet',surface.metadata['wavelet']),('Escalas',len(surface.scales)),
                ('Muestras',len(surface.coordinates)),('Escala mínima',number(surface.scales[0])),
                ('Escala máxima',number(surface.scales[-1])),
                ('Unidad de frecuencia equivalente',surface.metadata['frequency_units'])]
        rows.append(('Escalas con muestras interiores', int((2*surface.edge_samples<len(surface.coordinates)).sum())))
        notes = [surface.metadata['edge_rule'],
                 'Los colores representan 10 log₁₀(|CWT|²) respecto de una unidad de coeficiente al cuadrado.']
        report = Summary('Escalograma CWT',[Section('Escalas y bordes',rows=rows,paragraphs=notes)])
        self.present_report(result,report,settings,[source_id] if source_id else [])

    def accept_dwt(self,result,source,source_id,reference,reference_id,request):
        parents = [key for key in (source_id,reference_id) if key]
        output = self.window.publish(result.signal,operation=self.calculation_title,parents=parents)
        values = (source,result.signal) if reference is None else (source,result.signal,reference)
        self.view.show_result(values)
        self.view.result_ids = [source_id,output] if reference is None else [source_id,output,reference_id]
        self.map.clear()
        self.cwt_source = None
        self.export.hide()
        self.tabs.setTabVisible(1,False)
        self.tabs.setTabVisible(2,True)
        data = result.signal.metadata['wavelet_analysis']
        rows = [('Familia',data['wavelet']),('Extensión',data['extension']),('Niveles',data['decomposition_level']),
                ('Coeficientes de aproximación',result.bands[0])]
        rows += [(f'Coeficientes del detalle {index}',count) for index,count in enumerate(result.bands[1:],1)]
        sections = [Section('Descomposición',rows=rows)]
        def rms(metrics):
            return number(metrics['rms']) if metrics['rms'] is not None else 'Fuera de rango'
        metrics = [('RMS del cambio frente a la entrada',rms(result.difference))]
        if result.reference_errors is not None:
            metrics.extend([('RMS de la entrada frente a la referencia',rms(result.reference_errors['input'])),
                            ('RMS de la salida frente a la referencia',rms(result.reference_errors['output']))])
        if request.mode=='denoise':
            metrics.extend([('Umbral aplicado',number(data['threshold'])),('Modelo de ruido',data['noise_model']),
                            ('RMS de ruido estimado',number(data['noise_rms_estimate']) if data['noise_rms_estimate'] is not None else 'Fuera de rango')])
        sections.append(Section('Reconstrucción',rows=metrics))
        self.present_report(result,Summary('Análisis wavelet DWT',sections),asdict(request),[*parents,output],output)

    def export_scalogram(self):
        surface, source = self.map.surface, self.cwt_source
        if surface is None or self.window._workers:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Exportar escalograma', 'escalograma.npz', 'NumPy (*.npz)')
        if not path:
            return
        path = Path(path)
        if path.suffix.lower() != '.npz':
            path = path.with_suffix('.npz')
        project = self.window.project

        def write():
            context = ExecutionContext()
            digest = project.record_digest(source, context.checkpoint) if source else None
            save_scalogram(path, surface, source_digest=digest, execution=context)
            return path

        self.window._run_view_operation('Guardando escalograma…', write,
            lambda saved: self.window.statusBar().showMessage(f'Escalograma guardado en {saved}', 5000))
