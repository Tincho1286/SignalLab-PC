"""Time-domain oracles independent of direct-form and cascade recurrences."""
from fractions import Fraction
from math import comb
from unittest import TestCase

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from signallab_pc.control import discrete_response_parts
from signallab_pc.experimental_dsp import StreamingFilter, filter_record
from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock, concatenate_blocks
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.temporal_analysis import step_metrics, suggest_window


def lowpass(r, m):
    return Transfer([(1-r)**m], [comb(m, k)*(-r)**k for k in range(m+1)])


def impulse(r, m, count):
    return np.array([(1-r)**m*comb(n+m-1, m-1)*r**n for n in range(count)])


class RepeatedResponses(TestCase):
    def test_step_impulse_and_settling_match_negative_binomial_sums(self):
        for r, m in ((1023/1024, 5), (63/64, 8), (7/8, 12), (.75, 16)):
            with self.subTest(r=r, m=m):
                h = lowpass(r, m)
                n = suggest_window(h)['count']
                expected = impulse(r, m, n)
                actual = h.excitation_response(n, 'impulse')
                self.assertEqual(actual.metadata['realization'], 'repeated_factors')
                assert_allclose(actual.values, expected, rtol=2e-13)
                step = h.excitation_response(n, 'step')
                target = np.cumsum(expected)
                assert_allclose(step.values, target, rtol=2e-13)
                self.assertGreaterEqual(target[-1], .999)
                metrics = step_metrics(h, step)
                self.assertEqual(metrics['settling_from_start'], int(np.searchsorted(target, .98)))
                self.assertEqual(metrics['overshoot_percent'], 0)

    def test_previous_outputs_keep_a_constant_operating_point(self):
        h = lowpass(63/64, 8)
        source = Signal(np.ones(2000), origin=37)
        total, forced, natural = discrete_response_parts(h, source, [], [1]*8)
        assert_array_equal(total.values, 1)
        assert_allclose(forced.values + natural.values, total.values, atol=3e-14, rtol=0)
        self.assertEqual(total.origin, 37)
        self.assertFalse(total.metadata['initial_rest'])

    def test_history_with_distinct_repeated_pairs_and_a_delayed_input(self):
        a = np.convolve([1, 0, .25], [1, 0, .25])
        a = np.convolve(a, [1, -.5])
        h = Transfer([0, .5, -.25], a)
        x = np.arange(24) % 5 - 2
        previous = [2, -3, 5, -1, 1]
        past_x = [-1, 3]
        y = list(map(Fraction, reversed(previous)))
        for i in range(len(x)):
            v = Fraction(int(x[i-1]) if i else past_x[0], 2)
            v -= Fraction(int(x[i-2]) if i>=2 else past_x[1-i], 4)
            y.append(v - sum(Fraction(c)*y[-k] for k,c in enumerate(a[1:], 1)))
        actual = h.apply(Signal(x), past_x, previous)
        assert_allclose(actual.values, list(map(float, y[len(previous):])), atol=1e-14, rtol=0)

    def test_stream_partition_resume_and_legacy_initial_forcing(self):
        context = ExperimentalContext(ExperimentalClock(64., -17, 2.125, 'synthetic'), center_hz=100e6)
        plan = StreamingFilter(lowpass(63/64, 8))
        n = 6200
        x = np.ones(n)*(1+2j)
        expected = (1+2j)*np.cumsum(impulse(63/64, 8, n))
        block = lambda start, end: SampleBlock(x[start:end], -17+start, context)
        first, state = plan.process(block(0, 1))
        second, state = plan.process(block(1, 137), state)
        last, final = plan.process(block(137, n), state)
        replay, resumed = plan.process(block(137, n), initial_state=state.memory)
        self.assertEqual(final.memory, resumed.memory)
        self.assertEqual(final.next_index, n-17)
        record = concatenate_blocks([block(0, n)], max_samples=n)
        finite = filter_record(record, lowpass(63/64, 8), block_size=31)
        metadata = finite.metadata['experimental_filter']
        self.assertEqual(metadata['filter_sha256'], plan.digest)
        self.assertEqual(metadata['state_shape'], [len(final.memory)])
        self.assertEqual(len(metadata['repeated_factors']), 8)
        assert_array_equal([complex(*pair) for pair in metadata['final_state']], final.memory)
        assert_allclose(finite.values, expected, rtol=2e-13)
        assert_array_equal(last.values, replay.values)
        assert_allclose(np.r_[first.values, second.values, last.values], expected, rtol=2e-13)
        legacy = StreamingFilter(lowpass(.5, 2))
        initial, carry = legacy.process(SampleBlock([0.], -17, context), initial_state=[1, 2])
        tail, _ = legacy.process(SampleBlock(np.zeros(3), -16, context), carry)
        assert_array_equal(np.r_[initial.values, tail.values], [1, 3, 2.75, 2])

    def test_cancelled_stream_modes_only_act_on_initial_conditions(self):
        context = ExperimentalContext(ExperimentalClock(64., 0, 0., 'synthetic'))
        a = lowpass(63/64, 8).a
        data = np.random.default_rng(40).standard_normal(2500)
        block = SampleBlock(data, 0, context)
        identity = StreamingFilter(Transfer(a, a))
        result, _ = identity.process(block)
        assert_array_equal(result.values, data)
        # Cancel one of three modes. The natural response retains all three.
        h = Transfer([1, -.5], [1, -1.5, .75, -.125])
        stream = StreamingFilter(h)
        output, state = stream.process(SampleBlock(data[:17], 0, context), initial_state=[1,0,0])
        tail, _ = stream.process(SampleBlock(data[17:], 17, context), state)
        expected = np.convolve(data, impulse(.5, 2, len(data))*4)[:len(data)]
        expected += impulse(.5, 3, len(data))*8
        assert_allclose(np.r_[output.values, tail.values], expected, atol=5e-15, rtol=1e-14)
        total, forced, natural = discrete_response_parts(h, Signal(data), [-2], [])
        assert_allclose(total.values, expected, atol=5e-15, rtol=1e-14)
        assert_allclose(total.values, forced.values + natural.values, atol=5e-15, rtol=1e-14)

    def test_difference_equation_and_stored_history(self):
        from signallab_pc.difference_equations import numerical
        h = lowpass(63/64, 8)
        coefficients = [str(Fraction(c.real)) for c in h.a]
        result = numerical(dict(coefficients=coefficients, start=0, count=500,
                                rest=False, initial=['1']*8, expression='1/2^48'))
        assert_array_equal([complex(*v) for v in result['numeric_samples']], np.ones(500))
