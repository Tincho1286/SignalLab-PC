import math
from threading import Event
import unittest

import numpy as np
from numpy.testing import assert_allclose

from signallab_pc.execution import ExecutionContext
from signallab_pc.jobs import OperationCancelled
from signallab_pc.numerical_application import NumericalRequest, run_numerical, store_numerical
from signallab_pc.numerical_pde import evolve_field,solve_poisson
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError


class NumericalPDESolvers(unittest.TestCase):
    def test_wave_rejects_distinct_nodes_that_round_to_the_same_coordinate(self):
        with self.assertRaisesRegex(ValueError, 'coordenadas de la malla'):
            evolve_field('wave', [0]*5, length=1.5e-323, coefficient=5e-324, dt=1., steps=2,
                         velocity=[0]*5)

    def test_field_request_reports_conserved_mass_and_wave_speed(self):
        settings = dict(length=1,nodes=5,coefficient=1,dt=.01,steps=3)
        heat = NumericalRequest('field','heat',('1+x',),tuple(dict(settings,boundary='neumann').items()))
        result = run_numerical(heat)
        assert_allclose(result.result.mass,1.5,atol=1e-13)
        self.assertIn('Cambio de la integral espacial',result.document['report'])
        wave = NumericalRequest('field','wave',('0','sin(pi*x)'),tuple(settings.items()))
        result = run_numerical(wave)
        assert_allclose(result.result.values[1],.01*np.sin(np.pi*result.result.space),atol=1e-14)
        self.assertEqual(result.result.time[-1],.03)
        with self.assertRaisesRegex(ValueError,'nodos'):
            run_numerical(NumericalRequest('field','heat',('0',),tuple(dict(settings,nodes=2).items())))

    def test_poisson_excessive_operator_and_source_scale(self):
        for width,source,boundary in ((2e-154,0,0),(1e-80,0,1e200),(1e154,1e100,0)):
            with self.subTest(width=width), np.errstate(all='ignore'), self.assertRaises(FloatingPointError):
                solve_poisson(np.full((3,3),source),np.full((3,3),boundary),width=width,height=width)
        with self.assertRaisesRegex(FloatingPointError,'evolución'):
            evolve_field('wave',[0,1e308,0],length=1,coefficient=1,dt=.5,steps=2,velocity=[0,0,0])
        with np.errstate(over='ignore'), self.assertRaisesRegex(FloatingPointError,'masa'):
            evolve_field('heat',[1e308]*3,length=10,coefficient=1,dt=.1,steps=1,boundary='neumann')

    def test_heat_dirichlet_converges_with_spatial_refinement(self):
        errors = []
        for n in (16,32,64):
            mesh = np.linspace(0,1,n+1)
            dt = .25/n**2
            steps = n**2//4
            run = evolve_field('heat',np.sin(np.pi*mesh),length=1,coefficient=1,dt=dt,steps=steps,
                               record_every=steps)
            exact = np.sin(np.pi*mesh)*np.exp(-np.pi**2*run.time[-1])
            errors.append(float(np.max(abs(run.values[-1]-exact))))
            self.assertEqual(run.values[-1,0],0)
            self.assertEqual(run.values[-1,-1],0)
        for coarse,fine in zip(errors,errors[1:]):
            self.assertAlmostEqual(math.log2(coarse/fine),2,delta=.2)

    def test_insulated_heat_conserves_mass_and_constant_equilibrium(self):
        x = np.linspace(0,2,65)
        field = 2+np.cos(np.pi*x/2)
        run = evolve_field('heat',field,length=2,coefficient=.4,dt=.0005,steps=40,
                           boundary='neumann',record_every=7)
        assert_allclose(run.mass,4,rtol=1e-10,atol=1e-12)
        self.assertEqual(len(run.time),7)
        self.assertAlmostEqual(run.time[-1],.02)
        stable = evolve_field('heat',[2]*5,length=1,coefficient=1,dt=1/32,steps=2,boundary='neumann')
        assert_allclose(stable.values,2,rtol=1e-10,atol=1e-12)

    def test_wave_initial_velocity_and_second_order(self):
        errors = []
        for n in (16,32,64):
            x = np.linspace(0,1,n+1)
            run = evolve_field('wave',np.sin(np.pi*x),velocity=np.sin(np.pi*x),
                               length=1,coefficient=1.5,dt=.4/n,steps=n,record_every=n)
            omega = 1.5*np.pi
            exact = np.sin(np.pi*x)*(np.cos(omega*.4)+np.sin(omega*.4)/omega)
            errors.append(float(np.max(abs(run.values[-1]-exact))))
        for coarse,fine in zip(errors,errors[1:]):
            self.assertAlmostEqual(math.log2(coarse/fine),2,delta=.2)

    def test_poisson_request_evaluates_the_source_and_preserves_the_rectangular_grid(self):
        # The five-point Laplacian is exact on this quadratic, even with unequal steps.
        request = NumericalRequest('field', 'poisson', ('4', 'x^2+y^2'),
                                   (('width',2), ('height',1), ('nodes',9), ('nodes_y',6)))
        run = run_numerical(NumericalRequest.from_document(request.document()))
        x, y = np.meshgrid(np.linspace(0,2,9), np.linspace(0,1,6))
        assert_allclose(run.result.values, x*x+y*y, atol=2e-13, rtol=0)
        self.assertIn('9 × 6',run.document['report'])
        project = Project()
        key = store_numerical(project,run)
        saved = Project.from_document(project.document()).get(key)
        self.assertEqual(saved['request'],request.document())
        self.assertEqual(saved['result'],run.document['result'])

    def test_field_requests_reject_incomplete_domains_and_initial_conditions(self):
        rectangle = dict(width=2,height=1,nodes=9,nodes_y=6)
        for method, expressions, settings, message in (
                ('poisson',('4',),rectangle,'fórmulas'),
                ('laplace',('x+y',),dict(rectangle,nodes_y=2),'nodos'),
                ('laplace',('x+y',),dict(rectangle,width=0),'dimensiones'),
                ('laplace',('x+y',),dict(rectangle,width=[2]),'dimensiones'),
                ('laplace',('x+y',),dict(nodes=5,nodes_y=4,height=1),'ancho'),
                ('wave',('x','0'),dict(length=1,nodes=9,dt=.01),'coeficiente')):
            with self.subTest(method=method,settings=settings), self.assertRaisesRegex(ValueError,message):
                run_numerical(NumericalRequest('field',method,expressions,tuple(settings.items())))

    def test_poisson_rectangular_orientation_and_measured_convergence(self):
        errors = []
        for divisions in (12,24,48):
            x = np.linspace(0,2,divisions+1)
            y = np.linspace(0,1,divisions//2+1)
            X,Y = np.meshgrid(x,y)
            mode = np.sin(np.pi*X/2)*np.sin(np.pi*Y)
            boundary = X+2*Y
            result = solve_poisson(-(np.pi**2/4+np.pi**2)*mode,boundary,width=2,height=1)
            exact = boundary+mode
            errors.append(float(np.max(abs(result.values-exact))))
            self.assertEqual(result.values.shape,(len(y),len(x)))
            assert_allclose(result.values[[0,-1]],boundary[[0,-1]])
            assert_allclose(result.values[:,[0,-1]],boundary[:,[0,-1]])
            self.assertLess(result.residual_relative,1e-10)
        for coarse,fine in zip(errors,errors[1:]):
            self.assertAlmostEqual(math.log2(coarse/fine),2,delta=.2)

    def test_laplace_linear_solution_and_invalid_explicit_conditions(self):
        x = np.linspace(0,2,9)
        y = np.linspace(0,1,5)
        X,Y = np.meshgrid(x,y)
        boundary = X+2*Y
        result = solve_poisson(np.zeros_like(boundary),boundary,width=2,height=1)
        assert_allclose(result.values,boundary,atol=1e-12)
        with self.assertRaisesRegex(ValueError,'estabilidad'):
            evolve_field('heat',[0,1,0],length=1,coefficient=1,dt=.2,steps=2)
        with self.assertRaisesRegex(ValueError,'estabilidad'):
            evolve_field('wave',[0,1,0],velocity=[0,0,0],length=1,coefficient=1,dt=.6,steps=2)
        with self.assertRaisesRegex(ValueError,'contorno'):
            evolve_field('heat',[1,1,0],length=1,coefficient=1,dt=.05,steps=2)

    def test_resource_and_cancellation_checkpoints(self):
        params = dict(length=1,coefficient=1,dt=.001,steps=200)
        with self.assertRaises(ResourceLimitError):
            evolve_field('heat',[0,1,0],**params,context=ExecutionContext(max_work_bytes=1))
        event = Event()
        context = ExecutionContext(cancel=event,progress=lambda value:event.set() if value>10 else None)
        with self.assertRaises(OperationCancelled):
            evolve_field('heat',[0,1,0],**params,context=context)


if __name__ == '__main__':
    unittest.main()
