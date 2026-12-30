"""Independent integer-grid oracles for point-fixed words and arithmetic."""

from fractions import Fraction
import math
import unittest

from signallab_pc.fixed_point import FixedWord, cast, mac, operate, shift
from signallab_pc.precision import Encoding
from signallab_pc.resources import ResourceLimitError


class FixedPointTests(unittest.TestCase):
    def test_binary_point_and_iq_names_preserve_exact_patterns(self):
        signed=Encoding('fixed',2,14)
        all_ones=FixedWord.from_pattern(signed,'0b11.11111111111111')
        self.assertEqual(signed.name,'I2Q14')
        self.assertEqual(all_ones.code,-1)
        self.assertEqual(all_ones.binary_display,'11.11111111111111')
        self.assertEqual(all_ones.binary,'1'*16)
        with self.assertRaisesRegex(ValueError,'punto binario'):
            FixedWord.from_pattern(signed,'0b1.111111111111111')
        unsigned=Encoding('fixed',0,4,signed=False)
        self.assertEqual(unsigned.name,'UI0Q4')
        self.assertEqual(FixedWord.from_pattern(unsigned,'0b.1010').value,Fraction(5,8))
        whole=Encoding('fixed',4,0)
        self.assertEqual(FixedWord.from_pattern(whole,'0b1010.').binary_display,'1010.')

    def test_grid_cast_policies_include_ties_on_both_sides_of_zero(self):
        rounding = {
            'floor': math.floor,
            'ceil': math.ceil,
            'truncate': int,
            'nearest_even': round,
            'nearest_up': lambda value: math.floor(value + Fraction(1, 2)),
            'round': lambda value: (-1 if value < 0 else 1) * math.floor(abs(value) + Fraction(1, 2)),
        }
        for width in range(2, 6):
            for signed in (True, False):
                codes = list(range(-2**(width - 1), 2**(width - 1))) if signed else list(range(2**width))
                for mode, oracle in rounding.items():
                    encoding = Encoding('fixed', 1, width - 1, mode, signed)
                    for quarter_code in range(4*(codes[0]-2), 4*(codes[-1]+2)+1):
                        scaled = Fraction(quarter_code, 4)
                        source = scaled / 2**(width-1)
                        raw = oracle(scaled)
                        nearest = min(codes, key=lambda code: abs(code - raw))
                        congruent = next(code for code in codes if (raw-code) % len(codes) == 0)
                        for policy, expected in [('saturate', nearest), ('wrap', congruent)]:
                            result = cast(source, encoding, policy)
                            self.assertEqual(
                                (result.word.code, result.raw_code, result.overflow),
                                (expected, raw, raw not in codes),
                                (width, signed, mode, policy, source),
                            )

    def test_binary_hex_roundtrip_preserves_signed_and_unsigned_patterns(self):
        for signed in (False, True):
            encoding = Encoding('fixed', int(signed), 5-int(signed), signed=signed)
            for pattern in range(32):
                expected = pattern - 32 if signed and pattern >= 16 else pattern
                word = FixedWord.from_pattern(encoding, f'0b{pattern:05b}')
                self.assertEqual(word.code, expected)
                self.assertEqual(word.value, Fraction(expected, 2**(5-int(signed))))
                self.assertEqual(word, FixedWord.from_pattern(encoding, '0x' + word.hexadecimal))
                self.assertEqual(word.binary, f'{pattern:05b}')
        with self.assertRaises(ValueError):
            FixedWord.from_pattern(encoding, '0x20')
        with self.assertRaises(ValueError):
            FixedWord.from_pattern(encoding, '0b000001')
        for raw in (None, 0b11, b'0x01', '0b' + '0'*100):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, 'patrón binario'):
                FixedWord.from_pattern(encoding, raw)

    def test_operations_align_differently_scaled_operands_and_round_at_destination(self):
        left = FixedWord(Encoding('fixed', 3, 2), -7)
        right = FixedWord(Encoding('fixed', 1, 3, signed=False), 3)
        output = Encoding('fixed', 4, 4, 'nearest_even')
        for operation, expected in [('add', -22), ('subtract', -34), ('multiply', -10), ('divide', -75)]:
            result = operate(operation, left, right, output)
            self.assertEqual(result.word.code, expected)
            self.assertFalse(result.overflow)
        self.assertEqual(shift(left, -3, output).word.code, -4)
        self.assertEqual(shift(right, 4, output).word.code, 96)
        with self.assertRaises(ZeroDivisionError):
            operate('divide', left, FixedWord(right.encoding, 0), output)

    def test_mac_accounts_for_product_accumulator_and_final_cast_separately(self):
        operand = Encoding('fixed', 3, 1)
        accumulator = FixedWord(Encoding('fixed', 5, 2), 1)
        word = FixedWord(operand, 7)
        full = mac(word, word, accumulator)
        reduced = mac(word, word, accumulator, product=operand)
        self.assertEqual(full.accumulator.word.value, Fraction(25, 2))
        self.assertEqual(full.intermediate_overflows, 0)
        self.assertEqual(reduced.accumulator.word.value, Fraction(15, 4))
        self.assertEqual(reduced.intermediate_overflows, 1)
        self.assertTrue(cast(full.accumulator.word.value, operand).overflow)
        wrapped = mac(word, word, FixedWord(operand, 7), overflow='wrap')
        self.assertEqual(wrapped.accumulator.word.value, 0)
        self.assertEqual(wrapped.intermediate_overflows, 1)

    def test_words_beyond_ieee_significand_keep_the_low_bit(self):
        wide = Encoding('fixed', 95, 15)
        original = FixedWord(wide, 2**100 + 1)
        duplicate = FixedWord.from_pattern(wide, '0x' + original.hexadecimal)
        result = operate('subtract', duplicate, FixedWord(wide, 2**100), wide)
        self.assertEqual(result.word.code, 1)
        with self.assertRaises(OverflowError):
            cast(2**95, wide, 'error')
        with self.assertRaises(ResourceLimitError):
            FixedWord(Encoding('fixed', 4097, 0), 0)
