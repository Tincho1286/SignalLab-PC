"""Paint the startup surface before importing the scientific desktop."""

from pathlib import Path
import sys

from PySide6.QtCore import QEventLoop, QSize, Qt
from PySide6.QtGui import QCursor, QIcon
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from . import __release_channel__, __version__
from .theme_tokens import COLORS as C


class StartupSplash(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setObjectName('startupSplash')
        self.setWindowTitle('SignalLab Engineering')
        self.setStyleSheet(f'''
            QWidget#startupSplash {{ background: {C['window']}; border: 1px solid {C['border']}; }}
            QLabel {{ color: {C['text']}; background: transparent; }}
            QLabel#startupVersion {{ color: {C['muted']}; }}
            QLabel#startupStatus {{ color: {C['muted']}; }}
            QProgressBar {{ background: {C['rule']}; border: 0; border-radius: 3px; }}
            QProgressBar::chunk {{ background: {C['accent']}; border-radius: 3px; }}
        ''')
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is not None:
            self.setScreen(screen)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(18)

        header = QHBoxLayout()
        header.setSpacing(16)
        logo = QLabel()
        icon = QApplication.windowIcon()
        logo.setPixmap(icon.pixmap(QSize(64, 64), self.devicePixelRatioF()))
        header.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)
        titles = QVBoxLayout()
        title = QLabel('SignalLab Engineering')
        title.setWordWrap(True)
        font = title.font()
        font.setPointSizeF(21)
        font.setBold(True)
        title.setFont(font)
        titles.addWidget(title)
        version = __version__ + (' Preview' if __release_channel__ == 'preview' else '')
        self.version = QLabel('Versión '+version)
        self.version.setObjectName('startupVersion')
        titles.addWidget(self.version)
        header.addLayout(titles, 1)
        root.addLayout(header)
        self.status = QLabel()
        self.status.setObjectName('startupStatus')
        self.status.setWordWrap(True)
        self.status.setAccessibleName('Estado de carga')
        root.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.setAccessibleName('Progreso de inicio')
        root.addWidget(self.progress)
        self.set_stage(0, 'Cargando módulos científicos…')

        if screen is not None:
            available = screen.availableGeometry()
            self.resize(min(540, max(1, available.width()-24)), self.sizeHint().height())
            self.move(available.center()-self.rect().center())

    def set_stage(self, completed, message):
        self.status.setText(message)
        self.progress.setValue(completed)
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)


def build_desktop():
    from .theme_presets import restore

    restore()
    splash = StartupSplash()
    splash.show()
    try:
        splash.set_stage(1, 'Cargando cálculo numérico…')
        import scipy.signal
        splash.set_stage(6, 'Cargando cálculo algebraico…')
        import sympy
        splash.set_stage(11, 'Cargando gráficos…')
        import matplotlib.backends.backend_qtagg
        splash.set_stage(16, 'Cargando el escritorio…')
        from .workbench import WorkbenchWindow
        from .tool_catalog import DETAIL_ENTRIES, locate

        splash.set_stage(20, 'Preparando el espacio de trabajo…')
        window = WorkbenchWindow(defer_startup=True)
        from .desktop_render import VisualPreparation

        total = len(DETAIL_ENTRIES) + 3
        with VisualPreparation(window) as visual:
            for index, detail in enumerate(DETAIL_ENTRIES):
                route = detail['route']
                splash.set_stage(23 + (index * 76)//total, f'Preparando herramienta {index + 1}/{len(DETAIL_ENTRIES)} · {detail["title"]}')
                _, document, view = window.prepare_tool(route, locate(route))
                page = window.pages[route]
                page._startup_prepared = True
                visual.prepare(view, page=page, document=document)
            splash.set_stage(23 + (len(DETAIL_ENTRIES)*76)//total, 'Preparando la calculadora CAS…')
            cas = window.ensure_cas()
            cas._startup_prepared = True
            visual.prepare(cas)
            for index, category, label in ((1,'Biblioteca','la Biblioteca'), (2,'Proyecto','Resultados')):
                splash.set_stage(23 + ((len(DETAIL_ENTRIES)+index)*76)//total, 'Preparando '+label+'…')
                key = window.prepare_menu(category)
                visual.prepare(window.views[key])
        window.show()
        splash.set_stage(100, 'SignalLab listo')
        window.start_desktop_services()
        return window
    finally:
        # Close before the event loop can display session recovery or dialogs.
        splash.close()


def main():
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('SignalLab.PC.Desktop')
    from .desktop_settings import apply_interface_scale
    apply_interface_scale()
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(Path(__file__).parent/'assets'/'signallab.ico')))
    app.setStyle('Fusion')
    app.setApplicationName('SignalLab PC')
    from .runtime_diagnostics import install_exception_hook
    install_exception_hook(app)
    window = build_desktop()
    return app.exec()
