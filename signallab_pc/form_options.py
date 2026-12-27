"""Progressive disclosure that preserves active input values and field metadata."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QLineEdit, QSizePolicy, QToolButton, QWidget


def automatic_entry(rule):
    field = QLineEdit()
    field.setPlaceholderText('Automático')
    field.setToolTip(f'Con el campo vacío, {rule} Un valor escrito tiene prioridad.')
    return field


class AdvancedOptions:
    def __init__(self, form, fields=()):
        self.main = form
        self.button = QToolButton()
        self.button.setObjectName('advancedOptions')
        self.button.setText('Opciones avanzadas')
        self.button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.button.setCheckable(True)
        self.button.setToolTip('Ajustes adicionales. Los valores cargados se conservan al plegar la sección.')
        self.body = QWidget()
        self.body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.body._open_advanced_options = lambda: self.button.setChecked(True)
        self.form = QFormLayout(self.body)
        self.form.setContentsMargins(10, 0, 0, 0)
        self.form.setRowWrapPolicy(form.rowWrapPolicy())
        self.form.setProperty('stackFields', True)
        self.rows = {}
        form.addRow(self.button)
        form.addRow(self.body)
        for field in fields:
            self.take(field)
        self.button.toggled.connect(self.refresh)
        self.refresh()

    def take(self, field):
        shown = self.main.isRowVisible(field)
        row = self.main.takeRow(field)
        if row.labelItem is None:
            self.form.addRow(field)
        else:
            self.form.addRow(row.labelItem.widget(), field)
        self.rows[field] = shown
        if shown and field.property('calculationInput') is None:
            field.setProperty('calculationInput', True)
        self.form.setRowVisible(field, shown)

    def set_relevant(self, field, shown):
        if field in self.rows:
            self.rows[field] = shown
            self.form.setRowVisible(field, shown)
            self.refresh()
        else:
            self.main.setRowVisible(field, shown)
        field.setProperty('calculationInput', shown)

    def refresh(self, *_):
        # A caller may also add its own nested rows directly, as in campaign settings.
        relevant = any(self.rows.values()) if self.rows else self.form.rowCount() > 0
        opened = self.button.isChecked()
        self.button.setArrowType(Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow)
        self.button.setVisible(relevant)
        self.body.setVisible(relevant and opened)
