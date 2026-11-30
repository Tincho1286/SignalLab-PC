"""Measure the Phase 07 numerical envelope in isolated platform processes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter

from check_engineering_baseline import clean_revision
from check_resource_limits import peak_rss
from measure_rf import RecordingPool

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np

from signallab_pc import session
from signallab_pc.atomic_file import write_json
from signallab_pc.cic import CICPlan,cic_block
from signallab_pc.converters import ADCModel,ADCRequest,ConverterScale,DACModel,DACRequest,hold_dac,sample_adc
from signallab_pc.dsp_application import design_fir
from signallab_pc.embedded_exchange import CodeVector,EmbeddedBundle,export_embedded,import_embedded
from signallab_pc.execution import ExecutionContext
from signallab_pc.filters import Transfer
from signallab_pc.fir_band_design import FIRBandDesignRequest
from signallab_pc.fixed_application import FixedRequest,run_fixed
from signallab_pc.fixed_filter import FilterFormats,FixedFilterRequest,execute_filter
from signallab_pc.fixed_quantization import QuantizationSpec,quantify,store_quantization
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.multirate_stream import PolyphasePlan,filter_block
from signallab_pc.oversampling import OversamplingRequest,study_oversampling
from signallab_pc.precision import Encoding
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError


def words(scale,ctx,folder):
    bits=scale*2048
    format_=Encoding('fixed',bits-12,12)
    value=Fraction((1<<(bits-14))+1,4096)
    spec=FixedRequest('convert',format_,value=value)
    repeated=16*scale
    for _ in range(repeated):
        assert run_fixed(spec,context=ctx).output.word.value==value
    return {'word_bits':bits,'repeats':repeated}


def quantization(scale,ctx,folder):
    count=4096*scale
    source=Signal(np.full(count,.375))
    profiles=[QuantizationSpec(Encoding('fixed',2,frac,'nearest_even')) for frac in range(2,6)]
    results=quantify(source,profiles,context=ctx)
    assert results[0].codes[0]==2 and results[-1].codes[-1]==12
    assert results[-1].metrics['mean_squared_error_exact']=='0'
    return {'samples':count,'profiles':len(profiles)}


def fir(scale,ctx,folder):
    taps=51*scale-1+scale%2
    model=design_fir(FIRBandDesignRequest.halfband(taps,.47*np.pi),ctx)
    assert model.transfer.b[len(model.transfer.b)//2]==.5
    np.testing.assert_allclose(model.transfer.b,model.transfer.b[::-1],atol=1e-15)
    return {'taps':taps,'grid_points':model.measurements['grid_points_per_band']}


def realization(scale,ctx,folder):
    count=scale*2048
    q=Encoding('fixed',2,12)
    system=Transfer.from_sos([[.5,0,0,1,-.5,0],[.5,0,0,1,-.5,0]])
    signal=Signal(np.zeros(count))
    spec=FixedFilterRequest(FilterFormats(q,q,q,q),initial=(Fraction(1,4),),trace_states=True)
    result=execute_filter(system,signal,spec,context=ctx)
    assert len(result.document()['state_trace'])==count and result.document()['cycle'] is not None
    return {'samples':count,'sections':2,'trace_states':4}


def rates(scale,ctx,folder):
    count=4096*scale
    plan=PolyphasePlan.antialias(3,4,half_width=6)
    source=np.ones(count)
    first=filter_block(plan,source[:count//2],context=ctx)
    rest=filter_block(plan,source[count//2:],first.state,final=True,context=ctx)
    assert len(first.values)+len(rest.values)==((count-1)*3+len(plan.taps)-1)//4+1
    cic=CICPlan('decimate',4,3,2)
    data=cic_block(cic,[1]*count,context=ctx)
    assert data.codes[-1]==512
    return {'samples':count,'products':first.products+rest.products,'cic_additions':data.integrator_additions}


def conversion(scale,ctx,folder):
    count=8192*scale
    source=Signal(np.full(count,.375),metadata={'sample_rate_hz':1024,'time_start_s':0})
    fmt=ConverterScale(8,-1,1)
    adc=sample_adc(source,ADCRequest(ADCModel(fmt)),context=ctx)
    dac=hold_dac(adc.codes,DACRequest(DACModel(fmt),factor=4),context=ctx)
    assert adc.codes.values[0].real==176 and len(dac.waveform.values)==(count-1)*4+1
    return {'samples':count,'analog_points':len(dac.waveform.values),'bits':8}


def shaping(scale,ctx,folder):
    count=8192*scale
    source=Signal(np.full(count,.25),metadata={'sample_rate_hz':8192})
    output=study_oversampling(source,OversamplingRequest('sigma_delta',osr=8,decimate=True),context=ctx)
    assert output.output.values.mean()==.25 and len(output.decimated.values)==count//8
    return {'samples':count,'osr':8}


def exchange(scale,ctx,folder):
    count=8192*scale
    q=Encoding('fixed',20,12)
    vector=CodeVector('samples',q,tuple(range(-count//2,count//2)),'ascending n')
    path=folder/'words.bin'
    export_embedded(path,EmbeddedBundle((vector,),byte_order='big'),context=ctx)
    assert import_embedded(path,context=ctx).vectors[0].codes==vector.codes
    return {'words':count,'file_bytes':path.stat().st_size}


PROFILES={'wide_words':words,'quantization':quantization,'fir_design':fir,'realization':realization,
          'multirate':rates,'adc_dac':conversion,'sigma_delta':shaping,'exchange':exchange}


def _cancel():
    signal=Signal(np.full(8192,.375))
    profiles=[QuantizationSpec(Encoding('fixed',2,3,'nearest_even'))]
    entered,released,canceled=Event(),Event(),Event()
    calls=0

    class Context(ExecutionContext):
        def checkpoint(self,percentage=None):
            nonlocal calls
            calls+=1
            if calls==8:
                entered.set()
                if not released.wait(5):raise TimeoutError('No se recibió la señal de prueba.')
            super().checkpoint(percentage)

    with ThreadPoolExecutor(max_workers=1) as workers:
        future=workers.submit(quantify,signal,profiles,context=Context(cancel=canceled))
        if not entered.wait(5):raise TimeoutError('No se alcanzó el punto de cancelación.')
        start=perf_counter();canceled.set();released.set()
        try:future.result(timeout=3)
        except OperationCancelled:elapsed=perf_counter()-start
        else:raise RuntimeError('El lote cancelado devolvió un resultado.')
    try:quantify(signal,profiles,context=ExecutionContext(max_work_bytes=128))
    except ResourceLimitError:rejected=True
    else:rejected=False
    result=quantify(signal,profiles)
    with TemporaryDirectory() as folder:
        path=Path(folder)/'recovery.slproj'
        project=Project()
        ids=store_quantization(project,signal,result)
        session.save(path,project,session.empty_workspace())
        loaded,_=session.load(path)
        retry=loaded.get(ids['profiles'][0]['result_id'])==result[0].document()
    return {'seconds_after_request':elapsed,'discarded':True,'retry':retry,'budget_rejected':rejected}


def _desktop():
    from desktop_measurement import close_profile
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    from signallab_pc.library_actions import apply_example
    from signallab_pc.library_catalog import guided_example_records
    from signallab_pc.workbench import WorkbenchWindow
    from signallab_pc.workspaces import ROUTES

    start=perf_counter()
    app=QApplication([])
    with TemporaryDirectory(prefix='sl-fixed-desktop-') as folder:
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,folder)
        window=WorkbenchWindow(recovery_directory=Path(folder))
        window.resize(1280,800)
        window.show()
        app.processEvents()
        startup=perf_counter()-start
        keys=('precision','rates','converter','fir')
        routes=[ROUTES['sampling',5],ROUTES['rational_resampling',0],ROUTES['converter',0],ROUTES['systems',0]]

        def opened(route):
            begin=perf_counter()
            window.open_tool(route)
            app.processEvents()
            return perf_counter()-begin

        cold=[opened(route) for route in routes]
        warm=[opened(route) for _ in range(3) for route in routes]
        example=next(item for item in guided_example_records() if item['id']=='adc-dac-escalones')
        apply_example(window,example)
        window.calculate_active()
        limit=perf_counter()+15
        while window._workers and perf_counter()<limit:
            app.processEvents()
        panel=window.pages[routes[2]].panel
        assert panel._report['kind']=='adc'
        begin=perf_counter()
        panel._plot_characteristic()
        panel._canvas.draw()
        render=perf_counter()-begin
        close_profile(window)
    return {'verified':True,'platform_plugin':app.platformName(),'seconds_startup':startup,
            'cold_open_seconds':dict(zip(keys,cold,strict=True)),'warm_navigation_median_seconds':median(warm),
            'warm_navigation_max_seconds':max(warm),'seconds_render':render,'peak_rss_bytes':peak_rss()}


def _trial(name,scale):
    if name=='desktop':return _desktop()
    if name=='cancel':return _cancel()
    pool=RecordingPool()
    context=ExecutionContext(pool=pool)
    with TemporaryDirectory(prefix='sl-fixed-profile-') as folder:
        start=perf_counter()
        parameters=PROFILES[name](scale,context,Path(folder))
        seconds=perf_counter()-start
    return {'verified':True,'scale':scale,'seconds':seconds,'peak_rss_bytes':peak_rss(),
            'max_observed_reservation_bytes':pool.maximum,'parameters':parameters}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--trial',choices=(*PROFILES,'desktop','cancel'))
    parser.add_argument('--scale',type=int,choices=(1,2),default=1)
    args=parser.parse_args()
    if args.trial:
        write_json(args.output,_trial(args.trial,args.scale))
        return
    revision=clean_revision()
    env=os.environ|{'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','QT_QPA_PLATFORM':'offscreen'}
    with TemporaryDirectory(prefix='sl-fixed-evidence-') as folder:
        def trial(name,scale=1):
            target=Path(folder)/f'{name}-{scale}.json'
            subprocess.run([sys.executable,'-B','-X','utf8',__file__,'--output',str(target),'--trial',name,
                            '--scale',str(scale)],env=env,cwd=ROOT,check=True,timeout=90)
            return json.loads(target.read_bytes())
        report={'schema':1,'phase':'07','commit':revision,'clean_checkout':True,'platform':platform.platform(),
                'threads':1,'profiles':{name:[trial(name,1),trial(name,2)] for name in PROFILES},
                'cancellation':trial('cancel'),'desktop':trial('desktop')}
    if clean_revision()!=revision:
        raise RuntimeError('Cambió el candidato mientras se caracterizaba.')
    write_json(args.output,report)


if __name__=='__main__':
    main()
