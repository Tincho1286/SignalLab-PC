"""Keep the controls of a detached scientific figure within its header."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget


class FigureTitle(QLabel):
    """One line with the full title available to the tooltip and accessibility."""
    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def setText(self, text):
        text=' '.join(text.splitlines())
        super().setText(text)
        self.setToolTip(text)
        self.setAccessibleName(text)

    def paintEvent(self, event):
        rect=self.contentsRect()
        text=self.fontMetrics().elidedText(self.text(),Qt.TextElideMode.ElideRight,rect.width())
        if text==self.text():
            return super().paintEvent(event)
        painter=QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(rect,self.alignment() | Qt.TextFlag.TextSingleLine,text)
        painter.end()


class FigureHeader(QWidget):
    """Measure actual tool buttons, including menu indicators and theme padding."""
    def __init__(self):
        super().__init__()
        self.setObjectName('figureHeader')
        self._buttons=()
        self._measurements={}

    def prioritize(self, *buttons):
        self._buttons=buttons
        for button in buttons:
            button.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.StyleChange,QEvent.Type.FontChange,QEvent.Type.ApplicationFontChange):
            self._measurements.pop(watched,None)
        return super().eventFilter(watched,event)

    def event(self, event):
        result=super().event(event)
        if event.type() in (QEvent.Type.Resize,QEvent.Type.Show,QEvent.Type.LayoutRequest):
            self._fit_buttons()
        return result

    def _fit_buttons(self):
        if not self._buttons:
            return
        icon=Qt.ToolButtonStyle.ToolButtonIconOnly
        full=Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        visible=[button for button in self._buttons if not button.isHidden()]
        widths={}
        for button in visible:
            signature=(button.text(),button.iconSize(),button.font().key())
            measured=self._measurements.get(button)
            if measured is None or measured[0]!=signature:
                button.setToolButtonStyle(full)
                expanded=button.sizeHint().width()
                button.setToolButtonStyle(icon)
                measured=(signature,button.sizeHint().width(),expanded)
                self._measurements[button]=measured
            widths[button]=measured[1:]
        layout=self.layout()
        margins=layout.contentsMargins()
        available=self.width()-margins.left()-margins.right()-layout.spacing()*len(visible)
        # Preserve space for the title while keeping the most useful labels.
        available-=min(self.fontMetrics().horizontalAdvance('M'*22),self.width()//3)
        available-=sum(compact for compact,_ in widths.values())
        for button,(compact,expanded) in widths.items():
            extra=expanded-compact
            if extra<=available:
                button.setToolButtonStyle(full)
                available-=extra
            else:
                button.setToolButtonStyle(icon)
