"""Live SDR plots using SignalLab's shared figure and cursor controls."""

import math

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from .numeric_input import real_field
from .signal_plot import configure_axis
from .theme_tokens import COLORS


class SdrView(QWidget):
    def __init__(self):
        super().__init__()
        self.frame = None
        self.axes = None
        self._artists = ()
        self._last_layout = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.figure = Figure(layout='constrained')
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas._signallab_explicit_plot = True
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
        options = QWidget()
        form = QFormLayout(options)
        self.mode = QComboBox()
        for label, key in (('Espectro FFT', 'fft'), ('Densidad promedio', 'psd'), ('Waterfall', 'waterfall'),
                           ('I/Q en el tiempo', 'time'), ('Constelación I/Q', 'iq')):
            self.mode.addItem(label, key)
        self.frequency = QComboBox()
        self.frequency.addItem('Banda base (Hz)', 'offset')
        self.frequency.addItem('Radiofrecuencia (Hz)', 'absolute')
        self.scale = QComboBox()
        for label, key in (('Lineal', 'linear'), ('dB relativos', 'relative'), ('dBFS', 'full_scale')):
            self.scale.addItem(label, key)
        self.range_db = QLineEdit('90')
        form.addRow('Vista', self.mode)
        form.addRow('Frecuencia', self.frequency)
        form.addRow('Escala de amplitud', self.scale)
        form.addRow('Rango del waterfall (dB)', self.range_db)
        self.spectral_span = QLabel()
        self.spectral_span.setObjectName('muted')
        self.spectral_span.setWordWrap(True)
        self.spectral_span.hide()
        form.addRow(self.spectral_span)
        self.canvas._signallab_plot_controls = options
        layout.insertWidget(0, options)
        self.mode.currentIndexChanged.connect(self.reset_layout)
        self.frequency.currentIndexChanged.connect(self.reset_layout)
        self.scale.currentIndexChanged.connect(self.reset_layout)
        self.range_db.editingFinished.connect(self.reset_layout)

    def reset_layout(self, *_):
        self._last_layout = None
        if self.frame is not None:
            self.update_frame(self.frame)

    def clear_frame(self):
        self.frame = None
        self._last_layout = None
        self.spectral_span.hide()
        self.figure.clear()
        self.canvas.draw_idle()

    def _layout(self, signature):
        rebuild = signature != self._last_layout
        if rebuild:
            self.figure.clear()
            self.figure.set_facecolor(COLORS['report'])
            self.axes = self.figure.add_subplot(111)
            self.axes.set_facecolor(COLORS['panel'])
            self.axes.tick_params(colors=COLORS['muted'])
            self.axes.xaxis.label.set_color(COLORS['text'])
            self.axes.yaxis.label.set_color(COLORS['text'])
            for spine in self.axes.spines.values():
                spine.set_color(COLORS['border'])
            self.axes.grid(True, color=COLORS['grid'], alpha=.35)
            self._artists = ()
            self._last_layout = signature
        return rebuild

    def update_frame(self, frame):
        self.frame = frame
        selected = self.mode.currentData()
        spectral = selected in ('fft', 'psd', 'waterfall')
        context = frame.context
        with np.errstate(over='ignore', invalid='ignore'):
            absolute_axis = frame.frequencies_hz + context.center_hz if context.center_hz is not None else None
            resolved_rf = bool(absolute_axis is not None and absolute_axis.size > 1 and np.isfinite(absolute_axis).all()
                               and np.all(absolute_axis[1:] > absolute_axis[:-1]))
        self.frequency.setEnabled(spectral and resolved_rf)
        self.scale.setEnabled(selected == 'fft')
        self.range_db.setEnabled(selected == 'waterfall')
        self.scale.model().item(2).setEnabled(context.full_scale is not None)
        if spectral and not frame.frequencies_hz.size:
            selected = 'time'
        receiver = frame.receiver_context or context
        encoding = receiver.configuration.get('driver_iq_format')
        span = []
        if selected in ('fft','psd','waterfall') and context.center_hz is not None:
            span.append(f'Ancho del espectro · {context.clock.sample_rate_hz/1e6:g} MHz (Fs)')
            if receiver.bandwidth_hz is not None:
                span.append(f'Ancho de banda RF · {receiver.bandwidth_hz/1e6:g} MHz')
        if encoding:
            span.append(f'I/Q · {encoding}')
        if frame.measurements.get('sampled_spectrum') and selected in ('fft','psd','waterfall'):
            span.append('FFT en ventanas espaciadas')
        caption = '   |   '.join(span)
        if self.spectral_span.text() != caption:
            self.spectral_span.setText(caption)
        self.spectral_span.setVisible(bool(caption))
        absolute = self.frequency.currentData() == 'absolute' and resolved_rf
        spectrum = absolute_axis if absolute else frame.frequencies_hz
        frequency_label = 'Frecuencia RF (Hz)' if absolute else 'Frecuencia de banda base (Hz)'
        signature = (selected, absolute, self.scale.currentData(), context.clock, context.center_hz,
                     frame.frequencies_hz.size, tuple(COLORS.values()))
        rebuild = self._layout(signature)
        axis = self.axes
        unit = context.amplitude_units
        if selected == 'fft':
            magnitude = np.hypot(frame.fft.real, frame.fft.imag)
            scale = self.scale.currentData()
            if scale == 'relative' or scale == 'full_scale' and context.full_scale is not None:
                reference = context.full_scale if scale == 'full_scale' else max(float(magnitude.max()), np.finfo(float).tiny)
                with np.errstate(divide='ignore', invalid='ignore'):
                    magnitude = 20*(np.log10(magnitude)-math.log10(reference))
                magnitude = np.maximum(magnitude, -300)
                ylabel = 'Amplitud (dBFS)' if scale == 'full_scale' else 'Amplitud relativa al pico (dB)'
            else:
                ylabel = f'Amplitud ({unit})'
            self._lines(rebuild, spectrum, (magnitude,), ('FFT',), frequency_label, ylabel)
        elif selected == 'psd':
            self._lines(rebuild, spectrum, (frame.mean_psd,), ('PSD promedio',), frequency_label,
                        f'Densidad ({unit}²/Hz)')
        elif selected == 'waterfall':
            self._waterfall(frame, spectrum, frequency_label, rebuild)
        elif selected == 'time':
            values = frame.values
            time = context.clock.time_at(frame.block_index)
            if time is None:
                horizontal = frame.block_index + np.arange(len(values), dtype=np.int64)
                xlabel = 'Índice n'
            else:
                horizontal = time + np.arange(len(values))/context.clock.sample_rate_hz
                xlabel = 'Tiempo (s)'
            self._lines(rebuild, horizontal, (values.real, values.imag), ('I', 'Q'), xlabel, f'Amplitud ({unit})',
                        follow=True)
            if time is None:
                configure_axis(axis, discrete_index=True, label=xlabel)
        else:
            values = frame.values
            offsets = np.column_stack((values.real, values.imag))
            if rebuild:
                axis.set_xlabel(f'I ({unit})')
                axis.set_ylabel(f'Q ({unit})')
                axis.set_aspect('equal', adjustable='box')
                points = axis.scatter(offsets[:, 0], offsets[:, 1], label='Muestras I/Q', color=COLORS['cyan'], s=10, alpha=.7)
                self._artists = (points,)
            else:
                self._artists[0].set_offsets(offsets)
        self.canvas.draw_idle()

    def _lines(self, rebuild, x, ys, names, xlabel, ylabel, *, follow=False):
        axis = self.axes
        if rebuild:
            axis.set_xlabel(xlabel)
            axis.set_ylabel(ylabel)
            self._artists = tuple(axis.plot(x, y, color=color, label=name)[0]
                                  for y, name, color in zip(ys, names, (COLORS['cyan'], COLORS['amber'])))
            if len(ys) > 1:
                axis.legend(loc='upper right', labelcolor=COLORS['text'], facecolor=COLORS['panel'])
        else:
            for line, y in zip(self._artists, ys):
                line.set_data(x, y)
        if not rebuild and (axis.get_autoscaley_on() or follow and axis.get_autoscalex_on()):
            axis.relim()
            axis.autoscale_view(scalex=follow)

    def _waterfall(self, frame, frequencies, xlabel, rebuild):
        axis = self.axes
        dt = 1/frame.context.clock.sample_rate_hz
        clock_time = frame.context.clock.time_at(frame.waterfall_indices[0])
        t0 = frame.waterfall_indices[0]*dt if clock_time is None else clock_time
        times = t0 + (np.asarray(frame.waterfall_indices, dtype=np.int64)-frame.waterfall_indices[0])*dt
        dx = float(frequencies[1]-frequencies[0])
        dy = float(times[1]-times[0]) if len(times) > 1 else dt
        extent = (frequencies[0]-dx/2, frequencies[-1]+dx/2, times[0]-dy/2, times[-1]+dy/2)
        try:
            span = real_field(self.range_db, minimum=1, maximum=300)
        except ValueError:
            span = 90.
        with np.errstate(divide='ignore'):
            density = 10*np.log10(frame.waterfall)
        top = float(np.max(density))
        top = top if math.isfinite(top) else 0.
        minimum = top-span
        display = np.maximum(density, minimum)
        if rebuild:
            axis.set_xlabel(xlabel)
            axis.set_ylabel('Tiempo (s)' if clock_time is not None else 'Tiempo relativo a n = 0 (s)')
            image = axis.imshow(display, origin='lower', extent=extent, interpolation='nearest', aspect='auto',
                                cmap='viridis', vmin=minimum, vmax=top, label='PSD de ventana (dB)')
            self._artists = (image,)
        else:
            image = self._artists[0]
            image.set_data(display)
            image.set_extent(extent)
            image.set_clim(minimum, top)
        image._signallab_cell_centers = (frequencies, times)
        image._signallab_scientific_grid = density
