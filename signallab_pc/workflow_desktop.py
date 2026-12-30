"""Load, bind and replay project workflows from the Workbench."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QLabel, QMessageBox, QScrollArea, QVBoxLayout, QWidget)

from .input_files import read_json
from .execution import ExecutionContext
from .resources import available_physical_memory
from .workflow_application import (MAX_DOCUMENT_BYTES, WorkflowDefinition, prepare_workflow, validate_workflow,
                                   workflow_definition)
from .workflow_operation_catalog import CATALOG


_REFERENCE_NETWORK = 'library:rf-attenuator'


def _context():
    return ExecutionContext(max_work_bytes=max(1, int(.35 * available_physical_memory())))


def _choose_inputs(window, definition, previous, *, example_network=False):
    from .results_browser import add_record_choice
    if not definition.inputs:
        return {}
    dialog=QDialog(window)
    dialog.setWindowTitle('Entradas del flujo')
    root=QVBoxLayout(dialog)
    title=QLabel(definition.title)
    title.setTextFormat(Qt.TextFormat.PlainText)
    title.setWordWrap(True)
    root.addWidget(title)
    instruction=QLabel('Elegí un resultado del proyecto para cada entrada.' if not example_network else
                       'Usá el atenuador de la guía o elegí una red compatible del proyecto.')
    instruction.setWordWrap(True)
    root.addWidget(instruction)
    scroll=QScrollArea()
    scroll.setWidgetResizable(True)
    content=QWidget()
    form=QFormLayout(content)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    scroll.setWidget(content)
    root.addWidget(scroll,1)
    catalog=[(record,window.project.describe(record['id'])) for record in reversed(window.project.headers())
             if not record.get('organization',{}).get('archived') or record['id'] in previous.values()]
    choices={}
    destinations = {label: [] for label in definition.inputs}
    for step in definition.steps:
        operation = CATALOG[step.operation]
        for position, source in enumerate(step.sources):
            if source in destinations:
                destinations[source].append(f'{operation.name} · {operation.input_name(position)}')
    for label in definition.inputs:
        guidance = QLabel('\n'.join(destinations[label]))
        guidance.setWordWrap(True)
        guidance.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(guidance)
        select=QComboBox()
        select.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        select.setMinimumContentsLength(18)
        select.setAccessibleName('Entrada '+label)
        select.addItem('Elegir un resultado…')
        default = previous.get(label)
        if example_network and label == 'network':
            select.addItem('Atenuador de la guía · Touchstone', _REFERENCE_NETWORK)
            default = _REFERENCE_NETWORK
        for record,info in catalog:
            if definition.accepts_input(label,info):
                add_record_choice(select, record, info)
        if select.count()==1:
            select.setItemText(0,'No hay resultados compatibles')
            guidance.setObjectName('workflowFieldIssue')
            guidance.setText(guidance.text() + '\nGuardá un resultado de ese tipo en el proyecto y volvé a abrir el flujo.')
        select.setCurrentIndex(max(0,select.findData(default)))
        form.addRow(label,select)
        choices[label]=select
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    run=buttons.button(QDialogButtonBox.StandardButton.Ok)
    run.setText('Ejecutar flujo')
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Cancelar')
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    root.addWidget(buttons)

    def update():
        run.setEnabled(all(combo.currentData() is not None for combo in choices.values()))

    for combo in choices.values():
        combo.currentIndexChanged.connect(update)
    update()
    dialog.resize(520,320)
    if dialog.exec()==QDialog.DialogCode.Accepted:
        return {label:select.currentData() for label,select in choices.items()}
    return None


def open_workflow(window, key=None):
    project=window.project
    try:
        if key is None:
            path,_=QFileDialog.getOpenFileName(window,'Abrir flujo','','Definición de flujo (*.json)')
            if not path:
                return
            definition=WorkflowDefinition(read_json(path,max_bytes=MAX_DOCUMENT_BYTES))
            previous={}
        else:
            definition,previous=workflow_definition(project,key)
    except (OSError,ValueError,TypeError,MemoryError,KeyError) as exc:
        QMessageBox.warning(window,'No se pudo abrir el flujo',str(exc))
        return
    _run(window, project, definition, previous)


def open_example_workflow(window, key):
    from .workflow_examples import RF_STUDY, definition as example_definition

    try:
        definition = example_definition(key)
    except (OSError,ValueError,TypeError,MemoryError,KeyError) as error:
        QMessageBox.warning(window, 'No se pudo abrir el ejemplo', str(error))
        return
    _run(window, window.project, definition, {}, example_network=key == RF_STUDY)


def _run(window, project, definition, previous, *, example_network=False):
    bindings=_choose_inputs(window,definition,previous,example_network=example_network)
    if bindings is not None:
        run_bound_workflow(window, project, definition, bindings)


def run_bound_workflow(window, project, definition, bindings, *, on_complete=None, on_progress=None,
                       on_elapsed=None, on_start=None):
    from time import perf_counter

    def prepare():
        start = perf_counter()
        ctx = _context()
        if _REFERENCE_NETWORK in bindings.values():
            publish = _prepare_reference_study(project, definition, bindings, ctx)
        else:
            publish = prepare_workflow(project, definition, bindings, context=ctx).publish
        return publish, perf_counter()-start

    def complete(result):
        if window.project is not project:
            from .jobs import OperationCancelled
            raise OperationCancelled('El proyecto activo cambió. Se descartó la ejecución sin guardar resultados.')
        publish, elapsed = result
        receipt=publish(project)
        window.refresh_project()
        if on_elapsed is not None:
            on_elapsed(elapsed)
        if on_complete is None:
            window.focus_result(receipt.result_id)
            window.set_calculation_elapsed(window.desktop_keys.active_page(), elapsed)
        else:
            on_complete(receipt)

    def progress(percentage):
        size = len(definition.steps)
        index = min(size - 1, ((percentage + 1) * size - 1) // 100)
        step = definition.steps[index]
        label=f'Bloque {index + 1}/{size} · {step.label} · {CATALOG[step.operation].name}'
        if on_progress is not None:
            on_progress(f'{label} · {percentage} %')
        return label

    return window._run_view_operation(progress(0), prepare, complete, progress_label=progress, on_start=on_start)


def preflight_bound_workflow(project, definition, bindings):
    ctx = _context()
    if _REFERENCE_NETWORK in bindings.values():
        project = project.snapshot()
        bindings = _attach_reference(project, bindings, ctx)
    return validate_workflow(project, definition, bindings, context=ctx)


def _attach_reference(staged, bindings, ctx):
    from .rf_storage import store_network
    from .touchstone import read_touchstone
    from .workflow_examples import ROOT

    network = read_touchstone(ROOT / 'rf-attenuator.s2p', context=ctx)
    source = store_network(staged, network, context=ctx)
    return {label: source if record == _REFERENCE_NETWORK else record for label, record in bindings.items()}


def _prepare_reference_study(project, definition, bindings, ctx):
    baseline = project.snapshot()
    staged = baseline.snapshot()
    bindings = _attach_reference(staged, bindings, ctx)
    receipt = prepare_workflow(staged, definition, bindings, context=ctx).publish(staged)

    def publish(destination):
        destination.publish_prepared(staged, based_on=baseline, before_commit=ctx.checkpoint)
        return receipt

    return publish


def open_workflow_builder(window, key=None):
    from .workflow_builder import WorkflowBuilder

    previous = getattr(window, '_workflow_builder', None)
    if previous is not None:
        if key is None and previous.project is window.project:
            if previous.isMinimized():
                previous.setWindowState(previous.windowState() & ~Qt.WindowState.WindowMinimized)
            previous.show()
            previous.raise_()
            previous.activateWindow()
            return previous
        if not previous.confirm_replace():
            return
    try:
        definition, bindings = (None, {}) if key is None else workflow_definition(window.project, key)
        editor = WorkflowBuilder(window, definition, bindings, run_key=key)
    except (ValueError, OSError, MemoryError, KeyError) as exc:
        QMessageBox.warning(window, 'No se pudo editar el flujo', str(exc))
        return
    if previous is not None:
        previous.discard()
    window._workflow_builder = editor
    editor.show()
    return editor


def send_record_to_workflow(window,key,*,replay=False):
    editor=open_workflow_builder(window)
    if editor is not None:
        editor.add_project_record(key,replay=replay)


def add_workflow_actions(menu, window, key, *, shortcut=False):
    """Expose the same typed destinations from any tool or the project list."""
    from functools import partial
    from .workflow_connections import can_stream_record, record_destinations

    if key is None:
        return []
    try:
        info = window.project.describe(key)
    except KeyError:
        return []
    destinations = list(record_destinations(info))
    if not destinations:
        return []
    actions = []
    if shortcut:
        direct = next((item for item in destinations if item[:2] == ('exp_filter', 1)), None)
        if direct is not None:
            actions.append(menu.addAction('Aplicar en Flujos…', partial(_use_record, window, key, *direct[:4])))
    group = menu.addMenu('Flujos')
    actions.append(group.menuAction())
    group.addAction('Añadir como entrada', partial(send_record_to_workflow, window, key))
    if can_stream_record(info):
        group.addAction('Reproducir en vivo', partial(send_record_to_workflow, window, key, replay=True))
    group.addSeparator()
    areas = {}
    for operation, position, size, settings, caption in destinations:
        area = CATALOG[operation].area
        if area not in areas:
            areas[area] = group.addMenu(area)
        areas[area].addAction(caption, partial(_use_record, window, key, operation, position, size, settings))
    return actions


def _use_record(window, key, operation, position, size, settings):
    editor = open_workflow_builder(window)
    if editor is not None:
        editor.add_operation_record(key, operation, position, size, settings)


def open_live_workflow(builder, plan, *, record=None):
    from PySide6.QtCore import QTimer

    class LiveDialog(QDialog):
        def start_if_open(self):
            if not self.closing and self.isVisible():
                self.panel.calculate()

        def reject(self):
            if self.panel._job is not None:
                self.panel.stop()
                if not self.closing:
                    self.closing = True
                    QTimer.singleShot(50,self,self.finish_stopping)
                return
            super().reject()

        def finish_stopping(self):
            if self.panel._job is not None:
                QTimer.singleShot(50,self,self.finish_stopping)
            else:
                super().reject()

    dialog = LiveDialog(builder)
    try:
        _show_live_dialog(dialog,builder,plan,record)
    except (ValueError,TypeError,MemoryError,KeyError,OSError) as error:
        builder.report_issue(f'No se pudo abrir el visor en vivo. {error}')
    finally:
        dialog.deleteLater()


def _show_live_dialog(dialog,builder,plan,record):
    from PySide6.QtCore import QTimer
    from .sdr_panel import SdrPanel

    dialog.setWindowTitle('Flujo en vivo')
    dialog.closing = False
    layout = QVBoxLayout(dialog)
    step_names={row['id']:CATALOG[row['operation']].name for row in builder.draft.steps}
    stages = ' → '.join([f'Entrada ({plan.input})',
                        *(f'{name} · {step_names.get(name,name)}' for name,_,_ in plan.stages),
                        f'Monitor ({plan.output})'])
    if plan.monitors:
        stages = f'Fuente · {plan.input}\n'+'\n'.join(f'{tap.name} ← {tap.source}' for tap in plan.monitors)
    label = QLabel(stages)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    layout.addWidget(label)
    source,kind = builder.live_source if record is None else (plan.input,'record')
    if kind=='record' and record is None:record=builder.project.get(builder.draft.bindings[source])
    if kind=='generator':record=plan.generator
    dialog.panel = SdrPanel(builder.window,live_workflow=plan,live_record=record)
    layout.addWidget(dialog.panel,1)
    if source == plan.input:
        from .workflow_live_source import apply_rx_settings
        apply_rx_settings(dialog.panel,kind,builder.live_settings)
        if plan.analysis is not None:
            dialog.panel.sdr_view.configure_monitor(plan.analysis.view)
    from PySide6.QtWidgets import QPushButton
    back = QPushButton('Volver al flujo')
    back.clicked.connect(dialog.reject)
    layout.addWidget(back,alignment=Qt.AlignmentFlag.AlignRight)
    screen = dialog.screen().availableGeometry()
    dialog.resize(min(1050,screen.width()-44),min(800,screen.height()-56))
    if source == plan.input:
        QTimer.singleShot(0,dialog,dialog.start_if_open)
    dialog.exec()
