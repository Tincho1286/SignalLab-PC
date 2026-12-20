"""Worksheet solutions must survive encoding with their shape and domain."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import sympy as sp

from signallab_pc.cas_engine import calculate,empty_state,restore
from signallab_pc.jobs import OperationCancelled


class WorksheetEquations(TestCase):
    def setUp(self):
        self.state=empty_state()

    def evaluate(self,source):
        cell=len(self.state['results'])+1
        self.last=calculate(dict(source=source,state=self.state,cell=cell))
        self.state=self.last['state']
        return restore(self.state['results'][str(cell)])

    def test_linear_parameter_cases_remain_reusable_after_storage(self):
        for command,domain in [('solve',sp.S.Complexes),('linsolve',sp.S.Complexes),
                               ('solve_real',sp.S.Reals),('solve_in',sp.Interval(-2,2))]:
            with self.subTest(command=command):
                self.state=empty_state()
                self.evaluate(command+'(a*x=b,x'+(',-2,2' if command=='solve_in' else '')+')')
                self.assertEqual(self.last['result_status'],'conditioned')
                self.assertEqual(self.evaluate('subst(r1,{a:0,b:0})'),domain)
                self.assertEqual(self.evaluate('subst(r1,{a:0,b:2})'),sp.EmptySet)
                self.assertEqual(self.evaluate('subst(r1,{a:3,b:-6})'),sp.FiniteSet(-2))
                expected=sp.EmptySet if command=='solve_in' else sp.FiniteSet(3)
                self.assertEqual(self.evaluate('subst(r1,{a:2,b:6})'),expected)

    def test_constant_constraints_and_cancelled_denominators(self):
        self.evaluate('solve_real(a=0,x)')
        self.assertEqual(self.evaluate('subst(r1,a,0)'),sp.S.Reals)
        self.assertEqual(self.evaluate('subst(r1,a,3)'),sp.EmptySet)
        self.evaluate('solve([a*x=0,x=1],x)')
        self.assertEqual(self.evaluate('subst(r4,a,0)'),sp.FiniteSet(1))
        self.assertEqual(self.evaluate('subst(r4,a,3)'),sp.EmptySet)
        self.evaluate('solve((a*x-a)/(a-1)=0,x)')
        self.assertEqual(self.evaluate('subst(r7,a,1)'),sp.EmptySet)
        self.assertEqual(self.evaluate('subst(r7,a,0)'),sp.S.Complexes)
        self.assertEqual(self.evaluate('subst(r7,a,2)'),sp.FiniteSet(1))
        self.evaluate('solve_in(cos(t)=t,t,0,1)')
        self.assertEqual(self.last['result_status'],'pending')

    def test_degree_loss_does_not_substitute_zero_into_a_discarded_root(self):
        self.evaluate('solve(a*x^2+b*x+1=0,x)')
        self.assertEqual(self.evaluate('subst(r1,{a:0,b:0})'),sp.EmptySet)
        self.assertEqual(self.evaluate('subst(r1,{a:0,b:2})'),sp.FiniteSet(-sp.S.Half))
        self.assertEqual(self.evaluate('subst(r1,{a:1,b:2})'),sp.FiniteSet(-1))
        self.evaluate('solve_real(a*x^2=b,x)')
        self.assertEqual(self.evaluate('subst(r5,{a:0,b:0})'),sp.S.Reals)
        self.assertEqual(self.evaluate('subst(r5,{a:1,b:-1})'),sp.EmptySet)
        self.evaluate('solve_in(a*(x^2-1)=0,x,-2,0)')
        self.assertEqual(self.evaluate('subst(r8,a,0)'),sp.Interval(-2,0))
        self.assertEqual(self.evaluate('subst(r8,a,1)'),sp.FiniteSet(-1))

    def test_rank_drop_preserves_free_coordinates_and_inconsistency(self):
        y=sp.Symbol('y')
        for source in ('solve([x+y=1,x+a*y=b],[x,y])',
                       'linsolve(matrix([[1,1,1],[1,a,b]]),[x,y])',
                       'linsolve([matrix([[1,1],[1,a]]),matrix([[1],[b]])],[x,y])'):
            with self.subTest(source=source):
                self.state=empty_state()
                self.evaluate(source)
                self.assertEqual(self.evaluate('subst(r1,{a:1,b:1})'),sp.FiniteSet(sp.Tuple(1-y,y)))
                self.assertEqual(self.evaluate('subst(r1,{a:1,b:2})'),sp.EmptySet)
                self.assertEqual(self.evaluate('subst(r1,{a:2,b:4})'),sp.FiniteSet(sp.Tuple(-2,3)))

    def test_cancel_during_pivot_preserves_previous_cell(self):
        self.evaluate('2+3')
        before=deepcopy(self.state)
        with patch('signallab_pc.cas_linear_cases.checkpoint',side_effect=[None,OperationCancelled]):
            with self.assertRaises(OperationCancelled):
                self.evaluate('linsolve([x+y=1,x+a*y=b],[x,y])')
        self.assertEqual(self.state,before)
        self.assertEqual(self.evaluate('ans'),5)

    def test_parameter_grid_against_determinants_and_substitution(self):
        from itertools import product
        from signallab_pc.cas_domains import substitute
        a,b=sp.symbols('a b')
        families=(
            ([[a,1],[b,a]],[b,1]), ([[a,0],[0,b]],[a,b]),
            ([[a,b],[b,a]],[1,1]), ([[a,b],[2*a,2*b]],[a,b]),
            ([[0,a],[a,b]],[b,0]))
        for matrix, rhs in families:
            source=f'linsolve([matrix({matrix}),matrix({[[v] for v in rhs]})],[x,y])'
            cases=self.evaluate(source)
            for u,v in product(range(-2,3),repeat=2):
                with self.subTest(source=source,a=u,b=v):
                    result=substitute(cases,[(a,sp.Integer(u)),(b,sp.Integer(v))])
                    m=sp.Matrix(matrix).subs({a:u,b:v})
                    d=sp.Matrix(rhs).subs({a:u,b:v})
                    det=m.det()
                    if det:
                        x=(d[0]*m[1,1]-m[0,1]*d[1])/det
                        y=(m[0,0]*d[1]-d[0]*m[1,0])/det
                        self.assertEqual(result,sp.FiniteSet(sp.Tuple(x,y)))
                    else:
                        self.assertEqual(result==sp.EmptySet,m.rank()!=m.row_join(d).rank())
                        for candidate in result:
                            self.assertEqual(m*sp.Matrix(candidate),d)
                            self.assertEqual(len(candidate.free_symbols),2-m.rank())

    def test_excess_cases_keep_original_constraints(self):
        equations=','.join(f'a{k}*x{k}=1' for k in range(6))
        variables=','.join(f'x{k}' for k in range(6))
        conditional=self.evaluate(f'linsolve([{equations}],[{variables}])')
        self.assertIsInstance(conditional,sp.ConditionSet)
        self.assertEqual(self.last['result_status'],'pending')
        self.assertEqual(self.evaluate('subst(r1,a2,0)'),sp.EmptySet)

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
