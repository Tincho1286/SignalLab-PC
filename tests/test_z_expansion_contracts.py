"""Expansion at infinity and algebraic transfer receipts against independent oracles."""
from threading import Event
from unittest import TestCase

import numpy as np
import sympy as sp

from signallab_pc import jobs
from signallab_pc.cas_engine import restore
from signallab_pc.filters import Transfer
from signallab_pc.symbolic import execute,parse,Z


def prefix(expression,count=6,**options):
    return execute(dict(operation='inverse_z',expression=expression,count=count,**options))


class ExpansionContracts(TestCase):
    def test_free_parameter_is_not_a_transform_coordinate(self):
        for name in ('q','a','beta'):
            r=prefix(f'z/(z-{name})')
            self.assertEqual(r['origin'],0)
            self.assertEqual(r['parameters'],[name])
            self.assertIsNone(r['numeric_samples'])
            self.assertEqual([sp.simplify(parse(c)-sp.Symbol(name)**k)
                              for k,c in enumerate(r['coefficients'])],[0]*6)
        r=prefix('q/z')
        self.assertEqual(r['origin'],1)
        self.assertEqual(r['coefficients'],['q']+['0']*5)
        self.assertEqual(prefix('1/(q*z-1)')['condition'],'Ne(q, 0)')

    def test_rational_sequences_match_independent_contour_and_pair_route(self):
        theta=2*np.pi*np.arange(512)/512
        z=1.6*np.exp(1j*theta)
        for source,origin,values in (
            ('-18/(z+1)',1,-18/(z+1)),
            ('1-18/z',0,1-18/z),
            ('(z^3+2)/(z-1/3)^2',-1,(z**3+2)/(z-1/3)**2),
            ('(1+i/z)/(1+1/(2*z^3))',0,(1+1j/z)/(1+1/(2*z**3))),
            ('z^3-z^(-4)',-3,z**3-z**(-4)),
            ('(z-1)/(z-1)',0,np.ones_like(z)),
            ('0',0,np.zeros_like(z)),
        ):
            with self.subTest(source=source):
                result=prefix(source,'2*5')
                self.assertEqual(result['origin'],origin)
                expected=[np.mean(values*z**n) for n in range(origin,origin+10)]
                for answer in (result,execute(dict(operation='z_inverse_expression',
                        expression=source,start=origin,count=10,roc='right'))):
                    np.testing.assert_allclose([complex(*v) for v in answer['numeric_samples']],
                                               expected,atol=2e-11,rtol=2e-12)

    def test_optional_samples_never_silently_drop_a_component(self):
        for source in ('10^(-350)/z','(1+i*10^(-350))/z','10^350/z'):
            result=prefix(source)
            self.assertIsNone(result['numeric_samples'])
            self.assertIn('rango',result['numeric_notice'])
            self.assertEqual(sp.simplify(parse(result['coefficients'][0])-parse(source).subs(Z,1)),0)
            self.assertEqual(result['coefficients'][1:],['0']*5)

    def test_invalid_domain_roc_count_and_cancel_then_retry(self):
        for source in ('1/(z-s)','1/(z-z)','log(z)','n+z','w','t','True'):
            with self.subTest(source=source),self.assertRaises(ValueError):
                prefix(source)
        for count in (0,-1,2.5,True):
            with self.assertRaises(ValueError):
                prefix('1/z',count)
        with self.assertRaisesRegex(ValueError,'ROC'):
            prefix('1/z',roc='left')
        event=Event()
        event.set()
        jobs.bind(event,None)
        try:
            with self.assertRaises(jobs.OperationCancelled):
                prefix('z/(z-1/2)',300)
        finally:
            jobs.clear()
        self.assertEqual(prefix('z/(z-1/2)',3)['coefficients'],['1','1/2','1/4'])

    def test_advance_is_present_in_steps_cas_and_frequency_response(self):
        for source,advance in (('z^2+z',2),('(z^2+3)/(2*z-1)',1),('2/(z+1)',0)):
            expected=parse(source)
            model=execute(dict(operation='system_formula',expression=source,domain='digital'))
            self.assertEqual(model['advance'],advance)
            self.assertEqual(sp.cancel(restore(model['cas_encoded'])-expected),0)
            for step in model['procedure']:
                self.assertEqual(sp.cancel(parse(step['after'])-expected),0)
            b,a=([complex(*v) for v in model[k]] for k in ('numeric_b','numeric_a'))
            h=Transfer(b,a,advance=advance)
            w=np.array([0,.2,1.,2.])
            target=[complex(expected.subs(Z,np.exp(1j*omega))) for omega in w]
            np.testing.assert_allclose(h.response(w),target,atol=2e-14)
        r=execute(dict(operation='system_analysis',domain='digital',b=['q','q'],a=[1,'q']))
        self.assertEqual(r['parameters'],['q'])
        for domain,advance in (('analog',1),('digital',-1),('digital',1.5),('digital',True)):
            with self.assertRaises(ValueError):
                execute(dict(operation='system_analysis',domain=domain,b=[1],a=[1],advance=advance))
