"""Desktop commands and search across the catalog."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QToolButton, QToolBar, QMenu, QSizePolicy
from PySide6.QtGui import QAction
from .design import icon


def register_commands(window):
    """Share the same actions between menus, the launcher and the start page."""
    from .command_palette import commands
    from .result_comparison import open_comparison
    from .plot_actions import choose_document_plots

    callbacks = {
        'home': window.show_home, 'cas': window.open_cas,
        'project': window.show_project,
        'antenna': lambda: open_lab(window, 'antenna'),
        'rf-usb': lambda: open_lab(window, 'rf-usb'),
        'sdr-tx': lambda: open_lab(window, 'sdr-tx'),
        'results': lambda: window.show_menu('Proyecto'),
        'compare': lambda: open_comparison(window),
        'channels': window.open_channels,
        'figures': lambda: choose_document_plots(window),
        'workflow-builder': window.open_flow_builder,
        'library': lambda: window.show_menu('Biblioteca'),
        'new-session': lambda: window.sessions.new_session(),
        'open': lambda: window.sessions.open_dialog(), 'save': window.save_project,
        'import': window.import_signal_file, 'recover': lambda: window.sessions.offer_recovery(),
        'updates': lambda: window.updates.show(),
    }
    window.command_actions = {}
    for choice in commands():
        key = choice.target[1]
        if key == 'inspector':
            if not window.studio_enabled:
                continue
            action = window.inspector.toggleViewAction()
        else:
            # The menu marks actions that request another choice before proceeding.
            opens_dialog = key in {'open', 'save', 'recover', 'import', 'compare', 'workflow-builder', 'channels', 'figures'}
            action = QAction(choice.title + '…' if opens_dialog else choice.title, window)
            action.triggered.connect(callbacks[key])
        action.setObjectName('command.' + key)
        action.setIcon(icon(choice.symbol, choice.color))
        action.setToolTip(choice.detail)
        window.command_actions[key] = action
    window.command_actions['cas'].setShortcut('Ctrl+Shift+C')


def open_lab(window, key):
    """Keep a single live window per instrument and preserve its draft."""
    if not hasattr(window, 'labs'):
        window.labs = {}
    if key not in window.labs:
        if key == 'antenna':
            from .antenna_dialog import AntennaDialog
            window.labs[key] = AntennaDialog(window)
        elif key == 'rf-usb':
            from .rf_usb_dialog import RfUsbDialog
            window.labs[key] = RfUsbDialog(window)
        elif key == 'sdr-tx':
            from .sdr_tx import TxWindow
            window.labs[key] = TxWindow(window)
    lab = window.labs[key]
    lab.showNormal()
    lab.raise_()
    lab.activateWindow()
    return lab


def recent_sessions(window, parent):
    from pathlib import Path

    menu = QMenu('Sesiones recientes', parent)
    menu.setToolTipsVisible(True)

    def populate():
        menu.clear()
        paths = window.sessions.recent_paths()
        for path in paths:
            action = menu.addAction(Path(path).name.replace('&', '&&'))
            action.setToolTip(path)
            action.triggered.connect(lambda checked=False, target=path: window.sessions.open_path(target))
        if paths:
            menu.addSeparator()
            menu.addAction('Limpiar la lista', lambda: window.settings.remove('studio/recent-sessions'))
        else:
            menu.addAction('Todavía no hay sesiones recientes').setEnabled(False)

    menu.aboutToShow.connect(populate)
    return menu


def install_toolbar(window):
    bar = QToolBar('Navegación', window)
    bar.setObjectName('studioToolbar')
    bar.setMovable(False)
    bar.setFloatable(False)
    bar.setIconSize(QSize(18, 18))
    window.addToolBar(bar)
    window.studio_toolbar = bar

    menu = QMenu(window)
    for action in window.menuBar().actions():
        menu.addAction(action)
    application = QToolButton()
    application.setObjectName('applicationMenu')
    application.setIcon(icon('menu'))
    application.setMenu(menu)
    application.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    application.setAccessibleName('Menú de la aplicación')
    application.setToolTip('Archivo, herramientas, vista y ayuda')
    window.studio_menu_action = bar.addWidget(application)
    brand = QWidget()
    brand_row = QHBoxLayout(brand)
    brand_row.setContentsMargins(4, 0, 5, 0)
    mark = QLabel()
    mark.setPixmap(window.windowIcon().pixmap(24, 24))
    brand_row.addWidget(mark)
    window.studio_brand_name = QLabel('SignalLab')
    window.studio_brand_name.setObjectName('studioBrand')
    brand_row.addWidget(window.studio_brand_name)
    bar.addWidget(brand)

    def action(title, symbol, callback, role='chromeAction'):
        button = QToolButton()
        button.setObjectName(role)
        button.setText(title)
        button.setAccessibleName(title)
        button.setToolTip(title)
        button.setIcon(icon(symbol))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.clicked.connect(callback)
        return button, bar.addWidget(button)

    def stretch():
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(spacer)

    stretch()
    caption = 'Buscar herramienta o resultado    Ctrl+K' if window.studio_enabled else 'Buscar   Ctrl+K'
    search, window.studio_search_action = action(caption, 'search', window.focus_tool_search, 'studioSearch')
    search.setToolTip('Buscar herramientas, documentos y resultados · Ctrl+K')
    window.studio_search_button = search
    stretch()
    window.studio_aux_buttons = [search]
    for key in ('channels', 'results', 'library', 'cas', 'inspector'):
        if key in window.command_actions:
            button = QToolButton()
            button.setObjectName('chromeAction')
            button.setDefaultAction(window.command_actions[key])
            if key == 'channels':
                button.setText('Señales')
                button.setToolTip('Gestor de señales · importar, elegir y comparar')
            button.setAccessibleName(button.text())
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            bar.addWidget(button)
            window.studio_aux_buttons.append(button)
    shortcut = QAction(window)
    shortcut.setShortcut('Ctrl+K')
    shortcut.triggered.connect(window.focus_tool_search)
    window.addAction(shortcut)
    window.menuBar().setVisible(window.studio_enabled)
    adapt_shell(window)


def adapt_shell(window):
    """Preserve task controls and reading space on small desktop windows."""
    width, height = window.width(), window.height()
    window.navigation.adapt(width, height)
    if window.studio_enabled:
        show_menu = width >= 825 and height >= 580 and not getattr(window, '_focus_panels', None)
        window.menuBar().setVisible(show_menu)
        window.studio_menu_action.setVisible(not show_menu)
    short = height < 580 or width < 825
    if getattr(window, '_studio_short', None) != short:
        window._studio_short = short
        window.refresh_context_path()
        window.title.setProperty('shortHeader', short)
        window.title.style().unpolish(window.title)
        window.title.style().polish(window.title)
        window.title.updateGeometry()
    compact = width < 825
    if getattr(window, '_studio_compact', None) == compact:
        return
    window._studio_compact = compact
    window.studio_brand_name.setVisible(not compact)
    style = Qt.ToolButtonStyle.ToolButtonIconOnly if compact else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
    window.studio_search_button.setMinimumWidth(0 if compact else 280 if window.studio_enabled else 172)
    for button in window.studio_aux_buttons:
        button.setToolButtonStyle(style)
    window.result_layout.setToolButtonStyle(style)
    heading_margins = (8, 5, 8, 5) if compact else (12, 6, 12, 6)
    window.heading.layout().setContentsMargins(*heading_margins)
