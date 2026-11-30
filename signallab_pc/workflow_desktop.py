"""Load, bind and replay project workflows from the Workbench."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QLabel, QMessageBox, QScrollArea, QVBoxLayout, QWidget)

from .input_files import read_json
from .workflow_application import MAX_DOCUMENT_BYTES, WorkflowDefinition, prepare_workflow, workflow_definition


def _choose_inputs(window, definition, previous):
    if not definition.inputs:
        return {}
    dialog=QDialog(window)
    dialog.setWindowTitle('Entradas del flujo')
    root=QVBoxLayout(dialog)
    title=QLabel(definition.title)
    title.setTextFormat(Qt.TextFormat.PlainText)
    title.setWordWrap(True)
    root.addWidget(title)
    root.addWidget(QLabel('Elegí un resultado del proyecto para cada entrada.'))
    scroll=QScrollArea()
    scroll.setWidgetResizable(True)
    content=QWidget()
    form=QFormLayout(content)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    scroll.setWidget(content)
    root.addWidget(scroll,1)
    catalog=[(record,window.project.describe(record['id'])) for record in reversed(window.project.headers())
             if record['kind'] in ('signal','system') and
             (not record.get('organization',{}).get('archived') or record['id'] in previous.values())]
    choices={}
    for label in definition.inputs:
        select=QComboBox()
        select.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        select.setMinimumContentsLength(18)
        select.setAccessibleName('Entrada '+label)
        select.addItem('Elegir un resultado…')
        for record,info in catalog:
            if definition.accepts_input(label,info):
                archived=' · Archivado' if record.get('organization',{}).get('archived') else ''
                select.addItem(record['title']+' · '+record['operation']+archived,record['id'])
        if select.count()==1:
            select.setItemText(0,'No hay resultados compatibles')
        select.setCurrentIndex(max(0,select.findData(previous.get(label))))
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
    bindings=_choose_inputs(window,definition,previous)
    if bindings is None:
        return

    def complete(prepared):
        if window.project is project:
            receipt=prepared.publish(project)
            window.refresh_project()
            window.focus_result(receipt.result_id)

    window._run_view_operation('Ejecutando flujo…',lambda:prepare_workflow(project,definition,bindings),complete)
