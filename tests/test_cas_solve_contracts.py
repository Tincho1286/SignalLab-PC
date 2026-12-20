"""Worksheet solutions must survive encoding with their shape and domain."""
from copy import deepcopy
from unittest import TestCase

import sympy as sp

from signallab_pc.cas_engine import calculate,empty_state,restore


class WorksheetEquations(TestCase):
    def setUp(self):
        self.state=empty_state()

    def evaluate(self,source):
        cell=len(self.state['results'])+1
        self.state=calculate(dict(source=source,state=self.state,cell=cell))['state']
        return restore(self.state['results'][str(cell)])

    def test_multiple_restrictions_and_open_boundaries(self):
        self.assertEqual(self.evaluate('solve_real(0<=x<2,x)'),sp.Interval.Ropen(0,2))
        self.assertEqual(self.evaluate('solve_real([x>=0,x<2],x)'),sp.Interval.Ropen(0,2))
        self.assertEqual(self.evaluate('solve_real((x<0) | (x>=2),x)'),sp.S.Reals-sp.Interval.Ropen(0,2))
        self.assertEqual(self.evaluate('solve_real([x>1,x<1],x)'),sp.EmptySet)
        self.assertEqual(self.evaluate('solve_real([-3<x<2,x^2=4],x)'),sp.FiniteSet(-2))
        self.assertEqual(self.evaluate('solve_real([x/x=1,-1<=x<=1],x)'),sp.Interval(-1,1)-sp.FiniteSet(0))
        self.evaluate('assume(n,integer)')
        self.assertEqual(self.evaluate('solve_real(-2<n<=1,n)'),sp.Range(-1,2))

    def test_single_unknown_intersection_and_coordinate_order(self):
        self.assertEqual(self.evaluate('solve([x^2-1,x-1],x)'),sp.FiniteSet(1))
        self.assertEqual(self.evaluate('linsolve([x=1,x=2],x)'),sp.EmptySet)
        self.assertEqual(self.evaluate('solve([x^2=1,y=x],[x,y])'),
                         sp.FiniteSet(sp.Tuple(-1,-1),sp.Tuple(1,1)))
        x,y=sp.symbols('x y')
        for fn in ('solve','linsolve'):
            self.assertEqual(self.evaluate(fn+'(x+y=1,[x,y])'),sp.FiniteSet(sp.Tuple(1-y,y)))
            self.assertEqual(self.evaluate(fn+'([x=x,y=y],[x,y])'),sp.FiniteSet(sp.Tuple(x,y)))
            self.assertEqual(self.evaluate(fn+'([x+y=3,x-y=1],[y,x])'),sp.FiniteSet(sp.Tuple(1,2)))
            self.assertEqual(self.evaluate(fn+'([x=1,x=2],[x,y])'),sp.EmptySet)

    def test_matrices_and_recovery_after_invalid_requests(self):
        target=sp.FiniteSet(sp.Tuple(2,1))
        self.assertEqual(self.evaluate('linsolve(matrix([[1,1,3],[1,-1,1]]),[x,y])'),target)
        before=deepcopy(self.state)
        for bad in ('solve()','solve(x)','solve(x,[])','solve([],[x])','solve([],x)',
                    'solve([x=1],[x,x])','solve([x=1],[x,2])','solve(x,x+1)',
                    'solve_real(x=2,[x])','solve([x>1,y=2],[x,y])','solve(x>1,x)',
                    'solve(0<x<1,x)','linsolve([x^2=1,y=2],[x,y])',
                    'linsolve(matrix([[1,1,3]]),[x])','linsolve(matrix([[x,1,3]]),[x,y])',
                    'linsolve([matrix([[1,1]]),matrix([[3],[1]])],[x,y])'):
            with self.subTest(source=bad),self.assertRaises(ValueError):
                self.evaluate(bad)
            self.assertEqual(self.state,before)
        self.assertEqual(self.evaluate('ans'),target)
        self.assertEqual(self.evaluate('linsolve([matrix([[1,1],[1,-1]]),matrix([[3],[1]])],[x,y])'),target)
