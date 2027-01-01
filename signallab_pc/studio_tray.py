"""A dock over the existing project tree, calculation state and validation notices."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
    QTabWidget, QVBoxLayout, QWidget,
)


class StudioTray(QTabWidget):
    def __init__(self, window, records):
        super().__init__()
        self.owner = window
        self.records = records
        self.addTab(records, 'Resultados')
        self.problems = QListWidget()
        self.problems.setAccessibleName('Problemas de los documentos abiertos')
        self.problems.setWordWrap(True)
        self.problems.itemActivated.connect(self.reveal_problem)
        self.addTab(self.problems, 'Problemas')
        tasks = QWidget()
        layout = QVBoxLayout(tasks)
        self.status = QLabel('Sin cálculos en curso.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.cancel = QPushButton('Cancelar cálculo')
        self.cancel.clicked.connect(window._cancel_operations)
        layout.addWidget(self.cancel, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        self.addTab(tasks, 'Tareas')
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(150)
        self.log.setAccessibleName('Registro de actividad')
        self.addTab(self.log, 'Registro')
        window.statusBar().messageChanged.connect(self.message)
        self.currentChanged.connect(self.refresh)
        window.workspace_dock.visibilityChanged.connect(self.refresh)

    def message(self, text):
        if text:
            self.log.appendPlainText(text)
        self.refresh()

    def refresh(self, *_):
        if not self.isVisible():
            return
        if self.currentWidget() is self.problems:
            self.problems.clear()
            shown = set()
            for route, page in self.owner.pages.items():
                workspace = getattr(page, 'workspace', None)
                issue = getattr(workspace, 'input_issue', None)
                if issue is None or issue.isHidden() or issue in shown:
                    continue
                shown.add(issue)
                item = QListWidgetItem(f'{route[0]} · {issue.message.text()}')
                item.setData(Qt.ItemDataRole.UserRole, route)
                item.setToolTip(issue.message.toolTip())
                self.problems.addItem(item)
            if not self.problems.count():
                self.problems.addItem('Sin problemas de entrada pendientes.')
        elif self.currentWidget() is not self.records:
            active = bool(self.owner._workers)
            self.cancel.setVisible(active)
            self.cancel.setEnabled(active and self.owner.cancel_button.isEnabled())
            self.status.setText(self.owner.statusBar().currentMessage() if active else 'Sin cálculos en curso.')

    def reveal_problem(self, item):
        route = item.data(Qt.ItemDataRole.UserRole)
        if route:
            self.owner.open_tool(route)
            self.owner.pages[route].workspace.input_issue.go_to_field()
