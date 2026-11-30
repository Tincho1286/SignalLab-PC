"""Scientific profile boundaries and atomic recovery for the new workspaces."""

from unittest import TestCase
from unittest.mock import patch

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc.state_space import StateModel


def static(gain=1,period=.1):
    return StateModel(np.empty((0,0)),np.empty((0,1)),np.empty((1,0)),[[gain]],period)


class ModelAdmissionTests(TestCase):
    def test_state_feedback_rejects_units_dimensions_and_invalid_cost(self):
        from signallab_pc.state_control import design_lqr,design_placement

        scalar=StateModel([[-1]],[[1]],[[1]],[[0]])
        with self.assertRaisesRegex(ValueError,'matriz 1'):
            design_lqr(scalar,np.eye(2),[[1]])
        with self.assertRaisesRegex(ValueError,'semidefinida'):
            design_lqr(scalar,[[-1]],[[1]])
        with self.assertRaisesRegex(ValueError,'al menos un estado'):
            design_lqr(static(),[[1]],[[1]])
        with self.assertRaisesRegex(TypeError,'modo de diseño'):
            design_placement(scalar,[-2],observer=1)
        with self.assertRaisesRegex(ValueError,'objetivo finitos'):
            design_placement(scalar,[-2,-1])
        with self.assertRaisesRegex(ResourceLimitError,'estados'):
            design_placement(static(),())
        with self.assertRaisesRegex(ValueError,'matrices reales'):
            design_placement(StateModel([[-1+1j]],[[1]],[[1]],[[0]]),[-2])
        with self.assertRaisesRegex(ValueError,'controlabilidad'):
            design_placement(StateModel([[-1]],[[0]],[[1]],[[0]]),[-2])
        with self.assertRaisesRegex(FloatingPointError,'ganancia'):
            design_placement(StateModel([[-1]],[[1e-315]],[[1]],[[0]]),[-2])

    def test_frequency_grid_and_state_record_require_valid_type_clock_and_dimensions(self):
        from signallab_pc.state_frequency_application import StateFrequencyRequest,run_state_frequency
        from signallab_pc.state_simulation import SimulationRequest,run_state_simulation

        model=StateModel([[-1]],[[1]],[[1]],[[0]])
        request=StateFrequencyRequest(0,5,12)
        with self.assertRaisesRegex(ValueError,'esquema'):
            StateFrequencyRequest.from_document({**request.document(),'schema':True})
        with self.assertRaisesRegex(ValueError,'intervalo creciente'):
            StateFrequencyRequest(1,0,20)
        with self.assertRaisesRegex(TypeError,'solicitud'):
            run_state_frequency(model,{'start':0})
        with self.assertRaisesRegex(ValueError,'rad/s'):
            run_state_frequency(model,StateFrequencyRequest(0,5,10,True))
        wide=StateModel(np.empty((0,0)),np.empty((0,130)),np.empty((130,0)),np.eye(130))
        with self.assertRaisesRegex(ResourceLimitError,'valores de canal'):
            run_state_frequency(wide,StateFrequencyRequest(0,5,100))
        with self.assertRaisesRegex(ValueError,'estado finito'):
            SimulationRequest((np.inf,))
        with self.assertRaisesRegex(ValueError,'una señal por entrada'):
            run_state_simulation(model,(),SimulationRequest())
        with self.assertRaisesRegex(ValueError,'esquema'):
            SimulationRequest.from_document({'schema':2})

    def test_balance_does_not_publish_when_a_numerical_stage_loses_accuracy(self):
        from signallab_pc.state_reduction import balanced_truncation

        model=StateModel(np.diag([-1,-2]),np.eye(2),np.eye(2),np.zeros((2,2)))
        with self.assertRaisesRegex(ValueError,'orden reducido'):
            balanced_truncation(model,2)
        large=StateModel(-np.eye(33),np.ones((33,1)),np.ones((1,33)),[[0]])
        with self.assertRaisesRegex(ResourceLimitError,'32 estados'):
            balanced_truncation(large,2)
        with self.assertRaisesRegex(ValueError,'singular'):
            balanced_truncation(StateModel(model.A,np.zeros((2,2)),model.C,model.D),1)
        large_input=StateModel(model.A,np.eye(2)*1e200,model.C,model.D)
        assert_allclose(balanced_truncation(large_input,1).hankel_values/1e200,[.5,.25],rtol=1e-12)
        for dynamics,ports,fragment in (
            (-.25*np.eye(2),1e154*np.array([[.85,0],[.68,.51]]),'factores balanceados'),
            (-.25*np.eye(2),np.sqrt(.7)*1e154*np.array([[1,0],[.5,np.sqrt(.75)]]),'valores de Hankel'),
            (np.diag([-.5,-.4]),np.diag([1.3e154,1.1e154]),'cota nominal'),
            (np.diag([-1e-120,-2e-120]),np.eye(2)*1e260,'factor del gramiano'),
        ):
            with self.subTest(fragment=fragment),self.assertRaisesRegex(FloatingPointError,fragment):
                balanced_truncation(StateModel(dynamics,ports,ports.T,model.D),1)
        # Emulate roundoff damaging otherwise finite singular factors from the native solver.
        actual=np.linalg.svd
        def wrong_basis(matrix,*args,**kwargs):
            u,s,vh=actual(matrix,*args,**kwargs)
            u[:,0]*=1.001
            return u,s,vh
        with patch('signallab_pc.state_reduction.np.linalg.svd',side_effect=wrong_basis):
            with self.assertRaisesRegex(ValueError,'proyección reducida'):
                balanced_truncation(model,1)

    def test_diagrams_validate_history_topology_domain_and_limits(self):
        from signallab_pc.realization_graph import Block,RealizationGraph,Wire
        from signallab_pc.realization_state import compile_realization,store_realization_model

        empty=RealizationGraph.empty('digital')
        graph=RealizationGraph('digital',(*empty.blocks,Block(3,'memory',100,0)),(Wire(1,3),Wire(3,2)))
        with self.assertRaisesRegex(ValueError,'período'):
            compile_realization(graph)
        result=compile_realization(graph,period_s=.1)
        self.assertEqual(result.model.dt,.1)
        for data in ({99:[1]},{3:[1,2]}):
            with self.subTest(data=data),self.assertRaises(ValueError):result.initial(data)
        project=Project();parent=project.add({'diagram':graph.to_document()})
        receipt=store_realization_model(project,result,parent=parent)
        self.assertEqual(project.headers('state_space')[0]['parents'],[receipt['diagram_id']])
        diagram=next(record for record in project.headers() if record['id']==receipt['diagram_id'])
        self.assertEqual(diagram['parents'],[parent])
        self.assertEqual(project.get(receipt['model_id']).states,1)
        analog=RealizationGraph('analog',RealizationGraph.empty('analog').blocks,(Wire(1,2),))
        with self.assertRaisesRegex(ValueError,'período'):
            compile_realization(analog,period_s=.1)

    def test_multirate_profile_rejects_ambiguous_clocks_and_persists_identity_bridge(self):
        from signallab_pc.multirate_simulation import CascadeRequest,ClockBridge,StageContract,run_cascade,store_cascade

        port=StageContract(('1',),('1',));signal=Signal([1,2,3],9,metadata={'sample_rate_hz':10})
        plan=CascadeRequest((port,port),(ClockBridge(2,2),))
        result=run_cascade((static(2),static(3)),(signal,),plan)
        self.assertEqual(result.stages[-1].outputs[0].origin,9)
        assert_allclose(result.stages[-1].outputs[0].values,[6,12,18],atol=1e-14)
        self.assertNotIn('antialias',result.diagnostic())
        linear=CascadeRequest((port,port),(ClockBridge(2,3,'linear'),))
        bridged=run_cascade((static(),static(period=.15)),(signal,),linear)
        self.assertIn('registro completo',bridged.diagnostic())
        with self.assertRaisesRegex(ValueError,'2 a 8'):
            CascadeRequest((port,),())
        with self.assertRaisesRegex(ValueError,'positiva'):
            ClockBridge(1,0)
        with self.assertRaisesRegex(ResourceLimitError,'reducidos'):
            ClockBridge(129,127)
        with self.assertRaisesRegex(ValueError,'unidades por puerto'):
            StageContract('1',('1',))
        with self.assertRaisesRegex(ValueError,'finito'):
            StageContract(('1',),('1',),(np.inf,))
        with self.assertRaisesRegex(ValueError,'frecuencia'):
            run_cascade((static(),static()),(Signal([1]),),plan)
        with self.assertRaisesRegex(ValueError,'modelo de estados por etapa'):
            run_cascade((static(),),(signal,),plan)
        with self.assertRaisesRegex(ValueError,'discretos'):
            run_cascade((static(period=None),static()),(signal,),plan)
        with self.assertRaisesRegex(ValueError,'valor inicial por estado'):
            run_cascade((static(),static()),(signal,),CascadeRequest((StageContract(('1',),('1',),(1,)),port),plan.bridges))
        with self.assertRaisesRegex(ResourceLimitError,'muestras por etapa'):
            bigger=CascadeRequest((port,port),(ClockBridge(128,1),))
            run_cascade((static(),static(period=.1/128)),(signal.copy_with(values=np.ones(1025)),),bigger)
        project=Project();wrong=project.add(static(5))
        with self.assertRaisesRegex(ValueError,'entrada referenciada cambió'):
            store_cascade(project,result,model_ids=(wrong,None))
        self.assertEqual(len(project.headers()),1)


class TransferAdmissionTests(TestCase):
    def test_inverse_reports_resolution_roc_and_domains(self):
        from signallab_pc.transform_numeric import evaluate_rational,inverse_laplace_numeric,inverse_z_numeric

        analog=Transfer([1],[1,2],'analog')
        digital=Transfer([1],[1,-.9],roc={'mode':'right'})
        for job,expected in (
            (lambda:evaluate_rational(analog,[0],formal='yes'),'política de dominio'),
            (lambda:inverse_laplace_numeric(digital,[1]),'transferencia en s'),
            (lambda:inverse_laplace_numeric(analog,[1+1j]),'reales'),
            (lambda:inverse_laplace_numeric(analog,[0]),'tiempos positivos'),
            (lambda:inverse_laplace_numeric(analog,[1],degree=2),'orden base'),
            (lambda:inverse_laplace_numeric(analog,[1],rtol=0),'tolerancias'),
            (lambda:inverse_z_numeric(analog,[0],1),'transferencia racional en z'),
            (lambda:inverse_z_numeric(digital,[.5],1),'índices enteros'),
            (lambda:inverse_z_numeric(digital,[0],0),'positivo'),
            (lambda:inverse_z_numeric(digital,[0],1,max_nodes=4),'contorno admite'),
            (lambda:inverse_z_numeric(Transfer([1],[1]),[0],1),'Especificá la ROC'),
            (lambda:inverse_z_numeric(digital,[100],1,max_nodes=256),'presupuesto del contorno'),
        ):
            with self.subTest(expected=expected),self.assertRaisesRegex((TypeError,ValueError,ResourceLimitError),expected):job()
        zero=Transfer([0],[1,2],'analog')
        assert_allclose(inverse_laplace_numeric(zero,[1]).values,0,atol=0)
        unresolved=inverse_z_numeric(digital,[2],.9+1e-7,rtol=1e-12,max_nodes=256)
        self.assertFalse(unresolved.converged.all())
        self.assertEqual(unresolved.resolution,256)

    def test_locus_and_sensitivity_reject_singular_interconnections(self):
        from signallab_pc.loop_sensitivity import analyze_loop
        from signallab_pc.root_locus import study

        simple=Transfer([1],[1,2,0],'analog')
        for model,limit,count in ((Transfer([1],np.r_[1,np.zeros(65)]),1,7),(simple,1,16_385)):
            with self.subTest(count=count),self.assertRaises(ResourceLimitError):study(model,0,limit,count)
        with self.assertRaisesRegex(ValueError,'escala común'):
            study(Transfer([complex(1.7e308,1.7e308)],[1,2],'analog'),0,1,7)
        with self.assertRaisesRegex(ValueError,'distinguir'):
            study(simple,1,np.nextafter(1.,2.),9)
        for function,message in (
            (lambda:analyze_loop({},1,[0]),'transferencia'),
            (lambda:analyze_loop(simple,1,[1j]),'frecuencias reales'),
            (lambda:analyze_loop(simple,-1,[0,1]),'ganancia|no negativa'),
            (lambda:analyze_loop(simple,1,np.linspace(0,1,16_385)),'valores|frecuencias'),
            (lambda:analyze_loop(Transfer([1],[1],advance=1),1,[0]),'sin avances'),
            (lambda:analyze_loop(Transfer([-1,1],[1]),1,[0,.1]),'coeficiente instantáneo'),
            (lambda:analyze_loop(Transfer([-1,1],[1,3],'analog'),1,[0,1]),'impropio'),
        ):
            with self.subTest(message=message),self.assertRaisesRegex((ValueError,TypeError,ResourceLimitError),message):function()
        section=Transfer.from_sos([[.2,.2,0,1,-.5,0]])
        result=analyze_loop(section,1,[0.,np.pi])
        assert_allclose(result.tracks['S']+result.tracks['T'],1,atol=1e-13)
        memoryless=analyze_loop(Transfer([3],[1]),1,[0.])
        self.assertIsNone(memoryless.margin)
        assert_allclose(memoryless.tracks['S'],[.25],atol=1e-14)


class ScientificAdmissionTests(TestCase):
    def test_derivative_shape_finiteness_and_integration_limits(self):
        from signallab_pc.numerical_calculus import differentiate,integrate_numeric

        for job,pattern in (
            (lambda:differentiate(lambda x:x,[]),'coordenadas|punto'),
            (lambda:differentiate(lambda x:x,[0],method='exact'),'método'),
            (lambda:differentiate(lambda x:x,[0],kind='directional',direction=[0]),'dirección'),
            (lambda:differentiate(lambda x:x,[0],direction=[1]),'direccional'),
            (lambda:differentiate(lambda x:x,[0],step=-1),'paso'),
            (lambda:differentiate(lambda x:[[x]],[0],kind='jacobian'),'vector'),
            (lambda:differentiate(lambda x:[x],[0]),'escalar'),
            (lambda:differentiate(lambda x:x if x==0 else np.nan,[0]),'valor finito'),
            (lambda:differentiate(lambda x:np.nan,[0]),'no está definida'),
            (lambda:integrate_numeric(lambda x:x,[(0,0)]),'límites distintos'),
            (lambda:integrate_numeric(lambda x:x,[(0,1)],points=[3]),'interiores'),
            (lambda:integrate_numeric(lambda x:x,[(0,1)],atol=-1),'tolerancias'),
            (lambda:integrate_numeric(lambda x:x,[(0,np.inf)],method='gauss'),'impropios'),
            (lambda:integrate_numeric(lambda x:x,[(0,1)],method='simpson',size=3),'par'),
        ):
            with self.subTest(pattern=pattern),self.assertRaisesRegex((ValueError,FloatingPointError),pattern):job()
        backward=integrate_numeric(lambda x:x*x,((1,0),))
        self.assertAlmostEqual(backward.value.real,-1/3)
        self.assertGreater(backward.evaluations,1)

    def test_curves_and_matrix_algorithms_validate_rank_and_query_domains(self):
        from signallab_pc.numerical_interpolation import interpolate_samples
        from signallab_pc.numerical_linear import study_matrix

        with self.assertRaisesRegex(ValueError,'cuadrada'):
            study_matrix([[1,2],[3,4],[5,6]],'cholesky')
        for job,pattern in (
            (lambda:interpolate_samples([0,1j],[0,1],[0]),'reales'),
            (lambda:interpolate_samples([0,1],[0,1],[np.nan]),'finitos'),
            (lambda:interpolate_samples([0,1],[0,1],[0],method='racional'),'método'),
            (lambda:interpolate_samples([0,1],[0],[0]),'pares de nodo'),
            (lambda:interpolate_samples(np.arange(130),np.arange(130),[0],method='newton'),'nodos'),
            (lambda:interpolate_samples([0,1],[0,1],[0],method='polynomial',degree=2),'grado'),
            (lambda:interpolate_samples([0,1],[0,1],[0],degree=1),'ajuste'),
        ):
            with self.subTest(pattern=pattern),self.assertRaisesRegex((ValueError,ResourceLimitError),pattern):job()
        outside=interpolate_samples([0,1],[0,1],[2,3])
        self.assertTrue(np.isnan(outside.values).all())

    def test_optimization_validates_hypotheses_and_termination_reasons(self):
        from signallab_pc.numerical_optimization import Constraint,optimize

        cost=lambda *x:sum(value*value for value in x)
        for job,pattern in (
            (lambda:Constraint(1,'eq'),'restricción'),
            (lambda:optimize(None,initial=[0]),'objetivo'),
            (lambda:optimize(cost,initial=[0],max_iterations=0),'iteraciones'),
            (lambda:optimize(cost,initial=[0],max_evaluations=1),'evaluaciones'),
            (lambda:optimize(cost,initial=[0],tolerance=0),'tolerancias'),
            (lambda:optimize(cost,method='bounded',initial=[0],bounds=[(0,1)]),'sólo usa el intervalo'),
            (lambda:optimize(cost,initial=[]),'estimación'),
            (lambda:optimize(cost,method='bounded',bounds=[(-np.inf,0)]),'intervalo finito'),
            (lambda:optimize(cost,initial=[0],bounds=[(-1,1)]),'límites usá'),
            (lambda:optimize(cost,initial=[0],method='lbfgsb',bounds=[]),'límite'),
            (lambda:optimize(cost,initial=[0],method='lbfgsb',bounds=[(1,-1)]),'límite inferior'),
            (lambda:optimize(cost,initial=[0],method='lbfgsb',bounds=[(1,2)]),'fuera de los límites'),
            (lambda:optimize(cost,initial=[0],constraints=[Constraint(lambda x:x,'eq')]),'SLSQP'),
            (lambda:optimize(cost,initial=[0],method='newton'),'Hessiano'),
            (lambda:optimize(cost,initial=[0],gradient=4),'función'),
            (lambda:optimize(cost,initial=[0],hessian=lambda x:[[2]]),'sólo corresponde'),
            (lambda:optimize(lambda x:[x,1],initial=[1]),'real|escalar'),
            (lambda:optimize(lambda x:np.nan,initial=[1]),'fuera de rango'),
            (lambda:optimize(lambda x:[],method='least_squares',initial=[1]),'residuos'),
            (lambda:optimize(lambda a,b:a*a+b*b,method='newton',initial=[1,1],gradient=lambda a,b:[2*a,2*b],hessian=lambda a,b:[[2,1],[0,2]]),'simétric'),
        ):
            with self.subTest(pattern=pattern),self.assertRaisesRegex((ValueError,TypeError,FloatingPointError),pattern):job()
        limited=optimize(lambda x:x**4,method='gradient',initial=[.5],gradient=lambda x:[4*x**3],max_iterations=1)
        self.assertFalse(limited.converged)
        self.assertIn('iteraciones',limited.reason)

    def test_scalar_root_protects_method_interpretation_and_finite_residuals(self):
        from signallab_pc.numerical_roots import solve_scalar_root,solve_system_root

        for job,pattern in (
            (lambda:solve_scalar_root(None,interval=(0,1)),'función'),
            (lambda:solve_scalar_root(lambda x:x,interval=(1,0)),'intervalo'),
            (lambda:solve_scalar_root(lambda x:x,interval=(0,1),initial=0),'intervalo'),
            (lambda:solve_scalar_root(lambda x:x,method='newton',interval=(0,1),initial=0),'estimaciones iniciales'),
            (lambda:solve_scalar_root(lambda x:x,method='newton',initial=np.nan),'finit'),
            (lambda:solve_scalar_root(lambda x:x,method='secant',initial=(1,1)),'distintas|finit'),
            (lambda:solve_scalar_root(lambda x:x,interval=(0,1),max_iterations=0),'iteraciones'),
            (lambda:solve_scalar_root(lambda x:x,interval=(0,1),rtol=0),'tolerancias'),
            (lambda:solve_scalar_root(lambda x:1j,interval=(0,1)),'real'),
            (lambda:solve_scalar_root(lambda x:np.inf,interval=(0,1)),'fuera de rango'),
            (lambda:solve_system_root(lambda *x:x,np.zeros((2,2))),'incógnitas'),
            (lambda:solve_system_root(lambda x:[x],[1],jacobian=5),'Jacobiano'),
        ):
            with self.subTest(pattern=pattern),self.assertRaisesRegex((TypeError,ValueError,FloatingPointError),pattern):job()
        zero=solve_scalar_root(lambda x:x-1,method='newton',initial=1)
        self.assertTrue(zero.converged)
        self.assertEqual(zero.estimate[0],1)
        stagnant=solve_scalar_root(lambda x:1,method='secant',initial=(0,1))
        self.assertFalse(stagnant.converged)

    def test_pde_profiles_reject_bad_boundaries_and_preserve_a_neumann_wave(self):
        from signallab_pc.numerical_pde import evolve_field,solve_poisson

        def evolve(equation='heat',initial=(0,1,0),**options):
            return evolve_field(equation,initial,**({'length':1,'coefficient':1,'dt':.02,'steps':3}|options))
        cases=(
            (lambda:evolve(initial=(0,1j,0)),'reales'),(lambda:evolve(initial=(0,np.nan,0)),'finitos'),
            (lambda:evolve(coefficient=0),'positivo'),(lambda:evolve(equation='difusión'),'Dirichlet o Neumann'),
            (lambda:evolve(steps=0),'pasos'),(lambda:evolve(record_every=4),'registro'),
            (lambda:evolve(initial=(0,1)),'nodos'),(lambda:evolve(boundary='neumann',boundary_values=(1,0)),'flujo nulo'),
            (lambda:evolve(equation='wave',velocity=[0,0]),'velocidad por nodo'),
            (lambda:evolve(velocity=[0,0,0]),'sólo corresponde'),
            (lambda:evolve(initial=np.zeros(2001),steps=1000,dt=1e-8),'millones'),
            (lambda:solve_poisson(np.zeros((3,3)),np.zeros((4,4)),width=1,height=1),'mismo tamaño'),
            (lambda:solve_poisson(np.zeros((3,3)),np.zeros((3,3)),width=1e-165,height=1e-165),'rango'),
        )
        for job,pattern in cases:
            with self.subTest(pattern=pattern),self.assertRaisesRegex((ValueError,ResourceLimitError),pattern):job()
        wave=evolve(equation='wave',initial=(1,1,1),velocity=(2,2,2),boundary='neumann')
        assert_allclose(wave.values, np.repeat((1+2*wave.time)[:,None],3,axis=1),atol=1e-14)

    def test_ode_profile_rejects_unrepresentable_steps_and_invalid_solver_interpretations(self):
        from signallab_pc.ode_numerical import OdeEvent,integrate_ode

        rhs=lambda t,y:y
        for job,pattern in (
            (lambda:OdeEvent(rhs,direction=2),'evento requiere'),
            (lambda:integrate_ode(None,(0,1),[1]),'función derivada'),
            (lambda:integrate_ode(rhs,(1,1),[1]),'extremos finitos'),
            (lambda:integrate_ode(rhs,(0,1),[1],method='adams'),'desconocido'),
            (lambda:integrate_ode(rhs,(0,1),[1],complex_state='sí'),'booleanos'),
            (lambda:integrate_ode(rhs,(0,1),[1],max_steps=0),'pasos'),
            (lambda:integrate_ode(rhs,(0,1),[1],max_evaluations=0),'evaluaciones'),
            (lambda:integrate_ode(rhs,(0,1),[]),'estados iniciales'),
            (lambda:integrate_ode(rhs,(0,1),[1],method='rk4',steps=0),'pasos fijos'),
            (lambda:integrate_ode(rhs,(0,1),[1],method='rk4',steps=10,max_step=.1),'adaptativos'),
            (lambda:integrate_ode(rhs,(0,1),[1],steps=10),'paso fijo'),
            (lambda:integrate_ode(rhs,(0,1),[1],rtol=0),'rtol'),
            (lambda:integrate_ode(rhs,(0,1),[1j],method='radau',complex_state=True),'Radau'),
            (lambda:integrate_ode(rhs,(0,1),[1],max_step=0),'paso máximo'),
            (lambda:integrate_ode(rhs,(0,1),[1],event=rhs),'OdeEvent'),
            (lambda:integrate_ode(rhs,(0,1),[1],event=OdeEvent(lambda t,y:y)),'escalar real'),
            (lambda:integrate_ode(lambda t,y:[1,2],(0,1),[1]),'un valor por ecuación'),
            (lambda:integrate_ode(rhs,(1,np.nextafter(1.,2.)),[1],method='euler',steps=4),'resolución temporal'),
        ):
            with self.subTest(pattern=pattern),self.assertRaisesRegex((ValueError,TypeError),pattern):job()
        real=integrate_ode(lambda t,y:[1+0j],(0,1),[0j],method='heun',steps=4)
        assert_allclose(real.states[:,0],real.time,atol=0)

    def test_ode_initial_events_and_nonterminal_crossings_respect_the_time_axis(self):
        from signallab_pc.ode_numerical import OdeEvent,integrate_ode

        rhs=lambda t,y:[1.]
        for direction in (0,1):
            for terminal in (True,False):
                with self.subTest(direction=direction,terminal=terminal):
                    trajectory=integrate_ode(rhs,(0,1),[0],event=OdeEvent(lambda t,y:y[0],direction,terminal),max_step=.05)
                    self.assertEqual(trajectory.event_times,(0.,))
                    self.assertEqual(trajectory.reason,'event' if terminal else 'end')
                    self.assertAlmostEqual(trajectory.time[-1],0. if terminal else 1.)
        crossing=integrate_ode(rhs,(0,1),[0],event=OdeEvent(lambda t,y:y[0]-.75,1,False),max_step=.1)
        self.assertEqual(crossing.reason,'end')
        assert_allclose(crossing.event_times,[.75],atol=1e-14)
