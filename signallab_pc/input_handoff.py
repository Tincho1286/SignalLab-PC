"""Context for an input brought from another document in the current session."""
from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolButton, QVBoxLayout

from .design import icon
from .wrapping_row import WrappingRow


@dataclass(frozen=True)
class HandoffOrigin:
    document: tuple
    route: tuple | None
    record: str | None
    title: str
    result: bool


class InputHandoff(QFrame):
    def __init__(self, summary, title, back, show_record):
        super().__init__()
        self.setObjectName('inputHandoff')
        layout=QVBoxLayout(self)
        layout.setContentsMargins(10,8,8,8)
        layout.setSpacing(6)
        header=QHBoxLayout()
        header.setSpacing(6)
        label=QLabel(summary)
        label.setObjectName('inputHandoffMessage')
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        label.setToolTip(summary)
        header.addWidget(label,1)
        close=QToolButton()
        close.setObjectName('inputHandoffDismiss')
        close.setText('×')
        close.setAccessibleName('Ocultar origen de la entrada')
        close.setToolTip('Ocultar este aviso')
        close.setFixedSize(QSize(26,26))
        close.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        close.clicked.connect(self.hide)
        header.addWidget(close,0,Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)
        if back is None and show_record is None:return
        row=WrappingRow()
        row.flow.text_padding=12
        layout.addWidget(row)
        if back is not None:
            button=QPushButton('Volver al origen');button.setIcon(icon('back'))
            button.setToolTip(title);button.clicked.connect(back);row.flow.addWidget(button)
        if show_record is not None:
            button=QPushButton('Ver en Resultados');button.clicked.connect(show_record);row.flow.addWidget(button)
