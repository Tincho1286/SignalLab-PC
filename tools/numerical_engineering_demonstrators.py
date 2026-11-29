"""Reproducible Phase 08 studies with independent mathematical references."""

from hashlib import sha256
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np

from rf_demonstrators import _check,_error
from signallab_pc import session
from signallab_pc.atomic_file import write_json
from signallab_pc.control import analog_response
from signallab_pc.dft_application import DFTRequest,calculate_dft,store_dft
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.ode_application import OdeRequest,run_ode
from signallab_pc.project import Project
from signallab_pc.state_application import StateRequest,run_state,store_state
from signallab_pc.state_simulation import SimulationRequest,run_state_simulation,store_state_simulation
from signallab_pc.state_space import StateModel

DEMONSTRATORS=tuple('ABCDEFGHIJ')


def representations(folder):
    model=StateModel([[0,1],[-2,-3]],[[0],[1]],[[1,0]],[[0]])
    transfer=Transfer([1],[1,3,2],'analog')
    samples=401
    t=np.linspace(0,2,samples)
    forced=.5-np.exp(-t)+.5*np.exp(-2*t)
    natural=np.exp(-t)
    input_signal=Signal(np.ones(samples),0,.005,'s','Escalón','continuous')
    state=run_state_simulation(model,(input_signal,),SimulationRequest((1,-1),separate=True))
    ode=run_ode(OdeRequest(('y2','1-3*y2-2*y1'),(1,-1),(0,2),'rk4',(('steps',samples-1),)))
    return [_error('Escalón por transferencia',analog_response(transfer,2,samples).values,forced,1e-12),
            _error('Modo inicial en estados',state.signals[2,'outputs'][0].values,natural,1e-12),
            _error('Entrada y condiciones iniciales',state.signals[0,'outputs'][0].values,forced+natural,1e-12),
            _error('EDO sobre la misma solución',ode.trajectory.states[:,0],forced+natural,4e-11)]


def interconnection(folder):
    from signallab_pc.multirate_simulation import CascadeRequest,ClockBridge,StageContract,run_cascade,store_cascade
    from signallab_pc.realization_graph import Block,RealizationGraph,Wire
    from signallab_pc.realization_state import compile_realization

    upstream=StateModel([[.5]],[[1]],[[1]],[[0]],.1)
    downstream=StateModel([[0]],[[1]],[[1]],[[0]],.15)
    signal=Signal(np.ones(5),7,metadata={'sample_rate_hz':10,'time_start_s':.2})
    first,second=StageContract(('1',),('1',),(1,)),StageContract(('1',),('1',),(-1,))
    plan=CascadeRequest((first,second),(ClockBridge(2,3),))
    result=run_cascade((upstream,downstream),(signal,),plan)
    project=Project();store_cascade(project,result)
    session.save(folder/'cascade.slproj',project,session.empty_workspace())
    block=Block(3,'sum',200,100)
    wires=(Wire(1,3,target_port=1),Wire(3,3,-1,target_port=2),Wire(3,2))
    graph=RealizationGraph('analog',(*RealizationGraph.empty('analog').blocks,block),wires)
    good=compile_realization(graph)
    bad=RealizationGraph('analog',(*graph.blocks[:2],Block(3,'sum',200,100,input_signs=(1,1))),wires)
    try:compile_realization(bad)
    except ValueError as error:rejected='singular' in str(error).lower()
    else:rejected=False
    return [_error('Ticks relativos de los dos relojes',[stage.tick_stride for stage in result.stages],[2,3],0),
            _error('Entrada en eventos simultáneos',result.stages[1].inputs[0].values,[1,1.5,1.875],1e-14),
            _error('Memoria de una muestra',result.stages[1].outputs[0].values,[-1,1,1.5],1e-14),
            _error('Realimentación algebraica y = x/2',good.model.D,[[.5]],1e-14),
            _check('Lazo singular rechazado',rejected,1,0)]


def control(folder):
    from signallab_pc.loop_sensitivity import analyze_loop

    plant=StateModel([[1.1]],[[1]],[[1]],[[.25]],.05)
    ctl=run_state(plant,StateRequest('place',poles=(.5,))).result
    observer=run_state(plant,StateRequest('observer',poles=(.2,))).result
    n=np.arange(12)
    u=np.zeros(len(n));x=np.zeros(len(n));estimate=np.zeros(len(n))
    x[0],estimate[0]=2,1
    for k in range(len(n)-1):
        u[k]=-ctl.gain[0,0].real*estimate[k]
        output=x[k]+.25*u[k]
        x[k+1]=1.1*x[k]+u[k]
        estimate[k+1]=float((observer.realization.A[0,0]*estimate[k]+observer.realization.B[0]@[u[k],output]).real)
    # e[k]=0.2^k; x[k+1]=0.5*x[k]+0.6*e[k].
    expected=2*.5**n + .6*(.5**n-.2**n)/(.5-.2)
    scalar=StateModel([[1]],[[1]],[[1]],[[0]],.05)
    lqr=run_state(scalar,StateRequest('lqr',q=[[1]],r=[[1]])).result
    golden=(1+math.sqrt(5))/2
    loops=analyze_loop(Transfer([1],[1,0],'analog'),2,[0.,1.,2.])
    return [_check('Rango controlable',plant.analysis()['controllability_rank'],1,0),
            _check('Rango observable',plant.analysis()['observability_rank'],1,0),
            _error('Error de estimación',x-estimate,.2**n,1e-13),_error('Estado en lazo cerrado',x,expected,1e-13),
            _error('Coste LQR discreto',lqr.cost_to_go,[[golden]],1e-12),
            _error('Canal de perturbaciones',loops.tracks['PS'],1/(2+1j*np.arange(3)),1e-13)]


def matrices(folder):
    from signallab_pc.matrix_application import MatrixRequest,run_matrix

    dense=np.array([[1.,2.,3.],[2.,1.,0.],[1.,0.,2.]])
    factors=run_matrix(MatrixRequest('lu',dense)).study
    p,l,u=(factors.arrays[key] for key in ('P','L','U'))
    design=np.array([[1.,0.],[1.,1.],[1.,2.]])
    estimate=run_matrix(MatrixRequest('least_squares',design,[1,2,4])).study
    inverse=run_matrix(MatrixRequest('pseudoinverse',[[1,2],[2,4]])).study
    poor=run_matrix(MatrixRequest('diagnostics',np.diag([1.,1e-9]))).study
    return [_error('Reconstrucción LU',p@l@u,dense/factors.scale,1e-13),
            _error('Ajuste de recta',estimate.arrays['solution'][:,0],[5/6,1.5],1e-13),
            _error('Pseudoinversa de vvᵀ',inverse.arrays['pseudoinverse'],np.array([[1,2],[2,4]])/25,1e-13),
            _check('Rango singular',inverse.rank,1,0),_check('Sensibilidad en norma 2',poor.condition,1e9,1e-6)]


def methods(folder):
    from signallab_pc.numerical_calculus import differentiate,integrate_numeric
    from signallab_pc.numerical_interpolation import interpolate_samples
    from signallab_pc.numerical_roots import solve_scalar_root

    derivative=differentiate(lambda x,y:x**3*y,(2.,3.))
    integral=integrate_numeric(lambda x:math.sin(x),((0,math.pi),),method='gauss',size=10)
    root=solve_scalar_root(lambda x:x*x-2,interval=(1,2))
    no_solution=solve_scalar_root(lambda x:x*x+1,method='fixedpoint',initial=0,max_iterations=4)
    knots=np.linspace(-2,2,7);query=np.linspace(-2,2,29)
    curve=interpolate_samples(knots,knots**3-2*knots,query,method='barycentric')
    return [_error('Gradiente cúbico',derivative.value,[36,8],1e-8),
            _check('Cuadratura del seno',integral.value.real,2,1e-13),
            _check('Raíz positiva de x²−2',root.estimate[0],math.sqrt(2),1e-10),
            _check('Iteración sin solución acreditada',no_solution.converged,0,0),
            _error('Interpolación de un polinomio cúbico',curve.values,query**3-2*query,1e-12)]


def optimization(folder):
    from signallab_pc.numerical_optimization import Constraint,optimize

    objective=lambda x,y:(x-2)**2+(y-1)**2
    gradient=lambda x,y:(2*x-4,2*y-2)
    constraints=(Constraint(lambda x,y:x+y-1,'eq'),Constraint(lambda x,y:x-.8,'ineq'))
    runs=[optimize(objective,method='slsqp',initial=initial,gradient=gradient,constraints=constraints) for initial in ((0,0),(3,-2))]
    return [_error('Óptimo por proyección sobre x+y=1',run.point,[1,0],1e-7) for run in runs]+[
        _check('Valor objetivo exacto',runs[0].objective,2,1e-10),
        _check('Violación de la restricción',runs[0].violation,0,1e-8),
        _check('Parada acreditada',all(run.converged and run.reason for run in runs),1,0)]


def equations(folder):
    expected=math.exp(-1)
    checks=[]
    for method,order in (('euler',1),('heun',2),('rk4',4)):
        errors=[abs(run_ode(OdeRequest(('-y1',),(1,),(0,1),method,(('steps',count),))).trajectory.states[-1,0]-expected)
                for count in (16,32)]
        checks.append(_check(f'Orden observado de {method}',math.log2(errors[0]/errors[1]),order,.12))
    adaptive=run_ode(OdeRequest(('-y1',),(1,),(0,1),'rk45'))
    checks.append(_error('EDO adaptativa',adaptive.trajectory.states[-1,0],expected,1e-7))
    return checks


def fields(folder):
    from signallab_pc.numerical_pde import evolve_field,solve_poisson

    errors=[]
    for divisions in (16,32):
        x=np.linspace(0,1,divisions+1);dt=.25/divisions**2
        trial=evolve_field('heat',np.sin(np.pi*x),length=1,coefficient=1,dt=dt,steps=divisions**2//4,record_every=divisions**2//4)
        errors.append(float(np.max(abs(trial.values[-1]-np.sin(np.pi*x)*np.exp(-np.pi**2*trial.time[-1])))))
    X,Y=np.meshgrid(np.linspace(0,2,21),np.linspace(0,1,11))
    harmonic=X**2-Y**2
    laplace=solve_poisson(np.zeros_like(X),harmonic,width=2,height=1)
    try:evolve_field('heat',[0,1,0],length=1,coefficient=1,dt=.2,steps=2)
    except ValueError as error:rejected='estabilidad' in str(error)
    else:rejected=False
    return [_check('Orden de convergencia del calor',math.log2(errors[0]/errors[1]),2,.1),
            _error('Campo armónico fabricado',laplace.values,harmonic,1e-12),_check('CFL inválida rechazada',rejected,1,0)]


def transforms(folder):
    from signallab_pc.cas_engine import calculate,restore
    from signallab_pc.transform_numeric import inverse_laplace_numeric,inverse_z_numeric

    import sympy as sp

    symbolic=calculate({'source':'inverse_laplace_transform(1/(s+2)^2,s,t)','cell':1})
    formula=restore(symbolic['state']['results']['1'])
    t=next(symbol for symbol in formula.free_symbols if symbol.name=='t')
    time=np.array([.1,.4,.7,1.])
    target=time*np.exp(-2*time)
    values=[float(sp.N(formula.subs(t,float(point)))) for point in time]
    numeric=inverse_laplace_numeric(Transfer([1],[1,4,4],'analog'),time)
    ode=run_ode(OdeRequest(('-2*y1','y1-2*y2'),(1,0),(0,1),'rk45'))
    n=np.arange(-3,4)
    left=Transfer([1],[1,-.5],roc={'mode':'left'})
    returned=inverse_z_numeric(left,n,.25)
    return [_error('Laplace en CAS',values,target,1e-13),_error('Inversión de Hoog',numeric.values,target,1e-10),
            _error('EDO desde estado inicial',ode.trajectory.states[-1,1],target[-1],1e-7),
            _error('La ROC interior elige una secuencia izquierda',returned.values,np.where(n<0,-.5**n,0),1e-11)]


def full_pipeline(folder):
    from signallab_pc.fixed_filter import FilterFormats,FixedFilterRequest,execute_filter,store_fixed_filter
    from signallab_pc.precision import Encoding

    rate=math.log(2)/.1
    analog=StateModel([[-rate]],[[rate]],[[1]],[[0]],name='Filtro continuo')
    project=Project()
    result=run_state(analog,StateRequest('discretize',period_s=.1,method='zoh'))
    digital=store_state(project,result)['result_id']
    source=Signal([.25]*8,-2,metadata={'sample_rate_hz':10,'time_start_s':.25})
    source_key=project.add(source)
    trace=run_state_simulation(result.result,(source,),SimulationRequest())
    store_state_simulation(project,trace,model_id=digital,source_ids=(source_key,))
    transfer=result.result.to_transfer()
    transfer_id=project.add(transfer,parents=[digital],operation='Transferencia discreta')
    fmt=Encoding('fixed',4,12,'nearest_even')
    fixed=execute_filter(transfer,source,FixedFilterRequest(FilterFormats(fmt,fmt,fmt,fmt),trace_states=True))
    receipt=store_fixed_filter(project,transfer,source,fixed,system_id=transfer_id,source_id=source_key)
    output_key=receipt['signal_id']
    spectrum=calculate_dft(DFTRequest(project.get(output_key),centered=True))
    _,spectrum_key=store_dft(project,spectrum,source_id=output_key)
    archive=folder/'engineering.slproj'
    session.save(archive,project,session.empty_workspace())
    reopened,_=session.load(archive)
    n=np.arange(8)
    expected=.25*(1-.5**n)
    exported=reopened.get(spectrum_key)
    omega=(2*np.pi/8)*np.arange(-4,4)
    dft=np.exp(-1j*omega[:,None]*(n-2))@expected
    return [_error('Respuesta discreta exacta de la ecuación',trace.signals[0,'outputs'][0].values,expected,1e-13),
            _error('Forma fija sobre la misma cuadrícula',reopened.get(output_key).values,expected,0),
            _error('DFT explícita con origen no nulo',exported.values,dft,1e-12),
            _check('Período y eje al reabrir',exported.metadata['input_clock']['sample_rate_hz'],10,0),
            _check('Registros y procedencia íntegros',reopened.headers()==project.headers(),1,0)]


def run(root:Path):
    results={}
    cases=(representations,interconnection,control,matrices,methods,optimization,equations,fields,transforms,full_pipeline)
    for label,case in zip(DEMONSTRATORS,cases,strict=True):
        folder=root/label
        folder.mkdir(parents=True,exist_ok=True)
        checks=case(folder)
        report=folder/'report.json'
        write_json(report,{'schema':1,'demonstrator':label,'checks':checks})
        results[label]={'passed':True,'reference_cases':len(checks),'report':report.relative_to(root).as_posix(),
                        'sha256':sha256(report.read_bytes()).hexdigest()}
    return results


if __name__=='__main__':
    import argparse
    from qualify_statistics import WithoutQt

    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    options=parser.parse_args()
    sys.meta_path.insert(0,WithoutQt())
    write_json(options.output/'demonstrators.json',run(options.output))
