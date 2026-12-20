"""Cross the symbolic dispatch boundary with user inputs and independent oracles."""
from unittest import TestCase

import numpy as np
import sympy as sp
from numpy.testing import assert_allclose

from signallab_pc.cas_engine import calculate, restore
from signallab_pc.cas_import import import_result
from signallab_pc.cas_transfer import payload
from signallab_pc.symbolic import S, execute


class TransferDomain(TestCase):
    def test_scientific_literals_are_scaled_before_binary_conversion(self):
        from signallab_pc.signal_notation import read
        from signallab_pc.scalar_expression import constant_value
        from signallab_pc.resources import ResourceLimitError
        from signallab_pc.symbolic import parse

        for exponent in ('400','-400'):
            literal = '1e'+exponent
            expected = sp.Integer(10)**int(exponent)
            self.assertEqual(parse(literal),expected)
            self.assertEqual(read(literal),expected)
            with self.assertRaisesRegex(ValueError,'rango'):
                constant_value(literal)
            request = dict(operation='system_analysis',domain='analog',b=[literal],a=[literal,literal])
            model = execute(request)
            self.assertEqual(model['numeric_b'], [[1.,0.]])
            self.assertEqual(model['numeric_a'], [[1.,0.],[1.,0.]])
            unscaled = execute(dict(request,a=[1]))
            self.assertNotIn('numeric_b', unscaled)
            self.assertIn('rango',unscaled['numeric_notice'])
        for reader in (parse,read):
            with self.assertRaises(ResourceLimitError):
                reader('1e-1000000000000000000')

    def test_cancellation_guard_reaches_the_worksheet(self):
        for request in (
            dict(operation='system_formula',domain='analog',expression='a/a/(s+1)'),
            dict(operation='system_formula',domain='analog',expression='a*(s+2)/((a*s+2*a)*(s+1))'),
            dict(operation='system_analysis',domain='analog',b=['a/a'],a=[1,1]),
        ):
            with self.subTest(request=request):
                result = execute(request)
                self.assertEqual(result['parameters'], ['a'])
                self.assertNotIn('numeric_b', result)
                self.assertEqual(restore(result['cas_domain_condition']), sp.Ne(sp.Symbol('a'), 0))
                record = payload(dict(request=request, result=result))
                state = import_result(dict(payload=record,cell=1))['state']
                with self.assertRaisesRegex(ValueError, 'fuera del dominio'):
                    calculate(dict(source='subst(r1,a,0)', cell=2, state=state))
                valid = calculate(dict(source='subst(r1,a,2)', cell=2, state=state))
                self.assertEqual(restore(valid['state']['results']['2']), 1/(1+S))

    def test_parameter_values_may_reduce_order_but_not_erase_denominator(self):
        result = execute(dict(operation='system_formula',domain='analog',expression='(a*s+b)/(a*s+b)'))
        a,b = sp.symbols('a b')
        guard = restore(result['cas_domain_condition'])
        for x,y in [(0,0),(1,0),(0,2),(1,2)]:
            self.assertEqual(bool(guard.subs({a:x,b:y})), bool(x or y))
        result = execute(dict(operation='system_formula',domain='digital',expression='(z-1)/(z-1)'))
        self.assertNotIn('cas_domain_condition', result)
        self.assertEqual(result['numeric_b'], [[1.,0.]])

    def test_combined_restrictions_and_nonrational_models(self):
        result = execute(dict(operation='system_analysis',domain='digital',b=['1/a'],a=['b',1]))
        a,b = sp.symbols('a b')
        self.assertEqual(restore(result['cas_domain_condition']),sp.And(sp.Ne(a,0),sp.Ne(b,0)))
        for operation,expr in [('system_formula','a/a*exp(-s)'),('system_frequency_expression','1/a*cos(w)')]:
            result = execute(dict(operation=operation,domain='analog',expression=expr))
            self.assertEqual(restore(result['cas_domain_condition']),sp.Ne(a,0))
            self.assertEqual(result['parameters'],['a'])

    def test_reducing_digital_order_can_produce_a_valid_advance(self):
        request = dict(operation='system_formula',domain='digital',expression='z/(a*z+1)')
        result = execute(request)
        self.assertNotIn('cas_domain_condition', result)
        record = payload(dict(request=request, result=result))
        state = import_result(dict(payload=record,cell=1))['state']
        value = calculate(dict(source='subst(r1,a,0)',cell=2,state=state))
        self.assertEqual(str(restore(value['state']['results']['2'])), 'z')
        concrete = execute(dict(request,expression='z/(0*z+1)'))
        self.assertEqual(concrete['advance'],1)
        # An explicit normalized recurrence has a different requirement.
        explicit = execute(dict(operation='system_analysis',domain='digital',b=[1],a=['a',1]))
        self.assertEqual(restore(explicit['cas_domain_condition']),sp.Ne(sp.Symbol('a'),0))
        conditional = execute(dict(request,expression='z/(a*z+b)'))
        guard = restore(conditional['cas_domain_condition'])
        a,b = sp.symbols('a b')
        self.assertEqual(guard.subs({a:0,b:1}),sp.true)
        self.assertEqual(guard.subs({a:0,b:0}),sp.false)

    def test_reject_invalid_axes_conditions_and_nonfinite_models(self):
        for operation,expr in [
            ('system_formula','1/(s+1)+z-z'), ('system_formula','s>0'),
            ('system_formula','Dirac(s)'), ('system_formula','1/0'),
            ('system_frequency_expression','w<1'), ('system_frequency_expression','Dirac(w)'),
            ('system_frequency_expression','z+1'), ('system_frequency_expression','oo'),
        ]:
            with self.subTest(expression=expr),self.assertRaises(ValueError):
                execute(dict(operation=operation,domain='analog',expression=expr))
        for operation in ('system_formula','system_analysis','system_frequency_expression'):
            with self.assertRaisesRegex(ValueError,'Dominio'):
                execute(dict(operation=operation,domain='continuous',expression='1'))
        for b,a in [([], [1]),([1],[]),([1],[0,0]),([1],[0,1])]:
            with self.assertRaises(ValueError):
                execute(dict(operation='system_analysis',domain='digital',b=b,a=a))


class SamplingDispatch(TestCase):
    def test_conditional_grid_keeps_mask_and_complex_values(self):
        base = dict(operation='expression_grid',expression='1+i*w',variable='w',start=-2,stop=2,count=5)
        condition = 'not (w==0) and ((w<0) | (w>=2))'
        grid = execute(dict(base,condition=condition,allow_undefined=True))
        self.assertEqual(grid['samples'], [[1,-2],[1,-1],None,None,[1,2]])
        self.assertEqual(grid['undefined_count'],2)
        with self.assertRaisesRegex(ValueError,'condiciones'):
            execute(dict(base,condition=condition))
        for change in (dict(expression='w>0'),dict(condition='w'),dict(expression='a*w'),
                       dict(count=1),dict(start=-1e308,stop=1e308),
                       dict(start=1e16,stop=1e16+2),dict(variable='z')):
            with self.subTest(change=change),self.assertRaises(ValueError):
                execute({**base,**change})

    def test_transform_axis_and_support_mistakes_are_reported(self):
        for lower,upper in [('-1/2','oo'),('-oo','pi'),('1','0')]:
            with self.assertRaisesRegex(ValueError,'límite'):
                execute(dict(operation='dtft_expression',lower=lower,upper=upper,expression='1'))
        for operation,expression in [('dtft_expression','sin(t)'),('fourier_angular','w+1'),
                                     ('inverse_fourier_angular','t+1'),('laplace','1/s'),
                                     ('inverse_laplace','sin(t)')]:
            with self.subTest(operation=operation),self.assertRaises(ValueError):
                execute(dict(operation=operation,expression=expression))

    def test_numerical_recurrence_matches_geometric_sum_with_history(self):
        result = execute(dict(operation='difference_equation_numerical',coefficients=[1,'-1/2'],
                              expression='1',start=-3,count=12,rest=False,initial=[4]))
        self.assertEqual(result['origin'],-3)
        assert_allclose(np.array(result['numeric_samples'])[:,0], 2+2*.5**np.arange(1,13))

    def test_causal_convolution_integrates_the_overlap(self):
        request = dict(operation='convolution_numerical',integral='continuous_convolution',
                       causal=True,left='1',right='t',plot_window=(-1,2))
        result = execute(request)
        t = np.linspace(-1,2,301)
        assert_allclose(np.array(result['samples'])[:,0], np.maximum(t,0)**2/2, atol=1e-13)
        with self.assertRaisesRegex(ValueError,'correlación'):
            execute(dict(request,integral='unrecognized'))
