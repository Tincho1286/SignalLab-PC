"""Run file readers away from Qt and deliver only a completed import."""
from concurrent.futures import ThreadPoolExecutor, wait
from threading import Event

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout

from . import jobs


class ImportProgress(QDialog):
    def __init__(self, parent, title, cancel):
        super().__init__(parent)
        self.cancel = cancel
        self.setWindowTitle('Importar datos')
        self.setMinimumWidth(330)
        layout = QVBoxLayout(self)
        self.label = QLabel(title)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.stop = QPushButton('Cancelar importación')
        self.stop.setToolTip('Interrumpe la lectura y descarta los datos parciales.')
        self.stop.clicked.connect(self.reject)
        for widget in (self.label, self.progress, self.stop):
            layout.addWidget(widget)

    def reject(self):
        self.cancel.set()
        self.label.setText('Cancelando la lectura…')
        self.stop.setEnabled(False)


def read_with_progress(parent, reader, *args, title='Leyendo muestras…', **kwargs):
    if parent is None:
        return reader(*args, **kwargs)
    cancel = Event()
    ready = Event()
    ready.set()
    percentage = None

    def report(value):
        nonlocal percentage
        percentage = value
        # Let Qt build and paint the first dialog before Python resumes parsing.
        # A finite wait keeps the reader recoverable if the native window fails.
        if not ready.is_set():
            if not ready.wait(timeout=2):
                ready.set()
            jobs.checkpoint()

    def read():
        jobs.bind(cancel, report)
        try:
            jobs.checkpoint()
            result = reader(*args, **kwargs)
            jobs.checkpoint()
            return result
        finally:
            jobs.clear()

    with ThreadPoolExecutor(max_workers=1, thread_name_prefix='SignalLab-import') as pool:
        future = pool.submit(read)
        # Keep small imports from flashing a progress window.
        if wait([future], timeout=.02).not_done:
            ready.clear()
            dialog = ImportProgress(parent, title, cancel)
            timer = QTimer(dialog)

            def refresh():
                ready.set()
                if future.done():
                    dialog.accept()
                elif percentage is not None:
                    dialog.progress.setRange(0, 100)
                    dialog.progress.setValue(percentage)

            timer.timeout.connect(refresh)
            timer.start(30)
            try:
                dialog.exec()
            finally:
                ready.set()
                timer.stop()
                timer.timeout.disconnect(refresh)
                dialog.deleteLater()
                if not future.done():
                    cancel.set()
        try:
            result = future.result()
        except jobs.OperationCancelled:
            return None
        return None if cancel.is_set() else result
