"""Worksheet solutions must survive encoding with their shape and domain."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import sympy as sp

from signallab_pc.cas_engine import calculate,empty_state,restore
from signallab_pc.jobs import OperationCancelled


class WorksheetEquations(TestCase):
    def test_complement_and_empty_branches_respect_the_active_domain(self):
        self.assertEqual(self.evaluate('solve_real(not(x>1 and x<3),x)'),
                         sp.Union(sp.Interval(-sp.oo, 1), sp.Interval(3, sp.oo)))
        self.assertEqual(self.evaluate('solve_real([x>0,where(x<0,1,0)>0],x)'), sp.EmptySet)
        self.assertEqual(self.evaluate('solve_real([x>0,where(x<0,x,-1)=where(x<0,x,1)],x)'),
                         sp.EmptySet)
        with self.assertRaisesRegex(ValueError, 'escalar'):
            self.evaluate('solve_real(matrix([[1]]),x)')
        unresolved = self.evaluate('solve([sin(x)=0,y^2=1],[x,y])')
        self.assertIsInstance(unresolved, sp.ConditionSet)
        self.assertEqual(self.last['result_status'], 'pending')

    def setUp(self):
        self.state=empty_state()

    def evaluate(self,source):
        cell=len(self.state['results'])+1
        self.last=calculate(dict(source=source,state=self.state,cell=cell))
        self.state=self.last['state']
        return restore(self.state['results'][str(cell)])

    def test_principal_roots_reject_extraneous_solutions_in_systems(self):
        for equation,expected in [('sqrt(x)=x-2',[4]),('sqrt(x)=-1',[]),
                                  ('sqrt(x)=-x',[0]),('sqrt(x)=2',[4])]:
            with self.subTest(equation=equation):
                result=self.evaluate(f'solve([{equation},y=x,z=y+1],[z,y,x])')
                self.assertEqual(result,sp.FiniteSet(*(sp.Tuple(x+1,x,x) for x in expected)))
                self.assertEqual(self.last['result_status'],'exact')
        x=sp.Symbol('x')
        self.assertEqual(self.evaluate('solve([sqrt(x)=y],[x,y])'),sp.FiniteSet(sp.Tuple(x,sp.sqrt(x))))
        # t = sqrt(x) obeys t² - t + 8 = 0. Both roots have positive real part.
        ts = [(1+sign*sp.I*sp.sqrt(31))/2 for sign in (-1,1)]
        self.assertEqual(self.evaluate('solve([sqrt(x)=x+8,y=2*x+1],[y,x])'),
                         sp.FiniteSet(*(sp.Tuple(2*t-15,t-8) for t in ts)))

    def test_rational_coordinates_keep_excluded_points_after_cancellation(self):
        for root in (-5,-2,1,3):
            equation=f'solve([x^2={root**2},y=(x^2-{root**2})/(x-({root}))],[y,x])'
            self.assertEqual(self.evaluate(equation),sp.FiniteSet(sp.Tuple(0,-root)))
        self.assertEqual(self.evaluate('solve([x^2=1,y=1/(x-1)],[x,y])'),
                         sp.FiniteSet(sp.Tuple(-1,sp.Rational(-1,2))))
        self.assertEqual(self.evaluate('solve([x=1,y=1/(x-1)],[x,y])'),sp.EmptySet)

    def test_generic_empty_system_preserves_exceptional_parameter_values(self):
        result = self.evaluate('solve([x*y=1,x*y=a],[x,y])')
        self.assertIsInstance(result, sp.ConditionSet)
        self.assertEqual(result.free_symbols, {sp.Symbol('a')})
        self.assertEqual(self.last['result_status'], 'pending')
        compatible = self.evaluate('subst(r1,a,1)')
        self.assertEqual(compatible.contains(sp.Tuple(2, sp.S.Half)), sp.true)
        self.assertEqual(compatible.contains(sp.Tuple(2, 1)), sp.false)
        inconsistent = self.evaluate('subst(r1,a,2)')
        self.assertEqual(inconsistent.contains(sp.Tuple(2, sp.S.Half)), sp.false)
        self.assertEqual(inconsistent.contains(sp.Tuple(2, 1)), sp.false)
        self.assertEqual(self.evaluate('solve([x*y=1,x*y=2],[x,y])'), sp.EmptySet)

    def test_nonlinear_solver_filters_wrong_principal_roots_and_duplicate_equations(self):
        self.assertEqual(self.evaluate('solve([sqrt(x)=y,y^2=4],[x,y])'), sp.FiniteSet((4, 2)))
        self.assertEqual(self.evaluate('solve([y=x^2,y=x^2,x^2=1],[x,y])'),
                         sp.FiniteSet((-1, 1), (1, 1)))
        self.assertEqual(self.evaluate('solve_real(Piecewise((x^2,x<0),(x-1,True))<1,x)'),
                         sp.Interval.open(-1, 2))

    def test_nonlinear_candidates_are_verified_even_without_an_explicit_coordinate(self):
        expected=sp.FiniteSet(*(sp.Tuple(x,y) for x in range(-3,4) for y in range(-3,4)
                                if x*x+y*y==5 and x*y==2))
        self.assertEqual(self.evaluate('solve([x^2+y^2=5,x*y=2],[x,y])'),expected)
        complex_roots=self.evaluate('solve([x^2+y^2=0,x*y=1],[x,y])')
        self.assertEqual(len(complex_roots),4)
        for x,y in complex_roots:
            self.assertEqual(sp.expand(x*x+y*y),0)
            self.assertEqual(sp.expand(x*y),1)
        self.assertEqual(self.evaluate('solve([x*y=1,x*y=2],[x,y])'),sp.EmptySet)

    def test_independent_systems_keep_the_principal_branch_and_coordinate_order(self):
        self.assertEqual(self.evaluate('solve([sqrt(x)=-1,sqrt(y)=1],[x,y])'),sp.EmptySet)
        self.assertEqual(self.evaluate('solve([sqrt(x)=2,sqrt(y)=1],[y,x])'),sp.FiniteSet(sp.Tuple(1,4)))
        axes=','.join(f'x{k}' for k in range(11))
        equations=','.join(f'x{k}^2=1' for k in range(11))
        product=self.evaluate(f'solve([{equations}],[{axes}])')
        self.assertIsInstance(product,sp.ProductSet)
        self.assertEqual(len(product),2048)
        self.assertIn(sp.Tuple(*([-1]*11)),product)
        self.assertNotIn(sp.Tuple(*([0]*11)),product)

    def test_nonpolynomial_fallback_retains_unresolved_constraints_and_parameter_poles(self):
        implicit=self.evaluate('solve([sqrt(x)+sqrt(y)=0,x^2+y^2=2],[x,y])')
        self.assertIsInstance(implicit,sp.ConditionSet)
        self.assertEqual(self.last['result_status'],'pending')
        self.assertFalse(implicit.contains(sp.Tuple(1,1)))
        hyperbola=self.evaluate('solve([x*y=1],[x,y])')
        self.assertIsInstance(hyperbola,sp.ConditionSet)
        self.assertFalse(hyperbola.contains(sp.Tuple(0,0)))
        self.assertEqual(hyperbola.condition,sp.Ne(sp.Symbol('y'),0))

    def test_periodic_coordinates_share_one_parameter_after_recall(self):
        result=self.evaluate('solve([sin(x)=0,y=x],[x,y])')
        self.assertIsInstance(result,sp.ImageSet)
        self.assertEqual(result.lamda(3*sp.pi),sp.Tuple(3*sp.pi,3*sp.pi))
        self.assertTrue(result.base_set.contains(3*sp.pi))
        self.assertFalse(result.base_set.contains(sp.pi/2))
        self.assertEqual(self.evaluate('ans'),result)

    def test_real_algebraic_roots_are_isolated_before_display(self):
        from math import cos, pi
        for command in ('solve','solve_real'):
            roots=self.evaluate(command+'(x^3-3*x+1,x)')
            self.assertEqual(len(roots),3)
            self.assertTrue(all(r.is_real for r in roots))
            self.assertFalse(roots.has(sp.Float))
            self.assertEqual(self.last['result_status'],'exact')
            rows=self.last['presentation']['rows']
            expected=sorted(2*cos(k*pi/9) for k in (2,4,8))
            for text,reference in zip(rows,expected,strict=True):
                self.assertAlmostEqual(float(text.replace('−','-')),reference,places=10)
        approximations=self.evaluate('approx(r1,20)')
        self.assertEqual(self.last['result_status'],'approximate')
        self.assertTrue(all(r.is_real for r in approximations))
        self.assertEqual(restore(self.state['results']['1']),roots)
        self.evaluate('assume(x>0,x<1)')
        selected=self.evaluate('solve(x^3-3*x+1,x)')
        self.assertEqual(len(selected),1)
        self.assertAlmostEqual(float(next(iter(selected))),expected[1])

    def test_quartic_roots_do_not_gain_or_lose_imaginary_parts(self):
        roots=self.evaluate('solve(x^4-10*x^2+x+1,x)')
        self.assertEqual(len(roots),4)
        for row in self.last['presentation']['rows']:
            x=float(row.replace('−','-'))
            self.assertLess(abs(x**4-10*x*x+x+1),1e-9)
        pair=self.evaluate('solve(((x-1)^2+1e-60)*(x-3),x)')
        eps=sp.I/sp.Integer(10)**30
        self.assertEqual(pair,sp.FiniteSet(3,1-eps,1+eps))
        self.assertEqual(self.evaluate('solve_real(((x-1)^2+1e-60)*(x-3),x)'),sp.FiniteSet(3))
        repeated=self.evaluate('solve_real((x-1)^3*(x^3-3*x+1),x)')
        self.assertEqual(len(repeated),4)
        self.assertIn(1,repeated)

    def test_display_precision_separates_nearby_roots_without_changing_the_set(self):
        from signallab_pc.cas_engine import present_result
        for exponent in (26,85):
            eps=sp.Rational(1,10**exponent)
            roots=sp.FiniteSet(1,1+eps,sp.I*eps,-sp.I*eps,sp.Rational(1,10**350))
            text,view,notices=present_result(roots)
            self.assertEqual(text,str(roots))
            self.assertFalse(notices)
            self.assertEqual(view['total'],5)
            self.assertEqual(view['digits'],32 if exponent==26 else 64)
            self.assertEqual(view['coincident_at_display_precision'],exponent==85)
            self.assertEqual(sum('i' in row for row in view['rows']),2)
            self.assertIn('e−350',' '.join(view['rows']))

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

    def test_mixed_harmonic_roots_are_shared_by_equations_and_comparisons(self):
        pi=sp.pi
        roots=sp.FiniteSet(*(i*pi/10 for i in (1,5,9,13,15,17)))
        selected=self.evaluate('solve_real([sin(2*x)=cos(3*x),0<=x<=2*pi],x)')
        self.assertEqual(selected,roots)
        for command in ('solve','solve_real'):
            full=self.evaluate(command+'(sin(2*x)=cos(3*x),x)')
            self.assertEqual(len(full.args),2)
            for root in roots:
                self.assertTrue(full.contains(root-6*pi))
            self.assertFalse(full.contains(0))
        above=sp.Union(sp.Interval.open(pi/10,pi/2),sp.Interval.open(9*pi/10,13*pi/10),
                       sp.Interval.open(3*pi/2,17*pi/10))
        for op,expected in [('>',above),('>=',above|roots),('!=',sp.Interval.Ropen(0,2*pi)-roots)]:
            self.assertEqual(self.evaluate(f'solve_real([0<=x<2*pi,sin(2*x){op}cos(3*x)],x)'),expected)

    def test_double_crossing_does_not_flip_the_sign(self):
        pi=sp.pi
        closed=sp.Interval(-2*pi/3,2*pi/3)
        self.assertEqual(self.evaluate('solve_real([cos(x)>=cos(2*x),-pi<=x<=pi],x)'),closed)
        self.assertEqual(self.evaluate('solve_real([cos(x)>cos(2*x),-pi<=x<=pi],x)'),
                         closed.interior-sp.FiniteSet(0))
        self.assertEqual(self.evaluate('solve_real([cos(x)<=cos(2*x),-pi/2<x<pi/2],x)'),sp.FiniteSet(0))
        self.assertEqual(self.evaluate('solve_real([sin(x)>cos(x),x=pi/2],x)'),sp.FiniteSet(pi/2))

    def test_scaled_and_shifted_harmonics_round_trip_with_their_period(self):
        result=self.evaluate('solve_real(3*sin(pi*x)>3*cos(pi*x),x)')
        self.assertEqual(result.base_sets[1],sp.Interval.open(sp.Rational(1,4),sp.Rational(5,4)))
        self.assertEqual(result.lamda(3,1),7)
        self.assertEqual(self.evaluate('ans'),result)
        pi=sp.pi
        selected=self.evaluate('solve_real([sin(x+pi/4)>cos(2*x+pi/4),0<=x<2*pi],x)')
        self.assertEqual(selected,sp.Union(sp.Interval.open(0,2*pi/3),sp.Interval.open(4*pi/3,3*pi/2)))
        roots=self.evaluate('solve_real(sin(400*x)=cos(3*x),x)')
        self.assertEqual(len(roots.args),2)
        self.assertTrue(roots.contains(pi/806))
        self.assertIsInstance(self.evaluate('solve_real(sin(400*x)>cos(3*x),x)'),sp.ConditionSet)
        self.assertEqual(self.last['result_status'],'pending')

    def test_periodic_inequalities_preserve_every_period_and_recall(self):
        result=self.evaluate('solve_real(sin(x)>0,x)')
        self.assertIsInstance(result,sp.ImageSet)
        self.assertEqual(result.base_sets,(sp.S.Integers,sp.Interval.open(0,sp.pi)))
        for k in (-100,-1,0,1,100):
            self.assertEqual(result.lamda(k,sp.pi/2),(4*k+1)*sp.pi/2)
        self.assertEqual(self.evaluate('ans'),result)
        nonzero=self.evaluate('solve_real(sin(x)!=0,x)')
        for k in (-11,0,20):
            self.assertFalse(nonzero.contains(k*sp.pi))
            self.assertTrue(nonzero.contains(k*sp.pi+sp.pi/2))

    def test_periodic_inequalities_clip_inclusive_and_exclusive_boundaries(self):
        pi=sp.pi
        expected=sp.Union(sp.Interval(-2*pi,-3*pi/2),sp.Interval(-pi/2,pi/2),sp.Interval(3*pi/2,2*pi))
        for terms in ('cos(x)>=0,-2*pi<=x<=2*pi','-2*pi<=x<=2*pi,cos(x)>=0'):
            self.assertEqual(self.evaluate('solve_real(['+terms+'],x)'),expected)
        self.assertEqual(self.evaluate('solve_real([cos(x)<=-1,-pi<=x<=pi],x)'),sp.FiniteSet(-pi,pi))
        self.assertEqual(self.evaluate('solve_real([sin(x)>=0,-pi<=x<pi],x)'),
                         sp.Union(sp.FiniteSet(-pi),sp.Interval.Ropen(0,pi)))
        self.assertEqual(self.evaluate('solve_real([sin(x)>0,x^2=1],x)'),sp.FiniteSet(1))
        self.assertEqual(self.evaluate('solve_real([sin(2*x+pi/2)>0,-pi<=x<=pi],x)'),
                         sp.Union(sp.Interval.Ropen(-pi,-3*pi/4),sp.Interval.open(-pi/4,pi/4),
                                  sp.Interval.Lopen(3*pi/4,pi)))
        self.assertEqual(self.evaluate('solve_real(sin(x)>2,x)'),sp.EmptySet)
        self.assertIsInstance(self.evaluate('solve_real(sin(x)>a,x)'),sp.ConditionSet)
        self.assertEqual(self.last['result_status'],'pending')

    def test_real_piecewise_comparisons_use_first_match_and_local_domains(self):
        cases=[
            ('where(x<0,x^2,x)>1',sp.Union(sp.Interval.open(-sp.oo,-1),sp.Interval.open(1,sp.oo))),
            ('where(x<0,1/x,0)>=0',sp.Interval(0,sp.oo)),
            ('where(x<0,0,1/x)>=0',sp.S.Reals-sp.FiniteSet(0)),
            ('where(x=0,1,1/x)=1',sp.FiniteSet(0,1)),
            ('where(x>=0,x,x^2)<where(x<1,2,1)',sp.Interval.open(-sp.sqrt(2),1)),
            ('piecewise((x,x<0))>=0',sp.EmptySet),
            ('piecewise((1,x<=0),(2,x<=1),(3,True))>1',sp.Interval.open(0,sp.oo)),
            ('[where(sin(x)>0,0,1),-pi<=x<=pi]',sp.Interval.open(0,sp.pi)),
            ('where(x<0,2,0)!=0',sp.Interval.open(-sp.oo,0))]
        for formula,expected in cases:
            with self.subTest(formula=formula):
                self.assertEqual(self.evaluate(f'solve_real({formula},x)'),expected)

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
