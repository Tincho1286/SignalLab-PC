"""Shutdown for disposable Workbench profiles used by the qualification tools."""

from unittest.mock import patch
from time import perf_counter


def measure_calculation(window, action=None):
    """Observe a real Qt event loop while the calculation runs in its worker."""
    from PySide6.QtCore import QEventLoop, QTimer, Qt

    loop = QEventLoop()
    heartbeat, watchdog = QTimer(), QTimer()
    heartbeat.setTimerType(Qt.TimerType.PreciseTimer)
    heartbeat.setInterval(10)
    watchdog.setSingleShot(True)
    watchdog.setTimerType(Qt.TimerType.PreciseTimer)
    watchdog.timeout.connect(loop.quit)
    ticks = []

    def sample():
        ticks.append(perf_counter())
        if not window._workers:
            loop.quit()

    heartbeat.timeout.connect(sample)
    start = perf_counter()
    heartbeat.start()
    watchdog.start(45_000)
    try:
        (action or window.calculate_active)()
        if window._workers:
            loop.exec()
        end = perf_counter()
        if end - start >= 45 or window._workers:
            raise TimeoutError('El perfil de escritorio excedió los 45 segundos del cálculo.')
        return start, end, ticks
    finally:
        if window._workers:
            window._cancel_operations()
            watchdog.start(10_000)
            loop.exec()
        watchdog.stop()
        heartbeat.stop()


def close_profile(window):
    from PySide6.QtCore import QDeadlineTimer
    from PySide6.QtTest import QTest

    if window._workers:
        raise RuntimeError('El trabajador todavía usa los archivos del perfil de escritorio.')
    with patch.object(window, 'session_has_changes', return_value=False):
        if not window.close():
            deadline = QDeadlineTimer(10_000)
            while window.isVisible() and not deadline.hasExpired():
                QTest.qWait(10)
    lock = window.sessions.lock
    if window.isVisible() or window.sessions.writing is not None or lock is not None and lock.isLocked():
        raise RuntimeError('El perfil de escritorio no terminó de cerrar la recuperación de la sesión.')


def verify_pending_recovery():
    """Exercise the real async close path before starting a long measurement."""
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    from signallab_pc.model import Signal
    from signallab_pc.workbench import WorkbenchWindow

    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory(prefix='sl-verify-profile-') as directory:
        profile = Path(directory)
        settings = QSettings(str(profile/'settings.ini'), QSettings.Format.IniFormat)
        with (patch('signallab_pc.workbench.desktop_settings', return_value=settings),
              patch('signallab_pc.update_ui.installed', return_value=None)):
            window = WorkbenchWindow(recovery_directory=profile/'recovery')
            window.show()
            window.publish(Signal([1,2,3]), operation='Comprobación de recuperación')
            window.sessions.autosave()
            if window.sessions.writing is None or not window.sessions.lock.isLocked():
                raise RuntimeError('La comprobación no inició un guardado de recuperación.')
            close_profile(window)
            if (window.sessions.directory/'recovery.lock').exists():
                raise RuntimeError('El cierre dejó el archivo de bloqueo de la sesión.')
    print(f'Cierre con guardado activo verificado en Qt {app.platformName()}.')


if __name__ == '__main__':
    from pathlib import Path
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    verify_pending_recovery()
