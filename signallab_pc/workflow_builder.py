"""Sequential editor for the same definitions used by Python and the CLI."""

from copy import deepcopy

from PySide6.QtCore import QSignalBlocker, QTimer, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QMenu, QMessageBox, QPushButton, QScrollArea, QSpinBox,
                               QSplitter, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .atomic_file import write_text
from .figure_controls import WrappedControls
from .input_files import read_json
from .live_workflow import LIVE_OPERATIONS
from .workflow_application import MAX_DOCUMENT_BYTES, WorkflowDefinition, _accepts_source, _ARITY, _parameters
from .workflow_operation_catalog import CATALOG, GUIDE_ROUTES
from .workflow_desktop import _REFERENCE_NETWORK, preflight_bound_workflow, run_bound_workflow
from .workflow_draft import WorkflowDraft, definition_text
from .workflow_examples import RF_STUDY, definition as example_definition, sections as example_sections
from .workflow_fields import FIELDS, initial
from .workflow_parameter_editor import parameter_editor
from .workspaces import ROUTES


LIVE_SOURCES = {'hardware':'SDR por USB','network':'SDR por red','virtual':'Tono virtual'}


def _note(text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def _bar(owner):
    widget = QWidget()
    layout = WrappedControls(widget)
    policy = widget.sizePolicy()
    policy.setHeightForWidth(True)
    widget.setSizePolicy(policy)
    owner.addWidget(widget)
    return layout


def _button(bar, title, command):
    button = QPushButton(title)
    if command is not None:
        button.clicked.connect(command)
    bar.addWidget(button)
    return button


def _scroll():
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    return scroll


def _picker(label):
    picker = QComboBox()
    picker.setAccessibleName(label)
    picker.setMinimumContentsLength(12)
    picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    return picker


class _OperationPicker(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('Añadir operación')
        box = QVBoxLayout(self)
        box.addWidget(_note('Elegí un cálculo. Sus entradas y parámetros se configuran en el flujo.'))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setAccessibleName('Operaciones de flujo por área')
        box.addWidget(self.tree, 1)
        self.details = _note('')
        box.addWidget(self.details)
        self.add = _button(_bar(box), 'Añadir etapa', self.accept)
        self.add.setEnabled(False)
        categories = {}
        for key, operation in sorted(CATALOG.items(), key=lambda item: (item[1].area, item[1].name)):
            if operation.area not in categories:
                area = QTreeWidgetItem([operation.area])
                area.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.tree.addTopLevelItem(area)
                categories[operation.area] = area
            node = QTreeWidgetItem([operation.name])
            node.setData(0, Qt.ItemDataRole.UserRole, key)
            node.setToolTip(0, operation.hint)
            categories[operation.area].addChild(node)
        self.tree.expandAll()
        self.tree.currentItemChanged.connect(self.show_details)
        self.tree.itemDoubleClicked.connect(lambda item, _column: self.accept() if self.operation else None)
        width = min(620, self.screen().availableGeometry().width() - 36)
        height = min(530, self.screen().availableGeometry().height() - 48)
        self.resize(width, height)

    @property
    def operation(self):
        item = self.tree.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None

    def show_details(self):
        self.add.setEnabled(self.operation is not None)
        if self.operation is None:
            self.details.clear()
            return
        row = CATALOG[self.operation]
        self.details.setText(row.hint + '\nResultado · ' + row.result)


class WorkflowBuilder(QDialog):
    def __init__(self, window, definition=None, bindings=None):
        super().__init__(window)
        self.window = window
        self.project = window.project
        self.setWindowTitle('Constructor de flujos')
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.draft = WorkflowDraft(definition, bindings)
        self.saved_document = deepcopy(self.draft.document)
        self.saved_bindings = dict(self.draft.bindings)
        self.live_source = None
        self.reference_network = None
        self.stage_index = -1
        self.stage_reader = None
        root = QVBoxLayout(self)
        self.title = QLineEdit(self.draft.document['title'])
        self.title.setPlaceholderText('Ej. Análisis de una señal filtrada')
        self.title.setAccessibleName('Nombre del flujo')
        self.title.setMaxLength(100)
        form = QFormLayout()
        form.addRow('Nombre del flujo', self.title)
        root.addLayout(form)
        toolbar = _bar(root)
        _button(toolbar, 'Abrir JSON…', self.open_file)
        _button(toolbar, 'Guardar JSON…', self.save_file)
        examples = _button(toolbar, 'Ejemplos', None)
        example_menu = QMenu(examples)
        for entry in example_sections():
            example_menu.addAction(entry['title'], lambda checked=False, key=entry['study']: self.open_example(key))
        example_menu.addAction('SDR en vivo · trasladar y diezmar', self.open_live_example)
        examples.setMenu(example_menu)
        _button(toolbar, 'Ayuda del flujo', self.show_help)
        self.help_shortcut = QShortcut(QKeySequence('F1'), self)
        self.help_shortcut.activated.connect(self.show_stage_help)

        self.tabs = QTabWidget()
        self.stage_page = QWidget()
        stage_area = QVBoxLayout(self.stage_page)
        stage_bar = _bar(stage_area)
        _button(stage_bar, 'Añadir operación…', self.add_stage)
        self.rename_stage = _button(stage_bar, 'Renombrar…', self.rename_stage_at_selection)
        self.duplicate_stage = _button(stage_bar, 'Duplicar', self.duplicate_stage_at_selection)
        self.up = _button(stage_bar, 'Subir', lambda: self.move_stage(-1))
        self.down = _button(stage_bar, 'Bajar', lambda: self.move_stage(1))
        self.remove = _button(stage_bar, 'Quitar', self.remove_stage_at_selection)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.stages = QListWidget()
        self.stages.setAccessibleName('Secuencia de etapas')
        self.stages.setWordWrap(True)
        self.stage_detail = _scroll()
        split.addWidget(self.stages)
        split.addWidget(self.stage_detail)
        split.setSizes([228, 600])
        split.setStretchFactor(1, 1)
        stage_area.addWidget(split, 1)
        self.tabs.addTab(self.stage_page, 'Etapas')

        self.inputs_page = QWidget()
        input_area = QVBoxLayout(self.inputs_page)
        input_bar = _bar(input_area)
        _button(input_bar, 'Añadir entrada externa', self.add_input)
        _button(input_bar, 'Actualizar registros', self.refresh_inputs)
        self.inputs_scroll = _scroll()
        input_area.addWidget(self.inputs_scroll, 1)
        self.tabs.addTab(self.inputs_page, 'Entradas')

        self.output_page = _scroll()
        self.tabs.addTab(self.output_page, 'Salidas')
        self.live_page = QWidget()
        live = QVBoxLayout(self.live_page)
        live.addWidget(_note('Conectá un receptor a una entrada del flujo y elegí qué salida ver en el monitor. Las muestras se procesan en vivo.'))
        live_form = QFormLayout()
        self.live_input = _note('')
        self.live_output = _picker('Salida que se muestra en el monitor')
        live_form.addRow('Entrada para SDR',self.live_input)
        live_form.addRow('Salida para observar',self.live_output)
        live.addLayout(live_form)
        self.live_path = _note('')
        live.addWidget(self.live_path)
        _button(_bar(live),'Cambiar fuente…',lambda:self.tabs.setCurrentWidget(self.inputs_page))
        live_bar = _bar(live)
        self.execute_live = _button(live_bar, 'Abrir monitor SDR', self.run_live)
        self.execute_live.setObjectName('primary')
        _button(live_bar, 'Probar con un tono virtual', self.open_live_example)
        self.live_output.currentIndexChanged.connect(self.show_live_path)
        live.addStretch(1)
        self.tabs.addTab(self.live_page,'SDR en vivo')
        root.addWidget(self.tabs, 1)
        self.status = _note('Agregá una operación o abrí una definición para editarla.')
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self.status)
        actions = _bar(root)
        _button(actions, 'Validar', self.validate)
        self.execute = _button(actions, 'Ejecutar flujo', self.run)
        self.execute.setObjectName('primary')
        _button(actions, 'Configurar SDR en vivo', lambda: self.tabs.setCurrentWidget(self.live_page))
        self.back_button = _button(actions, 'Volver al escritorio', self.hide)
        self.back_button.setToolTip('Deja abierto el borrador durante esta sesión.')

        self.stages.currentRowChanged.connect(self.select_stage)
        self.tabs.currentChanged.connect(self.tab_changed)
        self.rebuild_stages(0)
        rect = self.screen().availableGeometry()
        self.resize(min(950, rect.width() - 42), min(760, rect.height() - 52))

    def confirm_replace(self):
        try:
            self.sync_stage()
        except ValueError:
            changed = True
        else:
            changed = self.draft.document != self.saved_document or self.draft.bindings != self.saved_bindings
        if not changed:
            return True
        answer = QMessageBox.question(self, 'Cambios en el flujo',
                                      'Si continuás, se van a perder los cambios de esta edición.',
                                      QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                                      QMessageBox.StandardButton.Cancel)
        return answer == QMessageBox.StandardButton.Discard

    def discard(self):
        if getattr(self.window, '_workflow_builder', None) is self:
            self.window._workflow_builder = None
        super().reject()

    def reject(self):
        if self.confirm_replace():
            self.discard()

    def show_help(self):
        self.window.show_workflow_help()
        self.reveal_library()

    def show_stage_help(self):
        key = (GUIDE_ROUTES[self.draft.steps[self.stage_index]['operation']]
               if self.tabs.currentWidget() is self.stage_page and self.stage_index >= 0 else None)
        if key is None:
            self.show_help()
        else:
            self.window.show_tool_help(ROUTES[key])
            self.reveal_library()

    def reveal_library(self):
        self.lower()
        self.window.raise_()
        self.window.activateWindow()

    def _load(self, definition, *, bindings=None, reference=None):
        self.draft = WorkflowDraft(definition, bindings)
        self.saved_document = deepcopy(self.draft.document)
        self.saved_bindings = dict(self.draft.bindings)
        self.live_source = None
        self.execute.setEnabled(True)
        self.reference_network = reference
        self.title.setText(definition.title)
        self.tabs.setCurrentWidget(self.stage_page)
        self.rebuild_stages(0)
        self.status.setText('Definición abierta. Revisá las entradas del proyecto antes de ejecutar.')

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir flujo', '', 'Definición de flujo (*.json)')
        if not path:
            return
        try:
            definition = WorkflowDefinition(read_json(path, max_bytes=MAX_DOCUMENT_BYTES))
        except (ValueError, OSError, MemoryError) as exc:
            self.status.setText(str(exc))
            return
        if self.confirm_replace():
            self._load(definition)

    def open_example(self, key):
        if not self.confirm_replace():
            return
        try:
            definition = example_definition(key)
        except (ValueError, OSError, MemoryError) as exc:
            self.status.setText(str(exc))
            return
        reference = 'network' if key == RF_STUDY else None
        self._load(definition, bindings={reference: _REFERENCE_NETWORK} if reference else None, reference=reference)

    def save_file(self):
        try:
            self.sync_stage()
            definition = self.draft.definition()
            path, _ = QFileDialog.getSaveFileName(self, 'Guardar definición del flujo', '', 'Definición de flujo (*.json)')
            if not path:
                return
            write_text(path, definition_text(definition))
        except (ValueError, OSError, MemoryError) as exc:
            self.status.setText(str(exc))
            return
        self.saved_document = deepcopy(self.draft.document)
        self.saved_bindings = dict(self.draft.bindings)
        self.status.setText('Definición guardada. Asigná los registros al abrirla en otro proyecto.')

    def sync_stage(self):
        self.draft.document['title'] = self.title.text()
        if self.stage_reader is not None:
            stage = self.draft.steps[self.stage_index]
            try:
                stage['parameters'] = self.stage_reader()
            except ValueError as exc:
                raise ValueError(f'Etapa {stage["id"]}. {exc}') from exc

    def try_sync(self):
        try:
            self.sync_stage()
        except ValueError as exc:
            self.status.setText(str(exc))
            return False
        return True

    def select_stage(self, index):
        if self.try_sync():
            self.mount_stage(index)
        else:
            with QSignalBlocker(self.stages):
                self.stages.setCurrentRow(self.stage_index)

    def rebuild_stages(self, index):
        index = min(index, len(self.draft.steps) - 1)
        with QSignalBlocker(self.stages):
            self.stages.clear()
            for number, stage in enumerate(self.draft.steps, 1):
                self.stages.addItem(f'{number}. {CATALOG[stage["operation"]].name}\n{stage["id"]}')
            self.stages.setCurrentRow(index)
        self.mount_stage(index)
        self.render_outputs()

    def mount_stage(self, index):
        self.stage_index = index
        self.stage_reader = None
        for button in (self.rename_stage, self.duplicate_stage, self.remove):
            button.setEnabled(index >= 0)
        self.up.setEnabled(index > 0)
        self.down.setEnabled(0 <= index < len(self.draft.steps) - 1)
        detail = QWidget()
        layout = QVBoxLayout(detail)
        if index < 0:
            layout.addWidget(_note('Acá se configuran las entradas y los parámetros de cada etapa.'))
        else:
            stage = self.draft.steps[index]
            item = CATALOG[stage['operation']]
            heading = _note(item.name)
            heading.setObjectName('sectionTitle')
            layout.addWidget(heading)
            layout.addWidget(_note(item.hint))
            layout.addWidget(_note('Resultado · ' + item.result))
            _button(_bar(layout), 'Ayuda de la etapa (F1)', self.show_stage_help)
            form = QFormLayout()
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            layout.addLayout(form)
            arities = _ARITY[stage['operation']]
            if len(arities) > 1:
                size = QSpinBox()
                size.setAccessibleName('Cantidad de entradas de la etapa')
                size.setRange(min(arities), max(arities))
                size.setValue(len(stage['inputs']))
                size.valueChanged.connect(lambda count: self.resize_sources(size, count))
                form.addRow('Cantidad de entradas', size)
            for position, source in enumerate(stage['inputs']):
                chooser = _picker(item.input_name(position))
                chooser.addItem('Elegir una entrada…', '')
                for name in self.draft.inputs:
                    chooser.addItem('Proyecto · ' + name, name)
                for prior in self.draft.steps[:index]:
                    chooser.addItem(f'{prior["id"]} · {CATALOG[prior["operation"]].result}', prior['id'])
                chooser.setCurrentIndex(max(0, chooser.findData(source)))
                chooser.currentIndexChanged.connect(lambda _idx, control=chooser, pos=position:
                                                    self.set_source(stage, pos, control.currentData()))
                form.addRow(item.input_name(position), chooser)
            try:
                params, self.stage_reader = parameter_editor(FIELDS[stage['operation']], stage['parameters'])
            except (KeyError, TypeError, ValueError, IndexError) as exc:
                layout.addWidget(_note(f'No se pueden cargar los campos de {stage["id"]}. '
                                       'Podés restablecer los parámetros para editar esta etapa.'))
                _button(_bar(layout), 'Restablecer parámetros', self.reset_parameters)
                self.status.setText(str(exc))
            else:
                layout.addWidget(params)
        layout.addStretch()
        self.stage_detail.setWidget(detail)

    def set_source(self, stage, position, name):
        stage['inputs'][position] = name
        self.status.setText('Entrada actualizada. Validá el flujo antes de ejecutarlo.')

    def reset_parameters(self):
        stage = self.draft.steps[self.stage_index]
        stage['parameters'] = initial(FIELDS[stage['operation']])
        self.mount_stage(self.stage_index)
        self.status.setText('Se cargaron los parámetros iniciales de la etapa.')

    def resize_sources(self, control, size):
        if not self.try_sync():
            with QSignalBlocker(control):
                control.setValue(len(self.draft.steps[self.stage_index]['inputs']))
            return
        sources = self.draft.steps[self.stage_index]['inputs']
        sources[:] = (sources + [''] * size)[:size]
        self.mount_stage(self.stage_index)

    def add_stage(self):
        if not self.try_sync():
            return
        picker = _OperationPicker(self)
        operation = picker.operation if picker.exec() == QDialog.DialogCode.Accepted else None
        picker.deleteLater()
        if operation is None:
            return
        try:
            index = self.draft.add_step(operation, initial(FIELDS[operation]))
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.rebuild_stages(index)
        self.status.setText('Etapa añadida. Configurá sus entradas y parámetros.')

    def rename(self, name):
        value, accepted = QInputDialog.getText(self, 'Renombrar', 'Nombre dentro del flujo', text=name)
        if not accepted:
            return False
        try:
            self.draft.rename(name, value.strip())
        except ValueError as exc:
            self.status.setText(str(exc))
            return False
        return True

    def rename_stage_at_selection(self):
        if self.try_sync() and self.rename(self.draft.steps[self.stage_index]['id']):
            self.rebuild_stages(self.stage_index)

    def duplicate_stage_at_selection(self):
        if not self.try_sync():
            return
        try:
            self.draft.duplicate(self.stage_index)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.rebuild_stages(self.stage_index + 1)

    def move_stage(self, direction):
        if not self.try_sync():
            return
        new_index = self.stage_index + direction
        try:
            self.draft.move(self.stage_index, new_index)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.rebuild_stages(new_index)

    def remove_stage_at_selection(self):
        self.draft.remove_step(self.stage_index)
        self.rebuild_stages(self.stage_index)
        self.status.setText('Etapa quitada. Revisá las entradas de las etapas que dependían de ella.')

    def add_input(self):
        try:
            self.draft.add_input()
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.refresh_inputs()
        self.mount_stage(self.stage_index)

    def _edit_input(self, name, *, remove=False):
        if remove:
            self.draft.remove_input(name)
            if self.live_source and self.live_source[0]==name:
                self.set_live_source(name,None,refresh=False)
            if self.reference_network == name:
                self.reference_network = None
        else:
            old = self.draft.inputs.index(name)
            if not self.rename(name):
                return
            if self.reference_network == name:
                self.reference_network = self.draft.inputs[old]
            if self.live_source and self.live_source[0]==name:
                self.live_source = (self.draft.inputs[old],self.live_source[1])
        self.refresh_inputs()
        self.mount_stage(self.stage_index)

    def constraints(self, name):
        for step in self.draft.steps:
            if name not in step['inputs']:
                continue
            operation = step['operation']
            try:
                placeholders = tuple(f'in_{i}' for i in range(len(step['inputs'])))
                settings = _parameters(operation, placeholders, step['parameters'])
            except ValueError:
                continue
            for position, source in enumerate(step['inputs']):
                if source == name:
                    yield operation, position, settings

    def refresh_inputs(self):
        view = QWidget()
        box = QVBoxLayout(view)
        box.addWidget(_note('Asigná la fuente a cada entrada. Podés usar un registro del proyecto o conectar un SDR para procesar en vivo.'))
        headers = self.project.headers() if self.draft.inputs else ()
        bound = set(self.draft.bindings.values())
        available = [(row, self.project.describe(row['id'])) for row in reversed(headers)
                     if row['id'] in bound or not row.get('organization', {}).get('archived', False)]
        for name in self.draft.inputs:
            fields = QFormLayout()
            box.addLayout(fields)
            source = _picker('Fuente para '+name)
            source.addItem('Registro del proyecto',None)
            for kind,label in LIVE_SOURCES.items():
                source.addItem(label,kind)
            assigned = self.live_source[1] if self.live_source and self.live_source[0]==name else None
            source.setCurrentIndex(max(0,source.findData(assigned)))
            fields.addRow(name,source)
            source.currentIndexChanged.connect(lambda _idx,label=name,control=source:
                                               self.set_live_source(label,control.currentData()))
            combo = _picker('Registro para ' + name)
            combo.addItem('Elegí un registro…')
            if name == self.reference_network:
                combo.addItem('Atenuador de la guía · Touchstone', _REFERENCE_NETWORK)
            rules = tuple(self.constraints(name))
            for row, info in available:
                if all(_accepts_source(op, info, position, settings) for op, position, settings in rules):
                    suffix = ' · Archivado' if row.get('organization', {}).get('archived') else ''
                    combo.addItem(f'{row["title"]} · {row["operation"]}{suffix}', row['id'])
            previous = self.draft.bindings.get(name)
            index = combo.findData(previous)
            if previous and index < 0:
                combo.addItem('Asignación anterior fuera de las opciones compatibles', previous)
                index = combo.count() - 1
            if combo.count() == 1:
                combo.setItemText(0, 'No hay registros compatibles')
            combo.setCurrentIndex(max(0, index))
            combo.currentIndexChanged.connect(lambda _idx, label=name, control=combo:
                                              self.assign(label, control.currentData()))
            if assigned is None:
                fields.addRow('Registro',combo)
            else:
                combo.deleteLater()
            bar = _bar(box)
            if assigned:
                _button(bar,'Configurar y ver en vivo',lambda:self.tabs.setCurrentWidget(self.live_page))
            _button(bar, 'Renombrar…', lambda checked=False, label=name: self._edit_input(label))
            _button(bar, 'Quitar entrada', lambda checked=False, label=name: self._edit_input(label, remove=True))
        box.addStretch()
        self.inputs_scroll.setWidget(view)

    def set_live_source(self,name,kind,*,refresh=True):
        if kind is None:
            if self.live_source and self.live_source[0]==name:
                self.live_source = None
        else:
            self.live_source = (name,kind)
        self.execute.setEnabled(self.live_source is None)
        self.execute.setToolTip('La fuente asignada se ejecuta desde SDR en vivo.' if self.live_source else '')
        if refresh:
            QTimer.singleShot(0,self,self.refresh_inputs)
            self.status.setText('Fuente en vivo asignada. Configurá el receptor y elegí la salida en la pestaña SDR en vivo.'
                                if self.live_source else 'La entrada usa un registro del proyecto.')

    def assign(self, name, record):
        if record is None:
            self.draft.bindings.pop(name, None)
        else:
            self.draft.bindings[name] = record
        self.status.setText('Asignación actualizada.')

    def render_outputs(self):
        view = QWidget()
        box = QVBoxLayout(view)
        box.addWidget(_note('Elegí las salidas principales. El informe también conserva las etapas intermedias.'))
        for stage in self.draft.steps:
            name = stage['id']
            check = QCheckBox(f'{name} · {CATALOG[stage["operation"]].result}')
            check.setChecked(name in self.draft.outputs)
            check.toggled.connect(lambda checked, label=name: self.set_output(label, checked))
            box.addWidget(check)
        box.addStretch()
        self.output_page.setWidget(view)

    def set_output(self, name, checked):
        if checked:
            self.draft.outputs.append(name)
        else:
            self.draft.outputs.remove(name)
        self.status.setText('Salidas actualizadas.')

    def tab_changed(self, index):
        if self.tabs.widget(index) is self.stage_page:
            return
        if not self.try_sync():
            with QSignalBlocker(self.tabs):
                self.tabs.setCurrentWidget(self.stage_page)
            return
        if self.tabs.widget(index) is self.inputs_page:
            self.refresh_inputs()
        elif self.tabs.widget(index) is self.live_page:
            self.refresh_live_inputs()

    def refresh_live_inputs(self):
        self.live_input.setText((self.live_source[0]+' · '+LIVE_SOURCES[self.live_source[1]])
                                if self.live_source else 'Sin fuente asignada')
        current = self.live_output.currentText()
        with QSignalBlocker(self.live_output):
            self.live_output.clear()
            self.live_output.addItems(self.draft.outputs)
            if current in self.draft.outputs:
                self.live_output.setCurrentText(current)
            elif self.live_source:
                for name in reversed(self.draft.outputs):
                    path = self.live_chain(self.live_source[0],name)
                    if path and all(step['operation'] in LIVE_OPERATIONS for step in path):
                        self.live_output.setCurrentText(name)
                        break
        self.show_live_path()

    def live_chain(self,source,output):
        steps = {step['id']:step for step in self.draft.steps}
        chain = []
        visited = set()
        name = output
        while name!=source and name in steps and name not in visited and steps[name]['inputs']:
            visited.add(name)
            chain.append(steps[name])
            name = steps[name]['inputs'][0]
        return list(reversed(chain)) if name==source else None

    def show_live_path(self,*_):
        source = self.live_source[0] if self.live_source else ''
        output = self.live_output.currentText()
        self.execute_live.setEnabled(bool(source and output))
        if not source or not output:
            self.live_path.setText('Asigná un SDR o un tono virtual en Entradas y marcá una salida para observar.')
            return
        chain = self.live_chain(source,output)
        if chain is None:
            self.live_path.setText(f'La salida «{output}» no recibe muestras de «{source}». Elegí otra entrada o salida.')
            self.execute_live.setEnabled(False)
            return
        path = ' → '.join([f'{LIVE_SOURCES[self.live_source[1]]} ({source})',*(step['id'] for step in chain),'Monitor'])
        unsupported = next((item for item in chain if item['operation'] not in LIVE_OPERATIONS),None)
        if unsupported:
            path += f'\n«{unsupported["id"]}» necesita un registro completo. Elegí una salida anterior o ejecutá el cálculo sobre un registro.'
            self.execute_live.setEnabled(False)
        self.live_path.setText(path)

    def _preflight(self):
        self.sync_stage()
        if self.window.project is not self.project:
            raise ValueError('El proyecto activo cambió. Cerrá el constructor y abrilo desde ese proyecto.')
        definition = self.draft.definition()
        for label in definition.inputs:
            if label not in self.draft.bindings:
                raise ValueError(f'Asigná un registro en Entradas para {label}.')
        bindings = dict(self.draft.bindings)
        receipt = preflight_bound_workflow(self.project, definition, bindings)
        estimate = max(row['estimated_retained_and_decoded_bytes'] for row in receipt['steps'])
        self.status.setText(f'Validación previa aprobada · {len(definition.steps)} etapas · {len(definition.outputs)} salidas. '
                            f'El plan estima hasta {estimate / 1024 ** 2:.2f} MiB para registros y entradas decodificadas. '
                            'La ejecución verifica los datos de cada etapa.')
        return definition, bindings

    def validate(self):
        try:
            if self.live_source:
                plan = self.prepare_live_plan()
                self.status.setText(f'Flujo en vivo preparado. Se observará «{plan.output}».')
                return plan
            return self._preflight()
        except (ValueError, TypeError, MemoryError, KeyError, OSError) as exc:
            self.status.setText(str(exc))
        return None

    def run(self):
        if self.live_source:
            self.tabs.setCurrentWidget(self.live_page)
            return
        if self.window._workers:
            self.status.setText('Ya hay un cálculo en curso.')
            return
        prepared = self.validate()
        if prepared is not None:
            self.hide()
            run_bound_workflow(self.window, self.project, *prepared)

    def open_live_example(self):
        if self.confirm_replace():
            self._load(WorkflowDefinition(dict(schema=1,title='SDR en vivo',inputs=['sdr'],outputs=['mezcla'],
                steps=[dict(id='mezcla',operation='exp_convert',inputs=['sdr'],
                            parameters={'mode':'ddc','offset_hz':6000.,'up':1,'down':2})])))
            self.set_live_source('sdr','virtual',refresh=False)
            self.tabs.setCurrentWidget(self.live_page)
            self.refresh_live_inputs()
            self.status.setText('Abrí el monitor y usá SDR virtual. El flujo traslada el tono de 6 kHz a banda base y reduce la tasa a 24 kHz.')

    def run_live(self):
        if self.window._workers:
            self.status.setText('Ya hay un cálculo en curso.')
            return
        try:
            plan = self.prepare_live_plan()
        except (ValueError,TypeError,MemoryError,KeyError,OSError) as error:
            self.status.setText(str(error))
            return
        from .workflow_desktop import open_live_workflow
        open_live_workflow(self, plan)

    def prepare_live_plan(self):
        self.sync_stage()
        if self.window.project is not self.project:
            raise ValueError('El proyecto activo cambió. Volvé a abrir el constructor para ese proyecto.')
        if self.live_source is None:
            raise ValueError('Elegí una fuente SDR o un tono virtual en Entradas.')
        definition = self.draft.definition()
        self.refresh_live_inputs()
        from .live_workflow import compile_live_workflow
        return compile_live_workflow(self.project,definition,self.draft.bindings,
                                     self.live_source[0],self.live_output.currentText())
