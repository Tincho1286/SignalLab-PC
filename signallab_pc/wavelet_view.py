"""Scalogram figure with physical cell coordinates and explicit edge influence."""

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QCheckBox, QVBoxLayout, QWidget


def cell_edges(centers, width):
    half = np.diff(centers)/2
    padding = (half[0], half[-1]) if half.size else (width/2, width/2)
    return np.r_[centers[0]-padding[0], centers[:-1]+half, centers[-1]+padding[1]]


class WaveletMap(QWidget):
    def __init__(self):
        super().__init__()
        self.surface = None
        self.db = None
        self.figure = Figure(layout='constrained')
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas._signallab_explicit_plot = True
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        layout = QVBoxLayout(self)
        self.edges = QCheckBox('Marcar zonas afectadas por el borde')
        self.edges.setChecked(True)
        self.canvas._signallab_plot_controls = self.edges
        layout.addWidget(self.edges)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
        self.edges.toggled.connect(self.toggle_edges)

    def set_surface(self, result):
        self.surface, self.db = result
        surface = self.surface
        self.figure.clear()
        axis = self.axis = self.figure.add_subplot(111)
        dt = surface.metadata['time_step']
        time = np.asarray(surface.coordinates, dtype=float)
        labels = {'n':'Índice n','s':'Tiempo (s)'}
        label = labels.get(surface.metadata['time_units'], 'Tiempo ('+surface.metadata['time_units']+')')
        if max(abs(time[0]),abs(time[-1])) and dt < 8*np.spacing(max(abs(time[0]),abs(time[-1]))):
            label = ('Desplazamiento desde el primer índice (muestras)' if surface.metadata['time_units']=='n'
                     else f"Tiempo relativo a la primera muestra ({surface.metadata['time_units']})")
            time = dt*np.arange(time.size, dtype=float)
        x = cell_edges(time, dt)
        frequencies = surface.frequencies
        y = cell_edges(frequencies, frequencies[0]/4)
        top = float(np.max(self.db))
        top = top if np.isfinite(top) else 0.
        visible = np.maximum(self.db, top-90)
        image = axis.pcolormesh(x, y, visible, shading='flat', cmap='viridis', vmin=top-90, vmax=top)
        image._signallab_cell_centers = (time, frequencies)
        image._signallab_scientific_grid = self.db
        self.figure.colorbar(image, ax=axis, label='|CWT|² en dB')
        axis.set(xlabel=label, ylabel=f"Frecuencia equivalente ({surface.metadata['frequency_units']})",
                 title='Escalograma wavelet')
        clip = np.minimum(surface.edge_samples, time.size)
        left = np.minimum(x[clip], x[-1-clip])
        right = np.maximum(x[clip], x[-1-clip])
        entire = 2*clip >= time.size
        left[entire], right[entire] = x[-1], x[-1]
        # The exclusion is stepwise in scale. It must not cover or uncover
        # adjacent cells by interpolating the boundary across scales.
        outlines = np.repeat(y, 2)[1:-1]
        style = dict(color='white', alpha=.24, linewidth=0, zorder=3)
        self.shades = (axis.fill_betweenx(outlines, x[0], np.repeat(left,2), **style),
                       axis.fill_betweenx(outlines, np.repeat(right,2), x[-1], **style))
        self.toggle_edges(self.edges.isChecked())

    def clear(self):
        self.surface = self.db = None
        self.shades = ()
        self.figure.clear()
        self.canvas.draw_idle()

    def toggle_edges(self, visible):
        for shade in getattr(self,'shades',()):
            shade.set_visible(visible)
        self.canvas.draw_idle()
