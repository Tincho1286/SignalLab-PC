"""Sequential editor for the same definitions used by Python and the CLI."""

from copy import deepcopy
import re

from PySide6.QtCore import QPointF, QSignalBlocker, QSize, QTimer, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QMenu, QMessageBox, QPushButton, QScrollArea, QSpinBox,
                               QHBoxLayout, QSplitter, QTabWidget, QVBoxLayout, QWidget)

from .atomic_file import write_text
from .figure_controls import WrappedControls
from .input_files import read_json
from .live_workflow import LIVE_OPERATIONS, accepts_analysis, terminal_analysis, temporal_dependencies
from .workflow_live_source import RxBlockEditor, default_settings
from .validation import FieldError, clear_field, mark_field, reveal_field
from .workflow_capabilities import LIVE_MONITORS, WorkflowParameterError
from .workflow_application import MAX_DOCUMENT_BYTES, WorkflowDefinition, _accepts_source, _ARITY, _parameters
from .workflow_browser import WorkflowOperationBrowser
from .workflow_canvas import WorkflowCanvas
from .workflow_connections import can_stream_record, draft_descriptions, record_filter, validate_inlet
from .workflow_operation_catalog import CATALOG, GUIDE_ROUTES, live_role
from .workflow_desktop import _REFERENCE_NETWORK, preflight_bound_workflow, run_bound_workflow
from .workflow_draft import WorkflowDraft, definition_text
from .workflow_examples import RF_STUDY, definition as example_definition, sections as example_sections
from .workflow_fields import FIELDS, initial
from .workflow_help import quick_guide
from .workflow_parameter_editor import bind_row, parameter_editor
from .window_fit import WatchWorkArea, fit_window
from .workspaces import ROUTES


LIVE_SOURCES = {'hardware':'SDR por USB','network':'SDR por red','virtual':'SDR virtual · ruido I/Q',
                'record':'Reproducir señal del proyecto','sigmf':'Reproducir grabación SigMF','generator':'Generador del diagrama'}
_PROJECT_INLET = 'project:choose'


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
        self.browser = WorkflowOperationBrowser()
        self.tree = self.browser.tree
        box.addWidget(self.browser, 1)
        self.details = _note('')
        box.addWidget(self.details)
        self.add = _button(_bar(box), 'Añadir etapa', self.accept)
        self.add.setEnabled(False)
        self.tree.currentItemChanged.connect(self.show_details)
        self.browser.activated.connect(lambda _key: self.accept())
        self.browser.search.setFocus()
        width = min(620, self.screen().availableGeometry().width() - 36)
        height = min(530, self.screen().availableGeometry().height() - 48)
        self.resize(width, height)

    @property
    def operation(self):
        return self.browser.selected_key

    def show_details(self):
        self.add.setEnabled(self.operation is not None)
        if self.operation is None:
            self.details.clear()
            return
        self.details.setText(f'{quick_guide(self.operation)}\n\n{live_role(self.operation)}')


class WorkflowBuilder(QDialog):
    def __init__(self, window, definition=None, bindings=None, *, run_key=None):
        super().__init__(window, Qt.WindowType.Window | Qt.WindowType.WindowMinMaxButtonsHint |
                         Qt.WindowType.WindowCloseButtonHint)
        self.window = window
        self.project = window.project
        self.setWindowTitle('Constructor de flujos')
        self.setObjectName('workflowEditor')
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.draft = WorkflowDraft(definition, bindings)
        self.saved_document = deepcopy(self.draft.document)
        self.saved_bindings = dict(self.draft.bindings)
        self.live_source = None
        self.live_settings = default_settings()
        self.live_devices = []
        self._live_output_explicit = False
        self.reference_network = None
        self.stage_index = -1
        self.stage_reader = None
        self.selected_input = None
        self._active_job = None
        self._receipt_key = run_key
        self._run_data = self.project.get(run_key) if run_key is not None else None
        self._run_elapsed = None
        frame = QVBoxLayout(self)
        frame.setContentsMargins(0,0,0,0)
        scroll = _scroll()
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        frame.addWidget(scroll, 1)
        content = QWidget()
        scroll.setWidget(content)
        root = QVBoxLayout(content)
        root.setContentsMargins(8, 6, 8, 6)
        root.setSpacing(5)
        self.title = QLineEdit(self.draft.document['title'])
        self.title.setPlaceholderText('Ej. Análisis de una señal filtrada')
        self.title.setAccessibleName('Nombre del flujo')
        self.title.setMaxLength(100)
        form = QFormLayout()
        form.addRow('Nombre del flujo', self.title)
        bind_row(form, self.title)
        root.addLayout(form)
        toolbar = _bar(root)
        self.document_toolbar=toolbar.parentWidget()
        _button(toolbar, 'Abrir JSON…', self.open_file)
        _button(toolbar, 'Guardar JSON…', self.save_file)
        examples = _button(toolbar, 'Ejemplos', None)
        example_menu = QMenu(examples)
        for entry in example_sections():
            example_menu.addAction(entry['title'], lambda checked=False, key=entry['study']: self.open_example(key))
        example_menu.addAction('En vivo · comparar el espectro antes y después de un filtro', self.open_live_filter_example)
        example_menu.addAction('En vivo · trasladar y diezmar', self.open_live_example)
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
        self.remove = _button(stage_bar, 'Quitar', self.remove_selection)
        self.remove.setToolTip('Quita la entrada o etapa seleccionada en el diagrama.')
        self.canvas = WorkflowCanvas()
        self.canvas.selected.connect(self.select_canvas_block)
        from .workflow_history import WorkflowHistory
        self.history = WorkflowHistory(self)
        self.canvas.moved.connect(self.history.redo.clear)
        self.canvas.operationDropped.connect(self.insert_operation)
        self.canvas.connectPorts.connect(self.connect_blocks)
        self.canvas.choosePortRecord.connect(self.choose_inlet_record)
        self.canvas.removeConnection.connect(lambda target,port: self.connect_blocks('',target,port))
        _button(stage_bar,'Ajustar vista',self.canvas.fit_scene)
        _button(stage_bar,'Organizar',self.organize_diagram)
        self.diagram_menu = QMenu(self)
        self.copied_steps = []
        self.copy_steps_action = self.diagram_menu.addAction('Copiar bloques', self.copy_steps)
        self.paste_steps_action = self.diagram_menu.addAction('Pegar bloques', self.paste_steps)
        self.diagram_menu.addSeparator()
        grid = self.diagram_menu.addAction('Grilla')
        grid.setCheckable(True)
        grid.setChecked(True)
        grid.toggled.connect(self.canvas.toggle_grid)
        overview = self.diagram_menu.addAction('Minimapa')
        overview.setCheckable(True)
        overview.toggled.connect(self.canvas.toggle_overview)
        self.diagram_menu.addSeparator()
        self.undo_layout = self.diagram_menu.addAction('Deshacer · Ctrl+Z', self.undo_diagram)
        self.redo_layout = self.diagram_menu.addAction('Rehacer · Ctrl+Y', self.redo_diagram)
        self.align_left = self.diagram_menu.addAction('Alinear a la izquierda', lambda: self.canvas.arrange_selection('left'))
        self.align_top = self.diagram_menu.addAction('Alinear arriba', lambda: self.canvas.arrange_selection('top'))
        self.distribute = self.diagram_menu.addAction('Distribuir verticalmente', lambda: self.canvas.arrange_selection('space'))
        self.fit_selected = self.diagram_menu.addAction('Encuadrar selección', self.frame_selection)
        self.diagram_menu.aboutToShow.connect(self.refresh_diagram_menu)
        _button(stage_bar, 'Disposición', None).setMenu(self.diagram_menu)
        for key, command in (('Ctrl+C', self.copy_steps), ('Ctrl+V', self.paste_steps),
                             ('Ctrl+Z', self.undo_diagram), ('Ctrl+Y', self.redo_diagram)):
            shortcut = QShortcut(QKeySequence(key), self.canvas)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(command)
        _button(stage_bar,'−',lambda:self.canvas.zoom(1/1.15))
        _button(stage_bar,'+',lambda:self.canvas.zoom(1.15))
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self.operation_catalog())
        split.addWidget(self.canvas)
        inspector=QWidget()
        inspector.setObjectName('workflowInspector')
        inspector_layout=QVBoxLayout(inspector)
        inspector_layout.setContentsMargins(5,0,0,0)
        inspector_layout.setSpacing(4)
        properties = QLabel('Propiedades')
        properties.setObjectName('workspaceSection')
        inspector_layout.addWidget(properties)
        self.stages = QListWidget()
        self.stages.setAccessibleName('Secuencia de etapas')
        self.stages.setWordWrap(True)
        self.stages.setMaximumHeight(124)
        self.stages.hide()
        stage_list=QPushButton('Lista de bloques')
        stage_list.setCheckable(True)
        stage_list.toggled.connect(self.stages.setVisible)
        inspector_layout.addWidget(stage_list)
        inspector_layout.addWidget(self.stages)
        self.stage_detail = _scroll()
        self.stage_detail.setMinimumWidth(240)
        inspector_layout.addWidget(self.stage_detail,1)
        split.addWidget(inspector)
        split.setSizes([195,620,320])
        split.setStretchFactor(1, 1)
        stage_area.addWidget(split, 1)
        self.tabs.addTab(self.stage_page, 'Diagrama')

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
        live_form = QFormLayout()
        self.live_input = _note('')
        self.live_output = _picker('Salida que se muestra en el monitor')
        live_form.addRow('Fuente en vivo',self.live_input)
        self.live_output.setParent(self.live_page)
        self.live_output.hide()
        live.addLayout(live_form)
        self.live_path = _note('')
        live.addWidget(self.live_path)
        self.live_output.currentIndexChanged.connect(self.select_live_output)
        live.addStretch(1)
        self.tabs.addTab(self.live_page,'Visores')
        self.run_page = _scroll()
        self.tabs.addTab(self.run_page,'Resultados')
        root.addWidget(self.tabs, 1)
        # Keep diagnostics and their controls visible on short displays.
        controls = QVBoxLayout()
        controls.setContentsMargins(8, 4, 8, 4)
        controls.setSpacing(5)
        frame.addLayout(controls)
        self.status = _note('Agregá una operación o abrí una definición para editarla.')
        self.status.setObjectName('instrumentStatus')
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.issue_count = QLabel()
        self.issue_count.setObjectName('workflowIssueCount')
        self.issue_count.hide()
        status_row = QHBoxLayout()
        status_row.addWidget(self.issue_count, 0, Qt.AlignmentFlag.AlignVCenter)
        status_row.addWidget(self.status, 1)
        controls.addLayout(status_row)
        actions = _bar(controls)
        _button(actions, 'Validar', self.validate)
        self.issue_block = ''
        self.issues = {}
        self.issue_rows = {}
        self.jump_issue = _button(actions, 'Ir al aviso', self.focus_issue)
        self.jump_issue.setObjectName('workflowIssueJump')
        self.jump_issue.hide()
        self.execute = _button(actions, 'Ejecutar flujo', self.run)
        self.execute.setObjectName('primary')
        self.stop_execution = _button(actions,'Cancelar ejecución',self.cancel_execution)
        self.stop_execution.hide()
        self.back_button = _button(actions, 'Volver al escritorio', self.hide)
        self.back_button.setToolTip('Deja abierto el borrador durante esta sesión.')
        footer = QHBoxLayout()
        footer.setContentsMargins(8, 0, 8, 4)
        footer.addStretch(1)
        self.calculation_status = QLabel()
        self.calculation_status.setObjectName('calculationStatus')
        self.calculation_status.setToolTip('Tiempo de ejecución del último flujo finito.')
        self.calculation_status.hide()
        footer.addWidget(self.calculation_status)
        self.result_count = QLabel()
        self.result_count.setObjectName('desktopStatus')
        footer.addWidget(self.result_count)
        controls.addLayout(footer)

        self.stages.currentRowChanged.connect(self.select_stage)
        self.tabs.currentChanged.connect(self.tab_changed)
        self.validation_timer = QTimer(self)
        self.validation_timer.setSingleShot(True)
        self.validation_timer.setInterval(260)
        self.validation_timer.timeout.connect(self.validate_diagram)
        self.rebuild_stages(0)
        self.select_continuous_source()
        self._remember_live_setup()
        self.render_run_results()
        rect = self.screen().availableGeometry()
        self.resize(min(1280, rect.width() - 24), min(820, rect.height() - 36))
        self._work_area_watch = WatchWorkArea(self, self._fit_to_screen)

    def _fit_to_screen(self):
        fit_window(self, QSize(500, 320))

    def operation_catalog(self):
        panel=QWidget()
        panel.setObjectName('workflowCatalog')
        box=QVBoxLayout(panel)
        box.setContentsMargins(0,0,4,0)
        box.setSpacing(4)
        title = QLabel('Bloques')
        title.setObjectName('workspaceSection')
        box.addWidget(title)
        self.block_browser = WorkflowOperationBrowser(draggable=True)
        self.block_browser.activated.connect(self.insert_operation)
        box.addWidget(self.block_browser, 1)
        source_bar=_bar(box)
        _button(source_bar,'Añadir entrada externa',self.add_input)
        _button(source_bar,'Añadir SDR RX',lambda:self.add_live_input('hardware'))
        _button(source_bar,'Añadir reproducción',lambda:self.add_live_input('record'))
        return panel

    def _remember_live_setup(self):
        # Local receiver settings are intentionally not part of the portable definition.
        self._initial_live_setup = (self.live_source,dict(self.live_settings))

    def confirm_replace(self):
        if self._active_job is not None:
            self.status.setText('Esperá o cancelá la ejecución antes de cambiar de flujo.')
            return False
        local_changes = (self.live_source,self.live_settings) != self._initial_live_setup
        try:
            self.sync_stage()
        except ValueError:
            changed = True
        else:
            changed = self.draft.document != self.saved_document or self.draft.bindings != self.saved_bindings
        if not changed and not local_changes:
            return True
        message = 'Si continuás, se van a perder los cambios de esta edición.' if changed else ''
        if local_changes:
            message += '\nLa configuración local de la fuente en vivo se descartará. El JSON solo guarda la definición del flujo.'
        answer = QMessageBox.question(self, 'Cambios en el flujo',
                                      message.strip(),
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
        self.window.show_workflow_help(from_builder=True)
        self.reveal_library()

    def show_stage_help(self):
        from .workflow_help import guides
        focus = self.focusWidget()
        if self.live_source and self.selected_input == self.live_source[0] and self.live_source[1] in ('hardware','network','sigmf','virtual'):
            self.window.show_workflow_help(from_builder=True, receiver=True,
                                           field=focus.property('sdrHelpField') if focus else None)
            self.reveal_library()
            return
        operation = (self.draft.steps[self.stage_index]['operation']
                     if self.tabs.currentWidget() in (self.stage_page,self.run_page) and self.stage_index >= 0 else None)
        if operation in guides():
            field = None
            while focus is not None and focus is not self:
                field = focus.property('workflowHelpKey')
                if field:
                    break
                focus = focus.parentWidget()
            self.window.show_workflow_help(operation, from_builder=True, field=field)
            self.reveal_library()
            return
        key = GUIDE_ROUTES.get(operation)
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
        self.history.undo.clear()
        self.history.redo.clear()
        self.history.current = None
        self.draft = WorkflowDraft(definition, bindings)
        self.saved_document = deepcopy(self.draft.document)
        self.saved_bindings = dict(self.draft.bindings)
        self.live_source = None
        self.live_settings = default_settings()
        self._live_output_explicit = False
        self.selected_input = None
        self._run_data = None
        self._run_elapsed = None
        self._receipt_key = None
        self.execute.setEnabled(True)
        self.reference_network = reference
        self.title.setText(definition.title)
        self.tabs.setCurrentWidget(self.stage_page)
        self.rebuild_stages(0,positions={})
        self.select_continuous_source()
        self._remember_live_setup()
        self.canvas.resetTransform()
        self.canvas.horizontalScrollBar().setValue(self.canvas.horizontalScrollBar().minimum())
        self.canvas.verticalScrollBar().setValue(self.canvas.verticalScrollBar().minimum())
        self.render_run_results()
        self.status.setText('Definición abierta. Revisá las entradas del proyecto antes de ejecutar.')

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Abrir flujo', '', 'Definición de flujo (*.json)')
        if not path:
            return
        try:
            definition = WorkflowDefinition(read_json(path, max_bytes=MAX_DOCUMENT_BYTES))
        except (ValueError, OSError, MemoryError) as exc:
            self.report_issue(exc)
            return
        if self.confirm_replace():
            self._load(definition)

    def open_example(self, key):
        if not self.confirm_replace():
            return
        try:
            definition = example_definition(key)
        except (ValueError, OSError, MemoryError) as exc:
            self.report_issue(exc)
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
            self.report_issue(exc)
            return
        self.saved_document = deepcopy(self.draft.document)
        self.saved_bindings = dict(self.draft.bindings)
        self.status.setText('Definición guardada. Al abrirla, volvé a asignar los registros y a configurar el receptor.')

    def sync_stage(self):
        self.draft.document['title'] = self.title.text()
        if self.stage_reader is not None:
            stage = self.draft.steps[self.stage_index]
            try:
                stage['parameters'] = self.stage_reader()
            except FieldError as exc:
                raise FieldError(f'Etapa {stage["id"]}. {exc}', exc.field()) from exc
            except ValueError as exc:
                raise ValueError(f'Etapa {stage["id"]}. {exc}') from exc

    def try_sync(self):
        try:
            self.sync_stage()
        except ValueError as exc:
            self.report_issue(exc)
            return False
        return True

    def select_stage(self, index):
        if self.try_sync():
            self.selected_input = None
            self.mount_stage(index)
            if index >= 0:
                node = self.canvas.nodes[self.draft.steps[index]['id']]
                if not node.isSelected():
                    self.canvas.select(node.key)
        else:
            with QSignalBlocker(self.stages):
                self.stages.setCurrentRow(self.stage_index)
            self.canvas.select(self.selection_name())

    def copy_steps(self):
        if self._active_job is not None or not self.try_sync():
            return
        selected = {node.key for node in self.canvas.scene().selectedItems()}
        copied = [(deepcopy(step), step['id'] in self.draft.outputs)
                  for step in self.draft.steps if step['id'] in selected]
        if copied:
            self.copied_steps = copied
            self.status.setText(f'Bloques copiados al portapapeles del diagrama · {len(copied)}')

    def paste_steps(self):
        if self._active_job is not None or not self.copied_steps or not self.try_sync():
            return
        try:
            names = self.draft.paste_steps(self.copied_steps)
        except ValueError as exc:
            self.report_issue(exc)
            return
        self.selected_input = None
        self.rebuild_stages(len(self.draft.steps)-1)
        for name in names.values():
            self.canvas.nodes[name].setSelected(True)
        self.status.setText(f'Bloques pegados · {len(names)}. Revisá las entradas que quedaron sin conectar.')

    def organize_diagram(self):
        self.canvas.arrange()
        self.canvas.fit_scene()

    def undo_diagram(self):
        if self._active_job is None:
            if self.canvas._undo:
                self.canvas.undo_layout()
            else:
                self.history.restore(self.history.undo, self.history.redo)

    def redo_diagram(self):
        if self._active_job is None:
            if self.canvas._redo:
                self.canvas.redo_layout()
            else:
                self.history.restore(self.history.redo, self.history.undo)

    def refresh_diagram_menu(self):
        selected = len(self.canvas.scene().selectedItems())
        self.copy_steps_action.setEnabled(any(self.stage_index_for(node.key) >= 0
                                             for node in self.canvas.scene().selectedItems()))
        self.paste_steps_action.setEnabled(bool(self.copied_steps))
        self.undo_layout.setEnabled(self._active_job is None and bool(self.canvas._undo or self.history.undo))
        self.redo_layout.setEnabled(self._active_job is None and bool(self.canvas._redo or self.history.redo))
        self.align_left.setEnabled(selected >= 2)
        self.align_top.setEnabled(selected >= 2)
        self.distribute.setEnabled(selected >= 3)
        self.fit_selected.setEnabled(selected > 0)

    def frame_selection(self):
        selected = self.canvas.scene().selectedItems()
        if not selected:
            return
        bounds = selected[0].sceneBoundingRect()
        for node in selected[1:]:
            bounds = bounds.united(node.sceneBoundingRect())
        self.canvas.fitInView(bounds.adjusted(-32, -32, 32, 32), Qt.AspectRatioMode.KeepAspectRatio)
        self.canvas.overview.refresh()

    def rebuild_stages(self, index, *, positions=None):
        index = min(index, len(self.draft.steps) - 1)
        with QSignalBlocker(self.stages):
            self.stages.clear()
            for number, stage in enumerate(self.draft.steps, 1):
                self.stages.addItem(f'{number}. {CATALOG[stage["operation"]].name}\n{stage["id"]}')
            self.stages.setCurrentRow(index)
        self.mount_stage(index)
        self.refresh_canvas(positions=positions)
        self.render_outputs()

    def selection_name(self):
        return self.draft.steps[self.stage_index]['id'] if self.stage_index >= 0 else self.selected_input or ''

    def source_description(self, name):
        if self.live_source and name == self.live_source[0]:
            return LIVE_SOURCES[self.live_source[1]]
        key = self.draft.bindings.get(name)
        if key == _REFERENCE_NETWORK:
            return 'Red Touchstone de la guía'
        if key:
            try:
                info = self.project.describe(key)
            except KeyError:
                return 'Registro ausente'
            if info.get('kind') == 'system':
                form = 'H(z)' if info['domain']=='digital' else 'H(s)'
                return f'{form} · {info["name"]}'
            rate = info.get('sample_rate_hz')
            if rate is None and isinstance(info.get('physical_clock'),dict):
                rate = info['physical_clock'].get('sample_rate_hz')
            if rate is not None:
                return f'Registro · Fs {rate:g} Hz'
            return 'Registro del proyecto'
        return 'Fuente sin asignar'

    def refresh_canvas(self, *, positions=None):
        self.history.record()
        self.canvas.rebuild(self.draft,self.source_description,selection=self.selection_name(),positions=positions)
        self.validation_timer.start()

    def select_canvas_block(self, name):
        if name in self.draft.inputs:
            if not self.try_sync():
                self.canvas.select(self.selection_name())
                return
            self.selected_input = name
            with QSignalBlocker(self.stages):
                self.stages.setCurrentRow(-1)
            self.mount_stage(-1)
        else:
            index = self.stage_index_for(name)
            if index != self.stage_index:
                self.stages.setCurrentRow(index)

    def stage_index_for(self, name):
        return next((i for i,step in enumerate(self.draft.steps) if step['id']==name),-1)

    def focus_block(self, name):
        if name not in self.canvas.nodes:
            return
        self.tabs.setCurrentWidget(self.stage_page)
        self.select_canvas_block(name)
        self.canvas.select(self.selection_name())
        self.canvas.ensureVisible(self.canvas.nodes[name], 24, 24)

    def focus_live_source(self):
        if self.live_source:
            self.focus_block(self.live_source[0])
        else:
            self.tabs.setCurrentWidget(self.stage_page)
            self.status.setText('Añadí una fuente SDR RX o de reproducción en el catálogo.')

    def mark_issues(self, issues, *, rows=None):
        self.issues = issues
        self.issue_rows = rows or {}
        self._issue_index = 0
        self.canvas.set_issues(issues)
        self.issue_block = next(iter(issues), '')
        form_issue = bool(self.issue_rows.get(''))
        self.jump_issue.setVisible(form_issue or self.issue_block in self.canvas.nodes)
        caption = 'Ir al campo' if form_issue else 'Ir al bloque'
        self.jump_issue.setText('Recorrer avisos' if len(issues) > 1 else caption)
        self.issue_count.setVisible(bool(issues))
        self.issue_count.setText(f'!  {len(issues)} avisos' if len(issues) > 1 else '!  Aviso')
        if self.status.property('workflowIssue') != bool(issues):
            self.status.setProperty('workflowIssue', bool(issues))
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
        if issues:
            self.status.setText(issues[self.issue_block])
        self.status.setToolTip('\n'.join(issues.values()))
        self.highlight_rows()

    def highlight_rows(self):
        """Follow the selected block even when its form has just been rebuilt."""
        if 'title' in self.issue_rows.get('', ()):
            mark_field(self.title, self.issues[''])
        else:
            clear_field(self.title)
        if self.output_page.widget() is not None:
            for control in self.output_page.widget().findChildren(QCheckBox):
                if 'outputs' in self.issue_rows.get('', ()):
                    mark_field(control, self.issues[''])
                else:
                    clear_field(control)
        detail = self.stage_detail.widget()
        if detail is None:
            return
        name = self.selection_name()
        targets = self.issue_rows.get(name, ())
        for control in detail.findChildren(QWidget):
            if targets and control.property('workflowRowKey') in targets:
                mark_field(control, self.issues[name])
                control.setProperty('workflowMarked', True)
            elif control.property('workflowMarked'):
                clear_field(control)
                control.setProperty('workflowMarked', False)
        if self.inputs_scroll.widget() is not None:
            for combo in self.inputs_scroll.widget().findChildren(QComboBox):
                source = combo.property('workflowInput')
                if source in self.issues and 'record' in self.issue_rows.get(source, ()):
                    mark_field(combo, self.issues[source])
                elif source:
                    clear_field(combo)

    def focus_issue(self):
        names = list(self.issues)
        if names:
            self.issue_block = names[self._issue_index]
            if 'title' in self.issue_rows.get('', ()):
                reveal_field(self.title)
            elif 'outputs' in self.issue_rows.get('', ()):
                self.tabs.setCurrentWidget(self.output_page)
                reveal_field(self.output_page.widget().findChild(QCheckBox))
            else:
                self.focus_block(self.issue_block)
                for field in self.stage_detail.widget().findChildren(QWidget):
                    if field.property('inputError') and field.focusPolicy() != Qt.FocusPolicy.NoFocus:
                        reveal_field(field)
                        break
            self.status.setText(self.issues[self.issue_block])
            self._issue_index = (self._issue_index + 1) % len(names)

    @staticmethod
    def missing_inlets(step):
        operation = CATALOG[step['operation']]
        missing = [operation.input_name(i) for i, name in enumerate(step['inputs']) if not name]
        if missing:
            ports = '», «'.join(missing)
            return (f'En «{operation.name}» ({step["id"]}) falta conectar «{ports}». '
                    'Arrastrá un cable o elegí un resultado del proyecto.')
        return ''

    def missing_bindings(self, names):
        issues = {}
        unbound = {name: '' for name in names if name not in self.draft.bindings}
        for step in self.draft.steps:
            for i, source in enumerate(step['inputs']):
                if source in unbound and not unbound[source]:
                    port = CATALOG[step['operation']].input_name(i)
                    unbound[source] = f' para «{step["id"]}» ({port})'
        for name, target in unbound.items():
            issues[name] = f'Asigná un registro del proyecto a «{name}»{target}. Seleccioná la entrada y elegí el registro.'
        return issues

    def missing_connections(self):
        missing = {}
        for step in self.draft.steps:
            if message := self.missing_inlets(step):
                missing[step['id']] = message
        missing.update(self.missing_bindings(self.draft.inputs))
        self.mark_issues(missing, rows=self.connection_rows(missing))
        return bool(missing)

    def connection_rows(self, issues):
        rows = {name: ('record',) for name in self.draft.inputs if name in issues}
        for step in self.draft.steps:
            if step['id'] in issues:
                rows[step['id']] = tuple(f'inlet:{i}' for i, source in enumerate(step['inputs']) if not source)
        return rows

    def entered_value(self, name, parameter):
        if name == self.selection_name():
            for field in self.stage_detail.widget().findChildren(QWidget):
                if field.property('workflowRowKey') == parameter:
                    if not isinstance(field, (QLineEdit, QComboBox)):
                        break
                    text = field.currentText() if isinstance(field, QComboBox) else field.text()
                    value = ' '.join(text.split())
                    return value if len(value) <= 72 else value[:69] + '…'
        index = self.stage_index_for(name)
        if index >= 0:
            return self.draft.steps[index]['parameters'].get(parameter)
        return None

    def report_issue(self, error):
        message = str(error)
        if message == self.issues.get(self.issue_block):
            self.status.setText(message)
            return
        stage = re.search(r'Etapa ([A-Za-z_0-9]+)\.', message)
        name = stage[1] if stage else ''
        cause = getattr(error, '__cause__', None)
        rows = {}
        if isinstance(cause, WorkflowParameterError):
            rows[name] = (cause.parameter,)
            value = None if cause.parameter.startswith('inlet:') else self.entered_value(name, cause.parameter)
            if value is not None:
                message += f' Valor ingresado «{value}».'
        elif isinstance(error, WorkflowParameterError):
            rows[''] = (error.parameter,)
        self.mark_issues({name: message}, rows=rows)

    def _connect(self, row, source, position):
        sources = row['inputs'].copy()
        if source and 0 <= position < len(sources):
            sources[position] = source
            streaming = self.live_source is not None
            known = draft_descriptions(self.project, self.draft, live=streaming)
            validate_inlet(row, sources, position, known, live=streaming)
        self.draft.connect(source, row['id'], position)

    def connect_blocks(self, source, target, position):
        if self._active_job is not None or not self.try_sync():
            return
        index = self.stage_index_for(target)
        if index < 0:
            return
        try:
            self._connect(self.draft.steps[index], source, position)
        except (ValueError, TypeError, KeyError, MemoryError) as exc:
            self.mark_issues({target: str(exc)}, rows={target: (f'inlet:{position}',)})
            return
        self.selected_input = None
        self.rebuild_stages(self.stage_index_for(target))
        self.status.setText(f'{source} → {target}' if source else f'Entrada de «{target}» desconectada.')

    def mount_stage(self, index):
        self.stage_index = index
        self.stage_reader = None
        for button in (self.rename_stage, self.duplicate_stage):
            button.setEnabled(index >= 0)
        self.remove.setEnabled(index >= 0 or self.selected_input is not None)
        self.up.setEnabled(index > 0)
        self.down.setEnabled(0 <= index < len(self.draft.steps) - 1)
        detail = QWidget()
        layout = QVBoxLayout(detail)
        if index < 0:
            if self.selected_input is None:
                layout.addWidget(_note('Seleccioná un bloque del diagrama para ver sus puertos y parámetros.'))
            else:
                self.add_source_editor(layout,self.selected_input,self.available_records())
        else:
            stage = self.draft.steps[index]
            item = CATALOG[stage['operation']]
            heading = _note(item.name)
            heading.setObjectName('sectionTitle')
            layout.addWidget(heading)
            layout.addWidget(_note(quick_guide(stage['operation'])))
            layout.addWidget(_note(live_role(stage['operation'])))
            if record := self.last_stage_record(stage):
                _button(_bar(layout), 'Ver la última salida calculada',
                        lambda checked=False,key=record:self.open_run_record(key))
            if stage['operation']=='exp_generate':
                _button(_bar(layout),'Reproducir el registro del generador',lambda:self.set_live_source(stage['id'],'generator'))
            if stage['operation']=='stream_generate':
                _button(_bar(layout),'Usar como fuente en vivo',lambda:self.set_live_source(stage['id'],'generator'))
            primary=QCheckBox('Incluir entre las salidas principales')
            primary.setProperty('workflowOutput',stage['id'])
            primary.setChecked(stage['id'] in self.draft.outputs)
            primary.toggled.connect(lambda checked,name=stage['id']:self.set_output(name,checked))
            layout.addWidget(primary)
            if self.live_source and self.live_chain(self.live_source[0],stage['id']) is not None:
                available = self.unsupported_live_step(self.live_chain(self.live_source[0],stage['id'])) is None
                layout.addWidget(_note('Admite ejecución en vivo.' if available else 'Este cálculo necesita un registro completo.'))
            stage_actions = _bar(layout)
            _button(stage_actions, 'Ayuda de la etapa (F1)', self.show_stage_help)
            _button(stage_actions, 'Quitar bloque', self.remove_selection)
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
                    description = self.source_description(name)
                    chooser.addItem(f'{name} · {description}', name)
                for prior in self.draft.steps[:index]:
                    if prior['operation'] not in LIVE_MONITORS:
                        chooser.addItem(f'{prior["id"]} · {CATALOG[prior["operation"]].result}', prior['id'])
                chooser.insertSeparator(chooser.count())
                chooser.addItem('Cargar resultado del proyecto…', _PROJECT_INLET)
                chooser.setCurrentIndex(max(0, chooser.findData(source)))
                chooser.currentIndexChanged.connect(lambda _idx, control=chooser, pos=position:
                                                    self.set_source(stage, pos, control))
                form.addRow(item.input_name(position), chooser)
                bind_row(form, chooser)
                chooser.setProperty('workflowRowKey', f'inlet:{position}')
            try:
                from .workflow_help import settings_help

                operation = stage['operation']
                params, self.stage_reader = parameter_editor(FIELDS[operation], stage['parameters'], compact=True,
                                                             guidance=settings_help().get(operation))
            except (KeyError, TypeError, ValueError, IndexError) as exc:
                layout.addWidget(_note(f'No se pueden cargar los campos de {stage["id"]}. '
                                       'Podés restablecer los parámetros para editar esta etapa.'))
                _button(_bar(layout), 'Restablecer parámetros', self.reset_parameters)
                self.mark_issues({stage['id']: str(exc)})
            else:
                layout.addWidget(params)
                for editor in params.findChildren(QLineEdit):
                    editor.editingFinished.connect(self.validation_timer.start)
                for editor in params.findChildren(QComboBox):
                    editor.currentIndexChanged.connect(lambda *_:self.validation_timer.start())
                for editor in params.findChildren(QCheckBox):
                    editor.toggled.connect(lambda *_:self.validation_timer.start())
        layout.addStretch()
        # An inlet change can rebuild this panel while its combo is emitting.
        # Keep the old controls alive until their signal handlers have returned.
        previous = self.stage_detail.takeWidget()
        if previous is not None:
            previous.deleteLater()
        self.stage_detail.setWidget(detail)
        self.highlight_rows()

    def set_source(self, stage, position, control):
        prior = max(0, control.findData(stage['inputs'][position]))
        if self._active_job is not None or not self.try_sync():
            with QSignalBlocker(control):
                control.setCurrentIndex(prior)
            return
        if control.currentData() == _PROJECT_INLET:
            with QSignalBlocker(control):
                control.setCurrentIndex(prior)
            self.choose_inlet_record(stage['id'], position)
            return
        try:
            self._connect(stage, control.currentData(), position)
        except (ValueError, TypeError, KeyError, MemoryError) as error:
            self.mark_issues({stage['id']: str(error)}, rows={stage['id']: (f'inlet:{position}',)})
            with QSignalBlocker(control):
                control.setCurrentIndex(prior)
            return
        self.refresh_canvas()

    def choose_inlet_record(self, target, position):
        from .project_picker import ProjectPicker

        if self._active_job is not None or not self.try_sync():
            return
        index = self.stage_index_for(target)
        if index < 0:
            return
        row = self.draft.steps[index]
        # Validate current parameters before filtering any project records.
        try:
            live = self.live_source is not None
            known = draft_descriptions(self.project, self.draft, live=live)
            accepts = record_filter(row, position, known=known, live=live)
        except (ValueError, TypeError, KeyError) as error:
            self.mark_issues({target: str(error)}, rows={target: (f'inlet:{position}',)})
            return
        picker = ProjectPicker(self, None, accepts_record=accepts)
        picker.setWindowTitle('Cargar ' + CATALOG[row['operation']].input_name(position).lower())
        key = picker.selected_id if picker.exec() == QDialog.DialogCode.Accepted else None
        picker.deleteLater()
        if key is not None:
            self.bind_inlet_record(key, target, position)

    def bind_inlet_record(self, key, target, position):
        if self._active_job is not None or not self.try_sync():
            return
        index = self.stage_index_for(target)
        if index < 0:
            return
        draft = self.copy_draft()
        row = draft.steps[index]
        previous = row['inputs'][position]
        uses = sum(candidate['inputs'].count(previous) for candidate in draft.steps)
        replaceable = (previous in draft.inputs and uses == 1
                       and (not self.live_source or previous != self.live_source[0]))
        try:
            self.connect_record(draft, row, position, key, previous if replaceable else None)
        except (ValueError, TypeError, KeyError, MemoryError) as error:
            self.mark_issues({target: str(error)}, rows={target: (f'inlet:{position}',)})
            return
        self.accept_record_draft(draft, target)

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
        self.refresh_canvas()

    def add_stage(self):
        if not self.try_sync():
            return
        picker = _OperationPicker(self)
        operation = picker.operation if picker.exec() == QDialog.DialogCode.Accepted else None
        picker.deleteLater()
        if operation is None:
            return

        self.insert_operation(operation)

    def insert_operation(self, operation, position=None):
        if self._active_job is not None or not self.try_sync():
            return
        try:
            index = self.draft.add_step(operation, initial(FIELDS[operation]))
        except ValueError as exc:
            self.report_issue(exc)
            return
        positions = self.canvas.positions()
        if isinstance(position,QPointF):
            positions[self.draft.steps[index]['id']] = position-QPointF(110,25)
        self.selected_input = None
        self.rebuild_stages(index,positions=positions)
        if operation == 'stream_generate' and self.live_source is None:
            self.select_continuous_source()

    def rename(self, name):
        value, accepted = QInputDialog.getText(self, 'Renombrar', 'Nombre dentro del flujo', text=name)
        if not accepted:
            return False
        try:
            self.draft.rename(name, value.strip())
        except ValueError as exc:
            self.mark_issues({name: str(exc)})
            return False
        if self._live_output_explicit and self.live_output.currentText() == name:
            with QSignalBlocker(self.live_output):
                self.live_output.setItemText(self.live_output.currentIndex(), value.strip())
        return True

    def rename_stage_at_selection(self):
        old = self.draft.steps[self.stage_index]['id']
        if self.try_sync() and self.rename(old):
            renamed=self.draft.steps[self.stage_index]['id']
            if self.live_source and self.live_source[0]==old:self.live_source=(renamed,self.live_source[1])
            positions=self.canvas.positions()
            if old in positions:
                positions[renamed]=positions.pop(old)
            self.rebuild_stages(self.stage_index,positions=positions)

    def duplicate_stage_at_selection(self):
        if not self.try_sync():
            return
        try:
            self.draft.duplicate(self.stage_index)
        except ValueError as exc:
            self.mark_issues({self.selection_name(): str(exc)})
            return
        self.rebuild_stages(self.stage_index + 1)

    def move_stage(self, direction):
        if not self.try_sync():
            return
        new_index = self.stage_index + direction
        try:
            self.draft.move(self.stage_index, new_index)
        except ValueError as exc:
            self.mark_issues({self.selection_name(): str(exc)})
            return
        self.rebuild_stages(new_index)

    def remove_selection(self):
        if self._active_job is not None:
            return
        if self.selected_input is not None:
            self._edit_input(self.selected_input, remove=True)
            return
        if not 0 <= self.stage_index < len(self.draft.steps):
            return
        if self.live_source and self.live_source[0]==self.draft.steps[self.stage_index]['id']:
            self.set_live_source(self.live_source[0],None,refresh=False)
        self.draft.remove_step(self.stage_index)
        self.rebuild_stages(self.stage_index)
        self.status.setText('Etapa quitada. Revisá las entradas de las etapas que dependían de ella.')

    def add_input(self):
        if self._active_job is not None or not self.try_sync():
            return
        try:
            name = self.draft.add_input()
        except ValueError as exc:
            self.report_issue(exc)
            return
        if self.tabs.currentWidget() is self.stage_page:
            self.select_canvas_block(name)
        else:
            self.refresh_inputs()
            self.mount_stage(self.stage_index)
        self.refresh_canvas()
        return name

    def _edit_input(self, name, *, remove=False):
        if self._active_job is not None or name not in self.draft.inputs or not self.try_sync():
            return
        positions = self.canvas.positions()
        if remove:
            self.draft.remove_input(name)
            if self.selected_input == name:
                self.selected_input = None
            if self.live_source and self.live_source[0]==name:
                self.set_live_source(name,None,refresh=False)
            if self.reference_network == name:
                self.reference_network = None
            self.status.setText(f'Entrada «{name}» quitada. Revisá los bloques que la usaban.')
        else:
            old = self.draft.inputs.index(name)
            if not self.rename(name):
                return
            if name in positions:
                positions[self.draft.inputs[old]] = positions.pop(name)
            if self.reference_network == name:
                self.reference_network = self.draft.inputs[old]
            if self.live_source and self.live_source[0]==name:
                self.live_source = (self.draft.inputs[old],self.live_source[1])
            if self.selected_input == name:
                self.selected_input = self.draft.inputs[old]
        self.refresh_inputs()
        self.mount_stage(self.stage_index)
        self.refresh_canvas(positions=positions)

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

    def available_records(self):
        headers = self.project.headers() if self.draft.inputs else ()
        bound = set(self.draft.bindings.values())
        return [(row, self.project.describe(row['id'])) for row in reversed(headers)
                if row['id'] in bound or not row.get('organization', {}).get('archived', False)]

    def refresh_inputs(self):
        view = QWidget()
        box = QVBoxLayout(view)
        available = self.available_records()
        for name in self.draft.inputs:
            self.add_source_editor(box,name,available)
        box.addStretch()
        self.inputs_scroll.setWidget(view)
        self.highlight_rows()

    def add_source_editor(self, box, name, available):
        from .results_browser import add_record_choice
        fields = QFormLayout()
        box.addLayout(fields)
        source = _picker('Fuente para '+name)
        source.addItem('Registro del proyecto',None)
        for kind,label in LIVE_SOURCES.items():
            if kind!='generator':source.addItem(label,kind)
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
        if rules:
            ports = [f'{CATALOG[operation].name} · {CATALOG[operation].input_name(position)}'
                     for operation, position, _ in rules]
            fields.addRow(_note('\n'.join(ports)))
        for row, info in available:
            if assigned=='record' and not can_stream_record(info):
                continue
            if all(_accepts_source(op, info, position, settings) for op, position, settings in rules):
                add_record_choice(combo, row, info)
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
        if assigned in (None,'record'):
            fields.addRow('Señal con Fs' if assigned=='record' else 'Registro',combo)
            bind_row(fields, combo)
            combo.setProperty('workflowRowKey', 'record')
            combo.setProperty('workflowInput', name)
            if combo.count() == 1:
                notice = _note('Guardá un resultado compatible en el proyecto o elegí otra fuente.')
                notice.setObjectName('workflowFieldIssue')
                fields.addRow(notice)
        else:
            combo.deleteLater()
        bar = _bar(box)
        if assigned:
            if assigned=='record':box.addWidget(_note('Las muestras se reproducen a la Fs de la señal guardada.'))
            else:box.addWidget(RxBlockEditor(self.window,assigned,self.live_settings,self.live_devices))
        _button(bar, 'Renombrar…', lambda checked=False, label=name: self._edit_input(label))
        _button(bar, 'Quitar entrada', lambda checked=False, label=name: self._edit_input(label, remove=True))
        if assigned is None:
            _button(bar,'Capturar traza de instrumento…',self.open_instrument)

    def open_instrument(self):
        self.window.open_tool(ROUTES['instrument_scope',0])
        self.hide()

    def add_project_record(self,key,*,replay=False):
        if self._active_job is not None or not self.try_sync():return
        try:
            if replay:
                from .experimental_signal import SampleBlock
                SampleBlock.from_signal(self.project.get(key),stop=1)
            else:
                self.project.describe(key)
            name=self.draft.add_input()
        except (ValueError,TypeError,KeyError) as error:
            self.report_issue(error)
            return
        self.draft.bindings[name]=key
        self.tabs.setCurrentWidget(self.stage_page)
        self.select_canvas_block(name)
        if replay:
            self.set_live_source(name,'record')
        self.refresh_canvas()
        self.status.setText('Entrada añadida. Conectá su puerto al bloque que va a usar el resultado.')

    def suggest_companion_input(self, row, position, known, *, live):
        selected = self.selection_name()
        if live:
            source = self.live_source[0]
            chain = self.live_chain(source, selected)
            if chain and self.unsupported_live_step(chain) is None and not terminal_analysis(chain[-1]):
                return selected
            return source
        accepts = record_filter(row, position, known=known)
        if selected in self.draft.inputs and selected not in self.draft.bindings:
            return selected
        if selected in known and accepts(known[selected]):
            return selected
        candidates = [name for name in self.draft.inputs
                      if name in known and accepts(known[name])]
        return candidates[0] if len(candidates)==1 else None

    def copy_draft(self):
        draft = WorkflowDraft(bindings=self.draft.bindings)
        draft.document = deepcopy(self.draft.document)
        return draft

    def connect_record(self, draft, row, position, key, replaceable=None):
        streaming = self.live_source is not None
        source = replaceable or next((name for name, record in draft.bindings.items()
                                      if record == key and name not in row['inputs']
                                      and (not streaming or name != self.live_source[0])), None)
        if source is None:
            source = draft.add_input()
        known = draft_descriptions(self.project, draft, live=streaming)
        known[source] = self.project.describe(key)
        sources = row['inputs'].copy()
        sources[position] = source
        validate_inlet(row, sources, position, known, live=streaming)
        draft.bindings[source] = key
        draft.connect(source, row['id'], position)

    def add_operation_record(self, key, operation, position, size, settings):
        """Create a consumer of a saved result without modifying the project record."""
        if self._active_job is not None or not self.try_sync():
            return
        draft = self.copy_draft()
        try:
            index = draft.add_step(operation, settings)
            row = draft.steps[index]
            row['inputs'] = ['']*size
            self.connect_record(draft, row, position, key)
            if size == 2 and operation in LIVE_OPERATIONS:
                probe = dict(row, inputs=['first', 'second'])
                sample_ports = temporal_dependencies(probe)
                if len(sample_ports) == 1 and probe['inputs'][position] not in sample_ports:
                    live = self.live_source is not None
                    known = draft_descriptions(self.project, draft, live=live)
                    source = self.suggest_companion_input(row, 1-position, known, live=live)
                    draft.connect(source or draft.add_input(), row['id'], 1-position)
        except (ValueError, TypeError, KeyError, MemoryError) as error:
            self.report_issue(error)
            return
        if not self.title.text().strip():
            draft.document['title'] = CATALOG[operation].name
            self.title.setText(draft.document['title'])
        self.accept_record_draft(draft, row['id'])

    def accept_record_draft(self, draft, target):
        self.draft = draft
        self.selected_input = None
        self.tabs.setCurrentWidget(self.stage_page)
        self.rebuild_stages(self.stage_index_for(target))
        self.refresh_inputs()
        if self.live_source:
            self.refresh_live_inputs()
            self.live_output.setCurrentText(target)
        self.status.setText(f'Resultado conectado a «{target}». Revisá los parámetros y las entradas que falten.')

    def add_live_input(self,kind):
        if self.live_source:
            self.status.setText('Ya hay una fuente en vivo. Seleccioná ese bloque para cambiar su equipo y configuración.')
            self.focus_live_source()
            return
        name = self.add_input()
        if name is not None:
            self.set_live_source(name,kind)

    def set_live_source(self,name,kind,*,refresh=True):
        if kind is None:
            if self.live_source and self.live_source[0]==name:
                self.live_source = None
                self.live_settings = default_settings()
                self._live_output_explicit = False
        else:
            if self.live_source and self.live_source[0]!=name:self.live_settings=default_settings()
            self.live_source = (name,kind)
            self._live_output_explicit=False
        self.execute.setText('Iniciar flujo en vivo' if self.live_source else 'Ejecutar flujo')
        self.execute.setEnabled(self._active_job is None)
        self.refresh_run_footer()
        self.refresh_canvas()
        if refresh:
            QTimer.singleShot(0,self,self.refresh_inputs)
            if self.selected_input == name:
                QTimer.singleShot(0,self,lambda:self.mount_stage(-1) if self.selected_input==name else None)

    def select_continuous_source(self):
        generator = next((row['id'] for row in self.draft.steps if row['operation']=='stream_generate'), None)
        if generator is not None:
            self.set_live_source(generator, 'generator', refresh=False)
        elif self.live_source is None:
            self.execute.setText('Ejecutar flujo')

    def assign(self, name, record):
        if record is None:
            self.draft.bindings.pop(name, None)
        else:
            self.draft.bindings[name] = record
        self.refresh_canvas()

    def render_outputs(self):
        view = QWidget()
        box = QVBoxLayout(view)
        box.addWidget(_note('Marcá las salidas que querés destacar en el informe.'))
        for stage in self.draft.steps:
            name = stage['id']
            check = QCheckBox(f'{name} · {CATALOG[stage["operation"]].result}')
            check.setProperty('workflowOutput',name)
            check.setChecked(name in self.draft.outputs)
            check.toggled.connect(lambda checked, label=name: self.set_output(label, checked))
            box.addWidget(check)
        box.addStretch()
        self.output_page.setWidget(view)
        self.highlight_rows()

    def set_output(self, name, checked):
        if self.stage_index_for(name) < 0:
            return
        if checked and name not in self.draft.outputs:
            self.draft.outputs.append(name)
        elif not checked and name in self.draft.outputs:
            self.draft.outputs.remove(name)
        for panel in (self.stage_detail.widget(), self.output_page.widget()):
            if panel is not None:
                for control in panel.findChildren(QCheckBox):
                    if control.property('workflowOutput') == name:
                        with QSignalBlocker(control):
                            control.setChecked(checked)
        self.refresh_canvas()

    def validate_diagram(self):
        if self._active_job is not None:
            return
        if not self.draft.steps and not self.live_source:
            self.mark_issues({})
            self.status.setText('Agregá un bloque para construir el flujo.')
            return
        if not self.try_sync():
            return
        if self.live_source:
            self.refresh_live_inputs()
            self.check_live_route()
            return
        if self.missing_connections():
            return
        try:
            definition = self.draft.definition()
            preflight_bound_workflow(self.project,definition,self.draft.bindings)
        except (ValueError,TypeError,MemoryError,KeyError,OSError) as error:
            self.report_issue(error)
        else:
            self.status.setText(f'Listo para ejecutar · {len(definition.steps)} bloques · {len(definition.outputs)} salidas.')

    def tab_changed(self, index):
        if self.tabs.widget(index) is self.stage_page:
            return
        if not self.try_sync():
            with QSignalBlocker(self.tabs):
                self.tabs.setCurrentWidget(self.stage_page)
            return
        if self.tabs.widget(index) is self.inputs_page:
            self.refresh_inputs()
        elif self.tabs.widget(index) is self.output_page:
            self.render_outputs()
        elif self.tabs.widget(index) is self.live_page:
            self.refresh_live_inputs()

    def select_live_output(self,*_):
        self._live_output_explicit=True
        self.show_live_path()

    def source_issue(self):
        """Check local prerequisites without opening files, a receiver or a stream."""
        source, kind = self.live_source
        if kind == 'record':
            key = self.draft.bindings.get(source)
            if key:
                try:
                    if can_stream_record(self.project.describe(key)):
                        return ''
                except KeyError:
                    return 'El registro ya no está en el proyecto. Elegí otra señal para reproducir.'
            return 'Seleccioná una señal discreta con Fs en el bloque de reproducción.'
        if kind == 'sigmf' and not self.live_settings['sigmf_path']:
            return 'Falta la grabación SigMF. Pulsá «Elegir grabación SigMF…» y seleccioná el archivo .sigmf-meta o .sigmf.'
        if kind == 'hardware' and self.live_settings['device'] not in self.live_devices:
            return 'Falta seleccionar el equipo SDR. Pulsá «Buscar dispositivos…» y elegí el receptor en «Equipo USB».'
        if kind == 'network':
            field = 'pluto_host' if self.live_settings['network_device']=='pluto' else 'remote_host'
            if not self.live_settings[field].strip():
                target = 'Pluto' if field == 'pluto_host' else 'servidor'
                return f'Falta la dirección de red. Ingresá la IP o el nombre del {target} en el bloque SDR RX.'
        return ''

    def check_live_route(self):
        """Check only the subgraph to be run, without compiling or opening a receiver."""
        source = self.live_source[0]
        steps = {row['id']:row for row in self.draft.steps}
        monitors = tuple(key for key,row in steps.items() if row['operation'] in LIVE_MONITORS)
        output = self.live_output.currentText()
        outputs = monitors or (output,)
        required = set(outputs)
        issues = {}
        if message := self.source_issue():
            issues[source] = message
        for step in reversed(self.draft.steps):
            name = step['id']
            if name not in required:
                continue
            if message := self.missing_inlets(step):
                issues[name] = message
            required.update(item for item in step['inputs'] if item)
        issues.update(self.missing_bindings(label for label in self.draft.inputs if label in required and label != source))
        if not issues:
            for target in outputs:
                chain = self.live_chain(source,target)
                if chain is None:
                    issues[target] = (f'La salida «{target}» no recibe muestras de «{source}». '
                                      'Conectá la fuente a esa rama o elegí otra salida para el visor.')
                elif (unsupported := self.unsupported_live_step(chain)) is not None:
                    name = unsupported['id']
                    issues[name] = (f'«{name}» necesita un registro completo o debe cerrar la rama. '
                                    f'Para ver «{target}» en vivo, conectá el visor antes de «{name}».')
        previous = self.issue_block
        rows = self.connection_rows(issues)
        if source in issues:
            kind = self.live_source[1]
            if kind == 'network':
                key = 'pluto_host' if self.live_settings['network_device'] == 'pluto' else 'remote_host'
            else:
                key = {'hardware': 'device', 'sigmf': 'sigmf_path'}.get(kind, 'record')
            rows[source] = (key,)
        self.mark_issues(issues, rows=rows)
        if issues:
            message = next(iter(issues.values()))
            self.live_path.setText(message)
            return None
        if previous:
            self.status.setText('Conexiones en vivo verificadas.')
        return outputs,monitors,required

    def refresh_live_inputs(self):
        self.live_input.setText((self.live_source[0]+' · '+LIVE_SOURCES[self.live_source[1]])
                                if self.live_source else 'Sin fuente asignada')
        current = self.live_output.currentText()
        choices = list(self.draft.outputs)
        if self.live_source:
            source = self.live_source[0]
            # WorkflowDraft keeps dependencies in topological order. Visit each
            # block once instead of rebuilding every prefix of the same path.
            reachable = {source}
            choices = []
            for step in self.draft.steps:
                dependencies = temporal_dependencies(step)
                if step['id']==source or (dependencies and reachable.issuperset(dependencies)):
                    reachable.add(step['id'])
                    choices.append(step['id'])
            if source not in choices:choices.append(source)
            # Keep a disconnected target visible instead of switching to raw RX.
            primary = {step['id'] for step in self.draft.steps if step['operation'] in LIVE_OPERATIONS}
            target = next((name for name in reversed(self.draft.outputs)
                           if name in primary and name!=source),source)
            if self._live_output_explicit and current in primary and current not in choices:
                choices.append(current)
            if target not in choices:
                choices.append(target)
        with QSignalBlocker(self.live_output):
            self.live_output.clear()
            self.live_output.addItems(choices)
            if self._live_output_explicit and current in choices:
                self.live_output.setCurrentText(current)
            elif self.live_source:
                self._live_output_explicit=False
                self.live_output.setCurrentText(target)
        self.show_live_path()

    def live_chain(self,source,output):
        steps = {step['id']:step for step in self.draft.steps}
        ordered = {}
        valid = {source: True}
        def visit(name):
            if name in valid:
                return valid[name]
            step=steps.get(name)
            dependencies=temporal_dependencies(step) if step is not None else ()
            valid[name]=False
            if dependencies and all(visit(item) for item in dependencies):
                valid[name]=True
                ordered[name]=step
            return valid[name]
        return list(ordered.values()) if visit(output) else None

    @staticmethod
    def unsupported_live_step(chain):
        for i,item in enumerate(chain):
            operation=item['operation']
            if operation not in LIVE_OPERATIONS:return item
            if terminal_analysis(item) and i!=len(chain)-1:
                consumers=[row for row in chain[i+1:] if item['id'] in temporal_dependencies(row)]
                if not consumers or not all(
                    (operation=='dft' and row['operation']=='idft')
                    or accepts_analysis(row['operation'],operation) for row in consumers
                ):
                    return item
        return None

    def show_live_path(self,*_):
        source = self.live_source[0] if self.live_source else ''
        output = self.live_output.currentText()
        if not source or not output:
            self.live_path.setText('Agregá un generador o un SDR RX en el diagrama y conectá un visor a la señal que quieras observar.')
            return
        monitors = [row for row in self.draft.steps if row['operation'] in LIVE_MONITORS]
        if monitors:
            self.live_path.setText('\n'.join(f'{row["id"]} · {CATALOG[row["operation"]].name} · {row["inputs"][0] or "Sin conexión"}'
                                             for row in monitors))
            return
        chain = self.live_chain(source,output)
        if chain is None:
            self.live_path.setText(f'La salida «{output}» no recibe muestras de «{source}». Elegí otra entrada o salida.')
            return
        path = ' → '.join([f'{LIVE_SOURCES[self.live_source[1]]} ({source})',*(step['id'] for step in chain),'Monitor'])
        unsupported = self.unsupported_live_step(chain)
        if unsupported:
            path += f'\n«{unsupported["id"]}» necesita un registro completo. Elegí una salida anterior o ejecutá el cálculo sobre un registro.'
        self.live_path.setText(path)

    def _preflight(self):
        self.sync_stage()
        if self.window.project is not self.project:
            raise ValueError('El proyecto activo cambió. Cerrá el constructor y abrilo desde ese proyecto.')
        if self.missing_connections():
            return None
        definition = self.draft.definition()
        bindings = dict(self.draft.bindings)
        receipt = preflight_bound_workflow(self.project, definition, bindings)
        estimate = max(row['estimated_retained_and_decoded_bytes'] for row in receipt['steps'])
        self.status.setText(f'Validación previa aprobada · {len(definition.steps)} etapas · {len(definition.outputs)} salidas. '
                            f'El plan estima hasta {estimate / 1024 ** 2:.2f} MiB para registros y entradas decodificadas. '
                            'La ejecución verifica los datos de cada etapa.')
        return definition, bindings

    def validate(self):
        # An explicit check supersedes the pending edit-time validation.
        self.validation_timer.stop()
        try:
            if self.live_source:
                plan = self.prepare_live_plan()
                message = (f'{len(plan.monitors)} visores conectados.' if plan.monitors else
                           f'Salida del monitor · {plan.output}.')
                self.status.setText('Flujo listo para iniciar. '+message)
                return plan
            return self._preflight()
        except (ValueError, TypeError, MemoryError, KeyError, OSError) as exc:
            self.report_issue(exc)
        return None

    def run(self):
        if self.live_source:
            self.run_live()
            return
        if self.window._workers:
            self.status.setText('Ya hay un cálculo en curso.')
            return
        prepared = self.validate()
        if prepared is not None:
            self.tabs.setCurrentWidget(self.run_page)
            run_bound_workflow(self.window,self.project,*prepared,on_complete=self.accept_run,
                               on_progress=self.show_progress,on_elapsed=self.set_run_elapsed,
                               on_start=self.bind_execution)

    def bind_execution(self, worker):
        self._active_job = worker
        worker.signals.finished.connect(self.on_job_finished,Qt.ConnectionType.QueuedConnection)
        worker.signals.failed.connect(self.on_job_failed,Qt.ConnectionType.QueuedConnection)
        self.set_execution_locked(True)

    def set_execution_locked(self, locked):
        self.title.setEnabled(not locked)
        self.document_toolbar.setEnabled(not locked)
        self.execute.setEnabled(not locked)
        self.stop_execution.setEnabled(locked)
        self.stop_execution.setVisible(locked)
        for page in (self.stage_page,self.inputs_page,self.output_page,self.live_page):
            self.tabs.setTabEnabled(self.tabs.indexOf(page),not locked)
        # Focus changes when locking the editor can emit editingFinished.
        # That draft must not overwrite a later failure or completion message.
        self.validation_timer.stop()
        if not locked:
            self._active_job = None

    def cancel_execution(self):
        if self._active_job is not None:
            self._active_job.cancel_event.set()
            self.stop_execution.setEnabled(False)
            self.status.setText('Cancelación solicitada.')

    def show_progress(self, label):
        self.status.setText(label)

    def on_job_finished(self, worker, _result):
        if worker is self._active_job:
            if worker.delivery_error:
                self.report_issue(worker.delivery_error)
            elif worker.cancel_event.is_set():
                self.status.setText('Ejecución cancelada.')
            self.set_execution_locked(False)

    def on_job_failed(self, worker, message):
        if worker is self._active_job:
            self.set_execution_locked(False)
            if worker.cancel_event.is_set():
                self.status.setText('Ejecución cancelada.')
                return
            self.report_issue(message)
            if self.issue_block in self.canvas.nodes:
                self.tabs.setCurrentWidget(self.stage_page)
                self.select_canvas_block(self.issue_block)

    def accept_run(self, receipt):
        self._receipt_key = receipt.result_id
        self._run_data = self.project.get(receipt.result_id)
        self.status.setText(f'Ejecución completa · {len(self._run_data["definition"]["steps"])} bloques con resultados.')
        self.render_run_results()
        self.mount_stage(self.stage_index)

    def set_run_elapsed(self, elapsed):
        self._run_elapsed = elapsed
        self.refresh_run_footer()

    def refresh_run_footer(self):
        from .calculation_time import elapsed_label
        elapsed = self._run_elapsed if not self.live_source else None
        self.calculation_status.setVisible(elapsed is not None)
        self.calculation_status.setText(elapsed_label(elapsed) if elapsed is not None else '')
        run = self._run_data or {}
        data = run.get('calculated_data', {})
        inputs = set(run.get('definition', {}).get('inputs', ()))
        count = len(set(data.get('records', {}))-inputs) + sum(len(items) for items in data.get('details', {}).values())
        self.result_count.setText('1 resultado' if count == 1 else f'{count} resultados')
    def last_stage_record(self, stage):
        if self._run_data is None:
            return None
        labels = self._run_data['definition']['steps']
        if not any(row['id'] == stage['id'] and row['operation'] == stage['operation'] for row in labels):
            return None
        return self._run_data['calculated_data']['records'].get(stage['id'], {}).get('result_id')

    def render_run_results(self):
        self.refresh_run_footer()
        page=QWidget()
        layout=QVBoxLayout(page)
        if self._run_data is None:
            layout.addWidget(_note('Ejecutá el flujo sobre registros para consultar la salida de cada bloque.'))
        else:
            definition = self._run_data['definition']
            data = self._run_data['calculated_data']
            steps = {row['id']:row for row in definition['steps']}
            layout.addWidget(_note(f'Última ejecución completa · {definition["title"]}'))
            _button(_bar(layout),'Abrir informe de la ejecución',lambda:self.open_run_record(self._receipt_key))
            for title, names in (
                ('Salidas principales', definition['outputs']),
                ('Bloques intermedios', [name for name in steps if name not in definition['outputs']]),
                ('Entradas utilizadas', definition['inputs']),
            ):
                if not names:
                    continue
                heading = _note(title)
                heading.setObjectName('sectionTitle')
                layout.addWidget(heading)
                for name in names:
                    record = data['records'].get(name, {}).get('result_id')
                    if record is None:
                        continue
                    operation = CATALOG[steps[name]['operation']].name if name in steps else 'Entrada de proyecto'
                    self.add_result_row(layout, record, f'{name} · {operation}')
                    for number, detail in enumerate(data.get('details', {}).get(name, ()), 1):
                        self.add_result_row(layout, detail['result_id'], f'{name} · Resultado complementario {number}')
        layout.addStretch()
        self.run_page.setWidget(page)

    def add_result_row(self, layout, record, title):
        bar = _bar(layout)
        bar.addWidget(_note(title))
        try:
            info = self.project.describe(record)
        except KeyError:
            bar.addWidget(_note('Resultado fuera de la sesión'))
            return
        _button(bar,'Abrir resultado',lambda:self.open_run_record(record))
        if can_stream_record(info):
            _button(bar,'Reproducir en vivo',lambda:self.play_run_record(record))
            _button(bar,'Transmitir resultado (TX)…',lambda:self.transmit_record(record))

    def _available_result(self, key):
        if self.window.project is not self.project:
            self.status.setText('El proyecto activo cambió. Volvé a abrir el constructor desde ese proyecto.')
            return False
        try:
            self.project.describe(key)
        except KeyError:
            self.status.setText('Este resultado ya no está en el proyecto.')
            return False
        return True

    def play_run_record(self,key):
        from .experimental_signal import SampleBlock, MAX_BLOCK_SAMPLES
        from .live_workflow import LiveWorkflow
        from .workflow_desktop import open_live_workflow
        if self.window._workers or not self._available_result(key):return
        try:
            record=self.project.get(key);SampleBlock.from_signal(record,stop=1)
        except (ValueError,TypeError,KeyError) as error:
            self.report_issue(error)
            return
        open_live_workflow(self,LiveWorkflow((),'registro','registro',MAX_BLOCK_SAMPLES),record=record)

    def transmit_record(self,key):
        if not self._available_result(key):return
        route=ROUTES['sdr_capture',0]
        self.window.open_tool(route)
        self.hide()
        self.window.pages[route].panel.open_burst(key)

    def open_run_record(self, key):
        if not self._available_result(key):return
        self.window.focus_result(key)
        self.hide()

    def open_live_filter_example(self):
        if not self.confirm_replace():return
        definition=WorkflowDefinition({'schema':1,'title':'Tono filtrado en vivo','inputs':[],
            'outputs':['espectro_entrada','espectro_salida','tiempo_salida'],
            'steps':[{'id':'tono','operation':'stream_generate','inputs':[],
                      'parameters':{'kind':'tone','sample_rate_hz':48000.,'representation':'iq','frequency_hz':6000.}},
                     {'id':'h','operation':'design_fir','inputs':[],
                      'parameters':{'kind':'lowpass','taps':63,'f1_rad':.4}},
                     {'id':'filtrado','operation':'exp_filter','inputs':['tono','h'],'parameters':{}},
                     {'id':'espectro_entrada','operation':'scope_frequency','inputs':['tono'],'parameters':{'length':2048}},
                     {'id':'espectro_salida','operation':'scope_frequency','inputs':['filtrado'],'parameters':{'length':2048}},
                     {'id':'tiempo_salida','operation':'scope_time','inputs':['filtrado'],'parameters':{}}]})
        self._load(definition)
        self.refresh_live_inputs()
        self.status.setText('Iniciá el flujo para comparar el tono de 6 kHz antes y después del filtro.')

    def open_live_example(self):
        if self.confirm_replace():
            self._load(WorkflowDefinition(dict(schema=1,title='SDR en vivo',inputs=['sdr'],outputs=['mezcla'],
                steps=[dict(id='mezcla',operation='exp_convert',inputs=['sdr'],
                            parameters={'mode':'ddc','offset_hz':6000.,'up':1,'down':2})])))
            self.set_live_source('sdr','virtual',refresh=False)
            self._remember_live_setup()
            self.tabs.setCurrentWidget(self.live_page)
            self.refresh_live_inputs()
            self.status.setText('El SDR virtual recibe ruido I/Q. Iniciá el flujo para trasladar la banda 6 kHz y reducir Fs a 24 kHz.')

    def run_live(self):
        if self.window._workers:
            self.status.setText('Ya hay un cálculo en curso.')
            return
        self.validation_timer.stop()
        try:
            plan = self.prepare_live_plan()
        except (ValueError,TypeError,MemoryError,KeyError,OSError) as error:
            if self.live_source and self.issue_block == self.live_source[0]:
                self.focus_live_source()
            self.report_issue(error)
            return
        self.refresh_run_footer()
        from .workflow_desktop import open_live_workflow
        open_live_workflow(self, plan)

    def prepare_live_plan(self):
        self.sync_stage()
        if self.window.project is not self.project:
            raise ValueError('El proyecto activo cambió. Volvé a abrir el constructor para ese proyecto.')
        if self.live_source is None:
            raise ValueError('Agregá un generador en vivo, un SDR RX o un registro con Fs como fuente del flujo.')
        self.refresh_live_inputs()
        from .live_workflow import LiveWorkflow, compile_live_workflow
        from .experimental_signal import MAX_BLOCK_SAMPLES
        source = self.live_source[0]
        route = self.check_live_route()
        if route is None:
            raise ValueError(self.status.text())
        outputs,monitors,required = route
        if not monitors and outputs == (source,) and source in self.draft.inputs:
            return LiveWorkflow((),source,source,MAX_BLOCK_SAMPLES)
        document = dict(schema=1,title=self.title.text().strip() or 'Flujo en vivo',outputs=list(outputs),
                        inputs=[name for name in self.draft.inputs if name in required],
                        steps=[step for step in self.draft.steps if step['id'] in required])
        definition = WorkflowDefinition(document)
        return compile_live_workflow(self.project,definition,self.draft.bindings,source,outputs[0],monitors=monitors)
