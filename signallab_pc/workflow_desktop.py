"""Load, bind and replay project workflows from the Workbench."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QLabel, QMessageBox, QScrollArea, QVBoxLayout, QWidget)

from .input_files import read_json
from .workflow_application import MAX_DOCUMENT_BYTES, WorkflowDefinition, prepare_workflow, workflow_definition


_REFERENCE_NETWORK = 'library:rf-attenuator'


def _choose_inputs(window, definition, previous, *, example_network=False):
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
    for label in definition.inputs:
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
                archived=' · Archivado' if record.get('organization',{}).get('archived') else ''
                select.addItem(record['title']+' · '+record['operation']+archived,record['id'])
        if select.count()==1:
            select.setItemText(0,'No hay resultados compatibles')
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
    if bindings is None:
        return

    def prepare():
        if example_network and bindings.get('network') == _REFERENCE_NETWORK:
            return _prepare_reference_study(project, definition)
        return prepare_workflow(project, definition, bindings).publish

    def complete(publish):
        if window.project is project:
            receipt=publish(project)
            window.refresh_project()
            window.focus_result(receipt.result_id)

    window._run_view_operation('Ejecutando flujo…',prepare,complete)


def _prepare_reference_study(project, definition):
    from .execution import ExecutionContext
    from .rf_storage import store_network
    from .touchstone import read_touchstone
    from .workflow_examples import ROOT

    ctx = ExecutionContext()
    baseline = project.snapshot()
    staged = baseline.snapshot()
    network = read_touchstone(ROOT / 'rf-attenuator.s2p', context=ctx)
    source = store_network(staged, network, context=ctx)
    receipt = prepare_workflow(staged, definition, {'network': source}, context=ctx).publish(staged)

    def publish(destination):
        destination.publish_prepared(staged, based_on=baseline, before_commit=ctx.checkpoint)
        return receipt

    return publish
