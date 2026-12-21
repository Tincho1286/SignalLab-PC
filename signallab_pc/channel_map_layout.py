"""Shared, responsive geometry for linked maps. Preserve all scientific samples."""
import math
from matplotlib.layout_engine import ConstrainedLayoutEngine
from matplotlib.ticker import MaxNLocator
from PySide6.QtWidgets import QScrollArea, QFrame
from PySide6.QtCore import Qt


def _columns(width,count):
    maximum=max(1,int(width/300))
    return min(maximum,max(1,math.ceil(count/3)))


class ChannelScroll(QScrollArea):
    def __init__(self,canvas,maps):
        frame=canvas.parentWidget()
        super().__init__(frame)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumSize(0,0)
        self.maps=maps
        self.setAccessibleName('Espectrogramas sincronizados' if maps else 'Canales temporales')
        self.count=1
        frame.layout().removeWidget(canvas)
        frame.layout().addWidget(self)
        self.setWidget(canvas)
        canvas.show()
        self.show()

    def fit(self):
        canvas=self.widget()
        if canvas is None:return
        width=self.width()-self.verticalScrollBar().sizeHint().width()
        if self.maps:
            rows=math.ceil(self.count/_columns(width,self.count))
            canvas.setMinimumHeight(48+rows*130)
        else:
            canvas.setMinimumHeight(0 if self.count<2 else 182*self.count)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit()


def _short_title(title,artist,renderer,width):
    title=' '.join(title.split())
    def fits(text):
        return renderer.get_text_width_height_descent(text,artist.get_fontproperties(),False)[0]<=width
    if fits(title):
        return title
    left,right=0,len(title)
    while right-left>1:
        mid=(left+right)//2
        if fits(title[:mid-mid//3]+'…'+title[len(title)-mid//3:]):
            left=mid
        else:
            right=mid
    return title[:left-left//3]+'…'+title[len(title)-left//3:]


class ChannelTraceLayout(ConstrainedLayoutEngine):
    """One shared horizontal span for the complete stack of time series."""
    def __init__(self,linked):
        super().__init__()
        self.linked=linked
        self.geometry=None

    def execute(self,figure):
        axes=figure.axes
        if not axes or figure.legends or any(not hasattr(a,'_channel_name') for a in axes):
            self.geometry=None
            return super().execute(figure)
        pixels=figure.dpi/100
        width,height=figure.bbox.width/pixels,figure.bbox.height/pixels
        if width<1 or height<1:return
        key=width,height,pixels,tuple(id(a) for a in axes)
        if self.geometry==key:return
        # Leave room for the scientific multiplier and the unit of each channel.
        renderer=figure._get_renderer()
        left,right=min(104,width*.32),min(44,width*.15)
        room=width-left-right
        count=len(axes)
        top=min(38,height/count*.24)
        bottom=min(56,height/count*.32)
        middle=min(16,height/count*.1) if self.linked else bottom
        panel=(height-bottom-(count-1)*middle)/count-top
        for i,axis in enumerate(axes):
            last=i==count-1
            y=height-(i+1)*(panel+top)-i*middle
            axis.set_position([left/width,y/height,room/width,panel/height])
            axis.title.set_parse_math(False)
            axis.title.set_fontsize(10)
            axis.set_title(_short_title(axis._channel_name,axis.title,renderer,
                                        max(1,room-140)*pixels),fontsize=10,y=1.)
            axis.set_xlabel(axis._channel_unit if last or not self.linked else '')
            axis.yaxis.set_major_locator(MaxNLocator(nbins=max(2,min(6,int(panel/36))),prune='both'))
        self.geometry=key


class ChannelMapLayout(ConstrainedLayoutEngine):
    def __init__(self,total,common):
        super().__init__()
        self.total=total
        self.common=common
        self.geometry=None

    def execute(self,figure):
        count=self.total
        if len(figure.axes)!=2*count or not count:
            return super().execute(figure)
        pixels=figure.dpi/100
        width,height=figure.bbox.width/pixels,figure.bbox.height/pixels
        if width<1 or height<1:return
        shared=self.common
        key=(width,height,pixels,shared)
        if key==self.geometry:return
        columns=_columns(width,count)
        rows=math.ceil(count/columns)
        cell_w=(width-(96 if shared else 0))/columns
        left=min(88,cell_w*.33)
        right=16 if shared else 84
        bottom=52
        top=31
        gap=12
        room=max(cell_w*.25,cell_w-left-right)
        h=max(1,(height-bottom+gap)/rows-top-gap)
        renderer=figure._get_renderer()
        for i,(ax,bar) in enumerate(zip(figure.axes[:count],figure.axes[count:],strict=True)):
            row,col=divmod(i,columns)
            last=i+columns>=count
            x=col*cell_w+left
            y=height-(row+1)*(h+top+gap)+gap
            ax.set_position([x/width,y/height,room/width,h/height])
            draw_scale=not shared or i==0
            bar.set_visible(draw_scale)
            if draw_scale:
                bar.set_axes_locator(None)
                bar.set_box_aspect(None)
                bar.set_aspect('auto')
                bar_h=height-bottom-top if shared else h
                bar_x=width-87 if shared else x+room+8
                bar_y=bottom if shared else y
                bar.set_position([bar_x/width,bar_y/height,12/width,bar_h/height])
                bar.set_ylabel('Potencia por bin (dB re 1)' if shared and bar_h>=190 else '')
                bar.set_title('' if shared and bar_h>=190 else 'dB re 1',fontsize=8,loc='left',
                              color=ax.title.get_color())
                bar.yaxis.set_major_locator(MaxNLocator(nbins=max(2,min(6,int(bar_h/35))),prune='both'))
            from .spectrogram_image import ToneLocator
            if not isinstance(ax.yaxis.get_major_locator(),ToneLocator):
                ax.yaxis.set_major_locator(MaxNLocator(nbins=max(2,min(6,int(h/30))),prune='both'))
            ax.tick_params(axis='x',labelbottom=last)
            ax.set_xlabel(ax._channel_unit if last else '')
            ax.title.set_parse_math(False)
            ax.title.set_fontsize(10)
            ax.set_title(_short_title(ax._channel_name,ax.title,renderer,room*pixels),fontsize=10)
        figure.axes[0].xaxis.set_major_locator(MaxNLocator(nbins=max(2,min(8,int(room/75))),prune='both'))
        self.geometry=key


def update_map_colors(plot):
    if not plot.data:return
    figure=plot.figure
    engine=figure.get_layout_engine()
    engine.common=plot.component.currentIndex()==0
    axes=figure.axes[:engine.total]
    top=plot.highest
    for axis in axes:
        peak=top if engine.common else axis._channel_peak
        peak=peak if math.isfinite(peak) else 0.
        axis.images[0].set_clim(peak-(60 if plot.band.currentIndex() else 80),peak)
    plot.canvas.draw_idle()
