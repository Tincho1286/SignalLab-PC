"""Numerical roots must survive changes of units and respect the original domain."""
from copy import deepcopy
from math import pi, sqrt
from unittest import TestCase

import sympy as sp

from signallab_pc.cas_engine import calculate, empty_state, restore


class LocalRootChecks(TestCase):
    def setUp(self):
        self.state = empty_state()

    def evaluate(self, source):
        cell = len(self.state['results']) + 1
        row = calculate(dict(state=self.state, source=source, cell=cell))
        self.state = row['state']
        return restore(self.state['results'][str(cell)])

    def test_no_finite_real_root_even_with_small_absolute_residual(self):
        self.evaluate('a:=7')
        before = deepcopy(self.state)
        for expr, seed in [('1/x','1e8'), ('exp(-x)','45'), ('1e-30*(x^2+1)','1'),
                           ('1/(1+x^2)','1e6'), ('1e-60*cosh(x)','2'), ('exp(-x)','1e25'),
                           ('exp(-1e30*x)','1'), ('2^(-x)','300')]:
            with self.subTest(expr=expr), self.assertRaisesRegex(ValueError,'raíz|búsqueda'):
                self.evaluate(f'nsolve({expr},x,{seed})')
            self.assertEqual(self.state,before)
        self.assertEqual(self.evaluate('a+ans'),14)

    def test_equation_units_and_multiplicity(self):
        for expr, seed, expected in [('(x-1)^4','0',1), ('(x^2-2)^3','1',sqrt(2)),
                                     ('1e-80*(x^2-2)','1',sqrt(2)),
                                     ('1e80*sin(x)','3',pi), ('x^2-1e-60','1e-29',1e-30),
                                     ('1/x=2','1/3',0.5), ('(x-1)*exp(-1e30*x)','5',1)]:
            with self.subTest(expr=expr):
                result = self.evaluate(f'nsolve({expr},x,{seed})')
                self.assertAlmostEqual(float(result)/expected,1,places=14)
        self.assertEqual(complex(self.evaluate('nsolve(x^2+1,x,i*pi/4)')),1j)

    def test_independent_row_scaling_and_variable_order(self):
        for first, second in [('1e-34','1e42'),('1e60','1e-50'),('1','1')]:
            result = self.evaluate(f'nsolve([{first}*(x^2+y^2-5),{second}*(x-y-1)],[y,x],[1,1])')
            y,x = map(float,result)
            self.assertAlmostEqual(x*x+y*y,5)
            self.assertAlmostEqual(x-y,1)
            self.assertEqual((x,y),(2,1))

    def test_removed_poles_are_not_valid_irrational_roots(self):
        self.evaluate('f(x):=(x^2-2)^2/(x^2-2)')
        for expression in ('f(x)','(x^2-2)^2/(x^2-2)','(x^2-2)^2/(x^2-2)*(x-3)'):
            with self.subTest(expression=expression),self.assertRaisesRegex(ValueError,'dominio'):
                self.evaluate(f'nsolve({expression},x,1.4)')
        self.assertAlmostEqual(float(self.evaluate('nsolve(f(x)*(x-3),x,3.1)')),3)

    def test_malformed_systems_rejected_before_iteration(self):
        for source in ('nsolve([],[],[])','nsolve(x>1,x,2)','nsolve(x+y,1)',
                       'nsolve([x,y],[x,x],[1,2])','nsolve(x^2-1,y,1)','nsolve([x,y],[1,2])'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.evaluate(source)

    def test_simplification_keeps_phase_and_remainder_exclusions(self):
        for formula in ('arg(x)','atan2(x,y)','mod(1,x)','1%x'):
            with self.subTest(formula=formula):
                self.evaluate(f'f(x,y):=({formula})-({formula})')
                self.assertEqual(self.evaluate('f(1,0)'),sp.S.Zero)
                with self.assertRaisesRegex(ValueError,'dominio'):
                    self.evaluate('f(0,0)')
        self.evaluate('g(x,y):=atan2(x,y)-atan2(x,y)')
        self.assertEqual(self.evaluate('g(0,1)'),sp.S.Zero)
