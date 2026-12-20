"""Shared density for the desktop; scientific controls retain their own semantics."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QFormLayout, QLabel, QPlainTextEdit, QSizePolicy, QTextEdit


CONTROL_HEIGHT = 28
SURFACE_MARGIN = 10
SURFACE_GAP = 6
WORKSPACE_MARGIN = 10
SPLITTER_WIDTH = 7
INPUT_WIDTH = 372
FORM_ROW_GAP = 5
FORM_COLUMN_GAP = 10


def configure_parameter_form(form):
    """Respect stacked input forms and give complex editors their own line.

    Qt computes wrapping from the live width and the editors' size hints. No
    field is moved out of its original row, so validation, conditionally
    visible rows and session restoration keep their original contracts.
    """
    wide_editor = (form.property('stackFields') is True or
                   form.rowWrapPolicy() == QFormLayout.RowWrapPolicy.WrapAllRows)
    form.setVerticalSpacing(FORM_ROW_GAP)
    form.setHorizontalSpacing(FORM_COLUMN_GAP)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
    form.setAlignment(Qt.AlignmentFlag.AlignTop)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    for row in range(form.rowCount()):
        item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
        label = item.widget() if item is not None else None
        editor = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
        field = editor.widget() if editor is not None else None
        if isinstance(label, QLabel):
            label.setProperty('parameterLabel', True)
            single_line = bool(label.property('singleLineParameter'))
            label.setWordWrap(not single_line)
            policy = QSizePolicy.Policy.Fixed if single_line else QSizePolicy.Policy.Preferred
            label.setSizePolicy(policy, policy)
            # A composite editor contains controls, not a single scalar. In
            # a narrow input surface a label column takes space from every
            # child, even if Qt thinks the outer widget can be compressed.
            wide_editor |= editor is not None and (editor.layout() is not None or
                field is not None and (bool(field.property('fullWidthParameter')) or
                field.layout() is not None or isinstance(field, (QAbstractItemView, QPlainTextEdit, QTextEdit))))
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows if wide_editor
                          else QFormLayout.RowWrapPolicy.WrapLongRows)
