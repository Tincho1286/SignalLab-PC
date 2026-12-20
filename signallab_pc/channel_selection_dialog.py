"""Select source channels explicitly before incorporating a native project."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QHBoxLayout,QLabel,QPushButton,
                               QTreeWidget,QTreeWidgetItem,QVBoxLayout)

from .project import Project


class ChannelSelectionDialog(QDialog):
    def __init__(self,project,kind,parent,*,multiple):
        rows=[r for r in project.channel_headers() if kind=='import' or r['domain']==kind]
        if not rows:
            raise ValueError('El archivo no contiene canales activos compatibles con esta entrada.')
        super().__init__(parent)
        self.setWindowTitle('Importar canales')
        self.multiple=multiple
        self.project=project
        layout=QVBoxLayout(self)
        self.summary=QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.table=QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setHeaderLabels(['Canal','Dominio','Muestras','Inicio','Paso','Unidad'])
        self.table.setAccessibleName('Canales del archivo')
        layout.addWidget(self.table)
        marked=any(r['view'].get('selected') for r in rows)
        first=None
        for r in rows:
            item=QTreeWidgetItem([r['title'],{'discrete':'Discreto','continuous':'Continuo',
                'frequency':'Frecuencia'}.get(r['domain'],r['domain']),str(r['count']),
                str(r['origin']),str(r['step']),r['units']])
            item.setData(0,Qt.ItemDataRole.UserRole,r['id'])
            item.setToolTip(0,r['operation'])
            chosen=not marked or r['view'].get('selected',False)
            if chosen and first is None:
                first=item
            if multiple:
                item.setCheckState(0,Qt.CheckState.Checked if chosen else Qt.CheckState.Unchecked)
            self.table.addTopLevelItem(item)
        self.table.setCurrentItem(first)
        for i in range(5):
            self.table.resizeColumnToContents(i)
            self.table.setColumnWidth(i,min(self.table.columnWidth(i)+10,280))
        if multiple:
            actions=QHBoxLayout()
            layout.addLayout(actions)
            for title,mode in [('Todos',True),('Ninguno',False),('Invertir',None)]:
                button=QPushButton(title)
                button.clicked.connect(lambda _,mode=mode:self.select(mode))
                actions.addWidget(button)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        self.confirm=self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.confirm.setText('Importar')
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.table.itemChanged.connect(self.refresh)
        self.refresh()
        area=self.screen().availableGeometry()
        self.resize(min(750,area.width()-40),min(445,area.height()-40))

    def items(self):
        return (self.table.topLevelItem(i) for i in range(self.table.topLevelItemCount()))

    def keys(self):
        selected=([item for item in self.items() if item.checkState(0)==Qt.CheckState.Checked]
                  if self.multiple else [self.table.currentItem()])
        return [item.data(0,Qt.ItemDataRole.UserRole) for item in selected if item is not None]

    def select(self,mode):
        from PySide6.QtCore import QSignalBlocker
        with QSignalBlocker(self.table):
            for item in self.items():
                checked=item.checkState(0)!=Qt.CheckState.Checked if mode is None else mode
                item.setCheckState(0,Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        self.refresh()

    def refresh(self,*_):
        keys=self.keys()
        self.confirm.setEnabled(bool(keys))
        if self.multiple:
            parents=self.project.origin_count(keys)
            self.summary.setText(f'Canales marcados: {len(keys)}. Registros de origen necesarios: {parents}. '
                                 'Los orígenes se incorporan una sola vez para conservar el historial.')
        else:
            self.summary.setText('Elegí el canal que querés cargar en esta entrada.')


def choose_channels(parent,value,kind,multiple):
    if not isinstance(value,Project):
        return value
    dialog=ChannelSelectionDialog(value,kind,parent,multiple=multiple)
    try:
        if not dialog.exec():
            return None
        keys=dialog.keys()
        if multiple:
            return value.channel_selection(keys)
        signal=value.get(keys[0])
        signal.name=dialog.table.currentItem().text(0)
        return signal
    finally:
        dialog.deleteLater()
