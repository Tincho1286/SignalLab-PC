"""Exact coordinates and input boundaries shared by symbolic operations."""
import math
import unittest

import numpy as np
import sympy as sp

from signallab_pc.cas_engine import encode
from signallab_pc.symbolic import N, W, execute


def grid(source, **options):
    request=dict(operation='expression_grid',variable='w',expression=source,count=5,
                 start=-math.pi,stop=math.pi,start_exact='-pi',stop_exact='pi',allow_undefined=True)
    return execute({**request,**options})


class FrequencyGrid(unittest.TestCase):
    def test_actual_poles_are_not_giant_finite_lines(self):
        for source,missing in [('1/sin(w)',[0,2,4]),('tan(w)',[1,3]),('1/(w-pi)',[4])]:
            with self.subTest(source=source):
                result=grid(source)
                self.assertEqual([i for i,x in enumerate(result['samples']) if x is None],missing)
                self.assertEqual(result['undefined_count'],len(missing))
                self.assertLessEqual(max(abs(x[0]) for x in result['samples'] if x),1)
                with self.assertRaisesRegex(ValueError,'polo'):
                    grid(source,allow_undefined=False)

    def test_derivative_limit_and_explicit_point_take_priority(self):
        for source,index,expected in [('sin(w)/(w-pi)',4,-1),('cos(w)/(w-pi/2)',3,-1),
                                      ('where(Eq(w,pi),2,1/(w-pi))',4,2)]:
            for masked in (True,False):
                with self.subTest(source=source,masked=masked):
                    self.assertEqual(grid(source,allow_undefined=masked)['samples'][index],[expected,0])
        # Filtering an earlier point must not renumber the remaining grid.
        self.assertEqual(grid('cos(w)/(w-pi/2)',condition='w>0')['samples'][3],[-1,0])

    def test_distinct_nearby_frequency_is_finite(self):
        stop=np.nextafter(math.pi,math.inf)
        result=grid('1/(w-pi)',stop=stop,stop_exact=str(stop))
        exact=1/(sp.Rational(str(stop))-sp.pi)
        self.assertAlmostEqual(result['samples'][-1][0]/float(exact),1,places=14)
        self.assertEqual(result['undefined_count'],0)

    def test_fractional_grid_respects_band_edges_singletons_and_masks(self):
        window=dict(start=-1,stop=1,start_exact='-1',stop_exact='1',count=21)
        for guard,indices in [('abs(w)<=1/10',[9,10,11]),('abs(w)<1/10',[10]),
                              ('Eq(w,1/10)',[11]),('(w>-1/10)&(w<=1/10)',[10,11])]:
            with self.subTest(guard=guard):
                mask=grid('w',condition=guard,**window)
                self.assertEqual(np.flatnonzero(mask['valid']).tolist(),indices)
                for masked in (False,True):
                    band=grid(f'where({guard},42,0)',allow_undefined=masked,**window)
                    self.assertEqual([i for i,x in enumerate(band['samples']) if x==[42,0]],indices)
        pole=grid('1/(w-1/10)',**window)
        self.assertIsNone(pole['samples'][11])
        nearby=grid('1/(w-0.10000000000000001)',**window)
        self.assertEqual(nearby['samples'][11],[-1e17,0])

    def test_time_grid_uses_its_own_coordinate_for_shifted_zero(self):
        window=dict(variable='t',start=-1,stop=1,start_exact='-1',stop_exact='1',count=21)
        for masked in (True,False):
            result=grid('sin(3*(t-1/10))/(t-1/10)',allow_undefined=masked,**window)
            self.assertEqual(result['samples'][11],[3,0])

    def test_inactive_division_does_not_destroy_valid_samples(self):
        result=grid('where(w<0,3,1/0)')
        self.assertEqual(result['valid'],[True,True,False,False,False])
        self.assertEqual(result['samples'][:2],[[3,0],[3,0]])
        self.assertEqual(grid('where(w<4,3,1/0)',allow_undefined=False)['samples'],[[3,0]]*5)

    def test_grid_rejects_invalid_axes_and_pending_math(self):
        for options,message in [
            (dict(variable='n'),'variable'),(dict(count=1),'rejilla'),
            (dict(start=1,stop=1),'rejilla'),(dict(start=-1e308,stop=1e308),'amplitud'),
            (dict(start=1e16,stop=1e16+2),'precisión'),(dict(stop_exact='pi/2'),'límites'),
            (dict(condition='w>0',allow_undefined=False),'condiciones'),
            (dict(expression='w+a'),'parámetros'),(dict(encoded=encode(sp.Sum(W**N,(N,0,sp.oo)))),'pendiente'),
            (dict(expression='PVCot(w,pi)',allow_distribution=True,allow_undefined=False),'valor principal'),
            (dict(expression='PVCot(w)'),'argumentos'),
        ]:
            with self.subTest(options=options),self.assertRaisesRegex(ValueError,message):
                grid('cos(w)',**options)

    def test_logical_union_preserves_eligible_endpoints(self):
        result=grid('w',condition='(w<=-pi/2) | (w>=pi/2)')
        self.assertEqual(result['valid'],[True,True,False,True,True])


class TransformInputs(unittest.TestCase):
    def test_constant_zero_denominators_are_not_valid_transforms(self):
        for operation in ('system_frequency_expression','dtft_expression','z_expression',
                          'z_inverse_expression','laplace','inverse_laplace','fourier_angular'):
            for source in ('1/0','0/0','1/(cos(0)-1)','1/(a-a)'):
                with self.subTest(operation=operation,source=source),self.assertRaisesRegex(ValueError,'denominador'):
                    execute(dict(operation=operation,expression=source,domain='digital',lower='0',upper='3'))

    def test_comparisons_require_a_piecewise_signal(self):
        for op,axis in [('dtft_expression','n'),('z_expression','n'),('z_inverse_expression','z'),
                        ('inverse_dtft_expression','w'),('fourier_angular','t'),
                        ('inverse_fourier_angular','w'),('laplace','t'),('inverse_laplace','s')]:
            for formula in (axis+'<2','('+axis+',2)'):
                with self.subTest(op=op,formula=formula),self.assertRaisesRegex(ValueError,'escalar'):
                    execute(dict(operation=op,expression=formula,lower='0',upper='2'))

    def test_discrete_bounds_are_inclusive_and_ordered(self):
        for lower,upper in [('1/2','2'),('0','1/2'),('2','1'),('oo','oo'),('-oo','-oo')]:
            with self.subTest(lower=lower,upper=upper),self.assertRaisesRegex(ValueError,'límite'):
                execute(dict(operation='dtft_expression',expression='1',lower=lower,upper=upper))
        for origin,samples in [('1/2',[[1,0]]),('0',[])]:
            with self.assertRaises(ValueError):
                execute(dict(operation='z_finite',origin=origin,samples=samples))
        result=execute(dict(operation='z_finite',origin='-2',samples=[[0,0],[0,0]]))
        self.assertEqual(result['result'],'0')
        self.assertTrue(result['infinity_included'])

    def test_mixed_axes_are_not_amplitudes(self):
        for op,source in [('fourier_angular','n'),('fourier_angular','w'),('inverse_fourier_angular','t'),
                          ('inverse_fourier_angular','1/(s+1)'),('dtft_expression','cos(t)'),
                          ('laplace','z'),('inverse_laplace','t')]:
            with self.subTest(op=op,source=source),self.assertRaises(ValueError):
                execute(dict(operation=op,expression=source,lower='0',upper='3'))

    def test_system_input_mode_and_coefficient_errors_are_specific(self):
        from signallab_pc.realization_graph import RealizationGraph,Wire
        graph=RealizationGraph('analog',RealizationGraph.empty('analog').blocks,(Wire(1,2),))
        with self.assertRaisesRegex(ValueError,'dominio'):
            execute(dict(operation='system_realization',domain='digital',diagram=graph.to_document()))
        for operation in ('system_analysis','system_formula','system_frequency_expression'):
            with self.subTest(operation=operation),self.assertRaisesRegex(ValueError,'Dominio'):
                execute(dict(operation=operation,domain='unknown',expression='1'))
        for b,a,message in [([],['1'],'numerador'),(['1'],['0','0'],'denominador'),
                            (['1'],['0','1'],'a0'),(['w'],['1'],'constante')]:
            with self.subTest(b=b,a=a),self.assertRaisesRegex(ValueError,message):
                execute(dict(operation='system_analysis',domain='digital',b=b,a=a))
        for operation,expressions in [
            ('system_formula',['s+1','Dirac(z)','1/0']),
            ('system_frequency_expression',['z','Dirac(w)','oo']),
        ]:
            for source in expressions:
                with self.subTest(operation=operation,source=source),self.assertRaises(ValueError):
                    execute(dict(operation=operation,domain='digital',expression=source))
