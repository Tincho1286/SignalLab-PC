"""Expose a figure's existing result selectors without duplicating their state."""
from PySide6.QtCore import QEvent, QPersistentModelIndex, QSize, Qt, QTimer, Slot
from PySide6.QtWidgets import QMenu, QToolButton
from shiboken6 import isValid

from .design import icon


def register_choices(canvas, *choices, menu_only=False):
    """Expose the existing choice models for the canvas they redraw."""
    previous = tuple(choice for choice in getattr(canvas, '_signallab_representation_choices', ())
                     if isValid(choice[1]))
    seen = {id(combo) for _, combo, _ in previous}
    added = []
    for label, combo in choices:
        if not isValid(combo) or id(combo) in seen:
            continue
        seen.add(id(combo))
        if menu_only:
            if combo.parent() is None:
                combo.setParent(canvas)
            combo.hide()
        added.append((label, combo, menu_only))
    canvas._signallab_representation_choices = (*previous, *added)
    window = getattr(canvas, '_signallab_window', None)
    if window is not None and isValid(window):
        window.representation.bind(added)


class RepresentationButton(QToolButton):
    def __init__(self, canvas, parent):
        super().__init__(parent)
        self.canvas = canvas
        self.setObjectName('figureRepresentation')
        self.setText('Representación')
        self.setIcon(icon('wave'))
        self.setIconSize(QSize(17, 17))
        self.setAccessibleName('Representación del gráfico')
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setMenu(QMenu(self))
        self.menu().aboutToShow.connect(self.rebuild)
        self.choices = []
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setSingleShot(True)
        self.refresh_timer.timeout.connect(self.refresh)
        self.bind(getattr(canvas, '_signallab_representation_choices', ()))

    def bind(self, choices):
        for label, combo, menu_only in choices:
            if not isValid(combo):
                continue
            self.choices.append((label, combo, menu_only))
            combo.installEventFilter(self)
            combo.destroyed.connect(self.schedule_refresh)
            combo.currentIndexChanged.connect(self.schedule_refresh)
            combo.currentIndexChanged.connect(self.restore_limits)
            combo.currentTextChanged.connect(self.schedule_refresh)
            model = combo.model()
            for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset, model.dataChanged):
                signal.connect(self.schedule_refresh)
        self.refresh()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Show, QEvent.Type.Hide, QEvent.Type.ShowToParent,
                            QEvent.Type.HideToParent, QEvent.Type.EnabledChange):
            self.schedule_refresh()
        return super().eventFilter(watched, event)

    @Slot()
    def restore_limits(self):
        from .vertical_ranges import restore_ranges
        if not isValid(self.canvas) or getattr(self.canvas, '_signallab_live', False):
            return
        figure = getattr(self.canvas, 'figure', None)
        if figure is not None:
            restore_ranges(figure)

    @Slot()
    def schedule_refresh(self):
        if isValid(self.refresh_timer) and not self.refresh_timer.isActive():
            self.refresh_timer.start(0)

    def available(self):
        return [(label, combo, menu_only) for label, combo, menu_only in self.choices
                if self.is_applicable(combo, menu_only) and self.has_alternatives(combo)]

    @staticmethod
    def has_alternatives(combo):
        # Separators are rows in a combo model but cannot be selected.
        found = False
        for row in range(combo.count()):
            index = combo.model().index(row, combo.modelColumn(), combo.rootModelIndex())
            if index.flags() & Qt.ItemFlag.ItemIsSelectable:
                if found:
                    return True
                found = True
        return False

    @staticmethod
    def is_applicable(combo, menu_only):
        return isValid(combo) and combo.isEnabled() and (menu_only or not combo.isHidden())

    def refresh(self):
        self.choices = [choice for choice in self.choices if isValid(choice[1])]
        choices = self.available()
        self.setVisible(bool(choices))
        self.setToolTip('\n'.join(f'{label} · {combo.currentText()}' for label, combo, _ in choices))

    def rebuild(self):
        menu = self.menu()
        menu.clear()
        choices = self.available()
        for label, combo, menu_only in choices:
            section = menu.addMenu(label) if len(choices) > 1 else menu
            for row in range(combo.count()):
                index = combo.model().index(row, combo.modelColumn(), combo.rootModelIndex())
                if not index.flags() & Qt.ItemFlag.ItemIsSelectable:
                    continue
                action = section.addAction(combo.itemText(row).replace('&', '&&'))
                action.setCheckable(True)
                action.setChecked(row == combo.currentIndex())
                action.setEnabled(bool(index.flags() & Qt.ItemFlag.ItemIsEnabled))
                item = QPersistentModelIndex(index)
                action.triggered.connect(
                    lambda _checked=False, source=combo, index=item, hidden=menu_only:
                    self.select(source, index, hidden))

    @staticmethod
    def select(combo, item, menu_only=False):
        selectable = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if (RepresentationButton.is_applicable(combo, menu_only) and item.isValid() and item.model() is combo.model()
                and (item.flags() & selectable) == selectable):
            combo.setCurrentIndex(item.row())
