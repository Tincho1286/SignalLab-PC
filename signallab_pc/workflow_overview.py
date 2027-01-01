"""A low-cost overview of the editable diagram, using its existing scene geometry."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QTransform
from PySide6.QtWidgets import QFrame

from .theme_tokens import COLORS


class WorkflowOverview(QFrame):
    def __init__(self, canvas):
        super().__init__(canvas.viewport())
        self.canvas = canvas
        self.setFixedSize(164, 106)
        self.setAccessibleName('Minimapa del flujo')
        self.setToolTip('Hacé clic para centrar esta zona del diagrama.')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hide()
        canvas.scene().changed.connect(self.refresh)
        canvas.horizontalScrollBar().valueChanged.connect(self.refresh)
        canvas.verticalScrollBar().valueChanged.connect(self.refresh)

    def refresh(self, *_):
        if self.isVisible():
            self.update()

    def position(self):
        area = self.parentWidget().rect()
        self.move(max(0, area.width() - self.width() - 10), max(0, area.height() - self.height() - 10))
        self.setVisible(self.canvas.overview_enabled and area.width() >= 280 and area.height() >= 175)

    def transform(self):
        bounds = self.canvas.scene().sceneRect()
        area = self.rect().adjusted(6, 6, -6, -6)
        factor = min(area.width() / max(1, bounds.width()), area.height() / max(1, bounds.height()))
        transform = QTransform()
        transform.translate(area.center().x(), area.center().y())
        transform.scale(factor, factor)
        transform.translate(-bounds.center().x(), -bounds.center().y())
        return transform

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(COLORS['chrome']))
        painter.setPen(QColor(COLORS['border']))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        transform = self.transform()
        painter.setPen(QPen(QColor(COLORS['muted']), 1))
        for name, edges in self.canvas.edges.items():
            for edge in edges:
                if edge.source.node.key == name:
                    painter.drawPath(transform.map(edge.path()))
        for node in self.canvas.nodes.values():
            color = COLORS['amber'] if node.issue else COLORS['accent'] if node.isSelected() else node.accent
            painter.fillRect(transform.mapRect(node.sceneBoundingRect()), QColor(color))
        visible = self.canvas.mapToScene(self.canvas.viewport().rect()).boundingRect()
        painter.setPen(QPen(QColor(COLORS['text']), 1))
        painter.drawRect(transform.mapRect(visible).intersected(QRectF(self.rect().adjusted(2, 2, -2, -2))))
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            inverse, valid = self.transform().inverted()
            if valid:
                self.canvas.centerOn(inverse.map(event.position()))
            event.accept()
