"""Discrete CAS operations use the same indices for evaluation and validity."""
import json
import unittest
from fractions import Fraction
from math import prod

import sympy as sp

from signallab_pc.cas_engine import calculate,restore


class DiscreteBounds(unittest.TestCase):
    def evaluate(self,source,state=None):
        cell=1 if state is None else 2
        answer=calculate(dict(source=source,cell=cell,state=state or {}))
        return restore(answer['state']['results'][str(cell)]),answer

    def test_reversed_limits_exclude_endpoints_but_check_every_interior_index(self):
        for expression,expected in [
            ('sum(1/n,n,2,0)',-1),
            ('summation((n-5)/(n-5),n,5,2)',-2),
            ('product(2*n/n,n,3,0)',sp.Rational(1,4)),
            ('prod(n/n,n,1,0)',1),
            ('sum(n/n,n,0,-1)',0),
            ('sum(impulse(n-2),n,3,1)',-1),
            ('sum((2*n-3)/(2*n-3)*2^(-n),n,1,oo)',1),
            ('sum(2^n*n/n,n,-oo,-1)',1),
        ]:
            with self.subTest(expression=expression):
                value,answer=self.evaluate(expression)
                self.assertEqual(value,expected)
                self.assertFalse(answer.get('domain_symbols'))
        for expression in ('sum(n/n,n,-1,1)','prod((n-3)/(n-3),n,4,2)'):
            with self.assertRaisesRegex(ValueError,'dominio'):
                self.evaluate(expression)

    def test_signed_index_grid_against_rational_arithmetic(self):
        for command in ('sum','prod'):
            for a in range(-3,4):
                for b in range(-3,4):
                    indices=range(a,b+1) if a<=b else range(b+1,a)
                    values=[n+5 for n in indices]
                    if command=='sum':
                        expected=sum(values) if a<=b else -sum(values)
                    else:
                        expected=prod(values) if a<=b else Fraction(1,prod(values))
                    for term in ('(n+5)*n/n','n+5'):
                        source=f'{command}({term},n,{a},{b})'
                        with self.subTest(source=source):
                            if 0 in indices and '/n' in term:
                                with self.assertRaisesRegex(ValueError,'dominio'):
                                    self.evaluate(source)
                            else:
                                self.assertEqual(self.evaluate(source)[0],expected)

    def test_noninteger_endpoints_do_not_return_polynomial_continuations(self):
        for expression in ('sum(n,n,1,5/2)','prod(n,n,1,i)','summation(k,(k,pi,9))',
                           'product(n,n,1/2,3/2)'):
            with self.subTest(expression=expression),self.assertRaisesRegex(ValueError,'enteros'):
                self.evaluate(expression)
        for expression in ('prod(n,n,oo,2)','sum(n,n,1,-oo)'):
            with self.assertRaisesRegex(ValueError,'inferior'):
                self.evaluate(expression)

    def test_symbolic_limits_preserve_validity_when_reopened(self):
        _,answer=self.evaluate('sum((n-3)/(n-3),n,a,b)')
        state=json.loads(json.dumps(answer['state']))
        self.assertEqual(set(answer['domain_symbols']),{'a','b'})
        for a,b in [(0,2),(0,3),(3,2),(3,1),(5,1),(5,3),(3,3),(4,4)]:
            indices=range(a,b+1) if a<=b else range(b+1,a)
            source=f'subst(r1,{{a:{a},b:{b}}})'
            if 3 in indices:
                with self.assertRaisesRegex(ValueError,'dominio'):
                    self.evaluate(source,state)
            else:
                value,updated=self.evaluate(source,state)
                self.assertEqual(value,len(indices)*(1 if a<=b else -1))
                self.assertFalse(updated.get('domain_symbols'))
        with self.assertRaisesRegex(ValueError,'dominio'):
            self.evaluate('subst(r1,{a:1/2,b:2})',state)

    def test_inner_limits_are_checked_on_the_outer_support(self):
        for expression,expected in [
            ('sum(n/n,(n,1,k),(k,1,2))',3),
            ('sum(n,(n,1,k/k),(k,1,2))',2),
            ('sum(n,(n,1,2),(k,1,2),(j,1,2))',12),
            ('prod(n,(n,1,2),(k,1,2),(j,1,2))',16),
            ('integrate(x,(x,0,1),(y,0,2),(z,0,3))',3),
        ]:
            with self.subTest(expression=expression):
                value,answer=self.evaluate(expression)
                self.assertEqual(value,expected)
                self.assertFalse(answer.get('domain_symbols'))
        for expression in ('sum(n,(n,1,k/k),(k,0,2))','sum(n/n,(n,1,k),(k,-1,2))'):
            with self.assertRaisesRegex(ValueError,'dominio'):
                self.evaluate(expression)
