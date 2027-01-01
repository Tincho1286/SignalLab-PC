"""Reading guidance tied to the tool's current configuration."""

from dataclasses import dataclass

from PySide6.QtWidgets import QAbstractItemView, QCheckBox, QComboBox, QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QWidget
from .operation_guides import OperationGuide, panel_fields, panel_guide


@dataclass(frozen=True)
class GuideContext:
    label: str
    instructions: str
    diagram: str = ''
    operation: OperationGuide | None = None


def configured_guide(route, page, focus=None):
    if page is None:
        return None
    panel = getattr(page,'panel',page)
    context = legacy_context(route, panel)
    study = getattr(panel,'loop_study',None)
    scope = page
    if route[1:3] == ('system_analysis',0) and study is not None:
        on_study = panel.result_tabs.currentWidget() is study
        inputs = getattr(getattr(page,'workspace',None), 'inputs', None)
        focusing_input = inputs is not None and focus is not None and inputs.isAncestorOf(focus)
        if on_study and not focusing_input:
            scope = study
    operation = panel_guide(route[1:3], scope)
    if operation is not None:
        diagram = operation.diagram or (context.diagram if context is not None else '')
        if context is not None and route[1]=='course_tools':
            # The authored method guide is shared by the band shapes and units;
            # retain the actual choices of this form as well.
            return GuideContext(context.label, context.instructions, diagram, operation)
        return GuideContext(operation.title, operation.summary, diagram, operation)
    return context


def legacy_context(route, panel):
    kind, task = route[1:3]
    if kind == 'transform_lab':
        inverse = panel.mode.currentIndex() == 1
        if task == 'z':
            if inverse:
                return GuideContext(
                    'Inversa · X(z) → x[n]',
                    'Ingresá X(z) y elegí su región de convergencia. Si pedís muestras, el intervalo sólo determina qué índices se evalúan. La fórmula describe la secuencia completa.',
                    'Cómo elegir la región de convergencia',
                )
            if panel.direct_input.currentIndex() == 1:
                return GuideContext('Directa · Secuencia finita',
                                    'Cargá los valores y su primer índice. La suma Z incluye cada muestra en su índice n y toma cero fuera del registro.')
            return GuideContext('Directa · Expresión x[n]',
                                'Escribí la fórmula en n e indicá los extremos que incluye la suma. Usá -oo u oo para un soporte infinito.')
        bilateral = panel.interpretation.currentIndex() == 1
        label = ('Inversa' if inverse else 'Directa') + (' · Bilateral' if bilateral else ' · Unilateral')
        if inverse and bilateral:
            return GuideContext(label, 'Ingresá X(s) y elegí una franja de convergencia. Los polos a su izquierda producen términos hacia t positivo y los de su derecha hacia t negativo.', 'ROC y soporte temporal')
        if inverse:
            return GuideContext(label, 'Ingresá X(s). La inversa unilateral se expresa para t positivo y conserva los impulsos de Dirac, incluido el origen.')
        if bilateral:
            return GuideContext(label, 'Definí x(t) para todo el eje. Usá tramos o escalones si sólo existe a uno de los lados.')
        return GuideContext(label, 'Ingresá x(t). El cálculo unilateral integra desde 0− y conserva el impulso en el origen.')
    if kind == 'course_tools' and task in ('fir', 'iir', 'analog'):
        editor = panel.band_edges
        units = 'rad/s' if task == 'analog' else 'rad/muestra'
        band = editor.kind.currentText()
        tolerance = panel.fields['tolerance_units'].currentText()
        method = 'FIR' if task == 'fir' else 'IIR analógico' if task == 'analog' else 'IIR digital'
        return GuideContext(f'{method} · {band}',
                            f'Cargá los bordes numerados en {units}, en orden creciente. La unidad de tolerancia seleccionada es {tolerance}. Verde indica paso, ámbar rechazo y gris transición.',
                            band)
    if (kind, task) == ('system_analysis', 0):
        mode = panel.definition_mode.currentIndex()
        digital = panel.domain.currentIndex() == 1
        domain = 'H(z)' if digital else 'H(s)'
        instructions = (
            'Numerador y denominador se escriben en potencias de z⁻¹, empezando en la constante.' if digital
            else 'Numerador y denominador se escriben en potencias descendentes de s.',
            f'Ingresá una expresión en {"z" if digital else "s"}. Asigná valores a los parámetros si necesitás evaluar un gráfico.',
            f'Ingresá la respuesta en w, en {"rad/muestra" if digital else "rad/s"}. Podés usar condiciones por tramos.',
            'Agregá bloques y conectá sus puertos desde x hasta y. Los signos de los sumadores se aplican a cada entrada. Consultá Ecuaciones para comprobar el circuito antes de calcular.',
        )
        labels = ('Coeficientes', 'Fórmula', 'Respuesta en frecuencia', 'Diagrama')
        if 0 <= mode < len(labels):
            return GuideContext(f'{domain} · {labels[mode]}', instructions[mode])
    if (kind, task) == ('systems', 9):
        digital = panel.domain.currentIndex() == 1
        mode = panel.stimulus.currentIndex()
        variable = 'n' if digital else 't'
        starts = ('Usá el escalón unitario desde ' + variable + '=0.',
                  'En discreto se aplica una muestra unitaria en n=0.' if digital else 'El impulso continuo se representa por su área de Dirac.',
                  'Definí una entrada propia. Su primer punto fija el inicio de la simulación.')
        if 0 <= mode < len(starts):
            return GuideContext(('H(z)' if digital else 'H(s)') + ' · ' + panel.stimulus.currentText(),
                                starts[mode] + ' La salida y corresponde a la entrada aplicada y a las condiciones iniciales elegidas.')
    return None


def field_in_focus(page, focus, operation=None, labels=None):
    """Return the visible label of an editor before the workspace changes."""
    if page is None or focus is None or not page.isAncestorOf(focus):
        return ''
    if operation is not None:
        study = getattr(getattr(page,'panel',page), 'loop_study', None)
        scope = study if study is not None and study.isAncestorOf(focus) else page
        if labels is None:
            labels = operation_controls(scope, operation)
        widget = focus
        while widget is not None and widget is not page:
            if widget in labels:
                return labels[widget]
            reference = widget.property('libraryGuideField') or widget.property('workflowHelpKey')
            if reference in operation.field_labels:
                return operation.field_labels[reference]
            widget = widget.parentWidget()
    workspace = getattr(page, 'workspace', None)
    if workspace is not None and not workspace.inputs.isAncestorOf(focus):
        return ''
    if isinstance(focus, QCheckBox):
        return focus.accessibleName() or focus.text()
    editors = (QAbstractItemView, QComboBox, QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox)
    if not isinstance(focus, editors):
        return ''
    from .numeric_input import field_name
    name = field_name(focus)
    return name if name != 'Este campo' else 'Campos de entrada'


def operation_controls(scope, operation):
    fields = panel_fields(scope)
    labels = {}
    for name, label in operation.field_labels.items():
        control = fields.get(name)
        if isinstance(control, QWidget):
            labels.setdefault(control, label)
    return labels


def install_contextual_tooltips(route, page):
    """Extend authored field help to the editors inside composite controls."""
    from PySide6.QtWidgets import QAbstractButton, QHeaderView, QAbstractSpinBox
    from .library_fields import field_rows
    from .operation_guides import operation_guides

    workspace = getattr(page,'workspace',None)
    scope = workspace.inputs if workspace is not None else page
    editors = (QAbstractItemView,QCheckBox,QComboBox,QLineEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox)
    base_help = dict(field_rows(route))

    def refresh(*_):
        context = configured_guide(route,page)
        operation = context.operation if context is not None else None
        descriptions = dict(operation.field_rows()) if operation is not None else {}
        labels = operation_controls(page,operation) if operation is not None else {}
        for control in scope.findChildren(QWidget):
            if not isinstance(control,editors) or isinstance(control,QHeaderView):
                continue
            if isinstance(control.parentWidget(),(QAbstractSpinBox,QComboBox)):
                continue
            if control.property('inputError'):
                continue
            previous = getattr(control,'_contextual_tooltip',None)
            if control.toolTip() and control.toolTip() != previous:
                continue
            label = field_in_focus(page,control,operation,labels)
            body = descriptions.get(label) or base_help.get(label,'')
            if body:
                control.setToolTip(body)
                control._contextual_tooltip = body
            elif previous is not None:
                control.setToolTip('')
                control._contextual_tooltip = None

    fields = panel_fields(page)
    selectors = {name for guide in operation_guides().get(route[1:3],()) for name in guide.when}
    inspector = getattr(page.window(), 'inspector', None)
    for name in selectors:
        control = fields.get(name)
        if isinstance(control,QComboBox):
            control.currentIndexChanged.connect(refresh)
            if inspector is not None:
                control.currentIndexChanged.connect(inspector.refresh)
        elif isinstance(control,QAbstractButton):
            control.toggled.connect(refresh)
            if inspector is not None:
                control.toggled.connect(inspector.refresh)
    refresh()
