"""Build a reproducible CAS root calculation from a short form."""

import re

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QVBoxLayout)


METHODS = (
    ('Soluciones reales', 'solve_real', 'Obtiene las raíces reales y las condiciones que correspondan.'),
    ('Soluciones complejas', 'solve', 'Busca en el plano complejo y respeta los supuestos de la hoja.'),
    ('Aproximación numérica', 'nsolve', 'Busca una raíz cerca del valor inicial. El resultado depende de ese valor.'),
)


class CasRootDialog(QDialog):
    def __init__(self, parent, on_submit):
        super().__init__(parent)
        self.on_submit = on_submit
        self.setWindowTitle('Buscar raíces · CAS')
        self.resize(480, 320)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.equation = QPlainTextEdit()
        self.equation.setAccessibleName('Ecuación o expresión')
        self.equation.setPlaceholderText('Ej. x² = 2')
        self.equation.setFixedHeight(77)
        self.variable = QLineEdit('x')
        self.variable.setAccessibleName('Incógnita')
        self.method = QComboBox()
        self.method.setAccessibleName('Método de búsqueda')
        for label, command, _ in METHODS:
            self.method.addItem(label, command)
        self.initial = QLineEdit('1')
        self.initial.setAccessibleName('Valor inicial')
        self.initial.setToolTip('Ingresá un valor como 1, pi/4 o 1+i.')
        form.addRow('Ecuación o expresión', self.equation)
        form.addRow('Incógnita', self.variable)
        form.addRow('Método', self.method)
        form.addRow('Valor inicial', self.initial)
        self.form = form
        layout.addLayout(form)

        self.hint = QLabel()
        self.hint.setObjectName('muted')
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.calculate_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.calculate_button.setText('Buscar raíces')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Cancelar')
        buttons.accepted.connect(self.submit)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.method.currentIndexChanged.connect(self.update_method)
        self.update_method()

    def start(self, equation, variable='x'):
        self.equation.setPlainText(equation)
        self.variable.setText(variable)
        self.error.hide()
        self.open()
        self.equation.setFocus()

    def update_method(self):
        index = self.method.currentIndex()
        _, command, explanation = METHODS[index]
        self.form.setRowVisible(self.initial, command == 'nsolve')
        self.hint.setText('Una expresión sin igualdad se iguala a cero. ' + explanation)
        self.error.hide()

    def submit(self):
        equation = self.equation.toPlainText().strip().rstrip(';').rstrip()
        variable = self.variable.text().strip()
        initial = self.initial.text().strip()
        command = self.method.currentData()
        if not equation:
            self.show_problem('Ingresá la ecuación o expresión.', self.equation)
            return
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', variable):
            self.show_problem('Ingresá un nombre para la incógnita, por ejemplo x o z.', self.variable)
            return
        if command == 'nsolve' and not initial:
            self.show_problem('Ingresá un valor inicial para la aproximación.', self.initial)
            return
        arguments = f'({equation}),{variable}'
        if command == 'nsolve':
            arguments += f',({initial})'
        if self.on_submit(f'{command}({arguments})'):
            self.accept()

    def show_problem(self, message, field):
        self.error.setText(message)
        self.error.show()
        field.setFocus()
