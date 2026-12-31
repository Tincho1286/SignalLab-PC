"""Update checks and verified downloads alongside the existing Help menu."""
from pathlib import Path
from threading import Event
import sys
from PySide6.QtCore import QEvent, QObject, QThread, Signal, Qt, QTimer, QStandardPaths, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox,
    QPlainTextEdit, QProgressBar, QPushButton, QMessageBox, QComboBox)
from . import __version__,__release_channel__
from .installations import installed, platform_tag, start_update
from .update_download import fetch_release, download, Cancelled
from .release_policy import supports_final_release


class Job(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progressed = Signal(object, object)

    def __init__(self, function, parent):
        super().__init__(parent); self.function = function; self.cancel = Event()

    def run(self):
        try:
            result = self.function(self.cancel, self.progressed.emit)
            if not self.cancel.is_set():
                self.completed.emit(result)
        except Cancelled:
            self.failed.emit('Operación cancelada.')
        except Exception as exc:
            from .runtime_diagnostics import diagnostic
            diagnostic(exc, context='Actualizaciones')
            self.failed.emit(str(exc))


class UpdateDialog(QDialog):
    def __init__(self, controller):
        super().__init__(controller.window); self.controller = controller
        self.setWindowTitle('Actualizaciones de SignalLab PC'); self.resize(540, 380)
        layout = QVBoxLayout(self)
        self.heading = QLabel('Versión instalada: ' + __version__ + (' · Preliminar' if __release_channel__=='preview' else '')); layout.addWidget(self.heading)
        stable_label = 'Versiones estables' if supports_final_release(__version__) else 'Stable/LTS 2.0.x'
        self.channel = QComboBox()
        self.channel.addItem(stable_label, 'stable')
        self.channel.addItem('Incluir preliminares de Engineering', 'preview')
        self.channel.setCurrentIndex(self.channel.findData(controller.channel));self.channel.setAccessibleName('Canal de actualización')
        layout.addWidget(QLabel('Versiones que querés recibir'));layout.addWidget(self.channel);self.channel.currentIndexChanged.connect(controller.channel_changed)
        self.status = QLabel('Comprobá si hay una versión nueva en el canal elegido.'); self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText); layout.addWidget(self.status)
        self.notes = QPlainTextEdit(); self.notes.setReadOnly(True); layout.addWidget(self.notes, 1)
        self.automatic = QCheckBox('Comprobar actualizaciones al iniciar')
        self.automatic.setChecked(controller.installation is not None and controller.window.settings.value('updates/check_at_startup', True, type=bool))
        self.automatic.setEnabled(controller.installation is not None)
        self.automatic.toggled.connect(lambda value: controller.window.settings.setValue('updates/check_at_startup', value))
        layout.addWidget(self.automatic)
        self.progress = QProgressBar(); self.progress.hide(); layout.addWidget(self.progress)
        buttons = QHBoxLayout(); layout.addLayout(buttons)
        self.check = QPushButton('Buscar actualizaciones'); self.check.clicked.connect(controller.check); buttons.addWidget(self.check)
        self.apply = QPushButton('Descargar actualización'); self.apply.setObjectName('primary'); self.apply.setEnabled(False)
        self.apply.clicked.connect(controller.apply); buttons.addWidget(self.apply)
        self.cancel = QPushButton('Cerrar'); self.cancel.clicked.connect(self.close); buttons.addWidget(self.cancel)
        versions = QPushButton('Ver descargas en GitHub')
        versions.clicked.connect(lambda: QDesktopServices.openUrl(QUrl('https://github.com/Tincho1286/SignalLab-PC/releases' + ('' if controller.channel=='preview' else '/latest'))))
        layout.addWidget(versions)
        if controller.installation is None:
            self.status.setText('Esta es la edición portable o de desarrollo. Podés consultar las versiones; la instalación automática corresponde a la edición instalada.')

    def closeEvent(self, event):
        self.controller.cancel(); event.accept()


class UpdateController(QObject):
    def __init__(self, window):
        super().__init__(window); self.window = window; self.installation = installed()
        preference=window.settings.value('updates/channel','stable',type=str)
        self.channel=preference if preference in ('stable','preview') else 'stable'
        self.dialog = UpdateDialog(self); self.job = None; self.release = None; self.asset = None
        self.path = None; self.manual = False; self.close_when_done = False
        self.install_pending = False
        self._install_wait = QTimer(self)
        self._install_wait.setInterval(50)
        self._install_wait.timeout.connect(self._close_when_idle)
        self._startup_notice = False
        self._announced_version = None
        if self.installation is not None:
            from .update_cache import prune
            cache=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))/'updates'
            prune(cache,__version__)
            window.installEventFilter(self)
        # Packaged diagnostics must not contact the release service.
        if self.installation is not None and '--self-check' not in sys.argv and window.settings.value('updates/check_at_startup', True, type=bool):
            QTimer.singleShot(2000, self.background_check)

    @property
    def busy(self):
        return self.job is not None

    def show(self):
        self.dialog.show(); self.dialog.raise_(); self.dialog.activateWindow()

    def eventFilter(self, watched, event):
        if (watched is self.window and self._startup_notice and
                event.type() in (QEvent.Type.Show, QEvent.Type.WindowStateChange)):
            QTimer.singleShot(0, self._show_startup_notice)
        return super().eventFilter(watched, event)

    def _show_startup_notice(self):
        if (not self._startup_notice or self.busy or self.close_when_done
                or not self.window.isVisible() or self.window.isMinimized()):
            return
        self._startup_notice = False
        self._announced_version = self.release.version
        if not self.dialog.isVisible():
            self.show()

    def background_check(self):
        if self.installation is not None and self.window.settings.value('updates/check_at_startup',True,type=bool) and not self.busy and not self.close_when_done:
            self._check(False)

    def channel_changed(self,index):
        selected=self.dialog.channel.itemData(index)
        if selected not in ('stable','preview') or selected==self.channel:return
        if self.busy:
            self.dialog.channel.blockSignals(True);self.dialog.channel.setCurrentIndex(self.dialog.channel.findData(self.channel));self.dialog.channel.blockSignals(False);return
        self.channel=selected;self.window.settings.setValue('updates/channel',selected)
        self._startup_notice=False
        self.path=None;self.asset=None;self.release=None;self.dialog.apply.setEnabled(False);self.dialog.apply.setText('Descargar actualización');self.dialog.notes.clear()
        self.dialog.status.setText('Canal elegido. Buscá actualizaciones para consultar sus versiones.')
        if self.dialog.isVisible():self._check(True)

    def check(self):
        self._check(True)

    def _check(self, manual):
        if self.busy or self.install_pending:
            return
        self._startup_notice = False
        self.manual = manual; self.path = None; self.asset = None; self.release = None
        self.dialog.notes.clear(); self.dialog.status.setText('Consultando versiones estables y preliminares…' if self.channel=='preview' else 'Consultando versiones estables…')
        channel=self.channel
        self._start(lambda cancel, progress: fetch_release(cancel=cancel,channel=channel,target=platform_tag()), self._checked)

    def _start(self, function, accept):
        self.dialog.check.setEnabled(False); self.dialog.apply.setEnabled(False);self.dialog.channel.setEnabled(False)
        self.dialog.cancel.setText('Cancelar'); self.dialog.progress.setRange(0, 0); self.dialog.progress.show()
        self.job = Job(function, self)
        job=self.job
        self.job.completed.connect(lambda value:accept(value) if self.job is job and not job.cancel.is_set() else None)
        self.job.failed.connect(self._failed)
        self.job.progressed.connect(self._progress)
        self.job.finished.connect(self._finished)
        self.job.start()

    def _progress(self, done, total):
        self.dialog.progress.setRange(0, 100); self.dialog.progress.setValue(int(done * 100 / total))

    def _finished(self):
        job = self.job; self.job = None
        if job is not None and job.cancel.is_set():
            self.dialog.status.setText('Operación cancelada.')
            self._startup_notice = False
        if job is not None:
            job.deleteLater()
        self.dialog.check.setEnabled(True);self.dialog.channel.setEnabled(True); self.dialog.cancel.setText('Cerrar'); self.dialog.progress.hide()
        self.dialog.apply.setEnabled(self.asset is not None and self.installation is not None)
        if self.close_when_done:
            QTimer.singleShot(0, self.window.close)
        else:
            self._show_startup_notice()

    def _failed(self, message):
        self.dialog.status.setText(message)
        if not self.manual:
            self.window.statusBar().showMessage('No se pudo comprobar la actualización. Consultá Ayuda → Buscar actualizaciones.', 10000)

    def _checked(self, release):
        self.release = release;self.asset=None;self.path=None
        notice='\n\n'.join(release.notices)
        self.dialog.notes.setPlainText(('Avisos de consulta\n'+notice+'\n\n' if notice else '')+release.notes)
        if not release.newer_than(__version__):
            self.dialog.status.setText('No se encontró una versión posterior en el canal elegido.'); return
        self.asset = release.assets.get(platform_tag())
        if self.asset is None:
            self.dialog.status.setText('Hay una versión nueva, pero todavía no hay un instalador compatible para este equipo.'); return
        self.dialog.status.setText('Disponible: ' + release.version + (' · Preliminar (Pre-release)' if release.channel=='preview' else ' · Estable') + '. La descarga se verificará antes de ejecutarse.')
        self.dialog.apply.setText('Descargar actualización')
        if self.dialog.isVisible():
            self._announced_version = release.version
        elif not self.manual and release.version != self._announced_version:
            self._startup_notice = True
        self.window.statusBar().showMessage('SignalLab ' + release.version + ' disponible · Ayuda → Buscar actualizaciones', 30000)

    def apply(self):
        if self.busy or self.install_pending or self.asset is None or self.installation is None:
            return
        if self.path is None:
            self.manual = True; self.dialog.status.setText('Descargando y comprobando integridad…')
            cache = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)) / 'updates'
            asset=self.asset
            self._start(lambda cancel, progress: download(asset, cache, cancel=cancel, progress=progress), self._downloaded)
            return
        answer = QMessageBox.question(self.dialog, 'Instalar actualización',
            'Versión '+self.asset.version+'. SignalLab detendrá los cálculos, descartará los cambios sin guardar y se cerrará para instalar la actualización. Los proyectos guardados y la configuración se conservan.\n\n¿Instalar y reiniciar?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.install_pending = True
        self.dialog.check.setEnabled(False)
        self.dialog.channel.setEnabled(False)
        self.dialog.apply.setEnabled(False)
        self.dialog.status.setText('Cerrando SignalLab para instalar la actualización…')
        self._close_when_idle()

    def _close_when_idle(self):
        if self.window._workers:
            if not self._install_wait.isActive():
                self.window._cancel_operations()
                self._install_wait.start()
            return
        self._install_wait.stop()
        self.window.close()

    def launch_install(self):
        """Handoff only after the workbench has approved the confirmed close."""
        self.install_pending = False
        try:
            start_update(self.asset, self.path, self.installation)
        except Exception as exc:
            self.dialog.check.setEnabled(True)
            self.dialog.channel.setEnabled(True)
            self.dialog.apply.setEnabled(True)
            self.dialog.status.setText('La instalación no se inició. Podés volver a intentarlo.')
            QMessageBox.warning(self.dialog, 'No se pudo iniciar la actualización', str(exc))
            return False
        self.dialog.hide()
        return True

    def _downloaded(self, path):
        self.path = path; self.dialog.status.setText('Descarga verificada. Podés instalar cuando termines de trabajar.')
        self.dialog.apply.setText('Instalar y reiniciar')

    def cancel(self):
        if self.job is not None:
            self.dialog.status.setText('Cancelando operación…')
            self.job.cancel.set()

    def prepare_close(self):
        if self.busy:
            self.close_when_done = True; self.cancel(); return False
        return True
