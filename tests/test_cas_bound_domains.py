"""Check validity after cancellation and reuse outside a bound variable."""
import json
import unittest

from signallab_pc.cas_engine import calculate, restore


class BoundDomains(unittest.TestCase):
    def evaluate(self, source, state=None):
        cell = 1 if state is None else 2
        answer = calculate(dict(source=source, cell=cell, state=state or {}))
        saved = json.loads(json.dumps(answer['state']))
        return restore(saved['results'][str(cell)]), saved

    def test_parameter_cannot_annul_the_whole_denominator(self):
        for source in ('limit((a*x)/(a*x),x,0)', 'integrate((a*x)/(a*x),x,0,1)',
                       'integrate((a*sin(x))/(a*sin(x)),x,0,1)'):
            with self.subTest(source=source):
                _, state = self.evaluate(source)
                self.assertEqual(self.evaluate('subst(r1,a,-3)', state)[0], 1)
                with self.assertRaisesRegex(ValueError, 'dominio'):
                    self.evaluate('subst(r1,a,0)', state)

    def test_lower_degree_does_not_imply_zero_polynomial(self):
        _, state = self.evaluate('int((a*x+b)/(a*x+b),x,2,0)')
        for a, b in [(1, 0), (0, 1), (2, -1)]:
            self.assertEqual(self.evaluate(f'subst(r1,{{a:{a},b:{b}}})', state)[0], -2)
        with self.assertRaisesRegex(ValueError, 'dominio'):
            self.evaluate('subst(r1,{a:0,b:0})', state)

    def test_one_sided_limit_requires_points_on_that_side(self):
        for sign, valid, invalid in [('+', 'right', 'left'), ('-', 'left', 'right')]:
            term = f'(x{sign}abs(x))'
            self.assertEqual(self.evaluate(f'limit({term}/{term},x,0,{valid})')[0], 1)
            with self.assertRaisesRegex(ValueError, 'dominio'):
                self.evaluate(f'limit({term}/{term},x,0,{invalid})')

    def test_isolated_holes_and_missing_intervals(self):
        self.assertEqual(self.evaluate('limit(sin(x)/x,x,0)')[0], 1)
        self.assertEqual(self.evaluate('int(abs(x)/abs(x),x,-1,1)')[0], 2)
        self.assertEqual(self.evaluate('int((x-a)/(x-a),x,0,1)')[0], 1)
        for lo, hi in [(-1, 1), (1, -1), (-3, -2)]:
            with self.assertRaisesRegex(ValueError, 'dominio'):
                self.evaluate(f'int((x+abs(x))/(x+abs(x)),x,{lo},{hi})')

    def test_parametric_hole_checks_only_visited_indices(self):
        for command, start, end in [('sum', 1, 3), ('prod', 3, 1), ('sum', 2, 1)]:
            indices = range(start, end+1) if start <= end else range(end+1, start)
            _, state = self.evaluate(f'{command}((n-a)/(n-a),n,{start},{end})')
            for a in (0, 1, 2, 3, 4, '3/2'):
                if a in indices:
                    with self.assertRaisesRegex(ValueError, 'dominio'):
                        self.evaluate(f'subst(r1,a,{a})', state)
                else:
                    value, _ = self.evaluate(f'subst(r1,a,{a})', state)
                    self.assertEqual(value, 1 if command == 'prod' else len(indices))

    def test_symbolic_upper_bound_and_nonintegral_root(self):
        _, state = self.evaluate('sum((2*n-a)/(2*n-a),n,0,k)')
        self.assertEqual(self.evaluate('subst(r1,{k:2000,a:5})', state)[0], 2001)
        with self.assertRaisesRegex(ValueError, 'dominio'):
            self.evaluate('subst(r1,{k:2000,a:4000})', state)
