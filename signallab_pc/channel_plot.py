"""Shared detached figure, probes and representation controls for channel comparisons."""
from collections import Counter

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QComboBox,QVBoxLayout,QWidget

from .figure_representation import register_choices
from .plot_view import enlarge_plot,install_enlarge,set_figure_title
from .signal_plot import plot_samples
from .spectrogram_image import SpectrogramImage


class ChannelPlot(QWidget):
    def __init__(self,parent,*,maps=False):
        super().__init__(parent)
        self.hide()
        self.maps=maps
        self.data=()
        layout=QVBoxLayout(self)
        self.figure=Figure(layout='constrained')
        self.canvas=FigureCanvasQTAgg(self.figure)
        self.canvas._signallab_explicit_plot=True
        toolbar=NavigationToolbar2QT(self.canvas,self)
        layout.addWidget(toolbar)
        layout.addWidget(self.canvas)
        self.component=QComboBox()
        if maps:
            self.component.addItems(['Color común','Color por canal'])
            register_choices(self.canvas,('Escala de color',self.component),menu_only=True)
        else:
            self.component.addItems(['Parte real','Parte imaginaria','Módulo'])
            register_choices(self.canvas,('Componente',self.component),menu_only=True)
        self.component.currentIndexChanged.connect(self.draw)
        install_enlarge(toolbar,standalone=True)
        set_figure_title(self.canvas,'Espectrogramas por canal' if maps else 'Canales del proyecto')

    def present(self,data,mode='linked',shared=False):
        self.data,self.mode,self.shared=data,mode,shared
        self.draw()
        enlarge_plot(self.canvas,self)

    def draw(self,*_):
        if not self.data:
            return
        self.figure.clear()
        if self.maps:
            self.draw_maps()
        else:
            self.draw_samples()
        self.canvas.draw_idle()

    def draw_samples(self):
        overlay=self.mode=='overlay'
        axes=self.figure.subplots(1 if overlay or self.mode=='xy' else len(self.data),1,
                                  sharex=self.mode=='linked',sharey=self.shared,squeeze=False)[:,0]
        component=('real','imag','magnitude')[self.component.currentIndex()]
        def series(signal):
            return abs(signal.values) if component=='magnitude' else getattr(signal.values,component)
        if self.mode=='xy':
            (a,x),(b,y)=self.data
            axes[0].plot(series(x),series(y),color=b['color'],lw=.9,marker='.' if len(x.values)<500 else None)
            axes[0].set_xlabel(a['title'])
            axes[0].set_ylabel(b['title'])
            return
        counts=Counter(entry['title'] for entry,_ in self.data)
        for index,(row,signal) in enumerate(self.data):
            axis=axes[0 if overlay else index]
            title=row['title']
            if counts[title]>1:
                title=f'{title} ({index+1})'
            plot_samples(axis,signal.axis,series(signal),discrete=signal.domain=='discrete',
                         label=title,color=row['color'],source=signal,component=component)
            axis.set_ylabel(signal.metadata.get('amplitude_units','Amplitud'))
            axis.set_xlabel(signal.units)
            if not overlay:
                axis.set_title(title,color=row['color'])
        if overlay:
            axes[0].legend()

    def draw_maps(self):
        axes=self.figure.subplots(len(self.data),1,sharex=True,squeeze=False)[:,0]
        peaks=[float(grid.max()) for _,_,_,grid,*_ in self.data]
        for axis,peak,(title,x,y,grid,tunit,funit,hop) in zip(axes,peaks,self.data,strict=True):
            top=peak if self.component.currentIndex() else max(peaks)
            top=top if np.isfinite(top) else 0.
            half=(y[1]-y[0])/2
            image=SpectrogramImage(axis,grid,(x,y),(x[0]-hop/2,x[-1]+hop/2,y[0]-half,y[-1]+half),(top-80,top))
            axis.set_title(title)
            axis.set_xlabel(tunit)
            axis.set_ylabel(funit)
            self.figure.colorbar(image,ax=axis,label='Potencia por bin (dB re 1)')
