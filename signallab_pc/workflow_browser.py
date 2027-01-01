"""Shared block catalog for the canvas and the keyboard-driven operation picker."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QTreeWidgetItem, QVBoxLayout, QWidget

from .tool_catalog import normalize
from .workflow_canvas import OperationTree
from .workflow_help import quick_guide
from .workflow_operation_catalog import CATALOG, LIVE_ROLES, SEARCH_TERMS, live_role, operation_mode


class WorkflowOperationBrowser(QWidget):
    activated = Signal(str)

    def __init__(self, *, draggable=False):
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Buscar un bloque…')
        self.search.setAccessibleName('Buscar en el catálogo de bloques')
        self.search.setClearButtonEnabled(True)
        box.addWidget(self.search)
        self.mode = QComboBox()
        self.mode.setAccessibleName('Filtrar bloques por modo de ejecución')
        self.mode.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.mode.addItem('Todos los modos', '')
        for key, label in LIVE_ROLES.items():
            self.mode.addItem(label, key)
        box.addWidget(self.mode)
        self.tree = OperationTree()
        self.tree.setHeaderHidden(True)
        self.tree.setAccessibleName('Catálogo de operaciones')
        self.tree.setDragEnabled(draggable)
        self.tree.setMinimumWidth(145)
        self.tree.setWordWrap(True)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.addWidget(self.tree, 1)
        self.empty = QLabel('Sin coincidencias. Cambiá la búsqueda o el modo de ejecución.')
        self.empty.setWordWrap(True)
        self.empty.hide()
        box.addWidget(self.empty)
        self.groups = {}
        self.entries = []
        for key, op in sorted(CATALOG.items(), key=lambda item: (item[1].area, item[1].name)):
            group = self.groups.get(op.area)
            if group is None:
                group = QTreeWidgetItem([op.area])
                group.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.groups[op.area] = group
                self.tree.addTopLevelItem(group)
            item = QTreeWidgetItem(group, [op.name])
            item.setData(0, Qt.ItemDataRole.UserRole, key)
            item.setToolTip(0, f'{quick_guide(key)}\n\n{live_role(key)}')
            index = ' '.join((key.replace('_',' '), op.area, op.name, op.result, *op.sources, SEARCH_TERMS.get(key,'')))
            self.entries.append((key, item, normalize(index)))
        self.tree.wrap_labels()
        self.search.textChanged.connect(self.filter)
        self.mode.currentIndexChanged.connect(self.filter)
        self.search.returnPressed.connect(self.activate_first)
        self.tree.itemActivated.connect(self.activate_item)
        if not draggable:
            self.tree.expandAll()

    @property
    def selected_key(self):
        item = self.tree.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item is not None and not item.isHidden() else None

    def filter(self, *_):
        words = normalize(self.search.text()).split()
        mode = self.mode.currentData()
        matching_groups = set()
        for key, item, index in self.entries:
            visible = (not mode or operation_mode(key)==mode) and all(word in index for word in words)
            item.setHidden(not visible)
            if visible:
                matching_groups.add(CATALOG[key].area)
        for area, group in self.groups.items():
            group.setHidden(area not in matching_groups)
            if (words or mode) and area in matching_groups:
                group.setExpanded(True)
        if self.tree.currentItem() is not None and self.selected_key is None:
            self.tree.setCurrentItem(None)
        self.empty.setVisible(not matching_groups)

    def activate_item(self, item, _column=0):
        if item is not None and not item.isHidden() and (key := item.data(0, Qt.ItemDataRole.UserRole)):
            self.activated.emit(key)

    def activate_first(self):
        query = ' '.join(normalize(self.search.text()).split())
        if not query:
            return
        item = self.tree.currentItem() if self.selected_key else None
        if item is None:
            matches = ((key,row) for key,row,_ in self.entries if not row.isHidden())
            preferred = max(matches, key=lambda pair:(query==pair[0],
                            query in normalize(SEARCH_TERMS.get(pair[0],'')).split(),
                            query in normalize(CATALOG[pair[0]].name)), default=None)
            item = preferred[1] if preferred is not None else None
        if item is not None:
            self.tree.setCurrentItem(item)
            self.activate_item(item)
