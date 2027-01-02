"""Sample-based playback controls. Only the receiver clock advances the playhead."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QSlider, QStyle, QStyleOptionSlider, QVBoxLayout, QWidget

from .numeric_input import real_field
from .wrapping_row import WrappingRow


def time_label(seconds):
    minutes, milliseconds = divmod(round(seconds * 1000), 60000)
    return f'{minutes:02d}:{milliseconds / 1000:06.3f}'


class Timeline(QSlider):
    def mousePressEvent(self, event):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        style = self.style()
        handle = style.subControlRect(QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderHandle, self)
        if event.button() == Qt.MouseButton.LeftButton and not handle.contains(event.position().toPoint()):
            groove = style.subControlRect(QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderGroove, self)
            offset = round(event.position().x() - groove.x() - handle.width() / 2)
            value = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), offset,
                                                   max(1, groove.width() - handle.width()), option.upsideDown)
            self.setValue(value)
            event.accept()
            return
        super().mousePressEvent(event)


class PlaybackBar(QWidget):
    play = Signal()
    pause = Signal()
    seek = Signal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.recording = self.clock = None
        self.start = self.end = self.position = 0
        self.active = self.paused = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.toggle = QPushButton('Reproducir')
        self.toggle.clicked.connect(self.toggle_playback)
        row.addWidget(self.toggle)
        self.restart = QPushButton('Reiniciar')
        self.restart.clicked.connect(lambda: self.seek.emit(self.start))
        row.addWidget(self.restart)
        self.slider = Timeline(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName('Posición en la grabación')
        self.slider.setTracking(False)
        self.slider.valueChanged.connect(self.jump)
        self.slider.sliderMoved.connect(self.preview)
        row.addWidget(self.slider, 1)
        self.elapsed = QLabel()
        self.elapsed.setMinimumWidth(self.elapsed.fontMetrics().horizontalAdvance('000:00.000 / 000:00.000') + 8)
        row.addWidget(self.elapsed)
        settings = WrappingRow()
        layout.addWidget(settings)
        self.first, self.last = QLineEdit(), QLineEdit()
        for label, field in [('Inicio (s)', self.first), ('Final (s)', self.last)]:
            field.setAccessibleName(label)
            field.setMaximumWidth(120)
            settings.flow.addWidget(QLabel(label))
            settings.flow.addWidget(field)
        self.apply_range = QPushButton('Aplicar tramo')
        self.apply_range.clicked.connect(self.change_range)
        settings.flow.addWidget(self.apply_range)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.hide()

    def load(self, recording):
        self.recording = recording
        self.rate = recording.index.captures[0].context.clock.sample_rate_hz
        self.start, self.end = 0, recording.index.count
        self.first.setText('0')
        self.last.setText(f'{self.end / self.rate:.16g}')
        self.slider.blockSignals(True)
        self.slider.setRange(0, min(self.end, 2_147_483_647))
        self.slider.blockSignals(False)
        self.note.setText(f'Fs = {self.rate:g} Hz · {self.end:,} muestras')
        self.place(0)
        self.show()

    def place(self, position):
        self.position = max(self.start, min(self.end, position))
        if self.slider.isSliderDown():
            return
        self.slider.blockSignals(True)
        self.slider.setValue(round(self.position * self.slider.maximum() / self.recording.index.count))
        self.slider.blockSignals(False)
        self.preview(self.slider.value())

    def preview(self, value):
        seconds = value / self.slider.maximum() * self.recording.index.count / self.rate
        self.elapsed.setText(f'{time_label(seconds)} / {time_label(self.recording.index.count / self.rate)}')

    def jump(self, value):
        sample = round(value * self.recording.index.count / self.slider.maximum())
        self.seek.emit(max(self.start, min(self.end, sample)))

    def change_range(self):
        try:
            first = real_field(self.first, minimum=0)
            last = real_field(self.last, minimum=0)
            start, end = round(first * self.rate), round(last * self.rate)
            if not 0 <= start < end <= self.recording.index.count:
                raise ValueError('Elegí un inicio anterior al final dentro de la grabación.')
        except (ValueError, OverflowError) as error:
            self.note.setText(str(error))
            return
        self.start, self.end = start, end
        self.note.setText(f'Fs = {self.rate:g} Hz · Tramo de {start / self.rate:g} a {end / self.rate:g} s · {end - start:,} muestras')
        self.seek.emit(start)

    def toggle_playback(self):
        if not self.active:
            self.play.emit()
        else:
            self.pause.emit()

    def set_state(self, active, paused=False):
        self.active, self.paused = active, paused
        self.toggle.setText('Reanudar' if paused else 'Pausar' if active else 'Reproducir')
