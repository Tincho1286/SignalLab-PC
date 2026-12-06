"""Entradas escalares con expresiones y mensajes vinculados al campo."""
import re
from .scalar_expression import constant_value,real_value,integer_value

def _form_label(layout,field):
    if layout is None:return None
    if hasattr(layout,'labelForField'):
        label=layout.labelForField(field)
        if label is not None and hasattr(label,'text'):return label.text()
    for index in range(layout.count()):
        nested=layout.itemAt(index).layout()
        if nested is not None:
            if label:=_form_label(nested,field):return label
    return None

def field_name(widget):
    if not hasattr(widget, 'parentWidget'):
        return 'Este campo'
    field = widget
    while field is not None:
        if field.accessibleName():
            return field.accessibleName()
        parent = field.parentWidget()
        if parent is not None:
            if label:=_form_label(parent.layout(),field):return label
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QLabel
            for label in parent.findChildren(QLabel,options=Qt.FindChildOption.FindDirectChildrenOnly):
                if label.buddy() is field:return label.text()
        field = parent
    return 'Este campo'

def _scalar_field(widget,reader,detail,expected,default):
    from .validation import invalid
    entered=widget.text().strip()
    source=entered.replace('π','pi').replace('−','-')
    if re.fullmatch(r'[+-]?\d+,\d+',source):source=source.replace(',','.')
    try:
        return default if not source and default is not None else reader(source)
    except (ValueError,SyntaxError,TypeError,ArithmeticError) as exc:
        invalid(widget,detail,str(exc)+' '+expected,value=entered)

def real_field(widget,*,minimum=None,maximum=None,strict=False,default=None):
    from .validation import invalid
    value=_scalar_field(widget,real_value,'no se pudo interpretar el valor.','Ingresá una constante real finita: pi/4, 10^(-3), 1e-3 o 1/100.',default)
    if minimum is not None and (value<=minimum if strict else value<minimum):invalid(widget,'valor fuera de rango.',f'Debe ser {"mayor que" if strict else "mayor o igual que"} {minimum}.',value=widget.text())
    if maximum is not None and value>maximum:invalid(widget,'valor fuera de rango.',f'Debe ser menor o igual que {maximum}.',value=widget.text())
    return value

def complex_field(widget,*,default=None):
    return _scalar_field(widget,constant_value,'no se pudo interpretar el valor.','Ingresá una constante real o compleja finita, como pi/4 o 1+2i.',default)

def integer_field(widget,*,minimum=None,maximum=None,default=None):
    from .validation import invalid
    value=_scalar_field(widget,integer_value,'debe ser entero, sin parte decimal.','Ingresá un entero o una expresión exacta como 2^8.',default)
    if minimum is not None and value<minimum:invalid(widget,'valor fuera de rango.',f'Ingresá un entero mayor o igual que {minimum}.',value=widget.text())
    if maximum is not None and value>maximum:invalid(widget,'valor fuera de rango.',f'Ingresá un entero menor o igual que {maximum}.',value=widget.text())
    return value


def real_list(text):
    from .systems_panel import parse_list

    values=tuple(complex(value) for value in parse_list(text))
    if any(value.imag for value in values):
        raise ValueError('Ingresá coordenadas reales.')
    return tuple(value.real for value in values)
