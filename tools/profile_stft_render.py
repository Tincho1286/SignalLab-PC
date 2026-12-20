"""Run with PYTHONPATH=tools;tests;. and QT_QPA_PLATFORM=offscreen on Windows."""
import argparse
import gc
from time import perf_counter
from weakref import ref

import numpy as np
from PySide6.QtCore import QEvent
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
    metrics=dict(first_s=first-start,zoom_s=zoom-first,range_s=end-zoom,
                 peak_increment_mib=(peak_rss()-rss)/2**20,limits=view.axis.get_xlim())
    references = dict(view=ref(view), matrix=ref(data['values']),
                      grid=ref(view.axis.images[0]._signallab_scientific_grid))
    view.close()
    view.owner.bar.deleteLater()
    view.deleteLater()
    return metrics, references


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--cycles',type=int,default=1)
    args=parser.parse_args()
    app=QApplication.instance() or QApplication([])
    for cycle in range(args.cycles):
        metrics, references=profile()
        app.processEvents()
        app.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        gc.collect()
        kept=[name for name, reference in references.items() if reference() is not None]
        print(cycle+1,metrics,'retained',kept,'peak MiB',peak_rss()/2**20,flush=True)
        if kept:
            raise RuntimeError('STFT resources retained after disposal')
