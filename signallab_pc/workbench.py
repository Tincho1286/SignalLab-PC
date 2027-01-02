"""Escritorio científico: navegación, documentos y espacio de trabajo."""
from pathlib import Path
import json
import os
from PySide6.QtCore import QCoreApplication,Qt,QThreadPool,QSize,QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication,QComboBox,QMainWindow,QWidget,QHBoxLayout,QVBoxLayout,QLabel,QLineEdit,
    QPushButton,QTabBar,QToolButton,QScrollArea,QFrame,QDockWidget,QTreeWidget,QTreeWidgetItem)
from .toolbox import ToolboxWindow,ToolPage
from .project import Project
from .design import configure_theme,icon
from .desktop_theme import desktop_style,configure_desktop
from .desktop_settings import desktop_settings
from .workspaces import STATIONS,ROUTES,resolve_container
from .theory_panel import TheoryPanel
from .result_summary import operation_label
from . import __version__
from .theme_tokens import COLORS as C
from .cas_reference import CAS_ROUTE
from .window_fit import WatchWorkArea, fit_window
from .desktop_render import document_transition


def calculation_buttons(page):
    """Only commands in this document, never those in owned auxiliary windows."""
    def belongs(button):
        node=button
        while node is not page:
            if node is None or node.isWindow() or node.property('keepLocalAction'):return False
            node=node.parentWidget()
        return True
    return [button for button in page.findChildren(QPushButton)
            if (button.objectName()=='primary' or button.property('primaryAction')) and belongs(button)]


class WorkbenchWindow(ToolboxWindow):
    _signallab_wallpaper_host=True
    def __init__(self, *, recovery_directory=None, defer_startup=False):
        QMainWindow.__init__(self);self.setWindowTitle('SignalLab '+__version__+' · Escritorio de señales y sistemas');self.resize(1440,900)
        self.project=Project();self._published_signals={};self._workers=[];self._thread_pool=QThreadPool(self);self._thread_pool.setMaxThreadCount(1)
        self.current_operation=None;self.pages={};self.views={};self.category='Inicio';self.active_route=None
        self._project_catalog_dirty = True
        self._workspace_tree_dirty = True
        from .theme_presets import restore
        self.studio_enabled = os.environ.get('SIGNALLAB_STUDIO', '1') == '1'
        restore('studio' if self.studio_enabled else 'navy')
        configure_theme();configure_desktop()
        self.setWindowIcon(QIcon(str(Path(__file__).parent/'assets'/'signallab.ico')))
        # Apply the palette and style before constructing any child. Detached
        # widgets also inherit the theme while their real parent is assigned.
        app = QApplication.instance()
        self.settings = desktop_settings()
        app.setProperty('compactControls', self.studio_enabled and self.settings.value('studio/compact', False, type=bool))
        style = desktop_style()
        if app.styleSheet() != style:
            app.setStyleSheet(style)
        from .wallpaper import BackgroundSurface
        from .desktop_navigation import DesktopNavigation
        root = BackgroundSurface()
        root.setObjectName('desktop')
        frame = QHBoxLayout(root)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.setSpacing(0)
        self.navigation = DesktopNavigation(self)
        frame.addWidget(self.navigation)
        desktop = QWidget()
        frame.addWidget(desktop, 1)
        body = QVBoxLayout(desktop)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        from .document_strip import DocumentStrip
        self.document_strip=DocumentStrip(desktop);self.documents=self.document_strip.tabs;self.documents.setObjectName('documents');self.documents.setExpanding(False);self.documents.setMovable(True);self.documents.setUsesScrollButtons(True);self.documents.setElideMode(Qt.TextElideMode.ElideRight);self.documents.currentChanged.connect(self.activate_document);self.documents.tabCloseRequested.connect(self.close_document);body.addWidget(self.document_strip)
        self.document_strip.new_document.setVisible(self.studio_enabled)
        self.document_strip.new_document.clicked.connect(self.focus_tool_search)
        heading=QWidget();self.heading=heading;heading.setObjectName('documentHeading');row=QHBoxLayout(heading);row.setContentsMargins(12,6,12,6);row.setSpacing(6)
        titles=QVBoxLayout();titles.setSpacing(0);row.addLayout(titles,1)
        identity=QHBoxLayout();identity.setSpacing(5);titles.addLayout(identity)
        self.area_path=QToolButton();self.area_path.setObjectName('documentArea');self.area_path.setCursor(Qt.CursorShape.PointingHandCursor);self.area_path.clicked.connect(lambda:self.show_area(self.navigation_area));self.area_path.hide()
        identity.addWidget(self.area_path,0,Qt.AlignmentFlag.AlignVCenter)
        self.title=QLabel('Herramientas');self.title.setObjectName('pageTitle');self.title.setWordWrap(True);identity.addWidget(self.title,1)
        self.subtitle=QLabel();self.subtitle.setObjectName('muted');self.subtitle.setWordWrap(True);self.subtitle.hide();titles.addWidget(self.subtitle)
        self.back=QPushButton('Volver a resultados');self.back.clicked.connect(lambda:self.show_menu('Proyecto'));self.back.hide();row.addWidget(self.back)
        self.favorite_action = QToolButton()
        self.favorite_action.setObjectName('favoriteTool')
        self.favorite_action.setCheckable(True)
        self.favorite_action.setIconSize(QSize(18, 18))
        self.favorite_action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.favorite_action.clicked.connect(self.toggle_favorite)
        self.favorite_action.hide()
        row.addWidget(self.favorite_action)
        self.operation_menu=QToolButton();self.operation_menu.setText('Operaciones');self.operation_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup);row.addWidget(self.operation_menu)
        self.calculate_action=QPushButton('Calcular');self.calculate_action.setObjectName('primary');self.calculate_action.setIcon(icon('run',C['on_primary']));self.calculate_action.setIconSize(QSize(16,16));self.calculate_action.setMinimumWidth(100);self.calculate_action.setToolTip('Calcular con los datos actuales · Ctrl+Enter');self.calculate_action.clicked.connect(self.calculate_active);row.addWidget(self.calculate_action);self.current_calculate=None
        self.result_layout = QToolButton()
        self.result_layout.setObjectName('resultLayoutAction')
        self.result_layout.setCheckable(True)
        self.result_layout.setIconSize(QSize(17,17))
        self.result_layout.setCursor(Qt.CursorShape.PointingHandCursor)
        self.result_layout.clicked.connect(lambda: self.desktop_keys.toggle_output())
        self.result_layout.hide()
        row.addWidget(self.result_layout)
        self._layout_workspace = None
        self.help=QToolButton();self.help.setText('Ayuda');self.help.setObjectName('contextHelp');self.help.setIcon(icon('book',C['green']));self.help.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon);self.help.clicked.connect(self.open_help);row.addWidget(self.help);body.addWidget(heading)
        from .workflow_selector import WorkflowSelector
        self.variant_strip=WorkflowSelector(self)
        body.addWidget(self.variant_strip)
        from .active_stack import ActiveStack
        self.stack = ActiveStack()
        self.stack.setObjectName('documentStack')
        self.split = None
        if self.studio_enabled:
            from .studio_split import DocumentSplit
            self.split = DocumentSplit(self)
        body.addWidget(self.split or self.stack, 1)
        self.setCentralWidget(root)
        self.current_entry = self.navigation_area = None
        self.build_workspace()
        from .studio_shell import install_toolbar, register_commands
        if self.studio_enabled:
            from .studio_inspector import Inspector
            self.inspector = Inspector(self)
        register_commands(self)
        self.build_menus();install_toolbar(self)
        from .desktop_keys import DesktopKeys
        self.desktop_keys=DesktopKeys(self)
        self.calculation_status = QLabel()
        self.calculation_status.setObjectName('calculationStatus')
        self.calculation_status.setToolTip('Tiempo del último cálculo de la herramienta activa, antes de presentar el resultado.')
        self.calculation_status.hide()
        self.statusBar().addPermanentWidget(self.calculation_status)
        self.project_status=QLabel('0 resultados');self.project_status.setObjectName('desktopStatus');self.project_status.setToolTip('Resultados activos de la sesión. Consultalos en Resultados.');self.statusBar().addPermanentWidget(self.project_status)
        self.cancel_button=QPushButton('Cancelar cálculo');self.cancel_button.clicked.connect(self._cancel_operations);self.cancel_button.hide();self.statusBar().addPermanentWidget(self.cancel_button)
        self._primary_timer=QTimer(self);self._primary_timer.setInterval(300);self._primary_timer.timeout.connect(self._refresh_primary_action);self._primary_timer.start()
        geometry=self.settings.value('geometry');state=self.settings.value('studio/panels')
        self.recent_tools = self._load_tool_keys('studio/recent-tools')[:4]
        self.favorite_tools = self._load_tool_keys('studio/favorite-tools')
        if geometry:self.restoreGeometry(geometry)
        if self.studio_enabled:
            self.layout_controller.load()
        elif state:
            self.restoreState(state)
        self._fit_to_screen()
        self.show_home()
        if self.studio_enabled and self.layout_controller.warning:
            self.statusBar().showMessage(self.layout_controller.warning)
        self.updates = self.sessions = None
        self._recovery_directory = recovery_directory
        if not defer_startup:
            self.start_desktop_services()
        self._work_area_watch = WatchWorkArea(self, self._fit_to_screen)

    def start_desktop_services(self):
        if self.sessions is not None:
            return
        from .update_ui import UpdateController
        self.updates=UpdateController(self)
        from .wallpaper import refresh
        refresh(self)
        from .session_desktop import SessionController
        self.sessions = SessionController(self, self._recovery_directory)
    def _fit_to_screen(self):
        fit_window(self, QSize(640, 420))
    def paintEvent(self,event):
        super().paintEvent(event)
        from .wallpaper import paint_window
        paint_window(self)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'variant_strip'):
            self.variant_strip.adapt_height(event.size().height())
        if hasattr(self,'studio_toolbar'):
            from .studio_shell import adapt_shell
            adapt_shell(self)
        if hasattr(self, '_primary_timer'):
            self._refresh_primary_action()
    def import_matlab(self):
        self.import_signal_file(matlab_only=True)

    def import_signal_file(self, *, matlab_only=False):
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from .data_import import SIGNAL_FILES, load_signal

        formats = 'MATLAB (*.mat *.m)' if matlab_only else SIGNAL_FILES
        path, _ = QFileDialog.getOpenFileName(self, 'Importar señal', '', formats)
        if not path:
            return
        try:
            value = load_signal(self, 'import', path, multiple=True)
            if value is not None:
                from .project import Project
                if isinstance(value,Project):
                    imported=self.project.incorporate(value)
                    self.refresh_project()
                    self.workspace_dock.show()
                    self.statusBar().showMessage(f'{len(imported)} registros importados y disponibles en Resultados.')
                    return
                suffix = Path(path).suffix.lower()
                operation = 'Importación MATLAB' if suffix in ('.mat', '.m') else 'Importación de ' + Path(path).name
                if 'sigmf_reference' in value.metadata:
                    self.add_sigmf_interval(value)
                    return
                self.publish(value, operation=operation)
                self.workspace_dock.show()
                self.statusBar().showMessage('Señal importada: ' + value.name + ' · disponible para reutilizar en las herramientas.')
        except Exception as error:
            QMessageBox.warning(self, 'No se pudo importar', str(error))
    def add_sigmf_interval(self, signal, reference_id=None):
        from .execution import ExecutionContext
        reference = signal.metadata['sigmf_reference']
        start, stop = signal.metadata['sigmf_interval']
        with self.project.stage_records(before_commit=ExecutionContext().checkpoint) as staged:
            if reference_id is None:
                reference_id = staged.add(reference, title='Referencia SigMF · ' + reference['path_hint'],
                                          operation='Importar grabación')
            key = staged.add(signal, operation=f'Importar SigMF · muestras {start} a {stop - 1}',
                             parents=[reference_id])
        self.refresh_project()
        self.focus_result(key)
        self.statusBar().showMessage(f'{len(signal.values):,} muestras importadas. Elegí «Usar resultado en…» para analizarlas.')
        return key

    def analyze_sigmf_reference(self, key):
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from .sigmf_import_dialog import import_signal
        path, _ = QFileDialog.getOpenFileName(self, 'Ubicar grabación SigMF', '',
                                              'SigMF (*.sigmf *.sigmf-meta *.sigmf-data)')
        if path:
            try:
                signal = import_signal(self, path, reference=self.project.get(key))
                if signal is not None:
                    self.add_sigmf_interval(signal, key)
            except (ValueError, KeyError, OSError, MemoryError) as error:
                QMessageBox.warning(self, 'No se pudo importar', str(error))

    def _sync_navigation(self):
        if self.current_entry is not None:
            self.navigation_area = self.current_entry['area']
        self.navigation.select(self.navigation_area, catalog=self.stack.currentWidget() is self.pages.get(('browser',)))

    def build_workspace(self):
        self.workspace_dock=QDockWidget('Espacio de trabajo · resultados calculados',self);self.workspace_dock.setObjectName('workspaceDock')
        self.workspace_tree=QTreeWidget();self.workspace_tree.setHeaderLabels(['Nombre','Tipo','Operación']);self.workspace_tree.setRootIsDecorated(False);self.workspace_tree.setAlternatingRowColors(True);self.workspace_tree.itemDoubleClicked.connect(self.open_workspace_record)
        self.workspace_dock.visibilityChanged.connect(self._refresh_workspace_tree)
        self.channel_button=QPushButton('Gestor de señales…')
        self.channel_button.clicked.connect(self.open_channels)
        self.channel_button.hide()
        workspace=QWidget()
        box=QVBoxLayout(workspace)
        box.setContentsMargins(2,2,2,2)
        box.addWidget(self.channel_button,0,Qt.AlignmentFlag.AlignLeft)
        box.addWidget(self.workspace_tree)
        if self.studio_enabled:
            from .studio_tray import StudioTray
            self.tray = StudioTray(self, workspace)
            self.workspace_dock.setWidget(self.tray)
            self.attach_workspace = QPushButton('Acoplar abajo')
            self.attach_workspace.setToolTip('Volver a colocar el espacio de trabajo debajo del documento')
            self.attach_workspace.clicked.connect(self.dock_workspace)
            self.tray.setCornerWidget(self.attach_workspace)
            self.attach_workspace.hide()
            self.workspace_dock.topLevelChanged.connect(self.attach_workspace.setVisible)
        else:
            self.workspace_dock.setWidget(workspace)
        self.workspace_dock.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea,self.workspace_dock)
        self.workspace_dock.hide()

    def dock_workspace(self, visible=True):
        dock = self.workspace_dock
        bottom = Qt.DockWidgetArea.BottomDockWidgetArea
        if dock.isFloating():
            dock.setFloating(False)
        if self.dockWidgetArea(dock) != bottom:
            self.addDockWidget(bottom, dock)
        dock.setVisible(visible)
        if visible:
            self.resizeDocks([dock], [max(140, self.height() // 4)], Qt.Orientation.Vertical)

    def build_menus(self):
        from .tool_catalog import AREAS,ENTRIES
        file = self.menuBar().addMenu('Archivo')
        file.addAction(self.command_actions['import'])
        file.addAction(self.command_actions['channels'])
        self.populate_session_menu(file.addMenu('Sesiones'))
        results=self.menuBar().addMenu('Resultados');results.addAction(self.command_actions['compare'])
        results.addAction(self.command_actions['figures'])
        results.addAction(self.command_actions['channels'])
        from .workflow_desktop import open_workflow
        results.addAction(self.command_actions['workflow-builder'])
        results.addAction('Ejecutar flujo…',lambda:open_workflow(self))
        results.addAction('Guía y ejemplos de flujos',self.show_workflow_help)
        from .campaign_desktop import open_campaign
        results.addAction('Incorporar campaña…',lambda:open_campaign(self))
        from .command_palette import TOOL_COMMANDS
        tools=self.menuBar().addMenu('Herramientas')
        for key in TOOL_COMMANDS:
            tools.addAction(self.command_actions[key])
        tools.addSeparator()
        for area,title,_,_ in AREAS:
            menu=tools.addMenu(title);menu.addAction('Ver herramientas',lambda checked=False,value=area:self.show_area(value));menu.addSeparator()
            for entry in [e for e in ENTRIES if e['area']==area]:menu.addAction(entry['title'],lambda checked=False,value=entry:self.open_workflow(value))
        view = self.menuBar().addMenu('Vista')
        self.navigation_action = view.addAction('Herramientas')
        self.navigation_action.setCheckable(True)
        self.navigation_action.setChecked(True)
        self.navigation_action.toggled.connect(self.navigation.setVisible)
        view.addAction(self.workspace_dock.toggleViewAction())
        view.addAction('Acoplar espacio de trabajo abajo', lambda: self.dock_workspace())
        if self.studio_enabled:
            view.addAction(self.command_actions['inspector'])
            from .studio_layout import WorkspaceLayout
            self.layout_controller = WorkspaceLayout(self)
            self.layout_controller.install_menu(view.addMenu('Distribuciones'))
            from .desktop_settings import install_density_action
            install_density_action(self, view)
            self.navigation.install_compact_action(view)
        view.addSeparator()
        view.addAction('Concentrarse en el documento', self.focus_document, 'F11')
        view.addAction('Restablecer distribución', self.reset_layout)
        from .appearance import install_menu
        install_menu(self,view.addMenu('Tema'))
        from .desktop_settings import install_scale_menu
        install_scale_menu(self,view.addMenu('Escala de la interfaz'))
        help_menu=self.menuBar().addMenu('Ayuda');help_menu.addAction('Ayuda contextual',self.context_help,'F1');help_menu.addAction(self.command_actions['library']);help_menu.addAction('Funciones de las fórmulas…',self.show_function_help)
        help_menu.addAction('Interfaz de trabajo',self.show_interface_help);help_menu.addAction('Atajos de teclado…',lambda:self.desktop_keys.show_help())
        help_menu.addSeparator();help_menu.addAction(self.command_actions['updates']);help_menu.addAction('Acerca de SignalLab…',self.about)

    def about(self):
        from PySide6.QtWidgets import QMessageBox
        message=QMessageBox(self);message.setWindowTitle('Acerca de SignalLab')
        message.setIconPixmap(self.windowIcon().pixmap(64,64))
        message.setTextFormat(Qt.TextFormat.RichText)
        message.setText('<h2>SignalLab PC '+__version__+'</h2>')
        message.setInformativeText('Laboratorio de señales, sistemas y comunicaciones. Analizá señales, diseñá filtros y trabajá con datos de instrumentos.')
        message.setStandardButtons(QMessageBox.StandardButton.Ok);message.exec()

    def show_home(self):
        self.show_area(None)

    def _load_tool_keys(self, setting):
        from .tool_catalog import BY_KEY
        try:
            data = json.loads(self.settings.value(setting, '[]', type=str))
            return list(dict.fromkeys(tuple(key) for key in data if tuple(key) in BY_KEY))
        except (TypeError, ValueError):
            return []

    def _remember_tool(self, key, entry):
        from .tool_catalog import BY_KEY
        recent = [key, *(previous for previous in self.recent_tools if BY_KEY[previous] is not entry)][:4]
        if recent != self.recent_tools:
            self.recent_tools = recent
            self.settings.setValue('studio/recent-tools', json.dumps(recent))

    def toggle_favorite(self, checked):
        from .tool_catalog import normalized_key
        key = normalized_key(self.current_operation)
        if checked == (key in self.favorite_tools):
            return
        if checked:
            self.favorite_tools.append(key)
        else:
            self.favorite_tools.remove(key)
        self.settings.setValue('studio/favorite-tools', json.dumps(self.favorite_tools))
        self.refresh_favorite(key)
        self.statusBar().showMessage('Agregada a favoritos.' if checked else 'Retirada de favoritos.', 3000)

    def refresh_favorite(self, key):
        pinned = key in self.favorite_tools
        self.favorite_action.setChecked(pinned)
        self.favorite_action.setIcon(icon('star', C['amber'] if pinned else C['muted']))
        what = 'esta variante' if len(self.current_entry['variants']) > 1 else 'esta herramienta'
        label = f'Quitar {what} de favoritos' if pinned else f'Guardar {what} en favoritos'
        self.favorite_action.setAccessibleName(label)
        self.favorite_action.setToolTip(label)
        self.favorite_action.show()

    @document_transition
    def show_area(self,area,*,preserve_query=False):
        from .tool_browser import ToolBrowser
        from .tool_catalog import AREA_BY_ID
        key=('browser',)
        if key not in self.pages:
            self.pages[key]=ToolBrowser(self)
            self.stack.addWidget(self.pages[key])
        browser=self.pages[key]
        self._browser_location=area
        if browser.area != area or not preserve_query:
            browser.select_area(area)
        else:
            browser.refresh_shortcuts()
            browser.adapt_grid()
        self.variant_strip.hide()
        self.active_route=self.current_operation=self.current_entry=self.current_calculate=None
        self.category=AREA_BY_ID[area][1] if area else 'Inicio'
        self.activate_view(key,'Herramientas',browser)
        for control in (self.help,self.back,self.operation_menu,self.calculate_action):
            control.hide()
        self.navigation_area=area
        self._sync_navigation()
    def route_for_key(self,key):return ROUTES[key]
    def open_workflow(self,entry):
        key=self.variant_strip.memory.get(entry['key'],entry['key'])
        self.open_tool(ROUTES[key])

    def open_tool_search(self,key,settings=(),field=''):
        route=ROUTES[tuple(key)]
        self.open_tool(route)
        if settings:
            panel=self.pages[route].panel
            for name,index in settings:
                getattr(panel,name).setCurrentIndex(index)
        if field:
            self.reveal_search_field(self.pages[route], field)

    def reveal_search_field(self, page, field):
        from PySide6.QtWidgets import QDoubleSpinBox, QPlainTextEdit, QSpinBox
        from .guide_context import field_in_focus
        from .tool_search import match_words, tokens
        from .validation import reveal_field

        workspace = getattr(page, 'workspace', None)
        if workspace is not None:
            workspace.show_inputs()
        search = tokens(field)
        def openable(widget):
            while widget is not None and widget is not page:
                if widget.isHidden() and not hasattr(widget, '_open_advanced_options'):
                    return False
                widget = widget.parentWidget()
            return widget is page

        candidates = []
        for kind in (QLineEdit, QComboBox, QPlainTextEdit, QSpinBox, QDoubleSpinBox):
            for widget in page.findChildren(kind):
                if not widget.isEnabled() or not openable(widget):
                    continue
                label = tokens(field_in_focus(page, widget))
                if label and match_words(search, label):
                    candidates.append((label != search, len(label), widget))
        if candidates:
            chosen = min(candidates, key=lambda item: item[:2])[2]
            reveal_field(chosen)
            self.statusBar().showMessage(field)
        elif (sections := getattr(workspace, 'input_sections', None)) is not None:
            if sections.open_named_section(field) is not None:
                self.statusBar().showMessage(field)
    def operation_changed(self,item):
        from .tool_catalog import locate,AREA_BY_ID,normalized_key
        entry=locate(item)
        if entry is None:return
        from .workflow_choices import variant_title
        option=variant_title(entry,normalized_key(item))
        detail_label=f"{entry['title']} · {option}" if option else entry['title']
        view=self.views.get(getattr(self,'active_route',None))
        if view is not None and self.stack.currentWidget() is view:
            page=getattr(view,'active_page',view.widget())
            if locate(page.tool_item) is entry:
                index = self._document_index(self.active_route)
                if index >= 0:
                    if self.documents.tabText(index) != entry['title']:
                        self.documents.setTabText(index,entry['title'])
                    if self.documents.tabToolTip(index) != detail_label:
                        self.documents.setTabToolTip(index,detail_label)
        self.current_operation=tuple(item);self.variant_strip.set_entry(entry,item)
        self.current_entry=entry;self.title.setText(entry['title']);self.title.setToolTip(entry['summary']);self.category=AREA_BY_ID[entry['area']][1];self._sync_navigation();self.help.show()
        self.refresh_favorite(normalized_key(item))
        self.area_path.setText(self.category+'  ›');self.area_path.setAccessibleName('Ver herramientas de '+self.category);self.refresh_context_path()
        self.operation_menu.hide()
        self._refresh_primary_action();self.statusBar().showMessage(self.category+' / '+entry['title'])
        if self.studio_enabled:
            self.inspector.refresh()

    def refresh_context_path(self):
        tool_active = self.current_entry is not None and self.category not in ('Proyecto', 'Biblioteca', 'CAS')
        self.area_path.setVisible(tool_active and not self._studio_short)

    def _refresh_primary_action(self):
        page=self.pages.get(self.current_operation) if self.category not in ('Inicio','Proyecto','Biblioteca') else None
        candidates=[]
        if page is not None:
            candidates=calculation_buttons(page)
        visible=[button for button in candidates if button.isVisibleTo(page)]
        migrated=[button for button in candidates if button.property('commandBarAction')]
        button=next(iter(visible or migrated),None) if self.active_route is not None and self.category not in ('Proyecto','Biblioteca') else None
        self.current_calculate=button
        if self.calculate_action.isHidden() == (button is not None):
            self.calculate_action.setVisible(button is not None)
        if button is not None:
            state=getattr(page,'result_state',None) or getattr(getattr(page,'panel',None),'result_state',None)
            if state is not None:state.set_button(button)
            label = button.text()
            compact = self.width() < 850
            if not button.property('commandBarAction'):
                button.setProperty('commandBarAction', True)
            if not button.isHidden():
                button.hide()
            caption = label if len(label) <= (12 if compact else 27) else 'Calcular'
            if self.calculate_action.text() != caption:
                self.calculate_action.setText(caption)
            if self.calculate_action.accessibleName() != label:
                self.calculate_action.setAccessibleName(label)
                self.calculate_action.setToolTip(label + ' · Ctrl+Enter')
            if self.calculate_action.isEnabled() != button.isEnabled():
                self.calculate_action.setEnabled(button.isEnabled())
    def calculate_active(self):
        self._refresh_primary_action();button=self.current_calculate
        if button is not None and button.isEnabled():button.click();self._refresh_primary_action()

    def _document_index(self, key):
        return next((i for i in range(self.documents.count()) if self.documents.tabData(i) == key), -1)

    def _add_document_tab(self, key, title):
        index = self.documents.addTab(title)
        self.documents.setTabData(index, key)
        self.documents.setTabToolTip(index, title)
        slot = QWidget()
        spacing = QHBoxLayout(slot)
        spacing.setContentsMargins(4, 0, 7, 0)
        close = QToolButton(slot)
        close.setObjectName('documentClose')
        close.setIcon(icon('close'))
        close.setIconSize(QSize(14, 14))
        close.setFixedSize(22, 22)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setAccessibleName(f'Cerrar pestaña {title}')
        close.setToolTip('Cerrar pestaña')
        close.clicked.connect(lambda: self.documents.tabCloseRequested.emit(self._document_index(key)))
        spacing.addWidget(close)
        self.documents.setTabButton(index, QTabBar.ButtonPosition.RightSide, slot)
        return index

    def activate_view(self,key,title,page):
        browser=key==('browser',)
        self.documents.blockSignals(True)
        index = self._document_index(key)
        if index < 0:
            index = self._add_document_tab(key, title)
        self.documents.setCurrentIndex(index)
        self.documents.blockSignals(False)
        self.title.setText(title)
        if self.split is not None:
            self.split.activate(key, page)
        else:
            self.stack.setCurrentWidget(page)
        self.title.setToolTip('')
        self.heading.setVisible(not browser)
        self.area_path.hide()
        self.subtitle.hide()
        self.favorite_action.hide()
        self.studio_search_action.setVisible(True)
        self._refresh_document_tabs()
        workspace = self.desktop_keys.workspace()
        if workspace is not self._layout_workspace:
            if self._layout_workspace is not None:
                self._layout_workspace.expansionChanged.disconnect(self.refresh_result_layout_action)
            self._layout_workspace = workspace
            if workspace is not None:
                workspace.expansionChanged.connect(self.refresh_result_layout_action)
        self.refresh_result_layout_action()
        self.statusBar().showMessage(title)
        self.refresh_calculation_status()
        if self.studio_enabled:
            self.inspector.refresh()

    def refresh_result_layout_action(self, *_):
        workspace = self._layout_workspace
        expanded = workspace is not None and workspace.output_expanded
        self.result_layout.setVisible(workspace is not None)
        if workspace is not None:
            self.result_layout.setChecked(expanded)
            label = 'Restaurar paneles' if expanded else 'Ampliar resultado'
            self.result_layout.setText(label)
            self.result_layout.setAccessibleName(label)
            self.result_layout.setToolTip(label+' · Ctrl+Mayús+R')
            self.result_layout.setIcon(icon('restore' if expanded else 'expand'))
    def activate_document(self,index):
        key=self.documents.tabData(index)
        if not key:return
        if key[0]=='browser':
            self.show_area(self._browser_location, preserve_query=True)
        elif key==CAS_ROUTE:self.open_cas()
        elif key[0]=='home':self.show_home()
        elif key[0]=='menu':self.show_menu(key[1], browse=None)
        elif key[0]=='area':self.show_area(key[1])
        elif key in self.views:self.open_tool(key)
    def close_document(self,index):
        if not 0 <= index < self.documents.count():
            return
        if self.split is not None and self.documents.tabData(index) == self.split.pinned:
            self.split.clear()
        self.documents.blockSignals(True);self.documents.removeTab(index);self.documents.blockSignals(False)
        if self.documents.count():self.activate_document(self.documents.currentIndex())
        else:self.show_home()
        self.statusBar().showMessage('Documento cerrado. Sus datos se conservan durante esta sesión.')

    def _refresh_document_tabs(self):
        browser_only=self.documents.count()==1 and self.documents.tabData(0)==('browser',)
        visible=not browser_only and getattr(self,'_focus_panels',None) is None
        self.document_strip.setVisible(visible)
    @document_transition
    def open_tool(self,item):
        from .tool_catalog import BY_KEY,locate,normalized_key,AREA_BY_ID
        from .problem_document import document_route
        item=tuple(item);requested=item
        if item==CAS_ROUTE:self.open_cas();return
        if item[1]=='workspace':
            entry=BY_KEY[tuple(item[2])];doc_route=document_route(entry)
            document=self.pages.get(doc_route)
            item=(document.current_route if document is not None else None) or ROUTES[entry['key']]
        else:
            item=resolve_container(item)
        key=normalized_key(item);route=ROUTES[key];entry=locate(route)
        if entry is None:raise ValueError('La herramienta no tiene una ubicación pública: '+str(key))
        doc_route, document, view = self.prepare_tool(route, entry)
        page=self.pages[route]
        document.select_page(page);self.pages[requested]=page if requested[1]!='workspace' else document
        view.active_page=page;view.panel=getattr(page,'panel',None);view.context=getattr(page,'context',None)
        from .navigation import TRANSFORM_ALIASES
        if item[1:3] in TRANSFORM_ALIASES:page.panel.select_legacy(item[1:3])
        if item[1:3]==('systems',7):page.panel.fields['method'].setCurrentIndex(1)
        self.active_route=doc_route;self.category=AREA_BY_ID[entry['area']][1];self.activate_view(doc_route,entry['title'],view);self.back.hide();self.help.show()
        for source in self._active_project_inputs():
            source.refresh_recent()
        self.operation_changed(route)
        self._remember_tool(key, entry)

    def prepare_tool(self, route, entry):
        """Finish building a variant before inserting it in the document stack."""
        from .problem_document import ProblemDocument, document_route
        doc_route = document_route(entry)
        if doc_route not in self.pages:
            view = QScrollArea(self.stack)
            view.setProperty('desktopDocument', True)
            view.setWidgetResizable(True)
            view.setFrameShape(QFrame.Shape.NoFrame)
            document = ProblemDocument(entry, view.viewport())
            view.setWidget(document)
            self.pages[doc_route] = document
            self.views[doc_route] = view
        document, view = self.pages[doc_route], self.views[doc_route]
        if route not in self.pages:
            self.pages[route] = ToolPage(self, route, parent=document.stack)
        page = self.pages[route]
        if not getattr(page, '_desktop_configured', False):
            from .guide_context import install_contextual_tooltips
            from .operation_guides import bind_operation_help
            from .tool_workspace import install as install_workspace
            if install_workspace(page) is not None:
                view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
                view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self._configure_readable_layouts(page, view)
            bind_operation_help(route[1:3], page)
            install_contextual_tooltips(route,page)
            page._desktop_configured = True
        document.add_page(page)
        if self.stack.indexOf(view) < 0 and (self.split is None or self.split.pinned != doc_route):
            self.stack.addWidget(view)
        return doc_route, document, view
    def ensure_cas(self):
        from .cas_panel import CasWorksheet
        if CAS_ROUTE not in self.pages:
            page=CasWorksheet(self);self.pages[CAS_ROUTE]=page;self._add_auxiliary_view(CAS_ROUTE,page,scroll=False)
            self._configure_readable_layouts(page, self.views[CAS_ROUTE])
        return self.pages[CAS_ROUTE]

    @document_transition
    def open_cas(self,*_):
        page=self.ensure_cas();self.active_route=CAS_ROUTE;self.current_operation=CAS_ROUTE;self.current_entry=None;self.category='CAS';self.navigation_area=None
        self.variant_strip.hide();self.operation_menu.hide();self.back.hide();self.help.show();self.activate_view(CAS_ROUTE,'Calculadora CAS',self.views[CAS_ROUTE])
        self._sync_navigation();self._refresh_primary_action();page.input.setFocus()

    def open_station(self,index):self.open_tool(ROUTES[STATIONS[index][3][0]])
    def open_flow_builder(self):
        from .workflow_desktop import open_workflow_builder

        open_workflow_builder(self)
    def _add_auxiliary_view(self,key,page,*,scroll=True):
        view = page
        if scroll:
            view=QScrollArea(self.stack);view.setProperty('desktopDocument',True);view.setWidgetResizable(True);view.setFrameShape(QFrame.Shape.NoFrame);view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);view.setWidget(page);view.active_page=page
        view.setProperty('auxiliaryDocument',True);self.views[key]=view;self.stack.addWidget(view)
    def prepare_menu(self, category):
        key=('menu',category)
        if key not in self.pages:
            if category=='Proyecto':
                page=self.build_project_page();self._add_auxiliary_view(key,page)
            else:
                from .workflow_desktop import open_example_workflow
                page=TheoryPanel(self.open_tool,self.open_library_example,lambda study:open_example_workflow(self,study))
                self._add_auxiliary_view(key,page,scroll=False)
            self.pages[key]=page;self._configure_readable_layouts(page, self.views[key])
        return key

    @document_transition
    def show_menu(self,category, *, browse=True):
        if category not in ('Proyecto','Biblioteca'):self.show_home();return
        key = self.prepare_menu(category)
        if category == 'Proyecto' and self._project_catalog_dirty:
            self.pages[key].refresh()
            self._project_catalog_dirty = False
        if category=='Biblioteca' and browse is not None:self.pages[key].set_return_route(None)
        self.variant_strip.hide();self.current_calculate=None;self.operation_menu.hide();self.calculate_action.hide()
        self.category=category;self.activate_view(key,'Resultados' if category=='Proyecto' else 'Biblioteca',self.views[key]);self.help.hide();self.back.hide()
        self.navigation.select(None, activity='results' if category == 'Proyecto' else 'library')
        if category=='Biblioteca' and browse:
            library=self.pages[key];library.topic_toggle.setChecked(True);library.search.setFocus()
    def open_library_example(self,example):
        from .library_actions import apply_example
        from .workspaces import ROUTES
        from PySide6.QtWidgets import QMessageBox

        route = ROUTES[tuple(example['tool'])]
        if self.has_tool_draft(route):
            result = QMessageBox.question(
                self, 'Cargar datos del ejemplo',
                'La herramienta ya está abierta. ¿Querés reemplazar sus datos de entrada con los del ejemplo?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if result != QMessageBox.StandardButton.Yes:
                return
        apply_example(self,example)

    def has_tool_draft(self, route):
        return route in self.pages
    def show_function_help(self, article=None, *, formula=None):
        origin = self.current_operation if self.category not in ('Inicio','Proyecto','Biblioteca') else None
        self.show_menu('Biblioteca', browse=False)
        library = self.pages['menu','Biblioteca']
        library.set_return_route(origin)
        if isinstance(article, str):library.select_article(article, kind=3)
        else:library.select_functions()
        if formula is not None:
            library.open_chapter('form:'+formula)
    def show_interface_help(self):
        from .desktop_help import ARTICLE_ID
        self.show_menu('Biblioteca', browse=False);self.pages['menu','Biblioteca'].select_article(ARTICLE_ID)
    def show_workflow_help(self, block=None, *, from_builder=False, field=None, receiver=False):
        from .workflow_examples import HELP_ARTICLE
        from .workflow_help import article_id, guides
        self.show_menu('Biblioteca', browse=False)
        library = self.pages['menu','Biblioteca']
        if receiver:
            from .guide_context import GuideContext
            from .operation_guides import operation_guides

            guide, = operation_guides()['sdr_capture', 0]
            context = GuideContext(guide.title, guide.summary, guide.diagram, guide)
            library.select_tool(ROUTES['sdr_capture', 0], context=context, focused_field=field or '')
        else:
            library.select_article(article_id(block) if block in guides() else HELP_ARTICLE)
            if field:
                library.open_chapter('workflow-field:'+field)
        if from_builder:
            from .workflow_desktop import open_workflow_builder
            library.set_return_workflow(lambda:open_workflow_builder(self))
    def context_help(self):
        if self.split is not None:
            self.split.activate_focused()
        focus = QApplication.focusWidget()
        page = self.pages.get(self.current_operation)
        if self.studio_enabled and self.current_entry and page and focus and page.isAncestorOf(focus):
            self.inspector.show()
            self.inspector.raise_()
            self.inspector.refresh()
            if self.inspector.field:
                return
        self.open_help()

    def open_help(self):
        if self.category == 'Proyecto':self.show_workflow_help()
        elif self.current_operation and self.category not in ('Inicio','Biblioteca'):self.show_tool_help(self.current_operation)
        else:self.show_menu('Biblioteca')
    def show_tool_help(self,item, *, field=None):
        from .guide_context import configured_guide, field_in_focus
        page=self.pages.get(tuple(item))
        focus=QApplication.focusWidget()
        context=configured_guide(item,page,focus)
        if field is None:
            field=field_in_focus(page,focus,context.operation if context is not None else None)
        self.show_menu('Biblioteca', browse=False)
        self.pages['menu','Biblioteca'].select_tool(item,context=context,focused_field=field)
    def focus_tool_search(self,query=''):
        from .command_palette import open_search
        open_search(self,query if isinstance(query,str) else '')

    def focus_document(self):
        previous = getattr(self, '_focus_panels', None)
        if previous is None:
            self._focus_panels = (self.navigation_action.isChecked(), self.workspace_dock.isVisible(),
                                  self.studio_enabled and self.inspector.isVisible())
            self.navigation_action.setChecked(False)
            self.workspace_dock.hide()
            if self.studio_enabled:
                self.inspector.hide()
                self.studio_toolbar.hide()
                self.menuBar().hide()
        else:
            self._focus_panels = None
            self.navigation_action.setChecked(previous[0])
            self.workspace_dock.setVisible(previous[1])
            if self.studio_enabled:
                self.inspector.setVisible(previous[2])
                self.studio_toolbar.show()
                self.menuBar().setVisible(self.width() >= 825 and self.height() >= 580)
        self._refresh_document_tabs()

    def reset_layout(self):
        self._focus_panels = None
        self.navigation_action.setChecked(True)
        self.dock_workspace(visible=False)
        if self.studio_enabled:
            self.inspector.hide()
            self.studio_toolbar.show()
            self.menuBar().setVisible(self.width() >= 825 and self.height() >= 580)
        self._refresh_document_tabs()

    def _active_project_inputs(self):
        from .toolbox import LocalInput
        view = self.stack.currentWidget()
        page = getattr(view, 'active_page', view)
        if not isinstance(page, ToolPage):
            return ()
        return (field for field in page.findChildren(LocalInput) if field.entry_modes.view == 3)

    def refresh_project(self, *, changed_record=None):
        manager=getattr(self,'channels_dialog',None)
        if manager is not None:
            if manager.project is not self.project:
                manager.close()
            elif manager.isVisible():
                manager.refresh()
        catalog = self.views.get(('menu', 'Proyecto'))
        visible = catalog is not None and self.stack.currentWidget() is catalog
        inputs = dict.fromkeys(self._active_project_inputs())
        if changed_record is not None:
            from .toolbox import LocalInput
            for field in self.findChildren(LocalInput):
                if field.loaded_reference_id == changed_record:
                    inputs[field] = None
        super().refresh_project(inputs=inputs, refresh_catalog=visible)
        self._project_catalog_dirty = not visible
        self._workspace_tree_dirty = True
        if hasattr(self, 'workspace_dock') and self.workspace_dock.isVisible():
            self._refresh_workspace_tree(True)
        if hasattr(self,'project_status'):
            count = self.project.active_count()
            self.project_status.setText('1 resultado' if count == 1 else f'{count} resultados')

    def _refresh_workspace_tree(self, visible):
        if not visible or not self._workspace_tree_dirty:
            return
        self.workspace_tree.clear()
        groups = {}
        for record in reversed(self.project.headers(include_archived=False)):
            kind = record['kind']
            label = {'signal': 'Señal', 'system': 'Sistema', 'state_space': 'Estados',
                     'calculation': 'Cálculo'}.get(kind, kind)
            node = QTreeWidgetItem([record['title'], label, operation_label(record['operation'])])
            node.setData(0, Qt.ItemDataRole.UserRole, record['id'])
            if not self.studio_enabled:
                self.workspace_tree.addTopLevelItem(node)
                continue
            group = {'signal': 'Señales y registros', 'system': 'Sistemas',
                     'state_space': 'Sistemas'}.get(kind, 'Resultados')
            if record['operation'].startswith(('Entrada:', 'Modelo de entrada:')):
                group = 'Datos de entrada'
            elif kind == 'calculation' and 'flujo' in record['operation'].casefold():
                group = 'Flujos'
            elif kind == 'calculation' and 'experimento' in record['title'].casefold():
                group = 'Experimentos'
            if group not in groups:
                groups[group] = QTreeWidgetItem([group])
                self.workspace_tree.addTopLevelItem(groups[group])
                groups[group].setExpanded(True)
            groups[group].addChild(node)
        self.workspace_tree.setRootIsDecorated(self.studio_enabled)
        self.workspace_tree.resizeColumnToContents(0)
        self.channel_button.setVisible(len(self.project.channel_headers())>1)
        self._workspace_tree_dirty = False

    def open_channels(self):
        from .channel_manager import ChannelManager
        manager=getattr(self,'channels_dialog',None)
        if manager is None or manager.project is not self.project:
            if manager is not None:
                manager.close()
            self.channels_dialog=manager=ChannelManager(self)
        manager.refresh()
        manager.show()
        manager.raise_()
        manager.activateWindow()
        return manager
    def refresh_calculation_status(self):
        if not hasattr(self, 'calculation_status'):
            return
        page = self.desktop_keys.active_page()
        elapsed = getattr(page, '_last_calculation_elapsed', None)
        if elapsed is None:
            self.calculation_status.clear()
            self.calculation_status.hide()
        else:
            from .calculation_time import elapsed_label
            self.calculation_status.setText(elapsed_label(elapsed))
            self.calculation_status.show()

    def set_calculation_elapsed(self, page, elapsed):
        if page is not None:
            page._last_calculation_elapsed = elapsed
        self.refresh_calculation_status()
        if self.studio_enabled and self.inspector.isVisible():
            self.inspector.refresh_result(self.desktop_keys.active_page())

    def open_workspace_record(self,node,column=0):
        key = node.data(0,Qt.ItemDataRole.UserRole)
        if key:
            self.focus_result(key)
    def focus_result(self,key):
        self.show_menu('Proyecto')
        if not self.pages['menu','Proyecto'].focus_record(key):
            self.statusBar().showMessage('Este resultado ya no está en la sesión.')

    def capture_handoff(self):
        from .input_handoff import HandoffOrigin
        document=self.documents.tabData(self.documents.currentIndex())
        if not document:return None
        space=self.desktop_keys.workspace()
        result=space is not None and (not space.compact or space.tabs.currentWidget() is space.results)
        key=None
        if document==('menu','Proyecto'):
            row=self.project_list.currentRow()
            if 0<=row<len(self.visible_records):key=self.visible_records[row]['id']
        route=self.current_operation if document==CAS_ROUTE or len(document)>1 and document[1]=='workspace' else None
        return HandoffOrigin(document,route,key,self.title.text(),result)

    def return_to_handoff(self,origin):
        if origin.record is not None:
            self.focus_result(origin.record)
        elif origin.route is not None:
            self.open_tool(origin.route)
            space=self.desktop_keys.workspace()
            if origin.result and space is not None:space.show_results()
        elif origin.document[0]=='menu':
            self.show_menu(origin.document[1],browse=None)
        else:
            self.show_area(self._browser_location,preserve_query=True)

    def finish_handoff(self,origin,summary,key=None,field=None,*,worksheet=None):
        from .input_handoff import InputHandoff
        space=worksheet or self.desktop_keys.workspace()
        if space is None:return
        current=(CAS_ROUTE,CAS_ROUTE) if worksheet is not None else (self.documents.tabData(self.documents.currentIndex()),self.current_operation)
        back=None
        if origin is not None and current!=(origin.document,origin.route):
            back=lambda:self.return_to_handoff(origin)
        show_record=(lambda:self.focus_result(key)) if key is not None else None
        space.show_handoff(InputHandoff(summary,origin.title if origin else '',back,show_record))
        if worksheet is None:
            if field is not None and space.results.isAncestorOf(field):
                space.show_results()
                self.desktop_keys.reveal(field)
            else:
                space.show_inputs()
            if field is not None and space.inputs.isAncestorOf(field):
                self.desktop_keys.reveal(field.focusProxy() or field)
        self.statusBar().showMessage(summary)

    def show_record(self,index):
        before=self.stack.currentWidget()
        super().show_record(index)
        if self.stack.currentWidget() is not before:
            self.subtitle.show()
    def _run_operation(self,message,function,on_success,*,on_start=None):
        from time import perf_counter
        from .result_journal import ResultJournal
        journal=ResultJournal(self,message)
        from .calculation_notes import capture
        def calculate():
            started = perf_counter()
            with capture() as records:result=function()
            journal.elapsed = perf_counter() - started
            journal.calculation_notes=list(records.values())
            return result
        page=journal.page if getattr(self,'_figure_route',None) else self.desktop_keys.active_page()
        workspace=getattr(page,'workspace',None)
        if workspace is not None and not self._workers:
            workspace.clear_input_issue()
        def accepted(result):
            journal.accept(result,on_success)
            if workspace is not None:
                if journal.prefer_report:
                    from .result_presentation import show_primary_report
                    show_primary_report(workspace.results,journal.updated_reports)
                workspace.show_results()
            self.set_calculation_elapsed(page, journal.elapsed)
        return super()._run_operation(message,calculate,accepted,input_context=workspace is not None,on_start=on_start)

    def present_input_failure(self, worker, message):
        page = self.pages.get(worker.origin)
        workspace = getattr(page, 'workspace', None)
        if workspace is None:
            return False
        current = self.desktop_keys.active_page() is page
        workspace.show_input_issue(message, reveal=current)
        if current:
            self.statusBar().showMessage('Revisá los datos del cálculo.')
        return True

    def _run_view_operation(self,message,function,on_success,*,progress_label=None,on_start=None):
        """Build a view cache from already registered data, without duplicating it."""
        def accept(result):
            self._last_calculation_notes=[];on_success(result)
        return super()._run_operation(message,function,accept,progress_label=progress_label,on_start=on_start)
    def send_system(self,value,key,item):
        origin=self.capture_handoff()
        target=self._load_system(value,key,item)
        if target is not None:
            self.finish_handoff(origin,'Sistema cargado · '+str(value.name),key)
        elif origin is not None:
            self.return_to_handoff(origin)

    def _load_system(self,value,key,item):
        from .navigation import FILTER_KEYS,TRANSFORM_ALIASES
        if item[1:3] in FILTER_KEYS or item[1:3] in TRANSFORM_ALIASES:
            self.open_tool(item);panel=self.stack.currentWidget().panel
            if hasattr(panel,'set_system'):panel.set_system(value,key)
            else:
                page=self.pages[item]
                if hasattr(page,'pole_editor'):
                    panel.load_root_design(value,key)
                    page.pole_editor.redraw(preserve=False)
                    callback=getattr(page.context,'on_system_loaded',None)
                    if callback:callback(value)
                    if hasattr(page,'result_state'):page.result_state.accept(page.result_state.snapshot())
                else:
                    if hasattr(page,'context'):page.context.parents=[key] if key else [];page.context.system_id=key
                    panel._accept_system(value)
            return panel
        return super().send_system(value,key,item)
    def open_root_analysis(self,system,key=None):
        route=ROUTES['system_analysis',0];self.open_tool(route);self.pages[route].panel.inspect_system_roots(system,key)
    def send_signal(self,value,key,item):
        origin=self.capture_handoff()
        field=self._load_signal(value,key,item)
        if field is None:
            if origin is not None:self.return_to_handoff(origin)
            return
        label=field.title() if hasattr(field,'title') and callable(field.title) else None
        source_key=getattr(field,'loaded_reference_id',None) or key
        self.finish_handoff(origin,'Entrada cargada'+(f' en {label}' if label else '')+' · '+str(value.name),source_key,field)

    def send_model(self,value,key,item):
        origin=self.capture_handoff()
        if super().send_model(value,key,item) is not None:
            self.finish_handoff(origin,'Modelo de estados cargado · '+str(value.name),key)

    def _load_signal(self,value,key,item):
        if item[1:3]==('converter',0):
            self.open_tool(item)
            return self.pages[tuple(item)].panel.receive_signal(self.project.get(key) if key else value,key)
        if item[1:3] in (('communications','pulse'),('communications','awgn'),
                          ('communications','multipath'),('communications','fading'),('communications','carrier'),
                          ('communications','impairments'),('communications','interference'),
                          ('communications','propagation'),('communications','channel_pipeline'),
                          ('communications','receive'),('communications','decide')):
            self.open_tool(item);panel=self.pages[tuple(item)].panel
            return panel.receive_signal(self.project.get(key) if key else value,key)
        if item[1:3]==('state_space','simulation'):
            self.open_tool(item);panel=self.pages[tuple(item)].panel;panel.domain.setCurrentIndex(1 if value.domain=='discrete' else 0)
            index=max(0,panel.inputs.channel.currentIndex())
            if panel.inputs.count<1:self.statusBar().showMessage('Definí las entradas del modelo en B y D antes de cargar la señal.');return
            field=panel.inputs.field(index);field.set_source(self.project.get(key) if key else value,key)
            return field
        if item[1]=='fir_window':
            self.open_tool(item)
            return self.pages[tuple(item)].panel.receive_definition(self.project.get(key) if key else value,key)
        if item[1]=='signal_editor':
            self.open_tool(item)
            return self.pages[tuple(item)].panel.receive(value,key)
        if item[1]=='basic' and item[2] in ('generate','measures'):
            self.open_tool(item)
            page=self.pages[tuple(item)]
            selector=page.panel.domain if item[2]=='measures' else page.source_domain
            selector.setCurrentIndex(0 if value.domain=='discrete' else 1)
        if item[1]=='dsp_extensions' and item[2] in ('hilbert','stft'):
            self.open_tool(item);panel=self.pages[tuple(item)].panel;panel.domain.setCurrentIndex(0 if value.domain=='discrete' else 1)
        if item[1:3]==('fourier',6):
            self.open_tool(item);return self.pages[tuple(item)].panel.receive(value,key)
        return super().send_signal(value,key,item)
    def save_project(self):
        return self.sessions.save_dialog()

    def show_project(self):
        from PySide6.QtWidgets import QMenu
        menu = QMenu('Proyecto', self)
        menu.aboutToHide.connect(menu.deleteLater)
        self.project_menu = menu
        state = 'Cambios sin guardar' if self.session_has_changes() else 'Sin cambios pendientes'
        menu.addAction(f'{state} · {self.project.active_count()} resultados').setEnabled(False)
        menu.addSeparator()
        self.populate_session_menu(menu)
        menu.addSeparator()
        menu.addAction(self.command_actions['import'])
        menu.addAction(self.command_actions['channels'])
        menu.addAction(self.command_actions['workflow-builder'])
        menu.addAction(self.command_actions['results'])
        button = self.navigation.buttons.get('project', (self,))[0]
        menu.popup(button.mapToGlobal(button.rect().topRight()))

    def populate_session_menu(self, menu):
        if self.studio_enabled:
            from .studio_shell import recent_sessions
            menu.addAction(self.command_actions['new-session'])
            menu.addMenu(recent_sessions(self, menu))
        menu.addAction(self.command_actions['save'])
        menu.addAction(self.command_actions['open'])
        menu.addAction('Incorporar resultados…', self.import_project)
        menu.addAction(self.command_actions['recover'])

    def session_has_changes(self):
        return self.sessions.changed()

    def closeEvent(self,event):
        builder = getattr(self, '_workflow_builder', None)
        updates = getattr(self, 'updates', None)
        installing = updates is not None and updates.install_pending
        if installing and self._workers:
            updates._close_when_idle()
            event.ignore();return
        if not installing and builder is not None and not builder.confirm_replace():
            event.ignore();return
        if not self.sessions.prepare_close():
            event.ignore();return
        if updates is not None and not updates.prepare_close():
            event.ignore();return
        if installing:
            event.setAccepted(updates.launch_install())
        else:
            super().closeEvent(event)
        if event.isAccepted():
            if builder is not None:
                builder.discard()
            self.sessions.finish(warn_on_error=not installing)
            self.settings.setValue('geometry',self.saveGeometry())
            if self.studio_enabled:
                if getattr(self, '_focus_panels', None) is not None:
                    self.focus_document()
                self.layout_controller.save()
            else:
                self.settings.setValue('studio/panels',self.saveState())
            if installing:
                self.settings.sync()
                # An auxiliary window must not keep the process alive while
                # the verified installer waits for this PID to exit.
                QTimer.singleShot(0,QApplication.instance(),QCoreApplication.exit)
    def _configure_readable_layouts(self, page=None, view=None):
        """Prepare one document when its workspace is created."""
        from PySide6.QtWidgets import QAbstractSpinBox,QFormLayout,QScrollArea,QSizePolicy,QTabWidget
        from .desktop_metrics import CONTROL_HEIGHT, configure_parameter_form
        from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
        from .plot_view import install_enlarge
        from .tool_guide import ToolGuide
        if view is None:
            view = self.stack.currentWidget()
        if page is None:
            page = getattr(view, 'active_page', view)
        if page is None:
            return
        document_widgets = page.findChildren

        for toolbar in document_widgets(NavigationToolbar2QT):install_enlarge(toolbar,defer_empty=True)
        for guide in document_widgets(ToolGuide):guide.hide()
        for field in document_widgets(QLineEdit)+document_widgets(QComboBox)+document_widgets(QAbstractSpinBox):
            if isinstance(field.parentWidget(), QAbstractSpinBox):
                continue
            requested = field.minimumHeight() if field.minimumHeight() > 34 else 0
            field.setMinimumHeight(max(requested,CONTROL_HEIGHT,field.fontMetrics().height()+10));field.setMinimumWidth(0);field.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
            if isinstance(field,QComboBox):
                if field.property('fitComboText'):
                    field.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
                else:
                    field.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);field.setMinimumContentsLength(16)
                ancestor=field.parentWidget()
                while ancestor is not None and ancestor.objectName()!='inputSurface':ancestor=ancestor.parentWidget()
                if ancestor is not None:
                    field.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        for form in document_widgets(QFormLayout):
            configure_parameter_form(form)
        for tabs in document_widgets(QTabWidget):
            bar=tabs.tabBar();bar.setUsesScrollButtons(True);bar.setElideMode(Qt.TextElideMode.ElideRight)
            for index in range(tabs.count()):
                if not tabs.tabToolTip(index):tabs.setTabToolTip(index,tabs.tabText(index))
            from .result_selector import install as install_result_selector
            install_result_selector(tabs)
        for label in document_widgets(QLabel):
            if not label.property('parameterLabel') and label.objectName() not in {'brand','pageTitle','resultEmpty'}:
                vertical = QSizePolicy.Policy.Preferred if label.wordWrap() else QSizePolicy.Policy.Fixed
                label.setWordWrap(True)
                label.setSizePolicy(label.sizePolicy().horizontalPolicy(),vertical)
        for scroll in document_widgets(QScrollArea):scroll.setWidgetResizable(True)
        from .wallpaper import refresh
        refresh(self, content=page)
        workspace = getattr(page, 'workspace', None)
        if workspace is not None:
            from .result_action_dock import install as install_action_dock
            install_action_dock(workspace.results)
            workspace.schedule_width()
        elif view is not None and not view.property('auxiliaryDocument'):
            from .responsive_tools import install_tool_columns
            install_tool_columns(view)
