"""Live SDR plots using SignalLab's shared figure and cursor controls."""

import math
from time import monotonic
from types import SimpleNamespace

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import QSignalBlocker, QSize, Qt
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QLineEdit, QSizePolicy, QVBoxLayout, QWidget

from .numeric_input import real_field
from .signal_plot import configure_axis
from .sdr_spectrum_navigation import SpectrumNavigator
from .live_plot_range import LiveRange
from .sdr_acquisition import RECENT_SPECTRUM_WINDOWS
from .theme_tokens import COLORS
from .visible_curve import visible_indices


SPECTRUM_WINDOW_NAMES = {'boxcar': 'Rectangular', 'hann': 'Hann', 'hamming': 'Hamming',
                         'blackman': 'Blackman', 'blackmanharris': 'Blackman-Harris',
                         'bartlett': 'Bartlett', 'kaiser': 'Kaiser'}


def spectrum_amplitude(frame, trace):
    """Recover coherent amplitude from the power in one equivalent noise band."""
    bandwidth = frame.measurements.get('fft_enbw_hz')
    if trace == 'instant' or bandwidth is None or not frame.waterfall.size:
        return np.hypot(frame.fft.real, frame.fft.imag), 1
    measured = frame.trace_peak if trace == 'peak' else frame.trace_average
    if measured is not None:
        return np.sqrt(measured)*math.sqrt(bandwidth), frame.measurements['trace_windows']
    rows = frame.waterfall[-RECENT_SPECTRUM_WINDOWS:]
    density = rows.max(axis=0) if trace == 'peak' else np.add.reduce(rows/len(rows), axis=0)
    return np.sqrt(density)*math.sqrt(bandwidth), len(rows)


class LiveCaption(QLabel):
    """A fixed-height live readout. Changing numbers never resize the canvas."""
    def __init__(self):
        super().__init__()
        self.full_text = ''
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)

    def set_caption(self, text):
        if text != self.full_text:
            self.full_text = text
            self.setToolTip(text)
            self.fit_text()

    def sizeHint(self):
        return QSize(0,self.fontMetrics().height()+3)

    def minimumSizeHint(self):
        return self.sizeHint()

    def fit_text(self):
        text = self.fontMetrics().elidedText(self.full_text,Qt.TextElideMode.ElideRight,max(0,self.contentsRect().width()))
        if text != self.text():
            self.setText(text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_text()


class SdrView(QWidget):
    def __init__(self, *, embedded=False):
        super().__init__()
        self.frame = None
        self.axes = None
        self._artists = ()
        self._last_layout = None
        self._background = None
        self._render_key = None
        self._label_size = None
        self._radio_image = None
        self._line_range = LiveRange()
        self._visible_band = None
        self._scale_key = None
        self._waterfall_ceiling = None
        self._waterfall_smaller_since = None
        self._vertical_key = None
        self._manual_vertical = {}
        self._vertical_bounds = None
        self._vertical_unit = None
        self._receiver = None
        self._receiver_details = {}
        self._last_probe_update = 0.
        self._waterfall_span = ('90', 90.)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.figure = Figure(layout='constrained')
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.mpl_connect('draw_event', self._capture_background)
        self.canvas._signallab_explicit_plot = True
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.navigator = SpectrumNavigator(self.canvas, self.toolbar)
        self.overview = None
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
        options = QWidget()
        form = QFormLayout(options)
        self.display_form = form
        self.mode = QComboBox()
        for label, key in (('Espectro y waterfall', 'radio'), ('Espectro FFT', 'fft'), ('Densidad promedio', 'psd'), ('Waterfall', 'waterfall'),
                           ('I/Q en el tiempo', 'time'), ('Constelación I/Q', 'iq')):
            self.mode.addItem(label, key)
        self.frequency = QComboBox()
        self.frequency.addItem('Banda base (Hz)', 'offset')
        self.frequency.addItem('Radiofrecuencia (Hz)', 'absolute')
        self.time_axis = QComboBox()
        for label,key in (('Tiempo relativo · unidad automática','auto'),('Tiempo relativo (s)','s'),
                          ('Tiempo relativo (ms)','ms'),('Tiempo relativo (µs)','us'),
                          ('Índice de muestra n','samples')):
            self.time_axis.addItem(label,key)
        self.scale = QComboBox()
        for label, key in (('Lineal', 'linear'), ('dB relativos', 'relative'), ('dBFS', 'full_scale'),
                           ('Automática · dBFS si hay referencia', 'auto')):
            self.scale.addItem(label, key)
        self.scale.setCurrentIndex(self.scale.findData('auto'))
        self.trace = QComboBox()
        for label, key in (('Última ventana', 'instant'), ('Promedio reciente', 'average'),
                           ('Máximo reciente', 'peak')):
            self.trace.addItem(label, key)
        self.range_db = QLineEdit('90')
        self.vertical_mode = QComboBox()
        self.vertical_mode.addItem('Automático · estable', 'auto')
        self.vertical_mode.addItem('Manual', 'manual')
        self.vertical_min = QLineEdit()
        self.vertical_max = QLineEdit()
        self.help_fields = {
            'view': self.mode, 'frequency': self.frequency, 'time_axis': self.time_axis,
            'scale': self.scale, 'trace': self.trace, 'range_db': self.range_db,
            'vertical_mode': self.vertical_mode, 'vertical_min': self.vertical_min,
            'vertical_max': self.vertical_max,
        }
        from .operation_guides import operation_guides

        guide, = operation_guides()['sdr_capture', 0]
        guide.describe_controls(self.help_fields)
        representation_fields = ('view','frequency','time_axis','scale','trace')
        from .figure_representation import RepresentationButton, register_choices
        register_choices(self.canvas, *((guide.field_labels[name], self.help_fields[name])
                                        for name in representation_fields), menu_only=True)
        if embedded:
            self.representation = RepresentationButton(self.canvas,self)
            layout.insertWidget(0,self.representation,alignment=Qt.AlignmentFlag.AlignRight)
        for name in ('range_db','vertical_mode','vertical_min','vertical_max'):
            field = self.help_fields[name]
            form.addRow(guide.field_labels[name], field)
        self.spectral_span = LiveCaption()
        self.spectral_span.setObjectName('muted')
        self.spectral_span.hide()
        form.addRow(self.spectral_span)
        self.canvas._signallab_plot_controls = options
        layout.insertWidget(int(embedded), options)
        self.mode.currentIndexChanged.connect(self.reset_layout)
        self.frequency.currentIndexChanged.connect(self.reset_layout)
        self.scale.currentIndexChanged.connect(self.update_trace)
        self.trace.currentIndexChanged.connect(self.update_trace)
        self.range_db.editingFinished.connect(self.update_trace)
        self.time_axis.currentIndexChanged.connect(self.reset_layout)
        self.vertical_mode.currentIndexChanged.connect(self._vertical_changed)
        self.vertical_min.editingFinished.connect(self._vertical_changed)
        self.vertical_max.editingFinished.connect(self._vertical_changed)
        self._vertical_rows()
        self.refresh_display_controls(self.mode.currentData())

    def _vertical_rows(self):
        manual = self.vertical_mode.currentData() == 'manual'
        for field in (self.vertical_min,self.vertical_max):
            self.display_form.setRowVisible(field,manual)
            field.setEnabled(manual)

    def _prepare_vertical(self, key, reference=1.):
        from .vertical_ranges import Ordinate

        self._vertical_unit = Ordinate(key[0], key[1] in ('relative', 'full_scale'), reference=reference)
        if key == self._vertical_key:
            return
        self._vertical_key = key
        saved = self._manual_vertical.get((key[0], key[2]))
        bounds = saved[0].convert(saved[1], self._vertical_unit) if saved else None
        self._vertical_bounds = bounds
        if bounds is None and self.axes is not None:
            self.axes._signallab_y_mode = 'auto'
            self.axes.set_autoscaley_on(True)
        with QSignalBlocker(self.vertical_mode):
            self.vertical_mode.setCurrentIndex(self.vertical_mode.findData('manual' if bounds else 'auto'))
        if bounds:
            self.vertical_min.setText(format(bounds[0],'.12g'))
            self.vertical_max.setText(format(bounds[1],'.12g'))
        else:
            self.vertical_min.clear()
            self.vertical_max.clear()
        self._vertical_rows()

    def _vertical_changed(self, *_):
        self._vertical_rows()
        if self.axes is None or self._vertical_key is None:
            return
        from .plot_scale import set_vertical_range
        from .validation import mark_field
        if self.vertical_mode.currentData() == 'manual':
            current = self.axes.get_ylim()
            for field,value in zip((self.vertical_min,self.vertical_max),current):
                if not field.text().strip():
                    field.setText(format(value,'.12g'))
            try:
                bounds = real_field(self.vertical_min),real_field(self.vertical_max)
                set_vertical_range(self.axes,'manual',bounds)
            except ValueError as error:
                if not self.vertical_min.property('inputError') and not self.vertical_max.property('inputError'):
                    mark_field(self.vertical_max,str(error))
                return
            self._vertical_bounds = bounds
            self._manual_vertical[(self._vertical_key[0], self._vertical_key[2])] = self._vertical_unit, bounds
        else:
            self._vertical_bounds = None
            self._manual_vertical.pop((self._vertical_key[0], self._vertical_key[2]),None)
            set_vertical_range(self.axes,'auto')
            self._line_range.reset()
            self._scale_key = None
        self.update_trace()

    def _apply_manual_vertical(self):
        bounds = self._vertical_bounds
        if bounds is not None:
            axis = self.axes
            if tuple(axis.get_ylim()) != bounds or axis.get_autoscaley_on():
                axis.set_ylim(*bounds,auto=False)
            axis._signallab_y_mode = 'manual'

    def _vertical_from_dialog(self, mode, bounds):
        """Keep the detached figure and the per-view controls in sync."""
        key = self._vertical_key
        group = key[0], key[2]
        if mode == 'manual':
            self._manual_vertical[group] = self._vertical_unit, bounds
        else:
            self._manual_vertical.pop(group,None)
        self._vertical_key = None
        self._prepare_vertical(key, self._vertical_unit.reference)
        self._scale_key = None
        self._line_range.reset()
        self.update_trace()

    def enable_dft_views(self):
        if self.mode.findData('dft')<0:
            self.mode.addItem('DFT por ventanas · módulo','dft')
            self.mode.addItem('DFT por ventanas · fase','dft_phase')

    def configure_monitor(self, view):
        """Offer only the representations supported by a monitor's data."""
        if view=='dft':
            self.enable_dft_views()
            allowed={'dft','dft_phase'}
        elif view in ('time','iq'):
            allowed={'time','iq'}
        elif view=='waterfall':
            allowed={'radio','fft','psd','waterfall'}
        else:
            allowed={'fft','psd'}
        with QSignalBlocker(self.mode):
            for index in reversed(range(self.mode.count())):
                if self.mode.itemData(index) not in allowed:
                    self.mode.removeItem(index)
            self.mode.setCurrentIndex(self.mode.findData(view))
        if view in ('time','iq'):
            self.scale.setCurrentIndex(self.scale.findData('linear'))
        self.reset_layout()

    def refresh_display_controls(self, selected, *, resolved_rf=None, full_scale=None):
        spectral = selected in ('radio','fft','psd','waterfall')
        amplitude = selected in ('radio','fft','time')
        self.frequency.setEnabled(spectral)
        self.time_axis.setEnabled(selected=='time')
        self.scale.setEnabled(amplitude)
        self.trace.setEnabled(selected in ('radio','fft'))
        show_range = selected in ('radio','waterfall')
        if self.display_form.isRowVisible(self.range_db)!=show_range:
            self.display_form.setRowVisible(self.range_db,show_range)
        self.range_db.setEnabled(show_range)
        for item,enabled in ((self.frequency.model().item(1),resolved_rf is not False),
                             (self.scale.model().item(2),full_scale is not None)):
            if item.isEnabled()!=enabled:
                item.setEnabled(enabled)
        if spectral and resolved_rf is False and self.frequency.currentData()=='absolute':
            with QSignalBlocker(self.frequency):
                self.frequency.setCurrentIndex(self.frequency.findData('offset'))
        if amplitude and full_scale is None and self.scale.currentData()=='full_scale':
            with QSignalBlocker(self.scale):
                self.scale.setCurrentIndex(self.scale.findData('auto'))

    def reset_layout(self, *_):
        self._last_layout = None
        if self.frame is not None:
            self.update_frame(self.frame)
        else:
            self.refresh_display_controls(self.mode.currentData())

    def update_trace(self, *_):
        if self.frame is not None:
            self.update_frame(self.frame)

    def temporal_axis(self, count, rate):
        choice = self.time_axis.currentData()
        if choice=='samples':
            return np.arange(count,dtype=np.int64),'Índice dentro de la ventana n'
        duration = max(1,count-1)/rate
        if choice=='auto':
            choice='us' if duration<.001 else 'ms' if duration<1 else 's'
        factor, unit = {'s':(1.,'s'),'ms':(1000.,'ms'),'us':(1e6,'µs')}[choice]
        return np.arange(count,dtype=float)*(factor/rate),f'Tiempo relativo ({unit})'

    def temporal_values(self, values, context):
        ys = (values.real,) if context.representation=='real' else (values.real,values.imag)
        names = ('x',) if context.representation=='real' else ('I','Q')
        scale = self.scale.currentData()
        if scale=='relative' or scale=='full_scale' and context.full_scale is not None:
            reference = context.full_scale if scale=='full_scale' else max(float(np.max(np.abs(values))),np.finfo(float).tiny)
            with np.errstate(divide='ignore',invalid='ignore'):
                ys = tuple(np.maximum(20*(np.log10(np.abs(y))-math.log10(reference)),-300.) for y in ys)
            suffix = 'dBFS' if scale=='full_scale' else 'dB relativos al pico'
            return ys,tuple('|'+name+'|' for name in names),f'Magnitud ({suffix})'
        return ys,names,f'Amplitud ({context.amplitude_units})'

    def clear_frame(self):
        self.frame = None
        self._last_layout = None
        self._background = self._render_key = self._radio_image = None
        self._artists = ()
        self.spectral_span.hide()
        self.navigator.detach(reset=True)
        self.overview = None
        self.figure.clear()
        self.canvas.draw_idle()

    def _layout(self, signature):
        rebuild = signature != self._last_layout
        if rebuild:
            self.navigator.detach()
            self.overview = None
            self.figure.clear()
            self.figure.set_facecolor(COLORS['report'])
            self._background = self._render_key = self._radio_image = None
            self._line_range.reset()
            self._visible_band = None
            self._scale_key = None
            self._waterfall_ceiling = self._waterfall_smaller_since = None
            if signature[0]=='radio':
                grid = self.figure.add_gridspec(3,1,height_ratios=(4,2.5,1.25))
                self.axes = self.figure.add_subplot(grid[0])
                self.radio_waterfall = self.figure.add_subplot(grid[1],sharex=self.axes)
                self.axes.tick_params(labelbottom=False)
                self.overview = self.figure.add_subplot(grid[2])
            elif signature[0] in ('fft','psd','waterfall'):
                grid = self.figure.add_gridspec(2,1,height_ratios=(5,1.25))
                self.axes = self.figure.add_subplot(grid[0])
                self.overview = self.figure.add_subplot(grid[1])
            else:
                self.axes = self.figure.add_subplot(111)
            for axis in self.figure.axes:
                axis.set_facecolor(COLORS['panel'])
                axis.tick_params(colors=COLORS['muted'])
                axis.xaxis.label.set_color(COLORS['text'])
                axis.yaxis.label.set_color(COLORS['text'])
                for spine in axis.spines.values():
                    spine.set_color(COLORS['border'])
                if axis is self.axes:
                    axis.grid(True,color=COLORS['grid'],alpha=.35)
                else:
                    axis.grid(False)
            self._artists = ()
            self.axes._signallab_vertical_changed = self._vertical_from_dialog
            self._last_layout = signature
        return rebuild

    def _paintable(self):
        images = () if self._radio_image is None else (self._radio_image,)
        return (*self._artists, *images, *self.navigator.artists)

    def _scene_key(self):
        return tuple((axis.get_xlim(),axis.get_ylim(),tuple(axis.bbox.bounds)) for axis in self.figure.axes)

    def _capture_background(self, event):
        if event.canvas.is_saving() or not self._paintable():
            return
        from .signal_plot import vertical_axis_name
        size = (tuple(self.figure.bbox.size), tuple(vertical_axis_name(axis) for axis in self.figure.axes))
        if size != self._label_size:
            self._label_size = size
            from .plot_view import fit_axis_labels
            before = [(axis.get_ylabel(), axis.yaxis.label.get_fontsize()) for axis in self.figure.axes]
            fit_axis_labels(self.canvas, use_axis_height=True)
            if before != [(axis.get_ylabel(), axis.yaxis.label.get_fontsize()) for axis in self.figure.axes]:
                self.canvas.draw_idle()
        self._render_key = self._scene_key()
        self._background = tuple((axis,self.canvas.copy_from_bbox(axis.bbox)) for axis in self.figure.axes)
        self._refresh_spectrum_curves()
        for artist in self._paintable():
            artist.axes.draw_artist(artist)

    def _paint_frame(self):
        self.canvas._signallab_live = True
        self._refresh_spectrum_curves()
        if not self.canvas.isVisible() or self._background is None or self._render_key != self._scene_key():
            self.canvas.draw_idle()
            return
        for _,region in self._background:
            self.canvas.restore_region(region)
        for artist in self._paintable():
            artist.axes.draw_artist(artist)
        probe = getattr(self.canvas,'_signallab_probe',None)
        if probe is not None:
            now = monotonic()
            renderer = self.canvas.get_renderer()
            if now-self._last_probe_update >= .125:
                probe.drawn(SimpleNamespace(renderer=renderer))
                self._last_probe_update = now
            elif probe.enabled:
                probe.paint_over_frame(renderer)
        self.canvas.update()

    def _refresh_spectrum_curves(self):
        if self.overview is None:
            return
        for line in self._artists:
            full = getattr(line,'_signallab_probe_curve',None)
            if full is None:
                continue
            x,y = full
            budget = max(1024,int(self.axes.bbox.width*4))
            bounds = (*self.axes.get_xlim(),budget,id(y))
            if getattr(line,'_sdr_visible_key',None) == bounds:
                continue
            if len(x) > budget:
                ids = visible_indices(x,y,*bounds[:2],budget=budget)
                line.set_data(x[ids],y[ids])
            else:
                line.set_data(x,y)
            # Full scientific values remain available to probes and zoom.
            line.get_path().should_simplify = False
            line._sdr_visible_key = bounds

    def update_frame(self, frame):
        self.frame = frame
        selected = self.mode.currentData()
        if selected in ('dft','dft_phase') and frame.dft_frame is None:selected='time'
        spectral = selected in ('radio','fft', 'psd', 'waterfall')
        context = frame.context
        with np.errstate(over='ignore', invalid='ignore'):
            absolute_axis = frame.frequencies_hz + context.center_hz if context.center_hz is not None else None
            resolved_rf = bool(absolute_axis is not None and absolute_axis.size > 1 and np.isfinite(absolute_axis).all()
                               and np.all(absolute_axis[1:] > absolute_axis[:-1]))
        if spectral and not frame.frequencies_hz.size:
            # A short gap or a block shorter than L is not a change of view.
            # Retain the last valid spectrum until another complete FFT exists.
            if self._last_layout is not None and self._last_layout[0] == selected:
                return
            self.spectral_span.set_caption('Esperando una ventana FFT completa…')
            self.spectral_span.show()
            return
        elif selected == 'waterfall' and not frame.waterfall.size:
            selected = 'fft'
        self.refresh_display_controls(selected,resolved_rf=resolved_rf,full_scale=context.full_scale)
        receiver = frame.receiver_context or context
        if receiver is not self._receiver:
            self._receiver = receiver
            self._receiver_details = receiver.configuration
        encoding = self._receiver_details.get('driver_iq_format')
        span = []
        if encoding:
            channel = self._receiver_details.get('effective',{}).get('channel')
            if channel is not None:
                mode = self._receiver_details.get('rx_route',{}).get('mode')
                span.append(f'Entrada activa · RX{channel+1}' + (f' ({mode})' if mode else ''))
            antenna = self._receiver_details.get('effective',{}).get('antenna')
            if antenna:
                span.append(f'Puerto · {antenna}')
        if selected in ('radio','fft','psd','waterfall') and context.center_hz is not None:
            span.append(f'Centro efectivo · {context.center_hz/1e6:.9g} MHz')
            span.append(f'Ancho del espectro · {context.clock.sample_rate_hz/1e6:g} MHz (Fs)')
            if receiver.bandwidth_hz is not None:
                span.append(f'Ancho de banda RF · {receiver.bandwidth_hz/1e6:g} MHz')
        if encoding:
            span.append(f'I/Q · {encoding}')
        if frame.measurements.get('sampled_spectrum') and selected in ('radio','fft','psd','waterfall'):
            span.append('FFT en ventanas espaciadas')
        if frame.measurements.get('waterfall_paced') and selected in ('radio','waterfall'):
            span.append('Waterfall · potencia media por actualización')
        if selected in ('radio','fft','psd','waterfall') and (spacing := frame.measurements.get('fft_bin_spacing_hz')):
            name = frame.measurements.get('fft_window')
            span.append(f'FFT · {frame.frequencies_hz.size:,} puntos · Δf {spacing:.4g} Hz · {SPECTRUM_WINDOW_NAMES.get(name, name)}')
            if (density := frame.measurements.get('median_density_dbfs_hz')) is not None:
                span.append(f'Mediana PSD · {density:.1f} dBFS/Hz')
        if selected in ('radio','fft'):
            magnitude, count = spectrum_amplitude(frame, self.trace.currentData())
            span.append(f'{self.trace.currentText()} · {count} ventana' + ('s' if count != 1 else ''))
        if selected in ('dft','dft_phase'):
            span.append(f'DFT de N = {len(frame.dft_frame.coefficients)} muestras · inicio n = {frame.dft_frame.first_index:,}')
        if selected=='time':
            first_time = context.clock.time_at(frame.block_index)
            span.append(f'Primera muestra · n = {frame.block_index:,}' + (f' · t = {first_time:.6g} s' if first_time is not None else ''))
        if 'rms' in frame.measurements and 'power' in frame.measurements:
            span.append(f"RMS acumulado · {frame.measurements['rms']} | Potencia · {frame.measurements['power']}")
        if selected=='waterfall' and frame.waterfall_indices:
            latest = frame.waterfall_indices[-1]
            latest_time = context.clock.time_at(latest)
            span.append(f'Última ventana · n = {latest:,}' + (f' · t = {latest_time:.6g} s' if latest_time is not None else ''))
        caption = '   |   '.join(span)
        self.spectral_span.set_caption(caption)
        if self.spectral_span.isHidden():
            self.spectral_span.show()
        absolute = self.frequency.currentData() == 'absolute' and resolved_rf
        spectrum = absolute_axis if absolute else frame.frequencies_hz
        frequency_label = 'Frecuencia RF (Hz)' if absolute else 'Frecuencia de banda base (Hz)'
        paced = selected in ('radio', 'waterfall') and bool(frame.measurements.get('waterfall_paced'))
        signature = (selected, absolute, context.clock.sample_rate_hz, context.center_hz, paced,
                     frame.frequencies_hz.size, len(frame.values) if selected=='time' else 0,
                     self.time_axis.currentData(), context.representation, tuple(COLORS.values()))
        rebuild = self._layout(signature)
        scale_key = (self.scale.currentData(),context.full_scale,context.amplitude_units)
        scale_changed = scale_key != self._scale_key
        self._scale_key = scale_key
        effective_scale = self.scale.currentData()
        if effective_scale == 'auto':
            effective_scale = ('linear' if selected == 'time' else
                               'full_scale' if context.full_scale is not None else 'relative')
        reference = 1.
        if effective_scale == 'full_scale':
            reference = context.full_scale
        elif effective_scale == 'relative' and selected in ('radio','fft','time'):
            peak = np.max(np.abs(frame.values)) if selected == 'time' else magnitude.max()
            reference = max(float(peak), np.finfo(float).tiny)
        # Waterfall rows represent either elapsed seconds or display updates.
        vertical_units = context.amplitude_units
        if selected == 'waterfall':
            vertical_units = 'updates' if paced else 'seconds'
        self._prepare_vertical((selected,effective_scale if selected in ('radio','fft','time') else None,
                                vertical_units), reference)
        # Manual limits are applied after creating all artists; subsequent
        # updates must not re-enable autoscaling when units are unchanged.
        if not rebuild:
            self._apply_manual_vertical()
        axis = self.axes
        if self.overview is not None and rebuild:
            center = context.center_hz if absolute else 0.
            half_band = context.clock.sample_rate_hz/2
            spacing = context.clock.sample_rate_hz/len(spectrum)
            self.navigator.mount(axis, self.overview, (center-half_band, center+half_band), spacing)
        unit = context.amplitude_units
        if selected in ('radio','fft'):
            scale = self.scale.currentData()
            if scale == 'auto':
                scale = 'full_scale' if context.full_scale is not None else 'relative'
            if scale == 'relative' or scale == 'full_scale' and context.full_scale is not None:
                with np.errstate(divide='ignore', invalid='ignore'):
                    magnitude = 20*(np.log10(magnitude)-math.log10(reference))
                magnitude = np.maximum(magnitude, -300)
                ylabel = 'Amplitud (dBFS)' if scale == 'full_scale' else 'dB respecto del pico'
            else:
                ylabel = f'Amplitud ({unit})'
            self._lines(rebuild, spectrum, (magnitude,), ('FFT',), '' if selected=='radio' else frequency_label, ylabel,
                        db_scale=scale in ('relative', 'full_scale'), reset_scale=scale_changed,
                        nonnegative=scale=='linear')
            self.navigator.update(spectrum, magnitude,reset_scale=scale_changed,nonnegative=scale=='linear')
            if selected=='radio' and frame.waterfall.size:
                self._update_radio_waterfall(frame,spectrum,frequency_label)
        elif selected in ('dft','dft_phase'):
            values=frame.dft_frame.coefficients
            ys=np.abs(values) if selected=='dft' else np.where(values!=0,np.angle(values),np.nan)
            self._lines(rebuild,frame.dft_frame.bins,(ys,),('DFT',),'Índice k (bins)',
                        'Módulo |X[k]|' if selected=='dft' else 'Fase (rad)',reset_scale=scale_changed)
            if rebuild:
                self._artists[0].set_linestyle('none');self._artists[0].set_marker('.')
                self._artists[0].set_markersize(3)
                configure_axis(axis,discrete_index=True,label='Índice k (bins)',index_symbol='k')
        elif selected == 'psd':
            self._lines(rebuild, spectrum, (frame.mean_psd,), ('PSD promedio',), frequency_label,
                        f'Densidad ({unit}²/Hz)',reset_scale=scale_changed,nonnegative=True)
            self.navigator.update(spectrum, frame.mean_psd,nonnegative=True)
        elif selected == 'waterfall':
            self._waterfall(frame, spectrum, frequency_label, rebuild)
            self.navigator.update(spectrum, frame.waterfall[-1])
        elif selected == 'time':
            values = frame.values
            horizontal, xlabel = self.temporal_axis(len(values),context.clock.sample_rate_hz)
            ys,names,ylabel = self.temporal_values(values,context)
            self._lines(rebuild,horizontal,ys,names,xlabel,ylabel,reset_scale=scale_changed)
            if self.time_axis.currentData()=='samples' and rebuild:
                configure_axis(axis,discrete_index=True,label=xlabel)
        else:
            values = frame.values
            offsets = np.column_stack((values.real, values.imag))
            if rebuild:
                axis.set_xlabel(f'I ({unit})')
                axis.set_ylabel(f'Q ({unit})')
                axis.set_aspect('equal', adjustable='box')
                points = axis.scatter(offsets[:, 0], offsets[:, 1], label='Muestras I/Q', color=COLORS['cyan'], s=10, alpha=.7,animated=True)
                self._artists = (points,)
            else:
                self._artists[0].set_offsets(offsets)
            if axis.get_autoscalex_on() and axis.get_autoscaley_on() and self._vertical_bounds is None:
                peak = float(np.max(np.abs(offsets),initial=0.)) or 1.
                current = max(abs(v) for v in (*axis.get_xlim(),*axis.get_ylim()))
                limits = self._line_range.limits((-current,current),-peak,peak,force=rebuild or scale_changed)
                if limits is not None:
                    bound = max(abs(v) for v in limits)
                    axis.set_xlim(-bound,bound,auto=None);axis.set_ylim(-bound,bound,auto=None)
        self._apply_manual_vertical()
        self._paint_frame()

    def _lines(self, rebuild, x, ys, names, xlabel, ylabel, *, db_scale=False, reset_scale=False,
               nonnegative=False):
        axis = self.axes
        if rebuild:
            axis.set_xlabel(xlabel)
            axis.set_ylabel(ylabel)
            self._artists = tuple(axis.plot(x, y, color=color, label=name,animated=True)[0]
                                  for y, name, color in zip(ys, names, (COLORS['cyan'], COLORS['amber'])))
            if len(ys) > 1:
                axis.legend(loc='upper right', labelcolor=COLORS['text'], facecolor=COLORS['panel'])
        else:
            for line, y in zip(self._artists, ys):
                if self.overview is None:
                    line.set_data(x, y)
            from .signal_plot import vertical_axis_name
            if vertical_axis_name(axis) != ylabel:
                axis.set_ylabel(ylabel)
                for line, name in zip(self._artists,names):
                    line.set_label(name)
                if len(ys)>1:
                    axis.legend(loc='upper right',labelcolor=COLORS['text'],facecolor=COLORS['panel'])
                self._background = None
        if self.overview is not None:
            for line,y in zip(self._artists,ys):
                line._signallab_probe_curve = (x,y)
                line._sdr_visible_key = None
        if self._vertical_bounds is None:
            reset_scale = reset_scale or not axis.get_autoscaley_on()
            visible = self.navigator.visible_slice(x) if self.overview is not None else slice(None)
            if self.overview is not None:
                # The renderer includes neighbours for line continuity. A peak
                # just outside the zoom window must not dominate its range.
                if visible.stop-visible.start>2:
                    visible = slice(visible.start+int(x[visible.start]<axis.get_xlim()[0]),
                                    visible.stop-int(x[visible.stop-1]>axis.get_xlim()[1]))
                band = (visible.start,visible.stop)
                reset_scale = reset_scale or band != self._visible_band
                self._visible_band = band
            finite=[part if np.isfinite(part).all() else part[np.isfinite(part)] for part in (y[visible] for y in ys)]
            finite=[y for y in finite if y.size]
            low=min(float(y.min()) for y in finite) if finite else -1.
            high=max(float(y.max()) for y in finite) if finite else 1.
            if db_scale and getattr(axis,'_signallab_y_mode','auto')!='full':
                low = max(low, high-90.)
            limits = self._line_range.limits(axis.get_ylim(),low,high,force=rebuild or reset_scale,
                                             nonnegative=nonnegative)
            if limits is not None:
                axis.set_ylim(*limits,auto=True)

    def waterfall_span(self):
        text = self.range_db.text()
        if text != self._waterfall_span[0]:
            try:
                span = real_field(self.range_db, minimum=1, maximum=300)
            except ValueError:
                span = 90.
            self._waterfall_span = (text, span)
        return self._waterfall_span[1]

    def _waterfall_top(self, density):
        peak = float(np.max(density,where=np.isfinite(density),initial=-np.inf))
        if not math.isfinite(peak):
            return self._waterfall_ceiling if self._waterfall_ceiling is not None else 0.
        now = monotonic()
        if self._waterfall_ceiling is None or peak > self._waterfall_ceiling:
            self._waterfall_ceiling = 5*math.ceil(peak/5)
            self._waterfall_smaller_since = None
        elif peak < self._waterfall_ceiling-10:
            if self._waterfall_smaller_since is None:
                self._waterfall_smaller_since = now
            elif now-self._waterfall_smaller_since >= 5:
                self._waterfall_ceiling = 5*math.ceil(peak/5)
                self._waterfall_smaller_since = None
        else:
            self._waterfall_smaller_since = None
        return self._waterfall_ceiling

    def _update_radio_waterfall(self, frame, frequencies, xlabel):
        axis = self.radio_waterfall
        density = np.empty(frame.waterfall.shape, dtype=np.float32)
        with np.errstate(divide='ignore'):
            np.log10(frame.waterfall, out=density)
        density *= 10
        top = self._waterfall_top(density)
        span = self.waterfall_span()
        # Rows retain their scientific values. This live view indexes rows from
        # the newest window, so gaps never appear as invented uniform seconds.
        height = max(frame.measurements.get('waterfall_capacity',64),len(density))
        pixels = np.full((height,density.shape[1]),top-span,dtype=np.float32)
        pixels[-len(density):] = np.maximum(density,top-span)
        if self._radio_image is None or len(self._radio_image.get_array()) != height:
            if self._radio_image is not None:
                self._radio_image.remove()
            step = (frequencies[-1]-frequencies[0])/(len(frequencies)-1)
            extent = (frequencies[0]-step/2,frequencies[-1]+step/2,.5-height,.5)
            axis.set_xlabel(xlabel)
            axis.set_ylabel('Actualizaciones anteriores' if frame.measurements.get('waterfall_paced') else 'Ventanas anteriores')
            self._radio_image = axis.imshow(pixels,origin='lower',extent=extent,interpolation='nearest',aspect='auto',
                                            interpolation_stage='data',cmap='viridis',vmin=top-span,vmax=top,animated=True)
        else:
            self._radio_image.set_data(pixels)
            self._radio_image.set_clim(top-span,top)
        scientific = density
        if height != len(density):
            scientific = np.full(pixels.shape,np.nan,dtype=np.float32)
            scientific[-len(density):] = density
        self._radio_image._signallab_scientific_grid = scientific

    def _waterfall(self, frame, frequencies, xlabel, rebuild):
        axis = self.axes
        dt = 1/frame.context.clock.sample_rate_hz
        # Anchor the newest row at zero, allowing the time ruler to stay fixed
        # as the history scrolls. Individual row centers keep their measured age.
        paced = frame.measurements.get('waterfall_paced',False)
        times = (np.arange(1-len(frame.waterfall_indices),1,dtype=float) if paced else
                 (np.asarray(frame.waterfall_indices, dtype=np.int64)-frame.waterfall_indices[-1])*dt)
        dx = float(frequencies[1]-frequencies[0])
        dy = float(np.median(np.diff(times))) if len(times) > 1 else 1. if paced else dt
        extent = (frequencies[0]-dx/2, frequencies[-1]+dx/2, times[0]-dy/2, times[-1]+dy/2)
        span = self.waterfall_span()
        with np.errstate(divide='ignore'):
            density = 10*np.log10(frame.waterfall)
        top = self._waterfall_top(density)
        minimum = top-span
        display = np.maximum(density, minimum)
        if paced:
            height = max(frame.measurements.get('waterfall_capacity',64),len(density))
            if height != len(density):
                padded=np.full((height,len(frequencies)),np.nan,dtype=np.float32)
                padded[-len(density):]=density
                density=padded
                display=np.maximum(density,minimum)
            times=np.arange(1-height,1,dtype=float)
            extent=(extent[0],extent[1],.5-height,.5)
        if rebuild:
            axis.set_xlabel(xlabel)
            axis.set_ylabel('Actualizaciones anteriores' if paced else 'Tiempo respecto de la última ventana (s)')
            image = axis.imshow(display, origin='lower', extent=extent, interpolation='nearest', aspect='auto',
                                interpolation_stage='data', cmap='viridis', vmin=minimum, vmax=top,
                                label='PSD de ventana (dB)',animated=True)
            self._artists = (image,)
        else:
            image = self._artists[0]
            image.set_data(display)
            if tuple(image.get_extent()) != extent:
                image.set_extent(extent)
            image.set_clim(minimum, top)
        image._signallab_cell_centers = (frequencies, times)
        image._signallab_scientific_grid = density
