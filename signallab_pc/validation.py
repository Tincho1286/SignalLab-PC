"""Errors tied to the editable field; entered text is never discarded."""
from contextlib import contextmanager
from contextvars import ContextVar
from weakref import ref

_PASSIVE=ContextVar('passive_field_validation',default=False)


@contextmanager
def passive_fields():
    """Live hints may parse drafts, but must not select text or steal focus."""
    token=_PASSIVE.set(True)
    try:yield
    finally:_PASSIVE.reset(token)


class FieldError(ValueError):
    def __init__(self, message, field=None):
        super().__init__(message)
        self.field_ref = ref(field) if field is not None else None

    def field(self):
        return self.field_ref() if self.field_ref is not None else None


def _set_error_state(widget, active):
    from PySide6.QtCore import QCoreApplication, QEvent
    from .desktop_metrics import align_parameter_row
    from .numeric_input import field_label

    # Forms may associate a label with the editor so both halves of the row
    # follow the same validation and correction lifecycle.
    label_ref = getattr(widget, '_input_error_label', None)
    label = label_ref() if label_ref is not None else field_label(widget)
    for control in (widget, label):
        if control is not None and bool(control.property('inputError')) != active:
            control.setProperty('inputError', active)
            control.style().unpolish(control)
            control.style().polish(control)
            # QLabel caches its size hint. Recalculate it with the new border
            # and padding before the form lays out the text.
            QCoreApplication.sendEvent(control, QEvent(QEvent.Type.StyleChange))
            control.update()
    if label is not None:
        align_parameter_row(label, widget)


def clear_field(widget):
    if not widget.property('inputError'):
        return
    widget.setToolTip(getattr(widget, '_input_help_tip', widget.toolTip()))
    _set_error_state(widget, False)
    issue = getattr(widget, '_input_issue_ref', None)
    issue = issue() if issue is not None else None
    if issue is not None and issue.field() is widget:
        issue.clear()


def mark_field(widget, message):
    if not getattr(widget, '_input_clear_bound', False):
        for name in ('textChanged', 'currentIndexChanged', 'valueChanged', 'toggled'):
            signal = getattr(widget, name, None)
            if signal is not None:
                signal.connect(lambda *_: clear_field(widget))
                widget._input_clear_bound = True
                break
        if not getattr(widget,'_input_clear_bound',False):
            model=getattr(widget,'model',None)
            if hasattr(model,'dataChanged') and hasattr(model,'modelReset'):
                model.dataChanged.connect(lambda *_:clear_field(widget))
                model.modelReset.connect(lambda *_:clear_field(widget))
                widget._input_clear_bound=True
    if not widget.property('inputError'):
        widget._input_help_tip = widget.toolTip()
    widget.setToolTip(message)
    _set_error_state(widget, True)


def reveal_field(widget):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QScrollArea,QTabWidget
    tabs=[]
    parent = widget.parentWidget()
    while parent is not None:
        open_options = getattr(parent, '_open_advanced_options', None)
        if open_options is not None:
            open_options()
        if isinstance(parent,QTabWidget):
            for index in range(parent.count()):
                page=parent.widget(index)
                if page is widget or page.isAncestorOf(widget):
                    if parent.isTabVisible(index) and parent.isTabEnabled(index):tabs.append((parent,index))
                    break
        parent = parent.parentWidget()
    for tab,index in reversed(tabs):tab.setCurrentIndex(index)
    target = widget.focusProxy() or widget
    target.setFocus(Qt.FocusReason.OtherFocusReason)
    if hasattr(target, 'selectAll'):
        target.selectAll()
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, QScrollArea):
            parent.ensureWidgetVisible(widget, 12, 24)
        parent = parent.parentWidget()


def invalid(widget, detail, expected='', name=None, *, value=None):
    from .numeric_input import field_name
    label = (name or field_name(widget)).strip().rstrip(':')
    message = label+': '+detail
    if value is not None:
        entered=' '.join(str(value).split())
        if len(entered)>72:entered=entered[:69]+'…'
        message+=f' Valor ingresado: «{entered}».' if entered else ' El campo está vacío.'
    if expected:message+=' '+expected
    # Parsing may also be used without a GUI or by a calculation worker.
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QThread
    app = QApplication.instance()
    active = not _PASSIVE.get() and widget is not None and app is not None and QThread.currentThread()==app.thread()
    if active:
        mark_field(widget, message)
        if widget.isVisible():
            reveal_field(widget)
    raise FieldError(message, widget if active else None)


def show_input_error(parent, title, error):
    """Use the originating form for data errors and the normal dialog elsewhere."""
    from PySide6.QtWidgets import QMessageBox, QWidget
    window = QWidget.window(parent)
    if isinstance(error,SyntaxError) and error.filename in (None,'<unknown>','<string>'):
        error=ValueError('Revisá la expresión ingresada: completá los paréntesis y corregí los operadores o la sintaxis.')
    keys = getattr(window, 'desktop_keys', None)
    workspace = keys.workspace() if keys is not None else None
    field = error.field() if isinstance(error, FieldError) else None
    if isinstance(error, ValueError) and workspace is not None:
        belongs = workspace.inputs.isAncestorOf(parent) or workspace.parentWidget() is parent
        page = keys.active_page()
        if belongs or page is parent or getattr(page, 'panel', None) is parent:
            workspace.show_input_issue(str(error), field)
            return
    heading, message = calculation_failure(type(error), str(error))
    if isinstance(error, (ValueError, MemoryError, TimeoutError, ArithmeticError, OSError)):
        QMessageBox.warning(parent, title if isinstance(error, ValueError) else heading, message)
    else:
        from traceback import format_exception
        from .runtime_diagnostics import report_error
        report_error(parent, heading, message, details=''.join(format_exception(error)),
                     context=getattr(window, 'current_operation', None) or title)


def calculation_failure(error_type, detail):
    if issubclass(error_type, MemoryError):
        return 'Límite de recursos', detail or 'Reducí la longitud del registro, la malla o la cantidad de réplicas y volvé a calcular.'
    if issubclass(error_type, TimeoutError):
        return 'Límite de tiempo', detail or 'Reducí el tamaño del cálculo o dividilo en operaciones más pequeñas.'
    if issubclass(error_type, ArithmeticError):
        return 'Límite numérico', 'La operación encontró valores fuera del rango numérico o una condición singular. Revisá la escala de los datos y los parámetros.'
    if issubclass(error_type, OSError):
        return 'No se pudo acceder a los datos', detail or 'Revisá que el archivo o la carpeta existan y sean accesibles.'
    if issubclass(error_type, ValueError):
        return 'No se pudo completar el cálculo', detail
    return 'Error interno', 'El cálculo se interrumpió. Podés copiar el diagnóstico para identificar la causa.'


def ordered_interval(start_widget,stop_widget,start,stop,*,logarithmic=False):
    if stop<=start:invalid(stop_widget,'debe ser mayor que el inicio.',f'El inicio actual es {start:.12g}; ingresá un intervalo creciente.',value=stop_widget.text())
    if logarithmic and start<=0:invalid(start_widget,'debe ser mayor que cero para una escala logarítmica.','Usá una frecuencia positiva o elegí escala lineal.',value=start_widget.text())
