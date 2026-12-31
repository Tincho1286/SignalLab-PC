"""Time-frequency results: figure controls, frame records and reversible synthesis."""
import csv,json
from math import tau
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QFormLayout,QComboBox,QLineEdit,QSpinBox,QPushButton,QLabel,QTabWidget,QMessageBox,QFileDialog
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from .report_view import ReportView,report_panel
from .result_summary import Summary,Section,number
from .atomic_file import atomic_text_file
from .numeric_input import real_field
from . import stft_tools as math
from .spectrogram_image import SpectrogramImage, configure_frequency_range
from .experimental_time_frequency import stft_frame_signal, stft_view_data, synthesize_stft, window_constraints


_SCALES = (
    ('Nivel relativo (dB)', 'relative_db'), ('Amplitud lineal', 'amplitude'),
    ('Densidad de potencia', 'density'), ('Densidad de potencia (dB)', 'density_db'),
    ('Potencia por bin', 'power'), ('Potencia por bin (dB)', 'power_db'),
)


class StftExplorer(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.data=None;self.parents=[];self.saved={};self.selection=None
        # The main command always computes the STFT. Reconstruction and band
        # power remain available through their own buttons in the result.
        self.setProperty('keepLocalAction', True)
        from .toolbox import ResultView
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self.tabs=QTabWidget();layout.addWidget(self.tabs,1)
        page=QWidget();plot=QVBoxLayout(page);self.tabs.addTab(page,'Espectrograma')
        controls=QWidget();form=QFormLayout(controls);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.scale=QComboBox()
        for name,key in _SCALES:self.scale.addItem(name,key)
        self.sides=QComboBox();self.sides.addItem('Bilateral centrado','centered');self.sides.addItem('Unilateral','one-sided')
        self.clock=QComboBox();self.clock.addItems(['Índices y rad/muestra','Segundos y rad/s','Segundos y Hz'])
        self.range=QLineEdit('100');self.range.setMaximumWidth(160);self.range.setAccessibleName('Rango visible en dB')
        self.phase=QComboBox();self.phase.addItems(['Origen del registro','Inicio local del tramo'])
        form.addRow('Rango visible (dB)',self.range)
        self.figure=Figure();self.canvas=FigureCanvasQTAgg(self.figure);self.toolbar=NavigationToolbar2QT(self.canvas,self)
        self.canvas._signallab_plot_controls=controls;plot.addWidget(controls);plot.addWidget(self.toolbar);plot.addWidget(self.canvas,1)
        self.canvas._signallab_explicit_plot=True
        self.canvas.mpl_connect('button_press_event',self.pick_frame)
        self.frame_view=ResultView();self.tabs.addTab(self.frame_view,'Ventana seleccionada')
        self.frame_controls = QWidget()
        self.frame_view.layout().insertWidget(0, self.frame_controls)
        form = QFormLayout(self.frame_controls)
        form.setContentsMargins(0, 0, 0, 0)
        form.setProperty('stackFields', True)
        self.frame = QSpinBox()
        self.frame.setRange(1, 1)
        self.frame.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.frame.setAccessibleName('Ventana temporal seleccionada')
        form.addRow('Ventana temporal', self.frame)
        self.part = QComboBox()
        self.part.addItems(['Espectro de la ventana', 'Tramo de entrada', 'Ventana aplicada',
                            'Tramo enventanado', 'Densidad bilateral de la ventana'])
        form.addRow('Mostrar de la ventana', self.part)
        from .figure_representation import register_choices
        register_choices(self.canvas, ('Escala del mapa',self.scale), ('Frecuencias del mapa',self.sides),
                         ('Ejes',self.clock),
                         ('Referencia de fase del espectro',self.phase), menu_only=True)
        register_choices(self.frame_view.canvas, ('Vista de la ventana',self.part))
        register_choices(self.frame_view.canvas, ('Referencia de fase',self.phase), menu_only=True)
        page=QWidget();inverse_layout=QVBoxLayout(page);self.tabs.addTab(page,'Reconstrucción')
        self.reconstruct=QPushButton('Reconstruir registro desde STFT');self.reconstruct.setObjectName('primary');self.reconstruct.clicked.connect(self.inverse);inverse_layout.addWidget(self.reconstruct)
        self.inverse_note=QLabel('La inversa verifica que las ventanas conserven información en cada muestra.');self.inverse_note.setWordWrap(True);inverse_layout.addWidget(self.inverse_note)
        self.inverse_view=ResultView();inverse_layout.addWidget(self.inverse_view,1)
        from .spectral_measurements_panel import StftBandPowerView
        self.band_power=StftBandPowerView(owner);self.tabs.addTab(self.band_power,'Potencia por banda')
        self.report=ReportView()
        self.report_index=self.tabs.addTab(report_panel(self.report),'Informe')
        self.export=QPushButton('Exportar STFT completa (CSV)…');self.export.clicked.connect(self.export_matrix);layout.addWidget(self.export)
        self.export.setProperty('resultExport',True)
        for combo in (self.scale,self.clock,self.sides):combo.currentIndexChanged.connect(self.redraw)
        self.phase.currentIndexChanged.connect(self.show_frame);self.frame.valueChanged.connect(self.show_frame);self.part.currentIndexChanged.connect(self.show_frame);self.range.editingFinished.connect(self.redraw)

    def set_data(self,data,parents,*,restoring=False,profile=None):
        self._map_key=None
        profile=profile or data['metadata'].get('analysis_profile')
        self.data=data;self.parents=list(parents);self.saved={};m=data['metadata']
        self.band_power.set_data(data,parents)
        self.figure.clear();self.axis=None;self.selection=None;self.canvas._signallab_has_plot_result=False
        self.frame_view.clear_result()
        self.frame.blockSignals(True);self.frame.setMaximum(m['frames']);self.frame.setValue(1);self.frame.blockSignals(False)
        continuous=m['input_domain']=='continuous'
        has_clock=continuous or 'sample_rate_hz' in m['input_clock']
        self.clock.blockSignals(True)
        self.clock.setCurrentIndex(2 if has_clock else 0)
        self.clock.model().item(0).setEnabled(not continuous)
        self.clock.setEnabled(has_clock);self.clock.blockSignals(False)
        self.clock.setToolTip('El reloj registrado permite convertir los ejes.' if self.clock.isEnabled() else 'Sin Fs registrada, se utilizan índices y rad/muestra.')
        real = not np.any(data['source'].values.imag != 0)
        self.sides.blockSignals(True)
        if profile=='dtmf':
            self.sides.setCurrentIndex(1 if real else 0)
            self.scale.blockSignals(True)
            self.scale.setCurrentIndex(self.scale.findData('relative_db'))
            self.scale.blockSignals(False)
            self.range.setText('60')
        self._dtmf = profile == 'dtmf' and real
        if not real:self.sides.setCurrentIndex(0)
        self.sides.setEnabled(real);self.sides.blockSignals(False)
        self.sides.setToolTip('La vista unilateral combina los pares conjugados.' if real else 'Las señales complejas requieren el eje bilateral.')
        self.inverse_view.clear_result();self.inverse_note.setText('Calculá la inversa para recuperar el registro.')
        self.redraw(publish_frame=not restoring)
        if not restoring:
            self.tabs.setCurrentIndex(self.report_index)

    def window_report(self, view=None):
        m=self.data['metadata']
        nola,cola=window_constraints(self.data) if view is None else (view['nola'],view['cola'])
        rows = [('NOLA · solapamiento no nulo','Sí' if nola else 'No'),
                ('COLA · suma constante de ventanas','Sí' if cola else 'No')]
        rate=1/m['input_step'] if m['input_domain']=='continuous' else m['input_clock'].get('sample_rate_hz')
        if rate is not None:
            rows.append(('Frecuencia de muestreo (Hz)',number(rate)))
        else:
            rows.append(('Eje en Hz','Falta Fs. Al importar MATLAB, elegí el vector de tiempo en segundos o indicá Fs.'))
        if view is not None:
            units=view['frequency_units']
            rows.extend([(f'Separación de bins ({units})',number(view['bin_spacing'])),
                         (f'Ancho de ruido equivalente ({units})',number(view['equivalent_noise_bandwidth']))])
        self.report.set_readable(Summary('STFT y espectrograma',[Section('Ventanas calculadas',rows=[
            ('Ventana periódica',m['window']),('Longitud (muestras)',m['window_length']),
            ('Solapamiento (muestras)',m['overlap']),('Salto (muestras)',m['hop']),
            ('Puntos por FFT',m['nfft']),('Cantidad de ventanas',m['frames']),
            ('Ceros iniciales',m['left_padding']),('Ceros en la última ventana',m['last_frame_zeros']),
        ]),Section('Resolución y síntesis',rows=rows,paragraphs=[
            'La separación entre bins depende de NFFT. El ancho de ruido equivalente depende de la ventana.',
            'La reconstrucción ponderada requiere cobertura en todas las muestras. Se comprueban los extremos del registro al invertir.',
        ])]))

    @property
    def physical(self):return self.clock.currentIndex()!=0

    @property
    def hz(self):return self.clock.currentIndex()==2

    def redraw(self,*_,publish_frame=True):
        if self.data is None:return
        try:
            mode=self.scale.currentData()
            logarithmic=mode.endswith('_db');self.range.setEnabled(logarithmic)
            span=real_field(self.range,minimum=0,strict=True) if logarithmic else None
            key=(mode,self.sides.currentData(),self.clock.currentIndex())
            if key==self._map_key and self.axis is not None and self.axis.images:
                if logarithmic:
                    image=self.axis.images[0]
                    image.set_clim(image.norm.vmax-span,image.norm.vmax)
                    self.canvas.draw_idle()
                return
            result=stft_view_data(self.data,sides=self.sides.currentData(),scale=mode,
                                  frequency_unit='hz' if self.hz else 'rad',physical=self.physical)
            frequency,centers=result.frequencies,result.coordinates
            unit,time_unit=result.metadata['frequency_units'],result.metadata['time_units']
            label=f"Densidad ({result.metadata['amplitude_units']}² / {unit})" if mode.startswith('density') else self.scale.currentText()
            top=float(result.magnitude.max())
            if logarithmic:
                top=top if np.isfinite(top) else 0.
                limits=(top-span,top)
                if mode.startswith('density'):label+= ' · dB respecto de 1 unidad de densidad'
            else:
                limits=(0,top if top>0 else 1)
            m=self.data['metadata'];spacing=m['input_step'] if m['input_domain']=='continuous' or not self.physical else 1/float(m['input_clock']['sample_rate_hz'])
            half=m['hop']*spacing/2;df=frequency[1]-frequency[0]
            self.figure.clear();self.figure.set_layout_engine('constrained');self.axis=self.figure.add_subplot(111)
            extent=(centers[0]-half,centers[-1]+half,frequency[0]-df/2,frequency[-1]+df/2)
            image=SpectrogramImage(self.axis,result.magnitude,(centers,frequency),extent,limits)
            self.axis.set_autoscale_on(False)
            configure_frequency_range(self.axis, image, scale=mode,
                                      dtmf=self._dtmf and self.hz and self.sides.currentData()=='one-sided')
            self._map_key=key
            self.axis._signallab_owns_click=True
            self.axis.set_xlabel('Centro de ventana ('+time_unit+')');self.axis.set_ylabel(('f' if self.hz else 'ω')+' ('+unit+')');self.axis.set_title('STFT · '+self.scale.currentText());self.figure.colorbar(image,ax=self.axis,label=label)
            from .vertical_ranges import Ordinate, restore_ranges
            rate = 1 / spacing if self.physical else m['input_clock'].get('sample_rate_hz')
            factor = 1. if self.hz else tau if self.physical else tau / (rate or 1.)
            self.axis._signallab_ordinate = Ordinate('stft_frequency', multiplier=factor)
            restore_ranges(self.figure)
            self.selection=None;self._centers=centers;self._spacing=spacing;self.canvas.draw_idle()
            self.window_report(result.metadata)
        except Exception as exc:
            self.figure.clear();self.axis=None;self.selection=None;self.canvas._signallab_has_plot_result=False
            self.window_report()
            axis=self.figure.add_subplot(111);axis.set_axis_off();axis.text(.04,.5,'Vista no disponible.\n'+str(exc),transform=axis.transAxes,wrap=True);self.canvas.draw_idle()
            QMessageBox.warning(self,'Vista del espectrograma',str(exc))
        self.show_frame(notify=False, publish=publish_frame)

    def pick_frame(self,event):
        if self.data is None or event.inaxes is not getattr(self,'axis',None) or event.button!=1 or event.xdata is None or self.toolbar.mode or getattr(event,'key',None)=='shift':return
        position=int(np.searchsorted(self._centers,event.xdata))
        candidates=range(max(0,position-1),min(len(self._centers),position+1))
        self.frame.setValue(1+min(candidates,key=lambda index:abs(self._centers[index]-event.xdata)))

    def show_frame(self,*_,notify=True,publish=True):
        if self.data is None:return
        try:
            index=self.frame.value()-1;part=self.part.currentIndex();phase='global' if self.phase.currentIndex()==0 else 'local'
            value=(stft_frame_signal(self.data,index,physical=self.physical,hz=self.hz,phase=phase,density=part==4)
                   if part in (0,4) else math.frame_signals(self.data,index)[part-1])
            key=(index,part,self.clock.currentIndex(),phase)
            if publish and key not in self.saved:
                self.saved[key]=self.owner.publish(value,operation='Inspección STFT · '+value.name,parents=self.parents)
            self.frame_view.show_result(value)
            self.frame_view.result_ids=[self.saved[key]] if key in self.saved else []
            if getattr(self,'axis',None) is not None:
                if self.selection is not None:self.selection.remove()
                center=self._centers[index];half=self.data['metadata']['window_length']*self._spacing/2
                self.selection=self.axis.axvspan(center-half,center+half,facecolor='#ffffff',alpha=.12,edgecolor='#ffffff')
                self.selection._signallab_probe=True;self.selection._signallab_reference=True;self.canvas.draw_idle()
        except Exception as exc:
            self.frame_view.clear_result('No se obtuvo esta vista: '+str(exc))
            if notify:QMessageBox.warning(self,'Ventana seleccionada',str(exc))

    def inverse(self):
        if self.data is None:return
        data=self.data
        def accept(result):
            key=self.owner.publish(result,operation='STFT inversa',parents=self.parents);self.inverse_view.show();self.inverse_view.show_result(result);self.inverse_view.result_ids=[key]
            peak=max(np.max(abs(data['source'].values.real)),np.max(abs(data['source'].values.imag)))
            error=float(np.max(abs(result.values/peak-data['source'].values/peak))) if peak else float(np.max(abs(result.values)))
            self.inverse_note.setText(f'Registro reconstruido: {len(result.values)} muestras. Error máximo respecto al registro de entrada, dividido por su amplitud máxima de componente: {error:.6g}. Cobertura mínima: {result.metadata["coverage_min"]:.6g}.')
        self.owner._run_operation('Reconstruyendo registro desde STFT…',lambda:synthesize_stft(data),accept)

    def export_matrix(self):
        if self.data is None:return
        path,_=QFileDialog.getSaveFileName(self,'Exportar STFT completa','stft.csv','CSV (*.csv)')
        if not path:return
        try:
            data=self.data;m=data['metadata'];phase='global' if self.phase.currentIndex()==0 else 'local';frequency,centers,unit,time_unit,_=math.axes(data,self.physical)
            if self.hz:frequency=frequency/tau;unit='Hz'
            with atomic_text_file(path,newline='') as stream:
                stream.write('# '+json.dumps(dict(m,export_phase=phase,export_frequency_units=unit,export_time_units=time_unit),ensure_ascii=False)+'\n');writer=csv.writer(stream);writer.writerow(['ventana','centro','frecuencia_hz' if self.hz else 'frecuencia_angular','real','imaginaria'])
                for index,center in enumerate(centers):
                    spectrum=math.spectrum(data,index,physical=self.physical,phase=phase)
                    for omega,value in zip(frequency,spectrum.values):writer.writerow([index+1,float(center),float(omega),float(value.real),float(value.imag)])
            self.owner.statusBar().showMessage('STFT completa exportada: '+path)
        except Exception as exc:QMessageBox.warning(self,'No se pudo exportar',str(exc))
