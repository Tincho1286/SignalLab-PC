"""Shared detached figure, probes and representation controls for channel comparisons."""
from collections import Counter

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QComboBox,QVBoxLayout,QWidget

from .channel_map_layout import ChannelMapLayout,ChannelTraceLayout,ChannelScroll,update_map_colors
from .figure_representation import register_choices
from .plot_view import enlarge_plot,install_enlarge,set_figure_title
from .signal_plot import plot_samples,update_sample_component
from .spectrogram_image import SpectrogramImage, focus_dtmf


def _series(signal,component):
    return abs(signal.values) if component=='magnitude' else getattr(signal.values,component)


class ChannelPlot(QWidget):
    # Bound the scrollable raster, not the number of channels in a project.
    PAGE_SIZE=12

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
            self.band=QComboBox()
            self.band.addItems(['Banda completa','Tonos DTMF · 500–1800 Hz'])
            self.band.currentIndexChanged.connect(self.draw)
            register_choices(self.canvas,('Banda visible',self.band),menu_only=True)
            register_choices(self.canvas,('Escala de color',self.component),menu_only=True)
        else:
            self.component.addItems(['Parte real','Parte imaginaria','Módulo'])
            register_choices(self.canvas,('Componente',self.component),menu_only=True)
        self.page=QComboBox()
        register_choices(self.canvas,('Canales visibles',self.page),menu_only=True)
        self.page.currentIndexChanged.connect(self.change_page)
        self.component.currentIndexChanged.connect(self.change_component)
        install_enlarge(toolbar,standalone=True)
        self.base_title='Espectrogramas por canal' if maps else 'Canales del proyecto'
        set_figure_title(self.canvas,self.base_title)

    def present(self,data,mode='linked',shared=False):
        total=len(data)
        if not total:
            raise ValueError('Seleccioná al menos un canal para graficar.')
        self.data,self.mode,self.shared=data,mode,shared
        with QSignalBlocker(self.page):
            self.page.clear()
            if (self.maps or mode not in ('overlay','xy')) and total>self.PAGE_SIZE:
                for start in range(0,total,self.PAGE_SIZE):
                    self.page.addItem(f'{start+1}–{min(start+self.PAGE_SIZE,total)} de {total}',start)
        if self.maps:
            self.band.setEnabled(all(row[5]=='Hz' for row in data))
            with QSignalBlocker(self.band):
                self.band.setCurrentIndex(int(mode=='dtmf' and self.band.isEnabled() and all(row[2][0]==0 for row in data)))
            self.peaks=[float(grid.max()) for _,_,_,grid,*_ in data]
            self.highest=max(self.peaks)
        self.draw()
        enlarge_plot(self.canvas,self)
        if not hasattr(self,'channel_scroll'):
            self.channel_scroll=ChannelScroll(self.canvas,self.maps)
        self.fit_page()

    def fit_page(self):
        self.channel_scroll.count=len(self.visible_data) if self.maps else len(self.figure.axes)
        self.channel_scroll.fit()
        self.channel_scroll.verticalScrollBar().setValue(0)

    @property
    def visible_data(self):
        if not self.page.count():
            return self.data
        start=self.page.currentData()
        return self.data[start:start+self.PAGE_SIZE]

    def change_page(self,*_):
        if not self.data or self.page.currentIndex()<0:
            return
        axes=self.figure.axes
        linked=self.maps or self.mode=='linked'
        limits=axes[0].get_xlim() if axes and linked else None
        self.draw()
        if limits is not None:
            self.figure.axes[0].set_xlim(limits)
        self.fit_page()

    def change_component(self,*_):
        if self.maps and self.data and isinstance(self.figure.get_layout_engine(),ChannelMapLayout):
            update_map_colors(self)
        elif self.data and not self.maps and self.mode!='xy' and getattr(self,'sample_artists',None):
            self.update_components()
        elif self.data:
            # Preserve explicit horizontal zoom, but allow the new component to autoscale.
            limits=[a.get_xlim() if not a.get_autoscalex_on() else None for a in self.figure.axes]
            self.draw()
            for axis,limit in zip(self.figure.axes,limits):
                if limit is None:
                    continue
                lo,hi=sorted(axis.get_xlim())
                if self.mode!='xy' or max(limit)>lo and min(limit)<hi:
                    axis.set_xlim(limit)

    def update_components(self):
        component=('real','imag','magnitude')[self.component.currentIndex()]
        updated=set()
        for artists,(_,signal) in zip(self.sample_artists,self.visible_data,strict=True):
            values=_series(signal,component)
            axis=update_sample_component(artists,signal,component,values)
            # Zoomed adaptive artists span only the viewport. Include off-screen
            # peaks and the stem baseline, without touching x limits or history.
            if values.size:
                bounds=[values.min(),values.max()]
                if signal.domain=='discrete':
                    bounds.append(0.)
                axis.dataLim.update_from_data_y(bounds,ignore=axis not in updated)
                updated.add(axis)
        for axis in updated:
            if axis.get_autoscaley_on():
                axis.autoscale_view(scalex=False)
        self.canvas.draw_idle()

    def draw(self,*_):
        if not self.data:
            return
        title=self.base_title
        if self.page.count():
            title+=f' · {self.page.currentText()}'
        set_figure_title(self.canvas,title)
        self.figure.clear()
        if self.maps:
            self.draw_maps()
        else:
            self.draw_samples()
        self.canvas.draw_idle()

    def draw_samples(self):
        data=self.visible_data
        overlay=self.mode=='overlay'
        if self.mode in ('linked','independent'):
            self.figure.set_layout_engine(ChannelTraceLayout(self.mode=='linked'))
        elif isinstance(self.figure.get_layout_engine(),ChannelTraceLayout):
            self.figure.set_layout_engine('constrained')
        axes=self.figure.subplots(1 if overlay or self.mode=='xy' else len(data),1,
                                  sharex=self.mode=='linked',sharey=self.shared,squeeze=False)[:,0]
        component=('real','imag','magnitude')[self.component.currentIndex()]
        self.sample_artists=[]
        if self.mode=='xy':
            (a,x),(b,y)=self.data
            axes[0].plot(_series(x,component),_series(y,component),color=b['color'],lw=.9,marker='.' if len(x.values)<500 else None)
            axes[0].set_xlabel(a['title'])
            axes[0].set_ylabel(b['title'])
            return
        counts=Counter(entry['title'] for entry,_ in self.data)
        for index,(row,signal) in enumerate(data):
            axis=axes[0 if overlay else index]
            title=row['title']
            if counts[title]>1:
                title=f'{title} ({(self.page.currentData() or 0)+index+1})'
            artists=plot_samples(axis,signal.axis,_series(signal,component),discrete=signal.domain=='discrete',
                                 label=title,color=row['color'],source=signal,component=component,
                                 channel_panel=not overlay)
            self.sample_artists.append(artists)
            axis.set_ylabel(signal.metadata.get('amplitude_units','Amplitud'))
            axis.set_xlabel(signal.units)
            if not overlay:
                axis._channel_name=title
                axis._channel_unit=signal.units
                axis.set_title(title,color=row['color'])
        if overlay:
            axes[0].legend()

    def draw_maps(self):
        data=self.visible_data
        start=self.page.currentData() or 0
        axes=self.figure.subplots(len(data),1,sharex=True,squeeze=False)[:,0]
        peaks=self.peaks[start:start+len(data)]
        common=not self.component.currentIndex()
        for index,(axis,peak,(title,x,y,grid,tunit,funit,hop)) in enumerate(zip(axes,peaks,data,strict=True),start+1):
            top=self.highest if common else peak
            top=top if np.isfinite(top) else 0.
            half=(y[1]-y[0])/2
            span=60 if self.band.currentIndex() else 80
            image=SpectrogramImage(axis,grid,(x,y),(x[0]-hop/2,x[-1]+hop/2,y[0]-half,y[-1]+half),(top-span,top))
            if self.band.currentIndex():focus_dtmf(axis,image)
            axis._channel_name=f'{index} · {title}'
            axis._channel_unit=tunit
            axis._channel_peak=peak
            axis.set_xlabel(tunit)
            axis.set_ylabel(funit)
            self.figure.colorbar(image,ax=axis,label='Potencia por bin (dB re 1)')
        self.figure.set_layout_engine(ChannelMapLayout(len(axes),common))
