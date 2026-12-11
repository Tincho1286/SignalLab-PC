"""Paint the startup surface before importing the scientific desktop."""

import os
from pathlib import Path
import sys

from PySide6.QtCore import QEventLoop, QSize, Qt
from PySide6.QtGui import QColor, QCursor, QIcon, QPainter
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from . import __release_channel__, __version__
from .theme_tokens import COLORS as C


class StartupSplash(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setObjectName('startupSplash')
        self.setWindowTitle('SignalLab Engineering')
        self.setStyleSheet(f'''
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

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.fillRect(event.rect(), QColor(C['window']))
            painter.setPen(QColor(C['border']))
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))


def build_desktop():
    from .theme_presets import restore

    restore()
    splash = StartupSplash()
    splash.show()
    try:
        splash.set_stage(8, 'Cargando cálculo numérico…')
        import scipy.signal
        splash.set_stage(30, 'Cargando cálculo algebraico…')
        import sympy
        splash.set_stage(50, 'Cargando gráficos…')
        import matplotlib.backends.backend_qtagg
        splash.set_stage(70, 'Cargando el escritorio…')
        from .workbench import WorkbenchWindow

        splash.set_stage(88, 'Preparando el espacio de trabajo…')
        window = WorkbenchWindow(defer_startup=True)
        window.show()
        if window.recent_tools:
            from .desktop_render import prepare_recent_views
            from .session_desktop import recovery_pending

            if not recovery_pending(window._recovery_directory):
                prepare_recent_views(window, lambda index, title: splash.set_stage(90+5*index, 'Preparando '+title+'…'))
        splash.set_stage(100, 'SignalLab listo')
        window.start_desktop_services()
        return window
    finally:
        # Close before the event loop can display session recovery or dialogs.
        splash.close()


def configure_compute_threads():
    """Reserve CPU time for the desktop while its numerical worker is active."""
    logical_cpus = os.process_cpu_count() or 1
    limit = '1' if logical_cpus <= 8 else '2' if logical_cpus <= 16 else '4'
    os.environ.setdefault('OMP_NUM_THREADS', limit)
    os.environ.setdefault('OPENBLAS_NUM_THREADS', os.environ['OMP_NUM_THREADS'])


def main():
    configure_compute_threads()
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
