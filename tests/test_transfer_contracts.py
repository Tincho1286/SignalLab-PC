"""Independent frequency and recurrence checks at transfer interchange boundaries."""
from unittest import TestCase

import numpy as np
from numpy.testing import assert_allclose,assert_array_equal

from signallab_pc.filters import Transfer,bilinear,from_poles_zeros
from signallab_pc.model import Signal


class TransferContracts(TestCase):
    def test_extreme_common_scales_preserve_monic_coefficients_and_zeros(self):
        tiny = np.nextafter(0., 1.)
        for scale in (tiny, 1j*tiny, complex(tiny, tiny), 1e308+1e308j, -3+5j):
            for domain in ('analog', 'digital'):
                with self.subTest(domain=domain, scale=scale):
                    h = Transfer([0, 1j*scale], [scale, -scale], domain)
                    assert_array_equal(h.b, [0, 1j])
                    assert_array_equal(h.a, [1, -1])
                    assert_array_equal(Transfer.from_document(h.to_document()).b, h.b)

    def test_reject_unrepresentable_components_even_if_the_other_survives(self):
        for divisor in (1e200, 1e200j, 1e200+1e-200j):
            with self.subTest(a0=divisor), self.assertRaisesRegex(ValueError, 'componentes'):
                Transfer([1+1e-200j], [divisor])
        for divisor in (1e-320, 1e-320+1e-320j):
            with self.assertRaisesRegex(ValueError, 'excede'):
                Transfer([1], [divisor])

    def test_complex_quarter_turns_against_explicit_tap_sums(self):
        rng = np.random.default_rng(30012)
        w = np.arange(-8, 9)*np.pi/2
        z = np.tile(np.array([1, 1j, -1, -1j]), 5)[:len(w)]

        def taps(size):
            c = rng.integers(-5, 6, size) + 1j*rng.integers(-5, 6, size)
            c[0] = 1
            return c

        def moments(c):
            terms = [v*z**(-i) for i, v in enumerate(c)]
            return sum(terms), sum(i*v for i, v in enumerate(terms))

        for k in range(160):
            b, a = taps(11), taps(6)
            advance = k % 6
            h = Transfer(b, a, advance=advance)
            v, d = moments(b)
            u, e = moments(a)
            self.assertTrue(np.all((v != 0) & (u != 0)))
            assert_allclose(h.response(w), z**advance*v/u, rtol=1e-13, atol=1e-13)
            assert_allclose(h.group_delay(w), (d/v-e/u).real-advance, rtol=1e-13, atol=1e-13)

    def test_quarter_turns_keep_resonances_distinct_from_actual_poles(self):
        r = np.nextafter(1., 0.)
        w = np.array([[-5, -3, -1], [1, 3, 5]]) * (np.pi / 2)
        for h in (Transfer([1], [1, 0, r]), Transfer.from_sos([[1, 0, 0, 1, 0, r]])):
            # At odd quarter turns z^-2 = -1, hence the logarithmic
            # derivative of the denominator contributes 2r/(1-r).
            assert_array_equal(h.response(w), 1/(1-r))
            assert_array_equal(h.group_delay(w), 2*r/(1-r))
        pole = Transfer([1], [1, 0, 1])
        self.assertTrue(np.isnan(pole.response(w)).all())
        self.assertTrue(np.isnan(pole.group_delay(w)).all())
        cancelled = Transfer([1, 0, 1], [1, -.5, 1, -.5])
        assert_allclose(cancelled.response(w), 1/(1-.5*np.exp(-1j*w)), atol=1e-15)
        assert_allclose(cancelled.group_delay(w), -.2, atol=1e-15)

    def test_centered_fir_nulls_do_not_swallow_neighbouring_frequencies(self):
        notch = Transfer([1, 0, 1], [1], advance=1)
        for w in (np.pi/2, -np.pi/2, 3*np.pi/2):
            self.assertEqual(notch.response(w), 0)
            self.assertTrue(np.isnan(notch.group_delay(w)))
            adjacent = np.nextafter(w, [-np.inf, np.inf])
            assert_allclose(notch.response(adjacent), 2*np.cos(adjacent), rtol=1e-14, atol=0)
        phase = Transfer([1], [1], advance=7)
        assert_array_equal(phase.response(np.arange(5)*np.pi/2), [1, -1j, -1, 1j, 1])
        assert_array_equal(phase.group_delay(np.arange(5)*np.pi/2), -7)

    def test_cardinal_fir_moments_recover_small_terms_and_long_delays(self):
        h = Transfer([2.**60, 1, -2.**60], [1])
        assert_array_equal(h.response([0, 2*np.pi]), 1)
        assert_array_equal(h.group_delay([0, 2*np.pi]), 1 - 2.**61)
        b = np.zeros(8193)
        b[[0, -1]] = [1, -1]
        delayed = Transfer(b, [1])
        w = np.arange(-4, 5)*np.pi/2
        assert_array_equal(delayed.response(w), 0)
        self.assertTrue(np.isnan(delayed.group_delay(w)).all())

    def test_section_delays_survive_polynomial_export_history_and_advance(self):
        rows=[[0,2,0,2,0,0],[0,0,1,1,0,0]]
        h=Transfer.from_sos(rows)
        assert_array_equal(h.b,[0,0,0,1])
        w=np.array([0,.13,1.2,np.pi])
        assert_allclose(h.response(w),np.exp(-3j*w),atol=1e-14)
        assert_allclose(h.group_delay(w),3)
        assert_array_equal(h.apply(Signal([1,2,3,4]),previous_inputs=[6,5,4]).values,[4,5,6,1])
        current=h.to_document()
        legacy=current|{'b':[[1.,0.]]}
        for doc in (current,legacy):
            restored=Transfer.from_document(doc)
            self.assertEqual(restored.to_document(),current)
            assert_array_equal(restored.excitation_response(5).values,[0,0,0,1,0])
        with self.assertRaisesRegex(ValueError,'no coinciden'):
            Transfer.from_document(current|{'b':[[0,0],[1,0]]})
        shifted=Transfer([1],[1],sos=rows,advance=2)
        self.assertEqual(shifted.advance,0)
        assert_array_equal(shifted.b,[0,1])
        assert_allclose(shifted.response(w),np.exp(-1j*w),atol=1e-14)

    def test_reject_loss_of_nonzero_support_in_normalization_and_cascade(self):
        for rows in (
            [[1e-230,0,0,1e120,0,0]],
            [[1,0,0,1e120,1e-230,0]],
            [[1e300,0,0,1e-100,0,0]],
            [[1e-210,0,0,1,0,0]]*2,
            [[1,1e-210,0,1,0,0]]*2,
            [[1,0,0,1,0,1e-210]]*2,
            [[0,1e-210,1,1,0,0]]*2,
        ):
            with self.subTest(rows=rows),self.assertRaisesRegex(ValueError,'rango numérico'):
                Transfer.from_sos(rows)
        # A real cancellation in the middle must still be permitted.
        h=Transfer.from_sos([[1,-1,0,1,0,0],[1,1,0,1,0,0]])
        assert_array_equal(h.b,[1,0,-1])
        assert_array_equal(h.excitation_response(4).values,[1,0,-1,0])
        tiny=Transfer.from_sos([[1e-150,0,0,1,0,0]]*2)
        assert_allclose(tiny.b,[1e-300],atol=0,rtol=1e-15)

    def test_zero_transfer_never_invents_a_time_advance_or_group_delay(self):
        for h in (Transfer([0],[1],advance=2),
                  Transfer([1],[1],sos=[[0,1,0,1,0,0],[0,0,0,1,-.5,0]],advance=3)):
            self.assertEqual(h.advance,0)
            assert_array_equal(h.response([0,.5,np.pi]),[0,0,0])
            self.assertTrue(np.isnan(h.group_delay([0,.5,np.pi])).all())
            assert_array_equal(h.apply(Signal([1,2,3])).values,[0,0,0])

    def test_roundtrip_all_versions_against_complex_frequency_oracle(self):
        models=[
            Transfer([2,3j],[2,-1]),
            Transfer([1,2],[2,-1],advance=2),
            Transfer([1,2],[2,-1],sample_period_s=.001),
            Transfer([1,2],[2,-1],sample_period_s=.001,roc={'mode':'radius','radius':1}),
            Transfer([1,2],[2,1],'analog',roc={'mode':'line','sigma':0}),
        ]
        w=np.array([0,.13,.85,2.])
        q=np.exp(-1j*w)
        expected=[(2+3j*q)/(2-q),np.exp(2j*w)*(1+2*q)/(2-q),
                  (1+2*q)/(2-q),(1+2*q)/(2-q),(1j*w+2)/(2j*w+1)]
        for version,(h,target) in enumerate(zip(models,expected,strict=True),1):
            doc=h.to_document()
            self.assertEqual(doc['version'],version)
            restored=Transfer.from_document(doc)
            self.assertEqual(restored.to_document(),doc)
            assert_allclose(restored.response(w),target,rtol=1e-14)

    def test_invalid_documents_do_not_change_the_source_filter(self):
        source=Transfer.from_sos([[1,.5,0,1,-.25,0]])
        valid=source.to_document()
        for change in (
            {'format':'other'}, {'version':True}, {'version':6}, {'advance':1},
            {'domain':'unknown'}, {'name':[]}, {'b':[]}, {'b':[[1]]},
            {'a':[[True,0]]}, {'a':[[10**500,0]]}, {'b':[[np.inf,0]]},
            {'sos':[[1,1]]}, {'sos':[[1,True,0,1,0,0]]},
            {'b':[[1,0],[.25,0]]}, {'a':[[1,0],[-.125,0]]},
            {'version':2}, {'version':3,'advance':0}, {'sample_period_s':1},
            {'version':4,'advance':0}, {'roc':{'mode':'right'}},
            {'version':4,'advance':0,'roc':{'mode':'radius','radius':0}},
            {'version':4,'advance':0,'roc':{'mode':'line','sigma':1}},
            {'version':4,'advance':0,'roc':{'mode':'right'},'sample_period_s':'1'},
            {'version':5,'advance':0,'roc':{'mode':'left'}},
            {'version':4,'domain':'analog','advance':0,'roc':{'mode':'right'}},
            {'version':5,'domain':'analog','advance':0,'roc':{'mode':'line','sigma':np.nan}},
        ):
            with self.subTest(fields=tuple(change)),self.assertRaises(ValueError):
                Transfer.from_document(valid|change)
        restored=Transfer.from_document(valid)
        assert_allclose(restored.excitation_response(4).values,[1,.75,.1875,.046875])

    def test_recurrence_and_conversion_domain_guards(self):
        x=Signal([1,0,0])
        analog=Transfer([1],[1,1],'analog')
        digital=Transfer([1],[1,-.5])
        for h in (analog,Transfer([1],[1],advance=1)):
            with self.assertRaises(ValueError):
                h.apply(x)
        for coeff in ([],[np.nan],[np.inf]):
            with self.assertRaises(ValueError):
                Transfer(coeff,[1])
        for args in (([1],[0]),([1],[1],'invalid'),([1e308],[1e-4])):
            with self.assertRaises(ValueError):
                Transfer(*args)
        for sos in ([],[[1,2,3]],[[1,2,3,0,1,1]]):
            with self.assertRaises(ValueError):
                Transfer.from_sos(sos)
        for method in (digital.response,digital.group_delay):
            with self.assertRaises(ValueError):
                method([0,np.nan])
        with self.assertRaises(ValueError):
            digital.excitation_response(10,'unknown')
        with self.assertRaises(ValueError):
            from_poles_zeros([0],[np.inf])
        for h,period in ((digital,1),(analog,0),(analog,np.nan),(Transfer([1j],[1,1],'analog'),.1)):
            with self.assertRaises(ValueError):
                bilinear(h,period)
        converted=bilinear(analog,.25)
        w=np.array([.01,.2,1.5])
        assert_allclose(converted.response(w),1/(1+8j*np.tan(w/2)),rtol=1e-13)
        with self.assertRaises(FloatingPointError):
            Transfer([1],[1,-2]).apply(Signal([1e308,0]))
