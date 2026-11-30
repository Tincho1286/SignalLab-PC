"""Measure Phase 08 scientific workloads and Workbench latency in isolated processes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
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
from signallab_pc.execution import ExecutionContext
from signallab_pc.filters import Transfer
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc.state_space import StateModel


def states(scale,ctx,folder):
    from signallab_pc.state_simulation import SimulationRequest,run_state_simulation,store_state_simulation

    n=4*scale
    steps=1024*scale
    model=StateModel(np.eye(n)/2,np.eye(n),np.eye(n),np.zeros((n,n)),.02)
    sources=tuple(Signal(np.ones(steps),metadata={'sample_rate_hz':50}) for _ in range(n))
    trace=run_state_simulation(model,sources,SimulationRequest(),context=ctx)
    assert abs(trace.signals[0,'outputs'][0].values[-1]-2)<1e-14
    project=Project();store_state_simulation(project,trace,context=ctx)
    destination=folder/'trajectory.slproj'
    session.save(destination,project,session.empty_workspace(),checkpoint=ctx.checkpoint)
    reopened,_=session.load(destination,checkpoint=ctx.checkpoint)
    assert reopened.headers()==project.headers()
    return {'states':n,'channels':n,'samples':steps,'archive_bytes':destination.stat().st_size}


def graphs(scale,ctx,folder):
    from signallab_pc.realization_graph import Block,RealizationGraph,Wire
    from signallab_pc.realization_state import compile_realization

    size=12*scale
    gains=tuple(Block(i,'gain',i*20.,100.,gain='1') for i in range(3,3+size))
    links=(1,*(block.id for block in gains),2)
    graph=RealizationGraph('analog',(*RealizationGraph.empty('analog').blocks,*gains),
                          tuple(Wire(a,b) for a,b in zip(links,links[1:])))
    result=compile_realization(graph,context=ctx)
    assert abs(result.model.D[0,0]-1)<1e-14
    return {'blocks':size+2,'connections':len(graph.wires)}


def _cascade(length,states=2):
    from signallab_pc.multirate_simulation import CascadeRequest,ClockBridge,StageContract

    model=StateModel(np.eye(states)/2,np.ones((states,1)),np.ones((1,states))/states,[[0]],.05)
    delay=StateModel([[0]],[[1]],[[1]],[[0]],.075)
    request=CascadeRequest((StageContract(('1',),('1',)),StageContract(('1',),('1',))), (ClockBridge(2,3),))
    signal=Signal(np.ones(length),-8,metadata={'sample_rate_hz':20,'time_start_s':.25})
    return (model,delay),(signal,),request


def clocks(scale,ctx,folder):
    from signallab_pc.multirate_simulation import run_cascade,store_cascade

    count=2048*scale
    result=run_cascade(*_cascade(count),context=ctx)
    project=Project();store_cascade(project,result,context=ctx)
    down=result.stages[-1].outputs[0]
    assert len(down.values)==(count-1)*2//3+1 and abs(down.values[-1]-2)<1e-14
    return {'input_samples':count,'output_samples':len(down.values),'cycle_ticks':result.clock_cycle_ticks}


def matrices(scale,ctx,folder):
    from signallab_pc.matrix_application import MatrixRequest,run_matrix,store_matrix

    size=72*scale
    singular=np.linspace(4,1,size)
    matrix=np.roll(np.diag(singular),1,axis=1)
    result=run_matrix(MatrixRequest('svd',matrix),context=ctx)
    np.testing.assert_allclose(result.study.arrays['s']*result.study.scale,singular,atol=1e-14)
    store_matrix(Project(),result,context=ctx)
    return {'rows':size,'columns':size,'rank':result.study.rank}


def nonlinear(scale,ctx,folder):
    from signallab_pc.numerical_roots import solve_system_root

    n=4*scale
    result=solve_system_root(lambda *values:np.square(values)-np.arange(1,n+1),np.ones(n),context=ctx)
    assert result.converged
    np.testing.assert_allclose(result.estimate,np.sqrt(np.arange(1,n+1)),atol=1e-9)
    return {'variables':n,'evaluations':result.evaluations}


def optimization(scale,ctx,folder):
    from signallab_pc.numerical_optimization import optimize

    n=4*scale;target=np.linspace(0,1,n)
    result=optimize(lambda *values:np.sum((values-target)**2),method='bfgs',initial=np.full(n,2.),
                    gradient=lambda *values:2*(values-target),context=ctx)
    assert result.converged and result.objective<1e-15
    return {'variables':n,'evaluations':result.evaluations}


def ode(scale,ctx,folder):
    from signallab_pc.ode_application import OdeRequest,run_ode

    size=4*scale
    request=OdeRequest(tuple(f'-{i}*y{i}' for i in range(1,size+1)),(1,)*size,(0,1),'rk4',(('steps',256*scale),))
    trajectory=run_ode(request,context=ctx).trajectory
    np.testing.assert_allclose(trajectory.states[-1],np.exp(-np.arange(1,size+1)),atol=1e-9)
    return {'states':size,'accepted_points':len(trajectory.time),'evaluations':trajectory.rhs_evaluations}


def pde(scale,ctx,folder):
    from signallab_pc.numerical_pde import evolve_field,solve_poisson

    n=32*scale
    samples=np.linspace(0,1,n+1)
    initial=np.sin(np.pi*samples)
    steps=n**2//4
    values=evolve_field('heat',initial,length=1,coefficient=1,dt=.25/n**2,steps=steps,
                        record_every=steps,context=ctx)
    # The grid eigenvalue of the centered second difference gives the exact
    # explicit-Euler amplification for this mode, independently of truncation.
    decay=1-np.sin(np.pi/(2*n))**2
    np.testing.assert_allclose(values.values[-1],initial*decay**steps,rtol=0,atol=2e-13)
    continuum=initial*np.exp(-np.pi**2*values.time[-1])
    error=float(np.max(abs(values.values[-1]-continuum)))
    assert error<2e-4
    X,Y=np.meshgrid(samples,samples)
    field=solve_poisson(np.zeros((n+1,n+1)),X**2-Y**2,width=1,height=1,context=ctx)
    np.testing.assert_allclose(field.values,X**2-Y**2,atol=1e-12)
    return {'spatial_nodes':n+1,'time_steps':steps,'plane_nodes':(n+1)**2,'continuum_max_error':error}


def transforms(scale,ctx,folder):
    from signallab_pc.transform_numeric import inverse_laplace_numeric,inverse_z_numeric

    time=np.linspace(.05,.75,8*scale)
    laplace=inverse_laplace_numeric(Transfer([1],[1,2,1],'analog'),time,context=ctx)
    n=np.arange(128*scale)
    z=inverse_z_numeric(Transfer([1],[1,-.9],roc={'mode':'right'}),n,1,context=ctx)
    np.testing.assert_allclose(laplace.values,time*np.exp(-time),atol=1e-12)
    np.testing.assert_allclose(z.values,.9**n,atol=1e-12)
    assert laplace.converged.all() and z.converged.all()
    return {'laplace_points':len(time),'z_indices':len(n),'contour_nodes':z.resolution}


def algebra(scale,ctx,folder):
    from signallab_pc.cas_engine import restore
    from signallab_pc.symbolic_process import run_request

    variables=','.join(f'x{i}' for i in range(1,1+scale*4))
    source=f"hessian({'+'.join(f'{i}*x{i}^2' for i in range(1,1+scale*4))},[{variables}])"
    ctx.checkpoint()
    answer=run_request({'operation':'cas_worksheet','source':source,'cell':1})
    value=restore(answer['state']['results']['1'])
    assert list(value.diagonal())==list(range(2,2+2*scale*4,2))
    ctx.checkpoint()
    return {'variables':scale*4,'encoded_bytes':len(answer['state']['results']['1'].encode())}


def sweeps(scale,ctx,folder):
    from signallab_pc.loop_parameter_study import study_parameter
    from signallab_pc.root_locus import study

    count=256*scale
    result=ctx.run(lambda:study(Transfer([1],[1,2,0],'analog'),0,2,count),work_bytes=256*count)
    errors=result.poles**2+2*result.poles+result.gains[:,None]
    assert np.max(abs(errors))<1e-12 and len(result.multiple_roots)==1
    uncertainty=study_parameter(Transfer([1],[1,2],'analog'),0,np.linspace(0,2,64),0,2,16*scale,seed=8,context=ctx)
    np.testing.assert_allclose(uncertainty.pole_margin,2+uncertainty.values,atol=1e-13)
    return {'gain_points':count,'polynomials':count,'multiple_points':len(result.multiple_roots),'scenarios':len(uncertainty.values)}


PROFILES={'states':states,'graphs':graphs,'clocks':clocks,'matrices':matrices,'nonlinear':nonlinear,
          'optimization':optimization,'ode':ode,'pde':pde,'transforms':transforms,'cas':algebra,'sweeps':sweeps}
DESKTOP_ROUTES={'ode':('numerical_ode',0),'pde':('numerical_field',0),'cascade':('multirate_cascade',0),
                'matrix':('numerical_matrix',0),'optimization':('numerical_optimization',0),'transform':('transform_numeric',0)}


def cancel():
    from signallab_pc.multirate_simulation import run_cascade,store_cascade

    entered,stop=Event(),Event()
    context=ExecutionContext(cancel=stop,progress=lambda value:entered.set() if value>=5 else None)
    with ThreadPoolExecutor(max_workers=1) as worker:
        future=worker.submit(run_cascade,*_cascade(50_000,8),context=context)
        if not entered.wait(5):raise TimeoutError('No se alcanzó un bloque activo de simulación.')
        start=perf_counter();stop.set()
        try:future.result(timeout=5)
        except OperationCancelled:elapsed=perf_counter()-start
        else:raise RuntimeError('La operación cancelada devolvió resultados.')
    try:run_cascade(*_cascade(4000),context=ExecutionContext(max_work_bytes=64))
    except ResourceLimitError:rejected=True
    else:rejected=False
    project=Project();execution=run_cascade(*_cascade(128))
    receipt=store_cascade(project,execution)
    return {'discarded':True,'seconds_after_request':elapsed,'budget_rejected':rejected,
            'retry':project.get(receipt['result_id'])['request']==execution.request.document()}


def desktop():
    from desktop_measurement import close_profile
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    from signallab_pc.workbench import WorkbenchWindow
    from signallab_pc.workspaces import ROUTES

    started=perf_counter();app=QApplication([])
    with TemporaryDirectory(prefix='sl-numerical-desktop-') as folder:
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,folder)
        window=WorkbenchWindow(recovery_directory=Path(folder));window.resize(1280,800);window.show();app.processEvents()
        startup=perf_counter()-started

        def opened(key):
            begin=perf_counter();window.open_tool(ROUTES[key]);app.processEvents();return perf_counter()-begin

        cold={name:opened(route) for name,route in DESKTOP_ROUTES.items()}
        warm=[opened(route) for _ in range(3) for route in DESKTOP_ROUTES.values()]
        route=ROUTES[DESKTOP_ROUTES['ode']]
        window.open_tool(route)
        panel=window.pages[route].panel
        panel.load_example();panel.calculate()
        until=perf_counter()+10
        while window._workers and perf_counter()<until:app.processEvents()
        assert panel.trajectory is not None
        begin=perf_counter();panel.plots[0][0].draw();elapsed=perf_counter()-begin
        close_profile(window)
    return {'verified':True,'platform_plugin':app.platformName(),'seconds_startup':startup,'cold_open_seconds':cold,
            'warm_navigation_median_seconds':median(warm),'warm_navigation_max_seconds':max(warm),
            'seconds_render':elapsed,'peak_rss_bytes':peak_rss()}


def _trial(name,scale):
    if name=='cancel':return cancel()
    if name=='desktop':return desktop()
    pool=RecordingPool();context=ExecutionContext(pool=pool)
    with TemporaryDirectory(prefix='sl-numerical-profile-') as folder:
        start=perf_counter();fields=PROFILES[name](scale,context,Path(folder));seconds=perf_counter()-start
    return {'verified':True,'parameters':fields,'scale':scale,'seconds':seconds,
            'peak_rss_bytes':peak_rss(),'max_observed_reservation_bytes':pool.maximum}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--trial',choices=(*PROFILES,'desktop','cancel'))
    parser.add_argument('--scale',type=int,choices=(1,2),default=1)
    args=parser.parse_args()
    if args.trial:
        write_json(args.output,_trial(args.trial,args.scale));return
    revision=clean_revision()
    env=os.environ|{'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','QT_QPA_PLATFORM':'offscreen'}
    with TemporaryDirectory(prefix='sl-numerical-evidence-') as folder:
        def trial(name,scale=1):
            destination=Path(folder)/f'{name}-{scale}.json'
            subprocess.run([sys.executable,'-B','-X','utf8',__file__,'--output',str(destination),'--trial',name,
                            '--scale',str(scale)],env=env,cwd=ROOT,timeout=90,check=True)
            return json.loads(destination.read_bytes())
        report={'schema':1,'phase':'08','commit':revision,'clean_checkout':True,'platform':platform.platform(),'threads':1,
                'profiles':{name:[trial(name,1),trial(name,2)] for name in PROFILES},
                'cancellation':trial('cancel'),'desktop':trial('desktop')}
    if clean_revision()!=revision:raise RuntimeError('Cambió el candidato durante las mediciones.')
    write_json(args.output,report)


if __name__=='__main__':
    main()
