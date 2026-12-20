"""Profile exact cursor queries, component switching and rasterization separately."""
import json
from time import perf_counter
import tracemalloc

import numpy as np
from PySide6.QtWidgets import QApplication, QWidget

from signallab_pc.channel_plot import ChannelPlot
from signallab_pc.model import Signal
from signallab_pc.plot_view import hide_plot
from signallab_pc.probe_data import collect


def measure(signals):
    app=QApplication.instance() or QApplication([])
    owner=QWidget()
    plot=ChannelPlot(owner)
    plot.data=[({'title':f'Canal {i}','color':'#399add'},sig) for i,sig in enumerate(signals)]
    plot.shared=False
    plot.mode='linked'
    plot.figure.set_size_inches(10,8)
    plot.draw()
    app.processEvents()
    trace=collect(plot.figure)[0]
    tracemalloc.start()
    start=perf_counter()
    for j in range(100):
        point=trace.point(500012.3+j)
        if point!=(500012+j,signals[0].values.real[500012+j]):
            raise AssertionError(point)
    elapsed=perf_counter()-start
    peak=tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    result={'reads_100_ms':round(1000*elapsed,2),'peak_traced_bytes':peak,'switches':[]}
    for zoom in [False,True]:
        if zoom:
            plot.figure.axes[0].set_xlim(500000,500200)
        app.processEvents()
        for i in [1,2,0]:
            start=perf_counter()
            plot.component.setCurrentIndex(i)
            switched=perf_counter()
            app.processEvents()
            draw=perf_counter()
            plot.canvas.draw()
            end=perf_counter()
            result['switches'].append(dict(zoom=zoom,component=['real','imag','abs'][i],
                switch_ms=round(1000*(switched-start),2),draw_ms=round(1000*(end-draw),2)))
            for trace,sig in zip(collect(plot.figure),signals,strict=True):
                value=sig.values[500012]
                np.testing.assert_allclose(trace.point(500012.3),(500012,[value.real,value.imag,abs(value)][i]))
                if zoom:
                    np.testing.assert_equal(trace.axis.get_xlim(),(500000,500200))
    owner.deleteLater()
    return result


def measure_window(signals):
    """Include Qt selector handling, queued work and draw events after opening."""
    app=QApplication.instance() or QApplication([])
    owner=QWidget()
    plot=ChannelPlot(owner)
    try:
        plot.present([({'title':f'Canal {i}','color':'#399add'},sig) for i,sig in enumerate(signals)])
        plot.canvas._signallab_window.resize(1000,740)
        for _ in range(4):
            app.processEvents()
        draws=[]
        plot.canvas.mpl_connect('draw_event',lambda event:draws.append(perf_counter()))
        result={'canvas':[plot.canvas.width(),plot.canvas.height()],
                'dpi':plot.figure.dpi,'platform':app.platformName(),'changes':[]}
        for i in [1,2,0]*4:
            draws.clear()
            start=perf_counter()
            plot.component.setCurrentIndex(i)
            for _ in range(3):
                app.processEvents()
            if not draws:
                raise AssertionError('No se recibió el evento de dibujo.')
            result['changes'].append(dict(component=['real','imag','abs'][i],draws=len(draws),
                                          elapsed_ms=round(1000*(draws[-1]-start),2)))
            for trace,sig in zip(collect(plot.figure),signals,strict=True):
                value=sig.values[500012]
                np.testing.assert_allclose(trace.point(500012.3),(500012,[value.real,value.imag,abs(value)][i]))
        return result
    finally:
        hide_plot(plot.canvas)
        owner.deleteLater()


if __name__=='__main__':
    signal=Signal(np.exp(.001j*np.arange(1000000)))
    print(json.dumps(dict(isolated=measure([signal]*4),window=measure_window([signal]*4)),indent=2))
