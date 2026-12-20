"""Reusing a simplified expression must also reuse its original domain."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import sympy as sp

from signallab_pc import session
from signallab_pc.cas_engine import calculate, empty_state, restore
from signallab_pc.cas_transfer import saved_answer
from signallab_pc.cas_worksheet import prepare
from signallab_pc.project import Project


class DomainReuse(TestCase):
    def setUp(self):
        self.state=empty_state()
        self.project=Project()
        self.entries=[]

    def evaluate(self,source):
        cell=len(self.entries)+1
        answer=calculate(dict(source=source,state=self.state,cell=cell))
        self.state=answer.pop('state')
        self.last=saved_answer(answer,self.state,cell)
        key=self.project.add(dict(source=source,cas_answer=self.last))
        self.entries.append(dict(cell=cell,source=source,imported=False,status='done',result_id=key))
        return restore(self.last['encoded_value'])

    def sheet(self):
        return dict(version=1,state=deepcopy(self.state),entries=self.entries,input='',draft='',
                    commands=[],command_position=0,selected=len(self.entries),math_size=17,
                    digits='16',bindings=[])

    def test_hidden_dependencies_survive_both_session_formats(self):
        for line in ('q:=x/x','x:=y/y','y:=z/z','q'):
            self.evaluate(line)
        self.assertEqual(restore(self.last['domain_condition']),sp.Ne(sp.Symbol('z'),0))
        original=self.sheet()
        with TemporaryDirectory() as folder:
            for extension in ('json','slproj'):
                with self.subTest(extension=extension):
                    path=Path(folder)/('test.'+extension)
                    session.save(path,self.project,dict(session.empty_workspace(),cas=original))
                    project,workspace=session.load(path)
                    with patch('signallab_pc.cas_engine.restore',side_effect=AssertionError):
                        state=prepare(workspace['cas'],project)['state']
                    self.assertEqual(state,original['state'])
                    for ref in ('ans','q','r1','r2','r4'):
                        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
                            calculate(dict(source=f'subst({ref},z,0)',state=state,cell=5))
                    accepted=calculate(dict(source='subst(q,z,2)',state=state,cell=5))
                    self.assertEqual(restore(accepted['state']['results']['5']),1)
                    self.assertEqual(accepted['result_status'],'exact')

    def test_function_scope_separates_free_and_formal_parameters(self):
        self.evaluate('f(t):=t+x/x')
        self.evaluate('x:=t')
        self.assertEqual(self.evaluate('f(0)'),1)
        self.assertEqual(restore(self.last['domain_condition']),sp.Ne(sp.Symbol('t'),0))
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(r3,t,0)')
        self.evaluate('x:=y/y')
        self.assertEqual(self.evaluate('f(2)'),3)
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(ans,y,0)')

    def test_reused_conditions_in_separate_arguments_and_conditional_branches(self):
        self.evaluate('q:=x/x')
        self.evaluate('x:=1/y')
        self.evaluate('piecewise((q,t>0),(2*q,True))')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(ans,y,0)')
        self.assertEqual(self.evaluate('subst(q,y,1)+subst(q,y,2)'),2)
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('subst(q,y,1)+subst(q,y,0)')

    def test_later_assumptions_apply_even_if_the_value_simplified_to_one(self):
        self.evaluate('q:=x/x')
        self.evaluate('assume(x=0)')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate('q')
        self.assertEqual(self.evaluate('piecewise((q,False),(7,True))'),7)
        self.evaluate('purge(x)')
        self.evaluate('assume(x>2)')
        self.evaluate('q')
        restricted=len(self.entries)
        self.evaluate('purge(x)')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate(f'subst(r{restricted},x,1)')
        self.assertEqual(self.evaluate(f'subst(r{restricted},x,3)'),1)
        self.evaluate('assume(x>0,x<1)')
        with self.assertRaisesRegex(ValueError,'fuera del dominio'):
            self.evaluate(f'r{restricted}')
        self.assertEqual(self.evaluate('q'),1)

    def test_hidden_self_dependency_does_not_replace_a_valid_binding(self):
        self.evaluate('q:=x/x')
        before=deepcopy(self.state)
        for invalid in ('x:=q','x:=x/x'):
            with self.assertRaisesRegex(ValueError,'propia variable'):
                self.evaluate(invalid)
            self.assertEqual(self.state,before)
        self.evaluate('x:=3')
        self.assertEqual(self.evaluate('q'),1)

    def test_numeric_handoff_preserves_poles_and_zeros_of_hidden_quotient(self):
        from signallab_pc.cas_numerical import scalar_input
        self.evaluate('q:=x/x')
        self.evaluate('x:=(y^2-1)/(y-2)')
        self.evaluate('q')
        result=scalar_input(self.last)
        self.assertEqual((result.expression,result.variable),('1','y'))
        self.assertEqual(len(result.intervals),4)
        for point in (-1,1,2):
            self.assertFalse(any(low<=point<=high for low,high in result.intervals))
        for point in (-2,0,1.5,3):
            self.assertTrue(any(low<=point<=high for low,high in result.intervals))

    def test_legacy_numeric_qualifier_and_domain_can_be_restored_from_sheet(self):
        self.evaluate('q:=x/x')
        sheet=self.sheet()
        context=sheet['state']['result_contexts']['1']
        context['numeric_origin']=True
        hydrated=prepare(sheet,self.project)
        self.assertIn('approximate',hydrated['entries'][0]['answer']['result_qualifiers'])
        context['numeric_origin']='false'
        with self.assertRaisesRegex(ValueError,'Origen numérico'):
            prepare(sheet,self.project)
        del context['numeric_origin']
        context['domain_condition']=False
        with self.assertRaisesRegex(ValueError,'coordenada inválida'):
            prepare(sheet,self.project)

    def test_inconsistent_conditions_are_rejected_and_missing_legacy_context_recovered(self):
        self.evaluate('q:=x/x')
        self.evaluate('x:=approx(2)')
        self.assertEqual(self.evaluate('q'),1)
        self.assertEqual(self.last['result_status'],'approximate')
        sheet=self.sheet()
        sheet['state']['result_contexts']['1']['domain_condition']='true'
        with self.assertRaisesRegex(ValueError,'no coinciden'):
            prepare(sheet,self.project)
        del sheet['state']['result_contexts']
        hydrated=prepare(sheet,self.project)
        self.assertNotIn('result_contexts',sheet['state'])
        contexts=hydrated['state']['result_contexts']
        self.assertEqual(restore(contexts['1']['domain_condition']),sp.Ne(sp.Symbol('x'),0))
        self.assertTrue(contexts['3']['numeric_origin'])
