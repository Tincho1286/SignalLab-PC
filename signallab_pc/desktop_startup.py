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
        self.progress.setRange(0, 3)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.setAccessibleName('Etapa de inicio')
        root.addWidget(self.progress)
        self.set_stage(0, 'Cargando módulos científicos…')

        if screen is not None:
            available = screen.availableGeometry()
            self.resize(min(540, max(1, available.width()-24)), self.sizeHint().height())
            self.move(available.center()-self.rect().center())

    def set_stage(self, completed, message):
        self.status.setText(message)
        self.progress.setValue(completed)
        self.repaint()


def build_desktop():
    from .theme_presets import restore

    restore()
    splash = StartupSplash()
    splash.show()
    # Deliver the initial paint before heavyweight imports and construction.
    QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
    try:
        from .workbench import WorkbenchWindow

        splash.set_stage(1, 'Preparando el espacio de trabajo…')
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        window = WorkbenchWindow()
        splash.set_stage(2, 'Abriendo el escritorio…')
        window.show()
        splash.set_stage(3, 'SignalLab listo')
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
