"""Exact fixed-point words and explicit arithmetic conversion boundaries."""

from dataclasses import dataclass
from fractions import Fraction
import re

from .precision import Encoding, binary_point, round_fixed
from .resources import ResourceLimitError


MAX_WORD_BITS = 4096
OVERFLOW_POLICIES = ('saturate', 'wrap', 'error')


def _format(encoding):
    if not isinstance(encoding, Encoding) or encoding.kind != 'fixed':
        raise ValueError('La operación requiere un formato de punto fijo.')
    if encoding.width > MAX_WORD_BITS:
        raise ResourceLimitError(f'Cada palabra admite hasta {MAX_WORD_BITS} bits.')


@dataclass(frozen=True, slots=True)
class FixedWord:
    encoding: Encoding
    code: int

    def __post_init__(self):
        _format(self.encoding)
        low, high = self.encoding.code_range
        if type(self.code) is not int or not low <= self.code <= high:
            raise ValueError('El código entero está fuera del formato indicado.')

    @property
    def value(self) -> Fraction:
        return Fraction(self.code, 1 << self.encoding.fractional_bits)

    @property
    def pattern(self) -> int:
        return self.code % (1 << self.encoding.width)

    @property
    def binary(self) -> str:
        return format(self.pattern, f'0{self.encoding.width}b')

    @property
    def binary_display(self) -> str:
        return binary_point(self.binary,self.encoding.integer_bits)

    @property
    def hexadecimal(self) -> str:
        return format(self.pattern, f'0{(self.encoding.width+3)//4}X')

    @classmethod
    def from_pattern(cls, encoding, source):
        _format(encoding)
        if not isinstance(source, str) or len(source) > encoding.width + 3:
            raise ValueError('Ingresá un patrón binario o hexadecimal de la longitud indicada.')
        if source[:2].lower()=='0b' and '.' in source[2:]:
            integer,_,fraction=source[2:].partition('.')
            if (len(integer),len(fraction))!=(encoding.integer_bits,encoding.fractional_bits):
                raise ValueError(f'El punto binario debe separar los {encoding.integer_bits} bits enteros de los {encoding.fractional_bits} fraccionarios.')
            source=source[:2]+integer+fraction
        if re.fullmatch(r'0[bB][01]+', source):
            base = 2
            digits = encoding.width
        elif re.fullmatch(r'0[xX][0-9a-fA-F]+', source):
            base = 16
            digits = (encoding.width + 3) // 4
        else:
            raise ValueError('Usá 0b para binario o 0x para hexadecimal.')
        bits = int(source, base)
        if len(source) - 2 > digits or bits >= 1 << encoding.width:
            raise ValueError('El patrón excede los bits de la palabra.')
        _, high = encoding.code_range
        code = bits - (1 << encoding.width) if encoding.signed and bits > high else bits
        return cls(encoding, code)


@dataclass(frozen=True, slots=True)
class FixedResult:
    word: FixedWord
    raw_code: int
    overflow: bool


def cast(value: int | Fraction, encoding: Encoding, overflow='saturate') -> FixedResult:
    """Round once, then apply the overflow rule to the signed integer code."""
    _format(encoding)
    if type(value) not in (int, Fraction):
        raise ValueError('Ingresá un entero o un racional exacto.')
    if overflow not in OVERFLOW_POLICIES:
        raise ValueError('Elegí saturación, wraparound o rechazo de overflow.')
    raw = round_fixed(Fraction(value) * (1 << encoding.fractional_bits), encoding.rounding)
    low, high = encoding.code_range
    outside = not low <= raw <= high
    if outside:
        if overflow == 'error':
            raise OverflowError(f'El código redondeado quedó fuera del rango de {encoding.name}.')
        if overflow == 'wrap':
            code = (raw - low) % (1 << encoding.width) + low
        else:
            code = max(low, min(high, raw))
    else:
        code = raw
    return FixedResult(FixedWord(encoding, code), raw, outside)


def operate(operation, left: FixedWord, right: FixedWord, output: Encoding, overflow='saturate') -> FixedResult:
    """Align the operands exactly and round the result only at the chosen destination."""
    if not isinstance(left, FixedWord) or not isinstance(right, FixedWord):
        raise ValueError('Ambos operandos requieren un código y formato de punto fijo.')
    a, b = left.value, right.value
    match operation:
        case 'add':
            exact = a + b
        case 'subtract':
            exact = a - b
        case 'multiply':
            exact = a * b
        case 'divide':
            if not b:
                raise ZeroDivisionError('El divisor de punto fijo es cero.')
            exact = a / b
        case _:
            raise ValueError('Operación de punto fijo desconocida.')
    return cast(exact, output, overflow)


def shift(word: FixedWord, bits: int, output: Encoding, overflow='saturate') -> FixedResult:
    if not isinstance(word, FixedWord) or type(bits) is not int or abs(bits) > MAX_WORD_BITS:
        raise ValueError(f'Indicá una palabra y un desplazamiento entero de hasta ±{MAX_WORD_BITS} bits.')
    factor = Fraction(1 << max(bits, 0), 1 << max(-bits, 0))
    return cast(word.value * factor, output, overflow)


@dataclass(frozen=True, slots=True)
class MACStep:
    product: FixedResult | None
    accumulator: FixedResult

    @property
    def intermediate_overflows(self) -> int:
        return int(self.accumulator.overflow) + int(self.product is not None and self.product.overflow)


def mac(left: FixedWord, right: FixedWord, accumulator: FixedWord, *, product: Encoding | None = None,
        overflow='saturate') -> MACStep:
    """Multiply, optionally cast the product, and cast the sum into the accumulator."""
    if not all(isinstance(word, FixedWord) for word in (left, right, accumulator)):
        raise ValueError('El producto y el acumulador requieren palabras de punto fijo.')
    exact = left.value * right.value
    product_result = cast(exact, product, overflow) if product is not None else None
    subtotal = product_result.word.value if product_result is not None else exact
    total = cast(accumulator.value + subtotal, accumulator.encoding, overflow)
    return MACStep(product_result, total)
