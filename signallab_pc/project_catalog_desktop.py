"""Edit metadata for one result inside the existing project."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit


def edit_record(parent, project, record):
    dialog=QDialog(parent)
    dialog.setWindowTitle('Organizar resultado')
    form=QFormLayout(dialog)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    meta=record.get('organization',{})
    title=QLineEdit(record['title'])
    group=QLineEdit(meta.get('group',''))
    description=QPlainTextEdit(meta.get('description',''))
    description.setMaximumHeight(130)
    tags=QPlainTextEdit('\n'.join(meta.get('tags',())))
    tags.setPlaceholderText('Una etiqueta por línea')
    tags.setMaximumHeight(98)
    form.addRow('Nombre',title)
    form.addRow('Grupo',group)
    form.addRow('Etiquetas',tags)
    form.addRow('Descripción',description)
    error=QLabel()
    error.setTextFormat(Qt.TextFormat.PlainText)
    error.setWordWrap(True)
    error.hide()
    form.addRow(error)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Save).setText('Guardar')
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Cancelar')
    form.addRow(buttons)

    def save():
        try:
            project.organize(record['id'],title=None if title.text()==record['title'] else title.text(),
                             group=group.text(),description=description.toPlainText(),
                             tags=[line for line in tags.toPlainText().splitlines() if line.strip()])
        except (ValueError,KeyError) as exc:
            error.setText(str(exc))
            error.show()
        else:
            dialog.accept()

    buttons.accepted.connect(save)
    buttons.rejected.connect(dialog.reject)
    dialog.resize(460,320)
    return dialog.exec()==QDialog.DialogCode.Accepted
