"""Characterize virtual SDR transport, recording, analysis, rendering and cancellation."""

import argparse
from dataclasses import asdict, replace
import json
import math
import os
from pathlib import Path
import platform
from shutil import disk_usage
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter, process_time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np

from check_resource_limits import peak_rss
from signallab_pc.atomic_file import write_json
from signallab_pc.execution import ExecutionContext
from signallab_pc.experimental_generation import GeneratorPlan
from signallab_pc.experimental_stream import StreamContinuity
from signallab_pc.experimental_stream_analysis import StreamingSpectrumPlan
from signallab_pc.iq_encoding import IQEncoding
from signallab_pc.jobs import OperationCancelled
from signallab_pc.sdr_acquisition import AcquisitionOptions, DisplayMailbox, DisplayOptions, acquire
from signallab_pc.sdr_device import SdrConfiguration
from signallab_pc.sdr_virtual import VirtualFault, VirtualSdr
from signallab_pc.sigmf_storage import open_sigmf


RATES=(1_000_000,2_000_000,5_000_000,10_000_000,20_000_000,40_000_000)
BLOCK=65536
FFT=1024


class MeasuredDevice(VirtualSdr):
    def __init__(self,source,**options):
        super().__init__(source,**options)
        self.read_times=[]
        self.read_count=0
        self.first=Event()

    def read(self,**options):
        start=perf_counter()
        block=super().read(**options)
        self.read_times.append(perf_counter()-start)
        if block is not None:
            self.read_count+=len(block.values)
            self.first.set()
        return block


class MeasuredMailbox(DisplayMailbox):
    def __init__(self):
        super().__init__()
        self.publications=[]

    def publish(self,frame):
        self.publications.append(perf_counter())
        super().publish(frame)


def numerical_stats(values):
    values=np.asarray(values,dtype=float)
    return {'count':len(values),'median_ms':float(np.median(values)*1000),
            'p95_ms':float(np.percentile(values,95)*1000),'max_ms':float(np.max(values)*1000)} if len(values) else None


def virtual_profile(rate,mode,duration,folder):
    requested_count=math.ceil(rate*duration)
    count=requested_count
    free=disk_usage(folder).free
    if mode!='transport':
        # A transactional archive needs both its staged payload and a new
        # final archive. Preserve room for metadata, OS and test artifacts.
        disk_count=max(0,(free-96*1024**2-8*1024**2)//16)
        count=min(count,disk_count)
        if count<FFT*4:
            return {'mode':mode,'rate_requested_hz':rate,'status':'not_run_disk_capacity',
                    'requested_nominal_duration_s':duration,'disk_free_bytes':free}
    center=433e6
    plan=GeneratorPlan('tone',rate,count,frequency_hz=rate/8,center_hz=center,amplitude=.5)
    device=MeasuredDevice(plan)
    settings=SdrConfiguration(center,rate,buffer_samples=BLOCK)
    mailbox=MeasuredMailbox()
    memory_before=peak_rss()
    start, cpu=perf_counter(),process_time()
    disk_bytes=0
    if mode=='transport':
        tracker=StreamContinuity()
        device.open()
        try:
            config=device.configure(settings)
            device.start_rx()
            while (block:=device.read()) is not None:
                tracker.accept(block)
        finally:
            device.close()
        elapsed=perf_counter()-start
        continuity=tracker.progress
        processed=continuity.received_samples
        queue=None
        telemetry=device.telemetry
        receiver_elapsed=elapsed
        result=None
    else:
        path=folder/'profile.sigmf'
        display=DisplayOptions(StreamingSpectrumPlan(FFT,0,FFT,window='boxcar'),waterfall_rows=8,
                               temporal_samples=1024,frames_per_second=15) if mode=='monitor' else None
        result=acquire(device,settings,AcquisitionOptions(count,maximum_wall_s=180.),
                       path=path,encoding=IQEncoding('cf32_le'),display=display,mailbox=mailbox)
        elapsed=perf_counter()-start
        config=result.configuration
        telemetry=result.telemetry
        continuity=result.continuity
        queue=asdict(result.queue)
        processed=result.queue.delivered_samples
        receiver_elapsed=result.elapsed_s
        disk_bytes=path.stat().st_size
        assert result.finish_reason=='sample_limit'
    cpu_seconds=process_time()-cpu
    memory=peak_rss()
    assert device.read_count==continuity.received_samples==count==processed
    assert continuity.next_index==count and continuity.known_lost_samples==continuity.unknown_loss_events==0
    assert telemetry.overflows==0
    if mode=='monitor':
        frame=mailbox.take()
        assert frame.measurements['peak_offset_hz']==rate/8
        assert abs(frame.measurements['digital_power']-.25)<1e-9
        assert frame.measurements['average_windows']==count//FFT
    if disk_bytes:
        # Read both ends after timing the write. This verifies restart/offset
        # and the actual persisted payload, not only the count from the writer.
        opened=open_sigmf(path)
        assert opened.index.count==count
        for position in (0,count-17):
            record=opened.read_signal(start=position,stop=position+17)
            expected=.5*np.exp(2j*np.pi*(np.arange(position,position+17)%8)/8)
            np.testing.assert_allclose(record.values,expected,atol=2e-8,rtol=0)
            assert record.origin==position and record.metadata['sample_rate_hz']==rate
    publications=mailbox.publications
    return {'mode':mode,'status':'measured','rate_requested_hz':rate,'rate_effective_hz':config.effective.sample_rate_hz,
            'source':'virtual accelerated, no physical radio','transport':'Python SampleBlock/in-process',
            'sample_format':'complex128 in memory; cf32_le on disk' if disk_bytes else 'complex128 in memory',
            'channels':1,'block_samples':BLOCK,'fft_length':FFT if mode=='monitor' else None,
            'requested_nominal_duration_s':duration,'nominal_signal_duration_s':count/rate,
            'shortened_for_disk_space':count<requested_count,'disk_free_before_bytes':free,
            'wall_elapsed_s':elapsed,'receiver_elapsed_s':receiver_elapsed,
            'received_samples':count,'processed_samples':processed,'known_lost_samples':continuity.known_lost_samples,
            'unknown_loss_events':continuity.unknown_loss_events,'overflows':telemetry.overflows,
            'throughput_samples_per_s':count/elapsed,'throughput_relative_to_requested':count/elapsed/rate,
            'cpu_seconds':cpu_seconds,'average_process_cpu_cores':cpu_seconds/elapsed,
            'peak_rss_bytes':memory,'baseline_peak_rss_bytes':memory_before,
            'disk_archive_bytes':disk_bytes,'archive_bytes_per_wall_s':disk_bytes/elapsed,
            'read_latency':numerical_stats(device.read_times),
            'queue':queue,'display_frames_published':len(publications),
            'display_frames_replaced':mailbox.replaced,'display_publish_spacing':numerical_stats(np.diff(publications)),
            'sustained_realtime_proven':False}


def recovery(folder):
    # Known and unknown losses are deliberately injected into a finite fixture.
    rate=65536
    plan=GeneratorPlan('tone',rate,BLOCK*5,frequency_hz=rate/8,center_hz=433e6)
    settings=SdrConfiguration(433e6,rate,buffer_samples=BLOCK)
    faults=(VirtualFault(2,'drop'),VirtualFault(3,'overflow'))
    result=acquire(VirtualSdr(plan,faults=faults),settings,AcquisitionOptions(plan.samples))
    assert result.continuity.known_lost_samples==BLOCK
    assert result.continuity.unknown_loss_events==1
    assert result.continuity.received_samples==3*BLOCK
    # Cancellation stops a nominal-paced receiver and preserves the prior archive.
    path=folder/'cancel.sigmf'
    short=GeneratorPlan('tone',rate,1024,frequency_hz=rate/8,center_hz=433e6)
    acquire(VirtualSdr(short),replace(settings,buffer_samples=1024),AcquisitionOptions(1024),
            path=path,encoding=IQEncoding('cf32_le'))
    previous=path.read_bytes()
    long=GeneratorPlan('tone',rate,rate*30,frequency_hz=rate/8,center_hz=433e6)
    device=MeasuredDevice(long,playback='nominal')
    event=Event()
    cancel_at=[]
    def cancel_after_read():
        if device.first.wait(10.):
            cancel_at.append(perf_counter())
            event.set()
    thread=Thread(target=cancel_after_read,daemon=True)
    thread.start()
    cancelled=False
    try:
        acquire(device,replace(settings,buffer_samples=1024),AcquisitionOptions(long.samples,maximum_wall_s=60),
                path=path,encoding=IQEncoding('cf32_le'),execution=ExecutionContext(cancel=event))
    except OperationCancelled:
        cancelled=True
    finally:
        thread.join(11.)
    assert cancelled and cancel_at and path.read_bytes()==previous
    latency=perf_counter()-cancel_at[0]
    assert latency<3.
    assert device.telemetry.state=='closed'
    resumed=acquire(VirtualSdr(short),replace(settings,buffer_samples=1024),AcquisitionOptions(1024),
                    path=path,encoding=IQEncoding('cf32_le'))
    assert resumed.continuity.received_samples==1024
    assert open_sigmf(path).index.count==1024
    return {'injected_known_loss':BLOCK,'injected_unknown_loss_events':1,
            'observed_continuity':asdict(result.continuity),'observed_segments':len(result.records),
            'cancel_latency_s':latency,'previous_archive_unchanged':True,'recovery_samples':1024}


def rendering(*, live_paint=False):
    # Separate software-rendering cost; this is not a display or DPI qualification.
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    from signallab_pc.sdr_view import SdrView
    app=QApplication.instance() or QApplication([])
    rate=8192.
    mailbox=DisplayMailbox()
    plan=GeneratorPlan('tone',rate,8192,frequency_hz=rate/8,center_hz=433e6)
    acquire(VirtualSdr(plan),SdrConfiguration(433e6,rate,buffer_samples=1024),AcquisitionOptions(8192),
            display=DisplayOptions(StreamingSpectrumPlan(FFT,0,FFT),waterfall_rows=8,temporal_samples=1024),
            mailbox=mailbox)
    frame=mailbox.take()
    view=SdrView()
    view.resize(960,640)
    view.show()
    app.processEvents()
    results={}
    try:
        for index in range(view.mode.count()):
            view.mode.setCurrentIndex(index)
            view.update_frame(frame);view.canvas.draw()
            durations=[]
            for turn in range(12):
                start=perf_counter()
                view.update_frame(replace(frame,values=frame.values*np.exp(.05j*turn),
                                          fft=frame.fft*np.exp(.05j*turn),
                                          waterfall=frame.waterfall*(1.+.001*turn)))
                if live_paint:
                    app.processEvents()
                else:
                    view.canvas.draw()
                durations.append(perf_counter()-start)
            assert view.axes.has_data()
            results[view.mode.currentData()]=numerical_stats(durations)
    finally:
        view.close()
    return {'platform':'Qt offscreen, CPU rendering only','canvas_pixels':list(view.canvas.get_width_height()),
            'render_path': 'live' if live_paint else 'full_redraw',
            'fft_length':FFT,'waterfall_rows':8,'temporal_samples':1024,'views':results}


def run(output,duration,long_duration):
    report={'schema':1,'phase':'10','platform':platform.platform(),'processor':platform.processor(),
            'logical_cpus':os.cpu_count(),'python':platform.python_version(),'numpy':np.__version__,
            'profiles':[],'complete':False,'hardware_rf_evaluated':False}
    for rate in RATES:
        for mode in ('transport','record','monitor'):
            profile=child(['--profile',mode,'--rate',str(rate),'--duration',str(duration)])
            report['profiles'].append(profile)
            write_json(output,report)
    report['long_profile']=child(['--profile','monitor','--rate',str(RATES[0]),'--duration',str(long_duration)])
    write_json(output,report)
    report['recovery']=child(['--profile','recovery'])
    report['rendering']=child(['--profile','rendering'])
    report['complete']=True
    write_json(output,report)
    return report


def child(arguments):
    command=[sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),*arguments]
    result=subprocess.run(command,stdout=subprocess.PIPE,check=True,encoding='utf-8',timeout=300)
    return json.loads(result.stdout)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--profile',choices=('transport','record','monitor','recovery','rendering','live-paint'))
    parser.add_argument('--rate',type=int,choices=RATES,default=RATES[0])
    parser.add_argument('--duration',type=float,default=1.)
    parser.add_argument('--long-duration',type=float,default=10.)
    args=parser.parse_args()
    if args.profile:
        with TemporaryDirectory(prefix='signallab-stream-profile-') as temporary:
            folder=Path(temporary)
            if args.profile in ('rendering', 'live-paint'):result=rendering(live_paint=args.profile=='live-paint')
            elif args.profile=='recovery':result=recovery(folder)
            else:result=virtual_profile(args.rate,args.profile,args.duration,folder)
        print(json.dumps(result,allow_nan=False))
    elif args.output:
        results=run(args.output,args.duration,args.long_duration)
        for profile in (*results['profiles'],results['long_profile']):
            if profile['status']=='measured':
                print(f"{profile['mode']:10s} {profile['rate_requested_hz']/1e6:g} MS/s: "
                      f"{profile['throughput_samples_per_s']/1e6:.2f} MS/s, "
                      f"{profile['peak_rss_bytes']/1024**2:.1f} MiB RSS, "
                      f"{profile['nominal_signal_duration_s']:.3f} s nominal")
            else:
                print(f"{profile['mode']:10s} {profile['rate_requested_hz']/1e6:g} MS/s: {profile['status']}")
    else:
        parser.error('Indicate --output or --profile.')
