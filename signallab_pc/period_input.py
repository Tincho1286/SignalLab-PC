"""Keep a suggested signal period in sync with the current input."""

from PySide6.QtCore import QObject, QTimer

from .validation import invalid


class PeriodInput(QObject):
    def __init__(self, field, detect, *changes, source='Detectado automáticamente', immediate=None, active=True):
        super().__init__(field)
        self.field = field
        self.detect = detect
        self.immediate = immediate
        self.source = source
        self.updating = False
        self.suggestion = None
        self.active = active
        self.dirty = True
        field.setPlaceholderText('Ingresá el período')
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(220)
        self.timer.timeout.connect(self.refresh)
        for change in changes:
            change.connect(self.schedule)
        field.textChanged.connect(self.edited)
        if self.active:
            self.refresh()

    @classmethod
    def for_formula(cls, field, formula, domain, *changes, active=True, series=False):
        from .signal_period import formula_period, immediate_formula_period, series_formula_period

        detector = series_formula_period if series else formula_period
        return cls(field, lambda: detector(formula(), domain()), *changes,
                   immediate=lambda: immediate_formula_period(formula(), domain()), active=active)

    def set_active(self, active):
        if active == self.active:
            return
        self.active = active
        if not active:
            self.timer.stop()
        elif self.dirty:
            self.schedule()

    def edited(self, *_):
        if not self.updating:
            self.timer.stop()
            manual = bool(self.field.text().strip())
            # Clearing an override restores automatic detection for the next
            # calculation, rather than making an already detectable period required.
            self.dirty = not manual
            self.suggestion = None
            self.field.setPlaceholderText('Ingresá el período' if manual else 'Automático')
            self.field.setToolTip('Período ingresado manualmente.' if manual else 'Se vuelve a detectar al calcular; si no se conoce, ingresá el período.')

    def replace(self, value):
        self.updating = True
        try:
            self.field.setText(str(value) if value is not None else '')
        finally:
            self.updating = False

    def schedule(self, *_):
        self.dirty = True
        if not self.active:
            self.suggestion = None
            self.replace(None)
            self.field.setPlaceholderText('Ingresá el período')
            self.field.setToolTip('')
            return
        if self.immediate is not None:
            value = self.immediate()
            if value is not None:
                self.timer.stop()
                self.apply_suggestion(value)
                return
        self.suggestion = None
        self.replace(None)
        self.field.setPlaceholderText('Detectando período…')
        self.timer.start()

    def refresh(self):
        self.apply_suggestion(self.detect())

    def apply_suggestion(self, value):
        self.dirty = False
        self.suggestion = value
        self.replace(value)
        self.field.setPlaceholderText('Ingresá el período')
        self.field.setToolTip(self.source if value is not None else 'Ingresá el período si la herramienta lo requiere.')

    def text(self, *, required=True):
        if self.dirty:
            self.timer.stop()
            self.refresh()
        text = self.field.text().strip()
        if required and not text:
            invalid(self.field, 'no se pudo detectar el período.', 'Ingresá un período para calcular.')
        return text
