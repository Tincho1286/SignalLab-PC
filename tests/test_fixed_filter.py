"""Independent recurrences and exact words for configurable fixed-point filters."""

from fractions import Fraction
import unittest

import numpy as np
from scipy.signal import sosfilt

from signallab_pc.filters import Transfer
from signallab_pc.fixed_filter import FilterFormats, FixedFilterRequest, execute_filter, store_fixed_filter
from signallab_pc.model import Signal
from signallab_pc.precision import Encoding
from signallab_pc.project import Project


class FixedFilterTests(unittest.TestCase):
    def test_explicit_initial_states_and_atomic_rejection_of_invalid_references(self):
        from dataclasses import replace
        from signallab_pc.fixed_filter import MAX_SAMPLES, sweep_accumulator
        from signallab_pc.resources import ResourceLimitError

        system = Transfer([.25, .5, .25], [1])
        source = Signal([1, 0, 0, 0])
        fmt = Encoding('fixed', 4, 18)
        request = FixedFilterRequest(FilterFormats(fmt, fmt, fmt, fmt, accumulator=fmt),
                                     initial=(Fraction(1, 2), Fraction(1, 4)))
        result = execute_filter(system, source, request)
        np.testing.assert_array_equal(result.output.values, [.75, .75, .25, 0])
        with self.assertRaises(ResourceLimitError):
            sweep_accumulator(system, source, replace(request, tail=MAX_SAMPLES//2), [22, 24])
        project = Project()
        with self.assertRaisesRegex(ValueError, 'origen'):
            store_fixed_filter(project, system, source, result, system_parents=['missing'])
        self.assertEqual(project.headers(), [])
        corrupted = replace(result, reference_hashes=(None, result.reference_hashes[1]))
        with self.assertRaisesRegex(ValueError, 'referencia temporal'):
            store_fixed_filter(project, system, source, corrupted)
        self.assertEqual(project.headers(), [])

    def test_direct_structures_agree_with_constant_exact_recurrence(self):
        source = Signal([1,-1,.5,0,0],origin=-4,metadata={'sample_rate_hz':8000,'time_start_s':.1})
        h = Transfer([.5,.25],[1,-.5],sample_period_s=1/8000)
        wide = Encoding('fixed',5,20)
        formats = FilterFormats(wide,wide,wide,wide)
        expected = []
        for n,value in enumerate(source.values.real):
            previous_x = source.values.real[n-1] if n else 0
            previous_y = expected[-1] if expected else 0
            expected.append(.5*value+.25*previous_x+.5*previous_y)
        for structure in ('direct_i','direct_ii','transposed_ii'):
            request = FixedFilterRequest(formats,structure,trace_states=True)
            result = execute_filter(h,source,request)
            np.testing.assert_array_equal(result.output.values.real,expected)
            np.testing.assert_array_equal(result.reference,expected)
            self.assertEqual(result.output.origin,-4)
            self.assertEqual(result.output.metadata['time_start_s'],.1)
            self.assertEqual(result.document()['output_codes'],[int(value*2**20) for value in expected])
            self.assertTrue(result.document()['state_trace'])

    def test_negative_pole_produces_exact_period_two_with_zero_input(self):
        system=Transfer([1],[1,.75])
        fmt=Encoding('fixed',2,2)
        formats=FilterFormats(fmt,fmt,fmt,fmt)
        request=FixedFilterRequest(formats,'direct_ii',initial=(Fraction(1,4),),tail=10,trace_states=True)
        self.assertEqual(FixedFilterRequest.from_document(request.document()),request)
        result=execute_filter(system,Signal([0],origin=8),request)
        document=result.document()
        self.assertEqual(document['output_codes'],[-1,1]*5+[-1])
        self.assertEqual(document['cycle']['period'],2)
        self.assertEqual(document['cycle']['zero_input_since'],8)
        self.assertTrue(document['cycle']['nonzero_state'])
        from signallab_pc.result_summary import calculation_summary
        text=calculation_summary(document).plain_text()
        self.assertIn('Ciclo confirmado de 2 muestras',text)
        self.assertIn('entrada nula desde n=8',text)
        self.assertIn('RMS/S',text)
        self.assertEqual(document['final_state_codes'],[-1])
        self.assertLess(abs(result.reference[-1]),.02)

    def test_product_and_state_overflows_identify_their_distinct_boundaries(self):
        sample=Encoding('fixed',2,2,'nearest_even')
        state=Encoding('fixed',1,2,'nearest_even')
        product=Encoding('fixed',1,2,'nearest_even',False)
        accum=Encoding('fixed',3,4,'nearest_even')
        formats=FilterFormats(sample,sample,state,state,product,accum)
        source=Signal([1.5,0])
        system=Transfer([1.5,.25],[1])
        result=execute_filter(system,source,FixedFilterRequest(formats,'direct_i',trace_states=True))
        document=result.document()
        self.assertEqual(document['output_codes'],[3,1])
        rows={item['boundary']:item for item in document['conversions']}
        self.assertEqual(rows['product']['overflows'],1)
        self.assertEqual(rows['output']['overflows'],1)
        self.assertEqual(rows['state']['label'],'x[n−1]')
        self.assertEqual(rows['state']['first_overflow'],0)
        self.assertEqual(rows['state']['peak_abs_code'],3)
        with self.assertRaisesRegex(OverflowError,'product .*n=0'):
            execute_filter(system,source,FixedFilterRequest(formats,'direct_i','error'))

    def test_cascade_uses_given_sections_and_atomic_project_lineage(self):
        rows=np.array([[.5,.25,0,1,-.5,0],[.5,0,0,1,.25,0]])
        system=Transfer.from_sos(rows)
        source=Signal([1,0,0,0,0,0])
        fmt=Encoding('fixed',4,18)
        result=execute_filter(system,source,FixedFilterRequest(FilterFormats(fmt,fmt,fmt,fmt)))
        np.testing.assert_array_equal(result.output.values.real,sosfilt(rows,source.values.real))
        project=Project()
        with self.assertRaises(ValueError):
            store_fixed_filter(project,system,source,result,system_id='missing')
        self.assertEqual(project.headers(),[])
        ids=store_fixed_filter(project,system,source,result)
        description = project.describe(ids['result_id'])
        self.assertTrue(description['verified'])
        self.assertEqual(description['signals']['output'], project.describe(ids['signal_id']))
        for role, key in ids['references'].items():
            self.assertEqual(description['signals'][role], project.describe(key))
        unbound = project.add(result.document())
        self.assertEqual(project.describe(unbound)['signals'], {})
        detached = project.add(project.get(ids['result_id']))
        self.assertEqual(project.describe(detached)['signals'], {})
        self.assertEqual(project.get(ids['result_id'])['coefficients'][1]['a_codes'],[2**16,0])
        np.testing.assert_array_equal(project.get(ids['system_id']).sos,rows)
