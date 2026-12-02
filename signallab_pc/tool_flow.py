"""Direct navigation to the active controls of each calculation."""

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import QAbstractItemView, QCheckBox, QComboBox, QMenu, QTabWidget, QToolButton, QWidget

from .choice_buttons import ChoiceButtons
from .operation_guides import panel_fields
from .validation import reveal_field
from .wrapping_row import WrappingRow


class ToolFlow(WrappingRow):
    def __init__(self, page, specification):
        super().__init__()
        self.page = page
        self.space = page.workspace
        self.setObjectName('toolFlow')
        self.setAccessibleName('Secciones de los datos de entrada')
        self.result_title, *steps = specification
        self.compact = False
        self._refresh_pending = False
        self.menu_button = QToolButton()
        self.menu_button.setObjectName('workflowSectionMenu')
        self.menu_button.setText('Ir a una sección…')
        self.menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu_button.setMenu(QMenu(self.menu_button))
        self.flow.addWidget(self.menu_button)
        self.steps = []
        for title, *paths in steps:
            action = QToolButton()
            action.setObjectName('workflowJump')
            action.setText(title)
            action.setAccessibleName(title)
            action.setToolTip('Ir al control de ' + title.lower())
            action.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            action.clicked.connect(lambda _checked=False, names=paths: self.open_section(names))
            self.flow.addWidget(action)
            shortcut = self.menu_button.menu().addAction(title)
            shortcut.triggered.connect(lambda _checked=False, names=paths: self.open_section(names))
            self.steps.append((action, paths, shortcut))
        self.space.results.title.setText(self.result_title)
        self.space.results.title.setWordWrap(True)
        self.bind_controls()

    def resolve(self, path):
        root, _, name = path.partition('.')
        if root == 'context':
            return getattr(self.page.context, name, None)
        panel = getattr(self.page, 'panel', self.page)
        fields = panel_fields(panel)
        current = fields.get(root)
        if current is None:
            current = getattr(panel, root, getattr(self.page, root, None))
        for part in name.split('.') if name else ():
            if isinstance(current, (list, tuple)) and part.isdigit():
                index = int(part)
                current = current[index] if index < len(current) else None
            else:
                current = current.get(part) if isinstance(current, dict) else getattr(current, part, None)
        return current if isinstance(current, QWidget) and self.space.inputs.isAncestorOf(current) else None

    def bind_controls(self):
        # Controls can take turns representing the same input. Refresh after the
        # owning form changes its mode, retaining all existing signal handlers.
        for choice in self.space.inputs.findChildren(QComboBox):
            choice.currentIndexChanged.connect(self.refresh)
        for check in self.space.inputs.findChildren(QCheckBox):
            check.toggled.connect(self.refresh)
        for _, paths, _ in self.steps:
            for path in paths:
                if (field := self.resolve(path)) is not None:
                    field.installEventFilter(self)
        self.refresh()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.EnabledChange and not self._refresh_pending:
            self._refresh_pending = True
            QTimer.singleShot(0, self, self.refresh)
        return super().eventFilter(watched, event)

    def target(self, paths):
        surface = self.space.inputs
        for path in paths:
            field = self.resolve(path)
            if field is None or not field.isEnabled():
                continue
            if isinstance(field, QComboBox) and isinstance(field.parentWidget(), ChoiceButtons):
                field = field.parentWidget().buttons[field.currentIndex() if field.currentIndex() >= 0 else 0]
            node = field
            reveal = []
            while node is not surface:
                parent = node.parentWidget()
                tabs = parent.parentWidget() if parent is not None else None
                if node.isHidden():
                    tab = tabs.indexOf(node) if isinstance(tabs, QTabWidget) else -1
                    if tab >= 0 and tabs.isTabVisible(tab) and tabs.isTabEnabled(tab):
                        reveal.append(lambda tabs=tabs, i=tab: tabs.setCurrentIndex(i))
                    elif (expand := getattr(node, '_open_advanced_options', None)) is not None:
                        reveal.append(expand)
                    else:
                        break
                node = parent
            if node is surface:
                return field, reveal
        return None, []

    def refresh(self, *_):
        self._refresh_pending = False
        has_choices = False
        for button, paths, shortcut in self.steps:
            field, _ = self.target(paths)
            relevant = field is not None
            has_choices |= relevant
            button.setVisible(relevant and not self.compact)
            shortcut.setVisible(relevant)
        self.menu_button.setVisible(has_choices and self.compact)
        self.flow.invalidate()
        self.reserve_rows()

    def adapt(self, height):
        compact = (height < 250 or self.space.window().height() < 500) and len(self.steps) > 1
        if compact != self.compact:
            self.compact = compact
            self.refresh()

    def open_named_section(self, title):
        from .tool_catalog import normalize

        names = (paths for button, paths, _ in self.steps if normalize(button.text()) == normalize(title))
        paths = next(names, ())
        return self.open_section(paths)

    def open_section(self, paths):
        field, reveal = self.target(paths)
        if field is None:
            return
        self.space.show_inputs()
        for activate in reversed(reveal):
            activate()
        if hasattr(field, 'entry_modes'):
            mode = field.entry_modes.view
            field = (field.expression, field.samples, field.file_button, field.recent)[mode]
        if field.focusPolicy() == Qt.FocusPolicy.NoFocus and field.focusProxy() is None:
            field = next((editor for editor in field.findChildren(QWidget)
                          if editor.isVisibleTo(field) and editor.isEnabled()
                          and editor.focusPolicy() & Qt.FocusPolicy.TabFocus), field)
        reveal_field(field)
        if isinstance(field, QAbstractItemView) and field.currentIndex().isValid():
            field.scrollTo(field.currentIndex())
        return field


def install(page):
    from .tool_flows import TOOL_FLOWS

    workspace = page.workspace
    specification = TOOL_FLOWS.get(getattr(page, 'tool_item', ())[1:3])
    if specification is None:
        return
    flow = ToolFlow(page, specification)
    layout = workspace.inputs.layout()
    layout.insertWidget(layout.indexOf(workspace.inputs.content), flow)
    workspace.input_flow = flow
    flow.adapt(workspace.height())
