"""Esquemas legibles que se adaptan al ancho de la biblioteca."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QPixmap, QTextDocument, QTextCursor
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QScrollArea, QVBoxLayout
from .report_view import ReportView


class _DiagramScroll(QScrollArea):
    def __init__(self, image, title):
        super().__init__()
        self.original = QPixmap.fromImage(image)
        self.fit = True
        self.picture = QLabel()
        self.picture.setAccessibleName(title)
        self.setWidget(self.picture)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.update_size()

    def set_fit(self, fit):
        self.fit = fit
        self.update_size()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_size()

    def update_size(self):
        pixmap = self.original
        available = self.maximumViewportSize()
        if self.fit and (pixmap.width() > available.width() or pixmap.height() > available.height()):
            pixmap = pixmap.scaled(available, Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
        self.picture.setPixmap(pixmap)
        self.picture.resize(pixmap.size())


class ResponsiveHelpView(ReportView):
    def show_diagram(self, index, title, caption):
        resource = self.document().resource(QTextDocument.ResourceType.ImageResource, QUrl(f'help-diagram-{index}'))
        if resource is None or resource.isNull():
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        layout = QVBoxLayout(dialog)
        diagram = _DiagramScroll(resource, title)
        layout.addWidget(diagram, 1)
        explanation = QLabel(caption)
        explanation.setTextFormat(Qt.TextFormat.PlainText)
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        fit = QCheckBox('Ajustar a la ventana')
        fit.setChecked(True)
        fit.toggled.connect(diagram.set_fit)
        layout.addWidget(fit)
        actions = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        actions.rejected.connect(dialog.reject)
        actions.button(QDialogButtonBox.StandardButton.Close).setText('Cerrar')
        layout.addWidget(actions)
        screen = dialog.screen().availableGeometry()
        dialog.resize(min(resource.width() + 40, screen.width() - 36),
                      min(resource.height() + 124, screen.height() - 52))
        dialog.exec()
        dialog.deleteLater()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        width=min(680,max(120,self.viewport().width()-50));block=self.document().begin()
        while block.isValid():
            iterator=block.begin()
            while not iterator.atEnd():
                fragment=iterator.fragment();fmt=fragment.charFormat()
                if fmt.isImageFormat():
                    image_format=fmt.toImageFormat();name=image_format.name()
                    if name.startswith('help-diagram-'):
                        image=self.document().resource(QTextDocument.ResourceType.ImageResource,QUrl(name))
                        if image is not None and hasattr(image,'width') and image.width()>0 and image_format.width()!=width:
                            image_format.setWidth(width);image_format.setHeight(image.height()*width/image.width())
                            cursor=QTextCursor(self.document());cursor.setPosition(fragment.position());cursor.setPosition(fragment.position()+fragment.length(),QTextCursor.MoveMode.KeepAnchor);cursor.setCharFormat(image_format)
                iterator+=1
            block=block.next()
