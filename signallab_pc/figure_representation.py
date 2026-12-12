"""Expose a figure's existing result selectors without duplicating their state."""
from PySide6.QtCore import QEvent, QPersistentModelIndex, QSize, Qt, QTimer
from PySide6.QtWidgets import QMenu, QToolButton

from .design import icon


def register_choices(canvas, *choices):
    """Associate (label, combo) pairs with the canvas they actually redraw."""
    canvas._signallab_representation_choices = (
        *getattr(canvas, '_signallab_representation_choices', ()), *choices)
    window = getattr(canvas, '_signallab_window', None)
    if window is not None:
        window.representation.bind(choices)


class RepresentationButton(QToolButton):
    def __init__(self, canvas, parent):
        super().__init__(parent)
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
        for label, combo in choices:
            self.choices.append((label, combo))
            combo.installEventFilter(self)
            combo.currentIndexChanged.connect(self.schedule_refresh)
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

    def schedule_refresh(self, *_):
        if not self.refresh_timer.isActive():
            self.refresh_timer.start(0)

    def available(self):
        return [(label, combo) for label, combo in self.choices
                if not combo.isHidden() and combo.isEnabled() and combo.count() > 1]

    def refresh(self):
        choices = self.available()
        self.setVisible(bool(choices))
        self.setToolTip('\n'.join(f'{label} · {combo.currentText()}' for label, combo in choices))

    def rebuild(self):
        menu = self.menu()
        menu.clear()
        choices = self.available()
        for label, combo in choices:
            section = menu.addMenu(label) if len(choices) > 1 else menu
            for row in range(combo.count()):
                index = combo.model().index(row, combo.modelColumn(), combo.rootModelIndex())
                if not index.flags() & Qt.ItemFlag.ItemIsSelectable:
                    continue
                action = section.addAction(combo.itemText(row).replace('&', '&&'))
                action.setCheckable(True)
                action.setChecked(row == combo.currentIndex())
                action.setEnabled(bool(index.flags() & Qt.ItemFlag.ItemIsEnabled))
                action.triggered.connect(lambda _checked=False, source=combo, item=QPersistentModelIndex(index):
                                         self.select(source, item))

    @staticmethod
    def select(combo, item):
        selectable = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if (not combo.isHidden() and combo.isEnabled() and item.isValid() and item.model() is combo.model()
                and (item.flags() & selectable) == selectable):
            combo.setCurrentIndex(item.row())
