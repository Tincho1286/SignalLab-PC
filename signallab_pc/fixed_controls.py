"""Structured controls for the exact fixed-point study in Quantization."""

from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QGroupBox, QLabel, QLineEdit, QWidget

from .fixed_application import FixedRequest, parse_rational
from .fixed_point import MAX_WORD_BITS, FixedWord, cast
from .numeric_input import integer_field
from .precision import Encoding
from .validation import invalid


_OPERATIONS = (
    ('Convertir un valor o patrón', 'convert'), ('Sumar A + B', 'add'),
    ('Restar A − B', 'subtract'), ('Multiplicar A × B', 'multiply'),
    ('Dividir A / B', 'divide'), ('Desplazar A', 'shift'),
    ('Multiplicar y acumular C + A × B', 'mac'),
)
_ROUNDINGS = (
    ('Al más próximo · empate al par', 'nearest_even'),
    ('Al más próximo · empate lejos de cero', 'round'),
    ('Al más próximo · empate hacia +∞', 'nearest_up'),
    ('Hacia cero', 'truncate'), ('Hacia −∞', 'floor'), ('Hacia +∞', 'ceil'),
)


def _choices(items):
    combo = QComboBox()
    for label, value in items:
        combo.addItem(label, value)
    return combo


def _form(widget):
    form = QFormLayout(widget)
    form.setProperty('stackFields', True)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
    return form


class FixedControls(QWidget):
    def __init__(self):
        super().__init__()
        self.fields = {}
        form = _form(self)
        self.operation = self.fields['operation'] = _choices(_OPERATIONS)
        form.addRow('Operación', self.operation)
        self.output = QGroupBox('Formato del resultado')
        self._add_format(_form(self.output), 'output', 2, 6, rounding=True)
        form.addRow(self.output)
        self.overflow = self.fields['overflow'] = _choices((
            ('Saturar en el límite', 'saturate'), ('Volver al otro extremo · wraparound', 'wrap'),
            ('Detener si desborda', 'error'),
        ))
        form.addRow('Si el valor desborda', self.overflow)
        self.values = []
        self.operand_groups = []
        for prefix, title, default in (('a', 'Entrada A', '3/8'), ('b', 'Entrada B', '1/2'),
                                        ('accumulator', 'Acumulador C', '0')):
            group = QGroupBox(title)
            settings = _form(group)
            value = self.fields[prefix + '_value'] = QLineEdit(default)
            value.setPlaceholderText('1/2, 0.5, 0b00.100000 o 0x20')
            value.setAccessibleName(title)
            value.setToolTip('Ingresá un decimal, una fracción o un patrón con prefijo 0b o 0x. El punto binario separa los bits enteros de los fraccionarios.')
            settings.addRow('Valor o patrón', value)
            self.operand_groups.append(group)
            self.values.append((prefix, value))
            if prefix == 'accumulator':
                self._add_format(settings, prefix, 6, 10, rounding=True)
            else:
                custom = self.fields[prefix + '_custom'] = QCheckBox('Usar su propio formato')
                settings.addRow(custom)
                box = QWidget()
                self._add_format(_form(box), prefix, 2, 6)
                settings.addRow(box)
                custom.toggled.connect(box.setVisible)
                box.hide()
            form.addRow(group)
        self.bits = self.fields['bits'] = QLineEdit('1')
        form.addRow('Desplazamiento en bits', self.bits)
        self.product_switch = self.fields['round_product'] = QCheckBox('Convertir el producto antes de sumar')
        form.addRow(self.product_switch)
        self.product_group = QGroupBox('Formato intermedio del producto')
        self._add_format(_form(self.product_group), 'product', 4, 12, rounding=True)
        form.addRow(self.product_group)
        self.hint = QLabel()
        self.hint.setObjectName('muted')
        self.hint.setWordWrap(True)
        form.addRow(self.hint)
        self.operation.currentIndexChanged.connect(self._update)
        self.product_switch.toggled.connect(self._update)
        self._update()

    def _add_format(self, form, prefix, integer, fraction, *, rounding=False):
        signed = self.fields[prefix + '_signed'] = _choices((('Con signo · IQ', True), ('Sin signo · UIQ', False)))
        integer_field_widget = self.fields[prefix + '_integer'] = QLineEdit(str(integer))
        fraction_field = self.fields[prefix + '_fraction'] = QLineEdit(str(fraction))
        form.addRow('Representación', signed)
        form.addRow('Bits enteros', integer_field_widget)
        form.addRow('Bits fraccionarios', fraction_field)
        integer_field_widget.setToolTip('En IQ este valor incluye el bit de signo. En UIQ puede ser cero.')
        if rounding:
            selector = self.fields[prefix + '_rounding'] = _choices(_ROUNDINGS)
            form.addRow('Redondeo', selector)

    def _update(self, *_):
        operation = self.operation.currentData()
        unary = operation in ('convert', 'shift')
        mac = operation == 'mac'
        self.operand_groups[1].setVisible(not unary)
        self.operand_groups[2].setVisible(mac)
        self.layout().setRowVisible(self.bits, operation == 'shift')
        self.product_switch.setVisible(mac)
        self.product_group.setVisible(mac and self.product_switch.isChecked())
        hints = {
            'convert': 'Un decimal o fracción se convierte directamente al formato de salida. Para leer un patrón, indicá su formato de origen si es diferente.',
            'shift': 'Un desplazamiento positivo multiplica por una potencia de dos, uno negativo divide. Se aplica el redondeo elegido al convertir la salida.',
            'mac': 'La suma se convierte al formato del acumulador. Después se convierte una vez al formato final.',
        }
        self.hint.setText(hints.get(operation, 'A y B deben poder almacenarse exactamente en sus formatos. El redondeo se aplica al convertir el resultado.'))

    def _encoding(self, prefix):
        signed = self.fields[prefix + '_signed'].currentData()
        fields = self.fields
        integer = integer_field(fields[prefix + '_integer'], minimum=int(signed), maximum=MAX_WORD_BITS)
        fraction = integer_field(fields[prefix + '_fraction'], minimum=0, maximum=MAX_WORD_BITS)
        if not 1 <= integer+fraction <= MAX_WORD_BITS:
            invalid(fields[prefix + '_fraction'], 'la longitud total está fuera de rango.',
                    f'La suma de ambos campos debe quedar entre 1 y {MAX_WORD_BITS} bits.')
        rounding = fields[prefix + '_rounding'].currentData() if prefix + '_rounding' in fields else 'nearest_even'
        return Encoding('fixed', integer, fraction, rounding, signed)

    def _word(self, index, output):
        prefix, widget = self.values[index]
        custom = index == 2 or self.fields[prefix + '_custom'].isChecked()
        encoding = self._encoding(prefix) if custom else output
        text = widget.text().strip()
        try:
            if text.lower().startswith(('0b', '0x')):
                return FixedWord.from_pattern(encoding, text)
            exact = parse_rational(text)
            word = cast(exact, encoding, 'error').word
            if word.value != exact:
                raise ValueError(f'{text} no se representa exactamente en {encoding.name}.')
            return word
        except (ValueError, OverflowError) as exc:
            invalid(widget, str(exc), 'Usá un patrón válido, aumentá los bits o convertí el valor primero.')

    def request(self):
        operation = self.operation.currentData()
        output = self._encoding('output')
        policy = self.overflow.currentData()
        if operation == 'convert':
            widget = self.values[0][1]
            text = widget.text().strip()
            if text.lower().startswith(('0b', '0x')):
                return FixedRequest(operation, output, (self._word(0, output),), policy)
            try:
                value = parse_rational(text)
            except ValueError as exc:
                invalid(widget, str(exc))
            return FixedRequest(operation, output, overflow=policy, value=value)
        if operation == 'shift':
            bits = integer_field(self.bits, minimum=-MAX_WORD_BITS, maximum=MAX_WORD_BITS)
            return FixedRequest(operation, output, (self._word(0, output),), policy, bits=bits)
        count = 3 if operation == 'mac' else 2
        operands = tuple(self._word(index, output) for index in range(count))
        product = self._encoding('product') if count == 3 and self.product_switch.isChecked() else None
        return FixedRequest(operation, output, operands, policy, product=product)
