"""Independent math and model regressions for the first implemented flow."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from signallab_pc.engine import ExpressionError, replace_sample, sequence_from_expression, sequence_from_values
from signallab_pc.storage import load_json, save_json


class FirstFlowTests(unittest.TestCase):
    def test_formula_masks_and_periodic_samples_do_not_silently_change_the_axis(self):
        from signallab_pc.engine import evaluate_expression

        n = np.arange(-5, 6)
        for expression, expected in (
            ('Mod(n-1,3)', (n-1) % 3),
            ('PulseTrain(n,4,4)', np.ones(len(n))),
            ('Step(n-1)*e^(-n)', np.where(n >= 1, np.exp(-n), 0)),
            ('Step(n-1)*Step(-n-1)*(1/n)', np.zeros(len(n))),
            ('RepeatSamples(n,-2,(1,2i,3))', np.array([1, 2j, 3])[(n+2) % 3]),
            ('(1<2)+Step(n)', 1+(n>=0)),
        ):
            with self.subTest(expression=expression):
                np.testing.assert_allclose(evaluate_expression(expression, n), expected, atol=1e-13)
        for expression in ('', 'Repeat(n,k,4)', 'Repeat(t,n,3)', 'RepeatSamples(n,0,())',
                           'RepeatSamples(n,0,(1,2),2)', 'ImpulseTrain(t,2)', 'PulseTrain(n,4)',
                           'Dirac(n,1)', 'sin(n,1)', 'Unknown(n)', 'n in (1,2)'):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                evaluate_expression(expression, n)
        with self.assertRaisesRegex(ValueError, 'enteros'):
            evaluate_expression('RepeatSamples(n,0,(1,2))', np.array([.25, 1.]))
        with self.assertRaisesRegex(ValueError, 'no está definida'):
            evaluate_expression('Step(n-1)*Step(-n-1)/n', n)

    def test_discrete_sample_boundaries_reject_invalid_indices_before_editing(self):
        for origin, count in ((True, 2), (1.5, 2), (0, False), (0, 0), (0, 1.5),
                              (-2**63-1, 1), (2**63-1, 2)):
            with self.subTest(origin=origin, count=count), self.assertRaises(ValueError):
                sequence_from_expression('1', origin, count)
        for text, origin in (('', 0), ('[ ]', 1), ('1', True), ('1,2', 2**63-1)):
            with self.assertRaises(ValueError):
                sequence_from_values(text, origin)
        source = sequence_from_values('1,2,3', -4)
        for index in (-1, 3):
            with self.assertRaises(IndexError):
                replace_sample(source, index, 8)
        np.testing.assert_array_equal(source.values, [1, 2, 3])
        self.assertEqual(source.origin, -4)

    def test_cosine_expression_against_known_values(self):
        signal = sequence_from_expression("cos(pi*x/4)", -2, 5)
        np.testing.assert_allclose(signal.values.real, [0, np.sqrt(0.5), 1, np.sqrt(0.5), 0], atol=1e-14)
        np.testing.assert_allclose(signal.values.imag, 0, atol=1e-14)
        np.testing.assert_array_equal(signal.axis, [-2, -1, 0, 1, 2])

    def test_complex_list_and_origin_are_retained(self):
        signal = sequence_from_values("1, 0, 1+2i, -3", -1)
        np.testing.assert_array_equal(signal.values, [1, 0, 1 + 2j, -3])
        np.testing.assert_array_equal(signal.axis, [-1, 0, 1, 2])

    def test_json_round_trip_preserves_complex_values_and_axis_metadata(self):
        original = sequence_from_values("1+2i, -3i", -2)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "signal.json"
            save_json(original, path)
            restored = load_json(path)
        np.testing.assert_array_equal(restored.values, original.values)
        np.testing.assert_array_equal(restored.axis, original.axis)
        self.assertEqual(restored.units, "n")

    def test_editing_sample_does_not_change_axis(self):
        signal = sequence_from_values("1, 0, -1", -2)
        edited = replace_sample(signal, 1, 2 + 3j)
        np.testing.assert_array_equal(edited.values, [1, 2 + 3j, -1])
        np.testing.assert_array_equal(edited.axis, [-2, -1, 0])

    def test_arbitrary_python_call_is_rejected(self):
        with self.assertRaises(ExpressionError):
            sequence_from_expression("__import__('os').system('whoami')", 0, 1)

    def test_discrete_signal_rejects_fractional_origin(self):
        from signallab_pc.model import Signal
        with self.assertRaises(ValueError):
            Signal(np.array([1]), 0.5, 1, "n")


if __name__ == "__main__":
    unittest.main()
