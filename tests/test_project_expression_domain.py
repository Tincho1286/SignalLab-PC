"""Project → catalog → CAS for historical continuous and discrete systems."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import sympy as sp

from signallab_pc import session
from signallab_pc.cas_engine import restore
from signallab_pc.cas_import import import_result
from signallab_pc.cas_transfer import can_send, payload
from signallab_pc.project import Project
from signallab_pc.result_expressions import expression_destinations, expression_result
from signallab_pc.symbolic import execute


class ProjectExpressionDomain(unittest.TestCase):
    def test_reopened_transfer_without_request_keeps_the_original_coordinate(self):
        project=Project()
        expected={}
        for domain, variable in [('analog','s'),('digital','z')]:
            formula='1/('+variable+'+1)'
            produced=execute(dict(operation='system_formula',domain=domain,expression=formula))
            for result in [produced,dict(transfer=formula,domain=domain),
                           dict(transfer=formula,output_variable=variable),dict(transfer=formula)]:
                key=project.add(dict(result=result))
                expected[key]=domain,variable
        with TemporaryDirectory() as folder:
            for suffix in ('.json','.slproj'):
                path=Path(folder)/('sistemas'+suffix)
                session.save(path,project,session.empty_workspace())
                reopened,_=session.load(path)
                for key,(domain,variable) in expected.items():
                    with self.subTest(format=suffix,formula=key):
                        self.assertEqual(reopened.describe(key)['variable'],variable)
                        actions=dict((action,label) for label,action in expression_destinations(reopened.expression(key)))
                        self.assertIn('H('+variable+')',actions['system'])
                        data=payload(reopened.get(key))
                        answer=import_result(dict(payload=data,cell=1))
                        self.assertEqual(answer['system_context']['domain'],domain)
                        value=restore(answer['encoded_value'])
                        self.assertEqual(sp.cancel(value*(1+sp.Symbol(variable))),1)

    def test_ambiguous_transfer_remains_reusable_without_assuming_a_domain(self):
        for record in [dict(result=dict(transfer='5')),dict(result=dict(transfer='s/z')),
                       dict(result=dict(transfer='5',domain='analog'),request=dict(domain='digital'))]:
            self.assertTrue(can_send(record))
            expression=expression_result(record)
            self.assertIsNone(expression.variable)
            self.assertEqual([key for _,key in expression_destinations(expression)],['copy','cas'])
            answer=import_result(dict(payload=payload(record),cell=1))
            self.assertNotIn('system_context',answer)

    def test_constant_gain_uses_declared_domain_and_available_conditions(self):
        for domain,variable in [('analog','s'),('digital','z')]:
            result=dict(transfer='5',mathematical_conditions={'causality':'Causal'})
            record=dict(request=dict(domain=domain),result=result)
            expression=expression_result(record)
            self.assertEqual(expression.variable,variable)
            self.assertEqual(expression.conditions,('Causalidad: Causal',))
            result.update(domain=domain)
            record['request']={}
            answer=import_result(dict(payload=payload(record),cell=1))
            context=answer['system_context']
            self.assertEqual(context['domain'],domain)
            self.assertEqual(context['source_calculation']['result']['domain'],domain)

    def test_frequency_transfer_keeps_angular_units_and_unresolved_branches_are_not_guessed(self):
        for domain,unit in [('analog','rad/s'),('digital','rad/muestra')]:
            record=dict(result=dict(transfer='cos(w)',model_kind='frequency',frequency_units=unit,domain=domain))
            expression=expression_result(record)
            self.assertEqual((expression.variable,expression.units),('w',unit))
        for branches in ([None], [{'expression':'1'},{'expression':'0'}], {'expression':'1'}):
            record=dict(result=dict(transfer='s',branches=branches))
            self.assertIsNone(expression_result(record))
            self.assertFalse(can_send(record))
            self.assertIsNone(payload(record))
