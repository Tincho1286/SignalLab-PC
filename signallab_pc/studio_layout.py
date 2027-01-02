"""Desktop layout preferences are independent of projects, signals and session drafts."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtWidgets import QApplication


VERSION = 1
LAYOUT_KEY = 'studio/workspace_layout'
CUSTOM_KEY = 'studio/custom_layout'


class WorkspaceLayout:
    def __init__(self, window):
        self.window = window
        self.previous = None
        self.warning = ''
        self.pending_split = None

    def snapshot(self):
        window = self.window
        return {'version': VERSION, 'panels': window.saveState(VERSION),
                'navigation': window.navigation_action.isChecked(), 'split': window.split.snapshot()}

    def restore(self, state, *, startup=False):
        window = self.window
        if not isinstance(state, dict) or state.get('version') != VERSION:
            return False
        panels = state.get('panels')
        if not isinstance(panels, QByteArray) or not window.restoreState(panels, VERSION):
            return False
        window.navigation_action.setChecked(state.get('navigation') is not False)
        self.pending_split = state.get('split') if startup else None
        if not startup and not window.split.restore(state.get('split')):
            self.warning = 'La vista dividida requiere dos documentos abiertos. Se recuperaron los demás paneles.'
        screens = [screen.availableGeometry() for screen in QApplication.screens()]
        workspace = window.workspace_dock
        if not workspace.isFloating() and window.dockWidgetArea(workspace) != Qt.DockWidgetArea.BottomDockWidgetArea:
            window.dock_workspace(visible=not workspace.isHidden())
        for dock, side in ((window.inspector, Qt.DockWidgetArea.RightDockWidgetArea),
                           (window.workspace_dock, Qt.DockWidgetArea.BottomDockWidgetArea)):
            if dock.isFloating() and not any(screen.intersects(dock.frameGeometry()) for screen in screens):
                dock.setFloating(False)
                window.addDockWidget(side, dock)
                self.warning = 'Se recuperó un panel que estaba fuera de las pantallas disponibles.'
        return True

    def load(self):
        settings = self.window.settings
        if settings.contains(LAYOUT_KEY):
            if not self.restore(settings.value(LAYOUT_KEY), startup=True):
                self.window.reset_layout()
                self.warning = 'Se recuperó la distribución predeterminada porque la guardada era incompatible.'
        elif settings.contains('studio/panels'):
            legacy = settings.value('studio/panels')
            if isinstance(legacy, QByteArray):
                self.window.restoreState(legacy)

    def save(self):
        self.window.settings.setValue(LAYOUT_KEY, self.snapshot())

    def restore_session_split(self):
        state = self.pending_split
        self.pending_split = None
        if state is not None and not self.window.split.restore(state):
            return 'La distribución anterior incluye un documento que no está abierto en esta sesión.'
        return ''

    def install_menu(self, menu):
        for title, name in (('Cálculo y teoría', 'calculation'), ('Análisis', 'analysis'),
                            ('Flujos', 'flows'), ('Instrumentación', 'instruments')):
            menu.addAction(title, lambda checked=False, key=name: self.apply(key))
        menu.addSeparator()
        menu.addAction('Guardar distribución personal', self.save_custom)
        menu.addAction('Recuperar distribución personal', self.restore_custom)
        self.undo_action = menu.addAction('Deshacer cambio de distribución', self.undo)
        self.undo_action.setEnabled(False)

    def remember(self):
        self.previous = self.snapshot()
        self.undo_action.setEnabled(True)

    def apply(self, name):
        window = self.window
        if getattr(window, '_focus_panels', None) is not None:
            window.focus_document()
        self.remember()
        window.navigation_action.setChecked(name != 'analysis')
        window.inspector.setVisible(name in ('calculation', 'flows'))
        window.workspace_dock.setVisible(name in ('analysis', 'instruments'))
        if name in ('analysis', 'instruments'):
            window.tray.setCurrentWidget(window.tray.records)
        if name == 'flows':
            window.open_flow_builder()
        elif name == 'instruments':
            window.show_area('experimental')
        window.statusBar().showMessage('Distribución aplicada. Podés volver a la anterior desde Vista.')

    def save_custom(self):
        self.window.settings.setValue(CUSTOM_KEY, self.snapshot())
        self.window.statusBar().showMessage('Distribución personal guardada.')

    def restore_custom(self):
        self.remember()
        if not self.restore(self.window.settings.value(CUSTOM_KEY)):
            self.restore(self.previous)
            self.window.statusBar().showMessage('No hay una distribución personal compatible.')

    def undo(self):
        if self.previous is not None:
            self.restore(self.previous)
            self.previous = None
            self.undo_action.setEnabled(False)
