"""Entradas escalares con expresiones y mensajes vinculados al campo."""
import re
from .scalar_expression import constant_value,real_value,integer_value

def _form_label(layout,field):
    from PySide6.QtWidgets import QBoxLayout,QFormLayout,QGridLayout
    # Only inspect public form layouts. Stacked/tab/main-window layouts are
    # not form rows and inspecting their private items can invalidate Qt
    # wrappers owned by an unrelated page.
    if not isinstance(layout,(QFormLayout,QBoxLayout,QGridLayout)):return None
    if isinstance(layout,QFormLayout):
        label=layout.labelForField(field)
        if label is not None and hasattr(label,'text'):return label
    for index in range(layout.count()):
        nested=layout.itemAt(index).layout()
        if nested is not None:
            if label:=_form_label(nested,field):return label
    return None

def _field_label(field, parent):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    if label := _form_label(parent.layout(), field):
        return label
    for label in parent.findChildren(QLabel, options=Qt.FindChildOption.FindDirectChildrenOnly):
        if label.buddy() is field:
            return label
    return None


def _field_context(widget):
    from PySide6.QtWidgets import QMainWindow,QScrollArea,QStackedWidget,QTabWidget
    field = widget
    while field is not None:
        parent = field.parentWidget()
        if isinstance(parent, (QMainWindow, QScrollArea, QStackedWidget, QTabWidget)):
            parent = None
        yield field, parent
        field = parent


def field_label(widget):
    for field, parent in _field_context(widget):
        if parent is not None and (label := _field_label(field, parent)):
            return label
    return None


def field_name(widget):
    if hasattr(widget, 'parentWidget'):
        for field, parent in _field_context(widget):
            if field.accessibleName():
                return field.accessibleName()
            if parent is not None and (label := _field_label(field, parent)):
                return label.text()
    return 'Este campo'

def _scalar_field(widget,reader,expected,default):
    from .validation import invalid
    entered=widget.text().strip()
    source=entered.replace('π','pi').replace('−','-')
    if re.fullmatch(r'[+-]?\d+,\d+',source):source=source.replace(',','.')
    try:
        return default if not source and default is not None else reader(source)
    except (ValueError,SyntaxError,TypeError,ArithmeticError) as exc:
        invalid(widget, str(exc) if entered else 'Ingresá un valor.', expected, value=entered)

def real_field(widget,*,minimum=None,maximum=None,strict=False,default=None):
    from .validation import invalid
    value=_scalar_field(widget, real_value, 'Ejemplos de valores reales: pi/4, 10^(-3), 1e-3 o 1/100.', default)
    if minimum is not None and (value<=minimum if strict else value<minimum):invalid(widget,'valor fuera de rango.',f'Debe ser {"mayor que" if strict else "mayor o igual que"} {minimum}.',value=widget.text())
    if maximum is not None and value>maximum:invalid(widget,'valor fuera de rango.',f'Debe ser menor o igual que {maximum}.',value=widget.text())
    return value

def complex_field(widget,*,default=None):
    return _scalar_field(widget, constant_value, 'Ejemplos de valores reales o complejos: pi/4 o 1+2i.', default)

def integer_field(widget,*,minimum=None,maximum=None,default=None):
    from .validation import invalid
    value=_scalar_field(widget, integer_value, 'Ejemplos de enteros: 4, -3 o 2^8.', default)
    if minimum is not None and value<minimum:invalid(widget,'valor fuera de rango.',f'Ingresá un entero mayor o igual que {minimum}.',value=widget.text())
    if maximum is not None and value>maximum:invalid(widget,'valor fuera de rango.',f'Ingresá un entero menor o igual que {maximum}.',value=widget.text())
    return value


def real_list(text):
    from .scalar_expression import scalar_list
    return scalar_list(text,real_value,label='Valor')


def list_field(widget,reader=constant_value,*,allow_empty=False,maximum=None):
    from .validation import invalid
    from .scalar_expression import scalar_list
    try:return scalar_list(widget.text(),reader,allow_empty=allow_empty,label='Valor',maximum=maximum)
    except ValueError as exc:
        example='2, 4, 2^3' if reader is integer_value else '1/2, pi/4, 10^(-3)'
        invalid(widget,str(exc),'Separá los valores por coma, por ejemplo '+example+'.',value=widget.text())
