"""Standalone single-burst TX with the same confirmation as the RX handoff."""
from threading import Event

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel, QPushButton

from .driver_settings import choose_driver_python, configured_driver_python
from .execution import ExecutionContext
from .operation_provenance import content_digest
from .sdr_burst_dialog import SdrBurstDialog
from .sdr_device import SdrError
from .sdr_isolation import IsolatedSoapySdr
from .sdr_virtual import VirtualSdr


def prepare_burst(draft, stop):
    device = VirtualSdr() if draft.descriptor is None else IsolatedSoapySdr(
        draft.descriptor, python=configured_driver_python(sdr=True))

    def run():
        from .sdr_transmission import transmit_record
        try:
            return transmit_record(device, draft.source, draft.request, confirmed=True,
                                   maximum_seconds=draft.maximum_seconds, stop=stop, execution=ExecutionContext())
        except SdrError as error:
            raise ValueError(str(error)) from error

    return device, run


def publish_burst(window, result, source_id):
    key = window.publish(result.receipt, title='Comprobante SDR de ráfaga', operation='Ráfaga SDR', parents=[source_id])
    record = None
    if result.loopback is not None:
        record = window.publish(result.loopback, operation='RX de loopback digital', parents=[source_id, key])
    journal = getattr(window, '_result_journal', None)
    if journal is not None:
        journal.reported(result, outputs_registered=True)
    return key, record


class TxWindow(SdrBurstDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle('Transmisión SDR (TX)')
        self.resize(560, 650)
        self.job = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_status)
        self.driver = QPushButton('Elegir Python de controladores SDR…')
        self.driver.clicked.connect(self.select_driver)
        self.form.insertRow(1, self.driver)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.layout().insertWidget(0, self.status)
        self.stop = QPushButton('Detener ráfaga')
        self.stop.clicked.connect(self.stop_burst)
        self.stop.setEnabled(False)
        self.layout().addWidget(self.stop)
        self.receipt = QPushButton('Ver comprobante')
        self.receipt.clicked.connect(lambda: self.window.focus_result(self.receipt_id))
        self.receipt.hide()
        self.layout().addWidget(self.receipt)
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.mode_changed()

    def mode_changed(self):
        physical = self.mode.currentData() is not None
        self.form.setRowVisible(self.driver, physical)
        self.status.setText('TX físico · requiere autorización por ráfaga' if physical else
                            'Loopback digital · sin emisión de radio')

    def select_driver(self):
        if choose_driver_python(self, sdr=True):
            self.hardware.clear()
            self.refresh()

    def accept(self):
        draft, self.draft = self.draft, None
        if draft is None or self.job is not None or self.window._workers:
            self.issue.setText('Esperá a que termine la operación actual y volvé a confirmar.')
            return
        try:
            current = self.window.project.get(draft.source_id)
        except KeyError:
            current = None
        checkpoint = ExecutionContext().checkpoint
        if current is None or content_digest(current, checkpoint) != content_digest(draft.source, checkpoint):
            self.issue.setText('Volvé a elegir el registro de la sesión actual.')
            return
        self.stop_event = Event()
        self.device, run = prepare_burst(draft, self.stop_event)
        self.receipt.hide()
        self.status.setText('TX físico autorizado · preparando ráfaga' if draft.descriptor else 'Preparando loopback digital')
        self.run.setEnabled(False)
        self.form.parentWidget().setEnabled(False)
        self.stop.setEnabled(True)
        self.window._run_view_operation('Ráfaga SDR en curso…', run,
                                        lambda result: self.finish_burst(result, draft.source_id),
                                        on_start=self.bind_worker)

    def bind_worker(self, worker):
        self.job = worker
        self.timer.start(50)

    def stop_burst(self):
        self.stop_event.set()
        self.stop.setEnabled(False)
        self.status.setText('Deteniendo la ráfaga…')

    def check_status(self):
        if self.job not in self.window._workers:
            self.reset_controls()
            self.status.setText('Ráfaga interrumpida. Revisá el estado del cálculo.')
        elif not self.stop_event.is_set():
            mode = 'Loopback digital' if self.device.descriptor.virtual else 'TX físico autorizado'
            self.status.setText(f'{mode} · {self.device.telemetry.transmitted_samples:,} muestras aceptadas')

    def reset_controls(self):
        self.timer.stop()
        self.job = None
        self.form.parentWidget().setEnabled(True)
        self.stop.setEnabled(False)
        self.run.setEnabled(True)

    def finish_burst(self, result, source_id):
        self.reset_controls()
        self.receipt_id, _ = publish_burst(self.window, result, source_id)
        self.receipt.show()
        data = result.receipt
        status = 'Completada' if data['finish'] == 'completed' else 'Detenida'
        self.status.setText(f"{status} · {data['accepted_samples']:,} de {data['requested_samples']:,} muestras aceptadas")

    def reject(self):
        if self.job is not None:
            self.stop_burst()
            return
        self.mode.setCurrentIndex(0)
        super().reject()
