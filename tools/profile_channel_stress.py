"""Isolated multichannel stress profiles. Only temporary synthetic data are written."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gc
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
SIZES = (1000,10000,100000,543743,1000000,5000000,10000000,20000000)
COUNTS = (1,2,4,8)
BLOCK = 65536


def samples(start, stop, channel):
    import numpy as np
    n = np.arange(start,stop)
    def dtmf(k):
        return np.sin(2*np.pi*697*k/48000)+np.sin(2*np.pi*1209*k/48000)
    if channel==0:
        return dtmf(n)
    if channel==1:
        return np.where(n>=17,.75*dtmf(n-17),0.)
    if channel==2:
        return np.random.default_rng(301+start).normal(size=len(n))
    if channel==3:
        return np.exp(2j*np.pi*(n%96)/96)
    if channel==4:
        return np.sin(.023*n+1.e-7*n*n)
    if channel==5:
        return np.where(n%401==3,1.e200,1.e-200)
    if channel==6:
        return .25+np.cos(2*np.pi*1000*n/48000)
    rng=np.random.default_rng(809+start)
    return rng.normal(size=len(n))+1j*rng.normal(size=len(n))


def generate(path, count, channels):
    import numpy as np
    with path.open('xb') as stream:
        np.lib.format.write_array_header_1_0(stream,dict(shape=(count,channels),
                                                descr='<c16',fortran_order=False))
        for i in range(0,count,BLOCK):
            rows=np.empty((min(BLOCK,count-i),channels),dtype='<c16')
            for ch in range(channels):
                rows[:,ch]=samples(i,i+len(rows),ch)
            stream.write(rows.tobytes())


def verify(project, keys, count, gain):
    import numpy as np
    for ch,key in enumerate(keys):
        signal=project.get(key)
        if (len(signal.values)!=count or signal.metadata['sample_rate_hz']!=48000 or
            signal.origin!=0 or signal.step!=1 or signal.metadata.get('channel_index',1)!=ch+1):
            raise AssertionError('Channel identity, length or clock changed')
        for i in range(0,count,BLOCK):
            end=min(i+BLOCK,count)
            np.testing.assert_array_equal(signal.values[i:end],gain*samples(i,end,ch))


def run_case(folder,count,channels,app,stats):
    import numpy as np
    from PySide6.QtCore import QTimer,QEventLoop
    from signallab_pc.sample_file import inspect_samples,read_samples
    from signallab_pc.channel_exchange import save_selection,read_native
    from signallab_pc.channels import prepare_batch,plot_inputs
    from signallab_pc.channel_plot import ChannelPlot
    from signallab_pc.execution import ExecutionContext
    from signallab_pc.jobs import OperationCancelled
    from signallab_pc.project_archive import load

    with ThreadPoolExecutor(max_workers=1) as pool:
        def measure(stage,action,*,desktop=False):
            stats['stage']=stage
            start=perf_counter()
            ticks=[start]
            def timed():
                before=perf_counter()
                value=action()
                return value,perf_counter()-before
            if desktop:
                result,duration=timed()
                app.processEvents()
            else:
                loop=QEventLoop()
                timer=QTimer()
                future=pool.submit(timed)
                def tick():
                    ticks.append(perf_counter())
                    if future.done():
                        loop.quit()
                timer.timeout.connect(tick)
                timer.start(10)
                if not future.done():
                    loop.exec()
                timer.stop()
                result,duration=future.result()
            ticks.append(perf_counter())
            stats['seconds'][stage]=round(duration,6)
            stats['elapsed'][stage]=round(ticks[-1]-start,6)
            stats['longest_gap_ms'][stage]=round(1000*max(np.diff(ticks)),2)
            return result

        source=folder/'signals.npy'
        generate(source,count,channels)
        layout=inspect_samples(source)
        cancel=Event()
        ctx=ExecutionContext(cancel=cancel,progress=lambda p:cancel.set() if p>=1 else None)
        def read(ctx=None):
            return read_samples(layout,ctx,rows=False,rate=48000,project=True)
        def interrupt():
            try:
                read(ctx)
            except OperationCancelled:
                return True
            raise AssertionError('Cancellation failed')
        stats['cancelled']=measure('cancel',interrupt)
        project=measure('import',read)
        source.unlink()
        keys=tuple(r['id'] for r in project.channel_headers())
        if len(keys)!=channels:
            raise AssertionError('Incomplete import')
        verify(project,keys,count,1)
        batch=measure('prepare',lambda:prepare_batch(project,keys,'scale',gain=-.5))
        outputs=measure('commit',lambda:batch.commit(project),desktop=True)
        del batch
        if len(outputs)!=channels:
            raise AssertionError('Incomplete calculation')
        verify(project,outputs,count,-.5)
        stats['processed']=channels*count
        data=measure('plot_inputs',lambda:plot_inputs(project,outputs))
        def draw():
            widget=ChannelPlot(None)
            try:
                for row,_ in data:
                    row['color']='#69a2df'
                widget.data,widget.mode,widget.shared=data,'linked',False
                widget.figure.set_size_inches(10,max(4,channels*2))
                widget.draw_samples()
                widget.canvas.draw()
                if len(widget.figure.axes)!=channels:
                    raise AssertionError('Incomplete plot')
                for axis,(_,signal) in zip(widget.figure.axes,data,strict=True):
                    lo,hi=axis.get_ylim()
                    if lo>signal.values.real.min() or hi<signal.values.real.max():
                        raise AssertionError('An extremum is outside the plotted range')
            finally:
                widget.figure.clear()
                widget.data=()
                widget.deleteLater()
        measure('draw',draw,desktop=True)
        del data
        gc.collect()
        exported=folder/'channels.slbin'
        measure('export',lambda:save_selection(exported,project,keys))
        selection=measure('read_export',lambda:read_native(exported))
        recovered=tuple(r['id'] for r in selection.channel_headers())
        if len(recovered)!=channels:
            raise AssertionError('Incomplete selection')
        verify(selection,recovered,count,1)
        del selection
        exported.unlink()
        archive=folder/'full.slproj'
        measure('save',lambda:project.save(archive))
        stats['archive_bytes']=archive.stat().st_size
        del project
        restored,_=measure('restore',lambda:load(archive))
        verify(restored,keys,count,1)
        verify(restored,outputs,count,-.5)
        stats.update(integrity=True,status='passed',stage='complete')


def child(count,channels):
    from check_resource_limits import peak_rss
    from signallab_pc.resources import available_physical_memory,ensure_working_set,ResourceLimitError
    from signallab_pc.sample_file import working_bytes
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QCoreApplication,QEvent
    app=QApplication.instance() or QApplication([])
    result=dict(samples=count,channels=channels,processed=0,seconds={},elapsed={},longest_gap_ms={},
                available_bytes=available_physical_memory(),initial_rss=peak_rss(current=True))
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        result['disk_free']=shutil.disk_usage(folder).free
        try:
            result['stage']='reader_admission'
            ensure_working_set(working_bytes(count,channels),bytes_per_sample=1,live_arrays=1)
            result['stage']='combined_admission'
            ensure_working_set(count*channels,bytes_per_sample=16,live_arrays=8)
            if result['disk_free'] < 48*count*channels+1024**3:
                result.update(status='disk_rejection',stage='disk')
            else:
                run_case(folder,count,channels,app,result)
        except ResourceLimitError as exc:
            result.update(status='memory_rejection',reason=str(exc))
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    app.processEvents()
    gc.collect()
    result.update(final_rss=peak_rss(current=True),peak_rss=peak_rss())
    result['released_from_peak']=result['peak_rss']-result['final_rss']
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--case',nargs=2,type=int)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.case:
        if args.case[0] not in SIZES or args.case[1] not in COUNTS:
            parser.error('Unsupported stress profile')
        print(json.dumps(child(*args.case)))
        return
    if not args.output:
        parser.error('Choose a new output JSONL path')
    env=dict(os.environ,QT_QPA_PLATFORM='offscreen',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    dirty=subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip()
    from importlib import import_module
    dependencies={name:import_module(name).__version__ for name in ('numpy','scipy','matplotlib','PySide6')}
    with args.output.open('x',encoding='utf8') as log:
        print(json.dumps(dict(sha=revision,dirty=bool(dirty),dependencies=dependencies,
                              python=platform.python_version(),platform=platform.platform(),
                              threads=1,qt='offscreen')),file=log,flush=True)
        for count in SIZES:
            for channels in COUNTS:
                command=[sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),'--case',str(count),str(channels)]
                raw=subprocess.check_output(command,env=env,cwd=ROOT,text=True,encoding='utf8',timeout=360)
                result=json.loads(raw)
                print(json.dumps(result),file=log,flush=True)
                print(count,channels,result['status'],result['stage'],flush=True)


if __name__=='__main__':
    main()
