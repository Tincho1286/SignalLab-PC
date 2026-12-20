"""Navigate a calculation by its choices and carry compatible drafts forward."""

from PySide6.QtCore import QPoint, QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QMenu, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from .calculation_mode import METHOD_GUIDANCE
from .calculation_mode_input import mount_in_header
from .tool_catalog import normalized_key
from .validation import passive_fields
from .workflow_choices import public_variants, values_for, variant_title
from .workflow_inputs import prepare_inputs
from .wrapping_row import WrappingRow


def input_column(entry, values):
    """Identify data sources, including routes that share a column with operations."""
    for i, name in enumerate(entry['dimensions']):
        if name in ('Definición', 'Modelo'):
            return i
        if name == 'Entrada' and values[i] in ('Fórmula', 'Fórmulas', 'Muestras'):
            return i
    return None


class InputVariants(QWidget):
    """Persistent controls on the input form, independent of header compaction."""

    def __init__(self, parent, selector, column, choices):
        super().__init__(parent)
        self.setObjectName('inputVariants')
        self.buttons = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 8)
        layout.setSpacing(4)
        layout.addWidget(QLabel('Definición de entrada'))
        row = WrappingRow()
        row.flow.setSpacing(4)
        layout.addWidget(row)
        for index, name in enumerate(choices):
            button = QToolButton(self)
            button.setText(name)
            button.setAccessibleName('Entrada · '+name)
            button.setProperty('segment', True)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _=False, i=index: selector.selectors[column][1].activate_choice(i))
            self.buttons.append(button)
            row.flow.addWidget(button)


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
        self.models = (None,None)
        self.header_groups = []
        self.copy_source = None
        self.compact = False
        self.setObjectName('workflowSelector')
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 0, 16, 6)
        self.tray = WrappingRow(self)
        self.tray.setObjectName('workflowTray')
        self.tray.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        outer.addWidget(self.tray)
        self.flow = self.tray.flow
        self.flow.setContentsMargins(8, 4, 8, 4)
        self.flow.setSpacing(12)

        self.copy_button = QToolButton()
        self.copy_button.setObjectName('variantCopyButton')
        self.copy_button.setText('Usar entrada anterior')
        self.copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.copy_button.clicked.connect(self.copy_previous_input)
        self.copy_group = QWidget()
        copy_layout = QHBoxLayout(self.copy_group)
        copy_layout.setContentsMargins(0, 0, 0, 0)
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
        self.bind_models()
        self.refresh_choices()

    def build_selectors(self):
        while self.flow.count():
            widget = self.flow.takeAt(0).widget()
            if widget not in (self.copy_group, self.short_choice):
                widget.hide()
                widget.deleteLater()
        self.selectors.clear()
        self.header_groups = [self.header_group(label,index) for index,label in enumerate(('Dirección','Método'))]
        for index, dimension in enumerate(self.entry['dimensions']):
            group = QWidget()
            layout = QHBoxLayout(group)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(5)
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
            if self.entry['title']=='Transformada de Fourier' and index==2:
                self.flow.addWidget(self.header_groups[1][0])
            self.flow.addWidget(group)
            self.selectors.append((group, combo, fixed))
        self.flow.addWidget(self.header_groups[0][0])
        if self.entry['title']!='Transformada de Fourier':
            self.flow.addWidget(self.header_groups[1][0])
        self.flow.addWidget(self.short_choice)
        self.flow.addWidget(self.copy_group)

    def header_group(self, label, index):
        group=QWidget()
        layout=QHBoxLayout(group)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(5)
        title=QLabel(label)
        title.setObjectName('variantCaption')
        choice=WorkflowChoice()
        choice.setObjectName('workflowChoice')
        choice.setAccessibleName(label)
        choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        if index==1:
            choice.setToolTip('\n'.join(f'{name}. {text}' for name,text in METHOD_GUIDANCE))
        title.setBuddy(choice)
        choice.activated.connect(lambda row: self.choose_header(index, choice.itemText(row)))
        layout.addWidget(title)
        layout.addWidget(choice)
        return group,choice

    def bind_models(self):
        page=self.window.pages.get(self.window.current_operation)
        panel=getattr(page,'panel',None)
        direction,method=None,getattr(panel,'method',None)
        if not isinstance(method,QComboBox) or not method.property('calculationMethodSelector'):
            method=None
        if self.current_key[0]=='transform_lab':
            direction=panel.mode
            mount_in_header(direction,row=panel.direction_row)
        if self.current_key in (('fourier',4),('fourier',5)):
            direction=page.series_operation
            method=panel.series_method
            mount_in_header(direction)
        if method is not None:
            mount_in_header(method)
        models=(direction,method)
        for before,after in zip(self.models,models,strict=True):
            if before is not after:
                if before is not None:before.currentIndexChanged.disconnect(self.refresh_choices)
                if after is not None:after.currentIndexChanged.connect(self.refresh_choices)
        self.models=models

    def method_destination(self):
        title=self.entry['title']
        values=values_for(self.entry,self.current_key)
        if title=='Transformada de Fourier':
            target=(*values[:2],'Fórmula')
        elif title in ('Convolución','Correlación y autocorrelación') and values[0]=='Continua':
            target=('Continua','Fórmulas')
        else:
            return None
        return next((key for key,row in self.variants() if row==target),None)

    def header_values(self, index):
        model=self.models[index]
        if model is not None and (index==0 or model.property('calculationInput') is not False):
            return [model.itemText(row) for row in range(model.count())],model.currentText()
        if index==1:
            if self.method_destination():
                return [value for value,_ in METHOD_GUIDANCE],'Numérico'
            if self.entry['title']=='Transformada de Fourier':
                return ['Numérico'],'Numérico'
        return [],''

    def choose_header(self, index, selection):
        model=self.models[index]
        if model is not None:
            model.setCurrentText(selection)
        elif index==1 and selection!='Numérico' and (target:=self.method_destination()):
            self.select(target)
            self.models[1].setCurrentText(selection)

    def variants(self):
        public = public_variants(self.entry)
        if any(key == self.current_key for key, _ in public):
            return public
        # Historical sessions can still show the study that was saved with them.
        return self.entry['variants']

    def refresh_choices(self, *_):
        if not self.selectors and not any(self.models):
            self.hide()
            return
        values = values_for(self.entry, self.current_key)
        available = self.variants()
        page = self.window.pages.get(self.window.current_operation)
        workspace = getattr(page, 'workspace', None)
        column = input_column(self.entry, values) if workspace is not None else None
        has_header = False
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
            # Laplace and Z use the live direction and method on their main page.
            if index == column and adjustable:
                form = workspace.inputs.content.widget()
                control = getattr(workspace, 'input_variants', None)
                if control is None:
                    control = workspace.input_variants = InputVariants(form, self, index, choices)
                    form.layout().insertWidget(0, control)
                control.buttons[combo.currentIndex()].setChecked(True)
            show_route_choice=self.current_key[0]!='transform_lab' and index != column
            if self.entry['dimensions'][index]=='Entrada' and show_route_choice:
                group.layout().itemAt(0).widget().setText('Operación')
                combo.setAccessibleName('Operación')
                show_route_choice = adjustable
            has_header |= show_route_choice
            group.setVisible(show_route_choice and not self.compact)
        for index,(group,choice) in enumerate(self.header_groups):
            labels,selected=self.header_values(index)
            with QSignalBlocker(choice):
                choice.clear()
                choice.addItems(labels)
                choice.setCurrentText(selected)
            choice.setEnabled(len(labels)>1)
            if index==1:
                fixed_dft=len(labels)==1 and values and values[0]=='DFT / FFT'
                choice.setToolTip('DFT/FFT se calcula numéricamente a partir del registro.' if fixed_dft else
                                   '\n'.join(f'{name}. {text}' for name,text in METHOD_GUIDANCE))
            group.setVisible(bool(labels) and not self.compact)
        title = self.header_title(self.current_key, values)
        selection=[selected for index in range(2) if (selected:=self.header_values(index)[1])]
        self.short_choice.setText(' · '.join(filter(None,[title,*selection])))
        self.short_choice.setToolTip('Cambiar operación o método · ' + title)
        self.short_choice.setVisible(self.compact)
        self.has_header_choices = (has_header and len(available) > 1) or bool(selection)
        self.update_copy_visibility()
        self.setVisible(self.has_header_choices or self.copy_source is not None)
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

    def header_title(self, key, values):
        column = input_column(self.entry, values)
        if column is None or key[0]=='transform_lab':
            return variant_title(self.entry, key)
        return ' · '.join(value for i,value in enumerate(values) if i!=column)

    def prepare_short_menu(self):
        menu = self.short_choice.menu()
        menu.clear()
        variants=self.variants()
        current = values_for(self.entry,self.current_key)
        destinations = {}
        for key, row in variants if len(variants)>1 else ():
            title = self.header_title(key,row)
            column = input_column(self.entry,row)
            if title and (title not in destinations or key==self.current_key or
                          (column is not None and row[column]==current[column])):
                destinations[title] = key
        for title,key in destinations.items():
            action = menu.addAction(title)
            action.setData(key)
            action.setCheckable(True)
            action.setChecked(key == self.current_key)
            action.triggered.connect(lambda _checked=False, target=key: self.select(target))
        for index,label in enumerate(('Dirección','Método')):
            choices,selected=self.header_values(index)
            if index==1 and choices==['Numérico']:
                menu.addAction('Método · Numérico').setEnabled(False)
            elif len(choices)>1:
                submenu=menu.addMenu(label)
                for value in choices:
                    action=submenu.addAction(value)
                    action.setCheckable(True)
                    action.setChecked(value==selected)
                    action.triggered.connect(lambda _checked=False,i=index,v=value: self.choose_header(i,v))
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
        for combo in [*(row[1] for row in self.selectors),*(row[1] for row in self.header_groups)]:
            if combo.isVisible() and combo.isEnabled():
                combo.setFocus()
                combo.showPopup()
                break

    def select(self, key):
        if key == self.current_key:
            return
        previous = variant_title(self.entry, self.current_key)
        source = self.window.pages.get(self.window.current_operation)
        route = self.window.route_for_key(key)
        existed = self.window.has_tool_draft(route)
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
        if self.entry is not None and not getattr(self,'has_header_choices',True):
            self.setVisible(self.copy_source is not None)
            if self.compact and self.copy_source is not None:
                self.short_choice.setText('Usar entrada anterior')

    def clear_copy(self):
        self.copy_source = None
        self.update_copy_visibility()

    def reset(self):
        self.clear_copy()
        self.memory.clear()
        for model in self.models:
            if model is not None:model.currentIndexChanged.disconnect(self.refresh_choices)
        self.models = (None,None)
        self.entry = self.current_key = None
        self.hide()
