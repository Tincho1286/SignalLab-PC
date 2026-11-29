"""Shared application boundary for exact fixed-point operations."""

from dataclasses import dataclass
from fractions import Fraction
import re

from .execution import ExecutionContext
from .fixed_point import MAX_WORD_BITS, OVERFLOW_POLICIES, FixedResult, FixedWord, cast, mac, operate, shift
from .operation_provenance import encoded_digest, settings_digest
from .precision import Encoding, ratio_text


BINARY_OPERATIONS = ('add', 'subtract', 'multiply', 'divide')
OPERATIONS = ('convert', *BINARY_OPERATIONS, 'shift', 'mac')
# Use hex for extended intermediate codes near Python's decimal length limit.
_RAW_HEX_THRESHOLD_BITS = 4096


def parse_rational(text):
    """Read a bounded exact literal without a float or symbolic evaluation."""
    if not isinstance(text, str) or len(text) > 2*MAX_WORD_BITS:
        raise ValueError('El valor exacto es demasiado largo.')
    text = text.strip()
    ratio = re.fullmatch(r'([+-]?[0-9]{1,1234})\s*/\s*([0-9]{1,1234})', text)
    decimal = re.fullmatch(r'[+-]?(?:[0-9]{1,1234}(?:\.[0-9]{0,1234})?|\.[0-9]{1,1234})(?:[Ee]([+-]?[0-9]{1,4}))?', text)
    if ratio is not None:
        numerator, denominator = map(int, ratio.groups())
        if denominator == 0:
            raise ValueError('El denominador debe ser distinto de cero.')
        value = Fraction(numerator, denominator)
    elif decimal is not None and abs(int(decimal[1] or 0)) <= 1234:
        value = Fraction(text)
    else:
        raise ValueError('Ingresá un entero, decimal finito o fracción p/q.')
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_WORD_BITS:
        raise ValueError(f'El numerador y el denominador admiten hasta {MAX_WORD_BITS} bits.')
    return value


def format_document(encoding):
    return {'integer_bits': encoding.integer_bits, 'fractional_bits': encoding.fractional_bits,
            'rounding': encoding.rounding, 'signed': encoding.signed}


def read_format(document):
    if (not isinstance(document, dict)
        or set(document) != {'integer_bits', 'fractional_bits', 'rounding', 'signed'}
        or type(document['integer_bits']) is not int or type(document['fractional_bits']) is not int
        or not 1 <= document['integer_bits'] + document['fractional_bits'] <= MAX_WORD_BITS):
        raise ValueError('El formato requiere bits enteros y fraccionarios, redondeo y signo.')
    return Encoding('fixed', **document)


def word_document(word):
    return {'format': format_document(word.encoding), 'pattern': '0x' + word.hexadecimal}


def read_word(document):
    if not isinstance(document, dict) or set(document) != {'format', 'pattern'}:
        raise ValueError('Cada operando requiere un formato y un patrón binario o hexadecimal.')
    return FixedWord.from_pattern(read_format(document['format']), document['pattern'])


@dataclass(frozen=True, slots=True)
class FixedRequest:
    operation: str
    output: Encoding
    operands: tuple[FixedWord, ...] = ()
    overflow: str = 'saturate'
    value: Fraction | None = None
    bits: int | None = None
    product: Encoding | None = None

    def __post_init__(self):
        if self.operation not in OPERATIONS or self.overflow not in OVERFLOW_POLICIES:
            raise ValueError('Operación o política de desborde desconocida.')
        count = 3 if self.operation == 'mac' else 2 if self.operation in BINARY_OPERATIONS else int(
            self.operation == 'shift' or self.operation == 'convert' and self.value is None
        )
        if (type(self.operands) is not tuple or len(self.operands) != count
                or any(not isinstance(word, FixedWord) for word in self.operands)):
            raise ValueError(f'Esta operación requiere {count} palabras de entrada.')
        if self.value is not None and (self.operation != 'convert' or type(self.value) is not Fraction
                or max(self.value.numerator.bit_length(), self.value.denominator.bit_length()) > MAX_WORD_BITS):
            raise ValueError('El valor racional está fuera del formato de la solicitud.')
        if self.operation == 'shift':
            if type(self.bits) is not int or abs(self.bits) > MAX_WORD_BITS:
                raise ValueError(f'Ingresá un desplazamiento entero de hasta ±{MAX_WORD_BITS} bits.')
        elif self.bits is not None:
            raise ValueError('El desplazamiento sólo corresponde a la operación shift.')
        if self.product is not None and self.operation != 'mac':
            raise ValueError('El formato intermedio de producto sólo corresponde a MAC.')
        for encoding in (self.output,) if self.product is None else (self.output, self.product):
            if not isinstance(encoding, Encoding) or encoding.kind != 'fixed' or encoding.width > MAX_WORD_BITS:
                raise ValueError('Cada formato de salida o de producto debe tener de 1 a 4096 bits.')

    def document(self):
        result = {'schema': 1, 'operation': self.operation, 'output': format_document(self.output),
                  'overflow': self.overflow, 'operands': [word_document(word) for word in self.operands]}
        if self.value is not None:
            result['value'] = str(self.value)
        if self.bits is not None:
            result['bits'] = self.bits
        if self.product is not None:
            result['product'] = format_document(self.product)
        return result

    @classmethod
    def from_document(cls, document):
        required = {'schema', 'operation', 'output', 'operands', 'overflow'}
        if (not isinstance(document, dict) or not required <= document.keys()
                or document.keys() - required - {'value', 'bits', 'product'}
                or type(document['schema']) is not int or document['schema'] != 1
                or not isinstance(document['operands'], list) or len(document['operands']) > 3):
            raise ValueError('La solicitud requiere schema 1, operación, salida, operandos y política de desborde.')
        return cls(document['operation'], read_format(document['output']),
                   tuple(read_word(word) for word in document['operands']), document['overflow'],
                   parse_rational(document['value']) if 'value' in document else None,
                   document.get('bits'), read_format(document['product']) if 'product' in document else None)


def _cast_document(result):
    word = result.word
    return {**word_document(word), 'binary': word.binary, 'binary_display': word.binary_display, 'code': str(word.code),
            'raw_code': hex(result.raw_code) if result.raw_code.bit_length() >= _RAW_HEX_THRESHOLD_BITS else str(result.raw_code),
            'value': ratio_text(word.value), 'overflow': result.overflow}


@dataclass(frozen=True, slots=True)
class FixedExecution:
    request: FixedRequest
    output: FixedResult
    product: FixedResult | None = None
    accumulator: FixedResult | None = None

    def document(self):
        request = self.request.document()
        return {'schema': 1, 'kind': 'fixed-point', 'request': request, 'request_sha256': settings_digest(request),
                'output': _cast_document(self.output),
                'product': _cast_document(self.product) if self.product is not None else None,
                'accumulator': _cast_document(self.accumulator) if self.accumulator is not None else None,
                'intermediate_overflows': sum(bool(result and result.overflow) for result in (self.product, self.accumulator)),
                'final_overflow': self.output.overflow}


def run_fixed(request: FixedRequest, *, context=None) -> FixedExecution:
    ctx = context if context is not None else ExecutionContext()
    product, accumulator = None, None
    # The largest intermediate is a product of two denominators bounded by MAX_WORD_BITS.
    work_bytes = 32768 + 16*sum(word.encoding.width for word in request.operands)
    with ctx.reserve(work_bytes):
        args = request.output, request.overflow
        match request.operation:
            case 'convert':
                value = request.operands[0].value if request.value is None else request.value
                output = cast(value, *args)
            case 'shift':
                output = shift(request.operands[0], request.bits, *args)
            case 'mac':
                step = mac(*request.operands, product=request.product, overflow=request.overflow)
                product, accumulator = step.product, step.accumulator
                output = cast(accumulator.word.value, *args)
            case _:
                output = operate(request.operation, *request.operands, *args)
        ctx.checkpoint()
    return FixedExecution(request, output, product, accumulator)


def store_fixed(project, result: FixedExecution, *, context=None, tool=None):
    ctx = context if context is not None else ExecutionContext()
    ctx.checkpoint()
    document = result.document()
    operation = 'Punto fijo · ' + result.request.operation
    digest = encoded_digest('calculation', document, ctx.checkpoint)
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        return staged.add(document, title=operation, operation=operation, tool=tool,
                          verification=(digest, (), ctx.checkpoint))
