"""Resolve named input sections for command search and contextual focus."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QComboBox, QTabWidget, QWidget

from .choice_buttons import ChoiceButtons
from .operation_guides import panel_fields
from .tool_catalog import normalize
from .validation import reveal_field


class InputSections:
    def __init__(self, page, steps):
        self.page = page
        self.space = page.workspace
        self.steps = {normalize(title): tuple(paths) for title, *paths in steps}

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

    def open_named_section(self, title):
        return self.open_section(self.steps.get(normalize(title), ()))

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

    specification = TOOL_FLOWS.get(getattr(page, 'tool_item', ())[1:3])
    if specification is None:
        return
    result_title, *steps = specification
    workspace = page.workspace
    workspace.results.title.setText(result_title)
    workspace.results.title.setWordWrap(True)
    workspace.input_sections = InputSections(page, steps)
