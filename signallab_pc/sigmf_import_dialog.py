"""Select a contiguous interval for analysis without starting SDR playback."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QInputDialog, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from .import_progress import read_with_progress
from .sigmf_metadata import MissingSampleRate
from .sigmf_storage import MAX_RECORD_SAMPLES, open_sigmf, verify_sigmf_reference


class SigmfImportDialog(QDialog):
    def __init__(self, parent, recording):
        super().__init__(parent)
        self.recording = recording
        self.result_signal = None
        self.setWindowTitle('Importar señal I/Q · SigMF')
        self.resize(500, 340)
        body = QVBoxLayout(self)
        index = recording.index
        self.info = QLabel(f'{recording.path.name}\n{index.count:,} muestras · {index.encoding.datatype} · '
                           f'Fs = {index.captures[0].context.clock.sample_rate_hz:g} Hz')
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.info.setWordWrap(True)
        body.addWidget(self.info)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        body.addLayout(form)
        self.capture = QComboBox()
        self.capture.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for number, segment in enumerate(index.captures):
            end = index.captures[number + 1].offset if number + 1 < len(index.captures) else index.count
            center = segment.context.center_hz
            label = f'{number + 1} · {end - segment.offset:,} muestras'
            if center is not None:
                label += f' · fc = {center:g} Hz'
            self.capture.addItem(label, (segment.offset, end))
        form.addRow('Captura', self.capture)
        self.start = QLineEdit()
        self.count = QLineEdit()
        form.addRow('Primera muestra en la captura', self.start)
        form.addRow('Cantidad de muestras', self.count)
        self.full = QPushButton('Restablecer intervalo')
        self.full.clicked.connect(self.reset_selection)
        form.addRow(self.full)
        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        body.addWidget(self.notice)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.run = self.buttons.addButton('Importar para análisis', QDialogButtonBox.ButtonRole.AcceptRole)
        self.run.setObjectName('primary')
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        body.addWidget(self.buttons)
        self.capture.currentIndexChanged.connect(self.reset_selection)
        self.start.textChanged.connect(self.refresh)
        self.count.textChanged.connect(self.refresh)
        self.reset_selection()

    def reset_selection(self, *_):
        begin, end = self.capture.currentData()
        self.full.setText('Seleccionar captura completa' if end - begin <= MAX_RECORD_SAMPLES else
                          f'Seleccionar las primeras {MAX_RECORD_SAMPLES:,} muestras')
        self.start.setText('0')
        self.count.setText(str(min(end - begin, MAX_RECORD_SAMPLES)))
        self.refresh()

    def interval(self):
        begin, end = self.capture.currentData()
        try:
            start, count = int(self.start.text()), int(self.count.text())
        except ValueError as error:
            raise ValueError('Ingresá dos números enteros. La primera muestra es la 0.') from error
        if start < 0 or count < 1 or start + count > end - begin:
            raise ValueError(f'Elegí un intervalo dentro de las {end - begin:,} muestras de esta captura.')
        if count > MAX_RECORD_SAMPLES:
            raise ValueError(f'Importá hasta {MAX_RECORD_SAMPLES:,} muestras por vez.')
        return begin + start, begin + start + count

    def refresh(self):
        try:
            start, end = self.interval()
        except ValueError as error:
            self.notice.setText(str(error))
            self.run.setEnabled(False)
            return
        self.run.setEnabled(True)
        capture = self.recording.index.captures[self.capture.currentIndex()]
        first = capture.first_index + start - capture.offset
        duration = (end - start) / capture.context.clock.sample_rate_hz
        self.notice.setText(f'Índices de la señal · {first} a {first + end - start - 1} · {duration:.6g} s\n'
                            'Se conservan las muestras complejas y el reloj de la captura.')

    def accept(self):
        try:
            start, stop = self.interval()
            signal = read_with_progress(self, self.recording.read_signal, start=start, stop=stop,
                                        title='Leyendo muestras I/Q para análisis…')
        except (ValueError, OSError, MemoryError) as error:
            self.notice.setText(str(error))
            return
        if signal is not None:
            self.result_signal = signal
            super().accept()


def import_signal(parent, path, kind='import', *, reference=None):
    if kind in ('frequency', 'continuous'):
        raise ValueError('SigMF contiene muestras temporales. Elegí una entrada de señal discreta.')
    path = Path(path)
    if path.suffix.lower() == '.sigmf-data':
        path = path.with_suffix('.sigmf-meta')
        if not path.is_file():
            raise ValueError('Colocá el archivo .sigmf-meta del mismo nombre junto al .sigmf-data.')
    title = 'Verificando el formato y las huellas de SigMF…'
    if reference is not None:
        recording = read_with_progress(parent, verify_sigmf_reference, reference, path, title=title)
    else:
        try:
            recording = read_with_progress(parent, open_sigmf, path, title=title)
        except MissingSampleRate:
            rate, accepted = QInputDialog.getDouble(parent, 'Frecuencia de muestreo',
                                                     'La grabación no indica Fs. Ingresá la tasa original en Hz.',
                                                     0, 0, 1e12, 9)
            if not accepted:
                return None
            recording = read_with_progress(parent, open_sigmf, path, rate_override=rate, title=title)
    if recording is None:
        return None
    dialog = SigmfImportDialog(parent, recording)
    try:
        return dialog.result_signal if dialog.exec() else None
    finally:
        dialog.result_signal = None
        dialog.deleteLater()
