"""Navigate a calculation by its choices and carry compatible drafts forward."""

from PySide6.QtCore import QPoint, QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QLabel, QMenu, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from .tool_catalog import normalized_key
from .validation import passive_fields
from .workflow_choices import public_variants, values_for, variant_title
from .workflow_inputs import prepare_inputs
from .wrapping_row import WrappingRow


class WorkflowChoice(QComboBox):
    """Keep the current calculation's choices in a freshly sized themed menu."""

    def __init__(self):
        super().__init__()
        self.popup=QMenu(self)
        self.popup.setObjectName('variantMenu')
        self.popup.aboutToHide.connect(super().hidePopup)

    def showPopup(self):
        if not self.count():return
        self.popup.clear()
        self.popup.setMinimumWidth(self.width())
        for index in range(self.count()):
            action=self.popup.addAction(self.itemIcon(index),self.itemText(index))
            action.setData(index)
            action.setCheckable(True)
            action.setChecked(index==self.currentIndex())
            action.triggered.connect(lambda _checked=False,row=index:self.activate_choice(row))
        self.popup.ensurePolished()
        self.popup.adjustSize()
        self.popup.popup(self.mapToGlobal(QPoint(0,self.height()+4)))
        if self.currentIndex()>=0:
            self.popup.setActiveAction(self.popup.actions()[self.currentIndex()])

    def activate_choice(self,row):
        self.setCurrentIndex(row)
        self.textActivated.emit(self.itemText(row))
        self.activated.emit(row)

    def hidePopup(self):
        if self.popup.isVisible():self.popup.hide()
        super().hidePopup()


class WorkflowSelector(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.entry = None
        self.current_key = None
        self.memory = {}
        self.selectors = []
        self.copy_source = None
        self.compact = False
        self.setObjectName('workflowSelector')
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 0, 16, 10)
        self.tray = WrappingRow(self)
        self.tray.setObjectName('workflowTray')
        self.tray.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        outer.addWidget(self.tray)
        self.flow = self.tray.flow
        self.flow.setContentsMargins(12, 8, 12, 8)
        self.flow.setSpacing(10)

        self.copy_button = QToolButton()
        self.copy_button.setObjectName('variantCopyButton')
        self.copy_button.setText('Usar entrada anterior')
        self.copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.copy_button.clicked.connect(self.copy_previous_input)
        self.copy_group = QWidget()
        copy_layout = QVBoxLayout(self.copy_group)
        copy_layout.setContentsMargins(0, 0, 0, 0)
        copy_layout.addStretch()
        copy_layout.addWidget(self.copy_button)
        self.short_choice = QToolButton()
        self.short_choice.setObjectName('workflowCompactChoice')
        self.short_choice.setAccessibleName('Cambiar operación o método')
        self.short_choice.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.short_choice.setCursor(Qt.CursorShape.PointingHandCursor)
        self.short_choice.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.short_choice.setMenu(QMenu(self.short_choice))
        self.short_choice.menu().setObjectName('variantMenu')
        self.short_choice.menu().aboutToShow.connect(self.prepare_short_menu)
        self.hide()

    def set_entry(self, entry, item):
        key = normalized_key(item)
        self.memory[entry['key']] = key
        if self.current_key != key or self.entry is not entry:
            self.clear_copy()
        if self.entry is not entry:
            self.entry = entry
            self.build_selectors()
        self.current_key = key
        self.refresh_choices()

    def build_selectors(self):
        while self.flow.count():
            widget = self.flow.takeAt(0).widget()
            if widget not in (self.copy_group, self.short_choice):
                widget.hide()
                widget.deleteLater()
        self.selectors.clear()
        for index, dimension in enumerate(self.entry['dimensions']):
            group = QWidget()
            layout = QVBoxLayout(group)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(3)
            label = QLabel(dimension)
            label.setObjectName('variantCaption')
            combo = WorkflowChoice()
            combo.setObjectName('workflowChoice')
            combo.setAccessibleName(dimension)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            combo.setCursor(Qt.CursorShape.PointingHandCursor)
            label.setBuddy(combo)
            fixed = QLabel()
            fixed.setObjectName('workflowFixed')
            layout.addWidget(label)
            layout.addWidget(combo, 1)
            layout.addWidget(fixed, 1)
            combo.activated.connect(lambda _selection, column=index: self.choose_value(column))
            self.flow.addWidget(group)
            self.selectors.append((group, combo, fixed))
        self.flow.addWidget(self.short_choice)
        self.flow.addWidget(self.copy_group)

    def variants(self):
        public = public_variants(self.entry)
        if any(key == self.current_key for key, _ in public):
            return public
        # Historical sessions can still show the study that was saved with them.
        return self.entry['variants']

    def refresh_choices(self):
        if not self.selectors:
            self.hide()
            return
        values = values_for(self.entry, self.current_key)
        available = self.variants()
        # A downstream choice depends on the selections to its left.
        for index, (group, combo, fixed) in enumerate(self.selectors):
            choices = list(dict.fromkeys(row[index] for _, row in available if row[:index] == values[:index]))
            with QSignalBlocker(combo):
                combo.clear()
                combo.addItems(choices)
                combo.setCurrentText(values[index])
            adjustable = len(choices) > 1
            combo.setVisible(adjustable)
            fixed.setText(values[index])
            fixed.setVisible(not adjustable)
            group.setVisible(not self.compact)
        title = variant_title(self.entry, self.current_key)
        self.short_choice.setText(title)
        self.short_choice.setToolTip('Cambiar operación o método · ' + title)
        self.short_choice.setVisible(self.compact)
        self.update_copy_visibility()
        self.setVisible(len(available) > 1)
        self.flow.invalidate()
        self.tray.reserve_rows()

    def adapt_height(self, height):
        compact = height < 530 or self.width() < 610
        if compact != self.compact:
            self.compact = compact
            if self.entry is not None and not self.isHidden():
                self.refresh_choices()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.adapt_height(self.window.height())

    def prepare_short_menu(self):
        menu = self.short_choice.menu()
        menu.clear()
        for key, _ in self.variants():
            action = menu.addAction(variant_title(self.entry,key))
            action.setData(key)
            action.setCheckable(True)
            action.setChecked(key == self.current_key)
            action.triggered.connect(lambda _checked=False, target=key: self.select(target))
        if self.copy_source is not None:
            menu.addSeparator()
            menu.addAction('Usar entrada anterior', self.copy_previous_input)

    def choose_value(self, index):
        combo = self.selectors[index][1]
        values = values_for(self.entry, self.current_key)
        prefix = (*values[:index], combo.currentText())
        candidates = [(key, row) for key, row in self.variants() if row[:len(prefix)] == prefix]
        if candidates:
            # Keep compatible downstream choices, starting with the nearest one.
            key, _ = max(candidates, key=lambda pair: tuple(
                old == new for old, new in zip(values[len(prefix):], pair[1][len(prefix):], strict=True)
            ))
            self.select(key)

    def open_menu(self):
        if self.short_choice.isVisible():
            self.short_choice.showMenu()
            return
        for _, combo, _ in self.selectors:
            if combo.isVisible():
                combo.setFocus()
                combo.showPopup()
                break

    def select(self, key):
        if key == self.current_key:
            return
        previous = variant_title(self.entry, self.current_key)
        source = self.window.pages.get(self.window.current_operation)
        route = self.window.route_for_key(key)
        existed = route in self.window.pages
        self.window.open_tool(route)
        target = self.window.pages.get(route)
        if source is None or target is None or source is target:
            return
        with passive_fields():
            plan = prepare_inputs(source, target)
            if not existed:
                note = plan.apply()
            elif plan.actions:
                self.copy_source = source
                self.copy_button.setToolTip(f'Cargar los datos de «{previous}» en esta vista.')
                self.update_copy_visibility()
                note = 'Esta vista ya tiene sus propios datos. Podés usar la entrada anterior.'
            else:
                note = plan.note
        self.report_transition(target, note)
        self.tray.reserve_rows()

    def report_transition(self, target, note):
        workspace = getattr(target, 'workspace', None)
        if workspace is not None:
            workspace.show_input_transition(note)
        self.window.statusBar().showMessage(note, 10000)

    def copy_previous_input(self):
        target = self.window.pages.get(self.window.current_operation)
        if self.copy_source is not None and target is not None:
            with passive_fields():
                note = prepare_inputs(self.copy_source, target).apply()
            self.report_transition(target, note)
            self.clear_copy()
            self.tray.reserve_rows()

    def update_copy_visibility(self):
        visible = self.copy_source is not None and not self.compact
        self.copy_button.setVisible(visible)
        self.copy_group.setVisible(visible)

    def clear_copy(self):
        self.copy_source = None
        self.update_copy_visibility()

    def reset(self):
        self.clear_copy()
        self.memory.clear()
        self.entry = self.current_key = None
        self.hide()
