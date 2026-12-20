"""Run with PYTHONPATH=tools;tests;. and QT_QPA_PLATFORM=offscreen on Windows."""
from time import perf_counter

import numpy as np
from PySide6.QtWidgets import QApplication

from check_resource_limits import peak_rss
from test_workflow_contracts import Host
from signallab_pc.model import Signal
from signallab_pc import stft_tools
from signallab_pc.stft_view import StftExplorer


def profile():
    view=StftExplorer(Host())
    view.figure.set_size_inches(10,5)
    t=np.arange(543743)/48000
    source=Signal(np.sin(2*np.pi*697*t)+np.sin(2*np.pi*1209*t),
                  metadata={'sample_rate_hz':48000,'time_start_s':0.})
    data=stft_tools.analyze(source,32,16,128,'hann',boundary='centered')
    rss=peak_rss()
    start=perf_counter()
    view.set_data(data,[],restoring=True)
    view.canvas.draw()
    first=perf_counter()
    view.axis.set_xlim(3000,7000)
    view.canvas.draw()
    zoom=perf_counter()
    view.range.setText('80')
    view.redraw(publish_frame=False)
    view.canvas.draw()
    end=perf_counter()
    return dict(first_s=first-start,zoom_s=zoom-first,range_s=end-zoom,
                peak_increment_mib=(peak_rss()-rss)/2**20,limits=view.axis.get_xlim())


if __name__=='__main__':
    app=QApplication.instance() or QApplication([])
    print(profile())
