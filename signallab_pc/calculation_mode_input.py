"""Method selector shared by tools with two equivalent solution paths."""

from PySide6.QtWidgets import QComboBox

from .calculation_mode import CalculationMode


def method_selector():
    selector = QComboBox()
    # Preserve the first two indices stored by older series sessions.
    selector.addItems(['Algebraico', 'Numérico', 'Automático'])
    selector.setCurrentIndex(2)
    selector.setToolTip('Automático intenta el método algebraico durante 30 segundos. '
                        'Si se agota el plazo, calcula y señala una aproximación numérica.')
    return selector


def selected_method(selector):
    if selector.currentIndex() < 0:
        return CalculationMode.AUTOMATIC
    return (CalculationMode.ALGEBRAIC, CalculationMode.NUMERIC, CalculationMode.AUTOMATIC)[selector.currentIndex()]
