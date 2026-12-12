"""Method selector shared by tools with two equivalent solution paths."""

from PySide6.QtWidgets import QComboBox, QFormLayout

from .calculation_mode import CalculationMode, METHOD_GUIDANCE


def mount_in_header(field, *, row=None):
    item=field if row is None else row
    form=item.parentWidget().layout()
    field.setProperty('inWorkflowHeader',True)
    if isinstance(form,QFormLayout):
        form.setRowVisible(item,False)


def method_selector():
    selector = QComboBox()
    selector.setProperty('calculationMethodSelector',True)
    # Preserve the first two indices stored by older series sessions.
    selector.addItems(['Algebraico', 'Numérico', 'Automático'])
    selector.setCurrentIndex(2)
    selector.setToolTip('\n'.join(f'{name}. {text}' for name,text in METHOD_GUIDANCE))
    return selector


def selected_method(selector):
    if selector.currentIndex() < 0:
        return CalculationMode.AUTOMATIC
    return (CalculationMode.ALGEBRAIC, CalculationMode.NUMERIC, CalculationMode.AUTOMATIC)[selector.currentIndex()]
