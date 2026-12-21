"""A gain condition must never be used as a time or frequency coordinate."""
import unittest

import sympy as sp

from signallab_pc.cas_engine import restore
from signallab_pc.difference_equations import solve
from signallab_pc.symbolic import N, W, Z, execute, parse


class ParameterSupport(unittest.TestCase):
    def test_recurrence_uses_same_external_parameter_at_every_sample(self):
        for source, forcing, closed in (
            ('where(a<2,1,0)', lambda a,n: int(a<2), True),
            ('where(Eq(a,1),3,0)', lambda a,n: 3*int(a==1), True),
            ('where(a<2,n,2*n)', lambda a,n: n if a<2 else 2*n, True),
            ('where(n<a,1,0)', lambda a,n: int(n<a), False),
            ('where(n<3,1,0)+where(a>2,1,0)', lambda a,n: int(n<3)+int(a>2), False),
            ('where(a<2,1,0)*Step(n-1)', lambda a,n: int(a<2 and n>=1), False),
        ):
            with self.subTest(source=source):
                result=solve(dict(coefficients=['1','-1'], initial=['5'], rest=False,
                                  start=-1, expression=source, count=3))
                exact=restore(result['cas_encoded'])
                if closed:self.assertTrue(result['closed_form'])
                self.assertIn(parse('a'),exact.free_symbols)
                for a in (1,2,3):
                    expected=5
                    for n in range(-1,6):
                        expected+=forcing(a,n)
                        self.assertEqual(exact.subs({N:n,parse('a'):a}).doit(),expected)

    def test_finite_transforms_apply_gain_to_entire_record(self):
        for operation,axis,point in [('z_expression',Z,2),('dtft_expression',W,sp.pi/2)]:
            with self.subTest(operation=operation):
                result=execute(dict(operation=operation,expression='where(a<2,n,2*n)',
                                    lower='0',upper='3'))
                value=restore(result.get('cas_encoded') or result['cas_piecewise_encoded']).subs(axis,point)
                ratio=sp.S.Half if axis==Z else -sp.I
                for a,gain in [(1,1),(2,2)]:
                    expected=sum(gain*n*ratio**n for n in range(4))
                    self.assertEqual(sp.simplify(value.subs(parse('a'),a)-expected),0)

    def test_cas_keeps_geometric_roc_and_alternative_zero_separate(self):
        for source,gain in [('where(a<2,1,0)',1),('where(Eq(a,1),3,0)',3)]:
            with self.subTest(source=source):
                result=execute(dict(operation='z_expression',expression=source,lower='0',upper='oo'))
                self.assertEqual(len(result['branches']),2)
                value=restore(result['cas_piecewise_encoded'])
                active=value.subs(parse('a'),1)
                self.assertEqual(active.subs(Z,2),2*gain)
                self.assertEqual(sp.expand(active.subs(Z,2*sp.I)),gain*(4-2*sp.I)/5)
                self.assertTrue(active.subs(Z,sp.S.Half).has(sp.Sum))
                self.assertEqual(value.subs(parse('a'),2),0)
                self.assertNotEqual(result['branches'][-1]['condition'],'True')

    def test_worksheet_reuses_closed_branch_only_in_its_own_annulus(self):
        from signallab_pc.cas_engine import calculate
        from signallab_pc.cas_import import import_result
        from signallab_pc.cas_transfer import payload
        request=dict(operation='z_expression',expression='where(a<2,1,0)',lower='0',upper='oo')
        record=dict(request=request,result=execute(request))
        for first in [import_result(dict(cell=1,payload=payload(record))),
                      calculate(dict(cell=1,source='z_transform(where(a<2,1,0),n,z,0,oo)'))]:
            with self.subTest(imported=bool(first.get('provenance'))):
                with self.assertRaisesRegex(ValueError,'subst'):
                    calculate(dict(state=first['state'],cell=2,source='inverse_z_transform(r1,z,n,right)'))
                selected=calculate(dict(state=first['state'],cell=2,source='subst(r1,a,1)'))
                self.assertEqual(restore(selected['state']['results']['2']),Z/(Z-1))
                self.assertEqual(selected['system_context']['roc'],{'mode':'right'})
                from signallab_pc.result_expressions import check_cas_destination
                for destination in ('system','inverse'):
                    check_cas_destination(selected,destination)
                for command,notice in [('subst(r2,z,1/2)','dominio'),('subst(r2,z,1)','dominio'),
                                       ('inverse_z_transform(r2,z,n,left)','ROC')]:
                    with self.assertRaisesRegex(ValueError,notice):
                        calculate(dict(state=selected['state'],cell=3,source=command))
                inverse=calculate(dict(state=selected['state'],cell=3,source='inverse_z_transform(r2,z,n)'))
                self.assertEqual(restore(inverse['state']['results']['3']),sp.Heaviside(N,1))
                altered=calculate(dict(state=first['state'],cell=2,source='subst(2*r1,a,1)'))
                self.assertFalse(altered['system_context']['preserved'])
                self.assertEqual(calculate(dict(state=altered['state'],cell=3,
                    source='inverse_z_transform(r2,z,n,right)'))['expression'],'2*Heaviside(n, 1)')
                zero=calculate(dict(state=first['state'],cell=2,source='subst(subst(r1,z,1/2),a,2)'))
                self.assertEqual(restore(zero['state']['results']['2']),0)

    def test_saved_annulus_is_checked_over_its_whole_extent(self):
        from signallab_pc.cas_engine import encode
        from signallab_pc.cas_z import verify_inverse
        result=execute(dict(operation='z_inverse_expression',expression='z/(z-1)',
                            roc='right',include_samples=False))
        # The old probe radius 2 satisfies all three incomplete restrictions.
        for condition in [sp.Abs(Z)>sp.Rational(3,2),sp.Abs(Z)<3,sp.Ne(sp.Abs(Z),3)]:
            with self.assertRaisesRegex(ValueError,'ROC'):
                verify_inverse(Z/(Z-1),result,{'roc_condition':encode(condition)},condition)

    def test_laplace_never_claims_a_half_axis_based_on_a_parameter(self):
        with self.assertRaisesRegex(ValueError,'soporte real'):
            execute(dict(operation='laplace',interpretation='bilateral',expression='where(a<2,1,0)'))
