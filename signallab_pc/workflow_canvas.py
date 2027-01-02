"""Qt canvas for the scientific workflow's named operations and ports."""

from collections import defaultdict
from math import floor

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QGraphicsEllipseItem, QGraphicsItem, QGraphicsPathItem, QGraphicsRectItem,
                               QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsTextItem, QGraphicsView, QMenu, QTreeWidget)

from .realization_diagram import DiagramView
from .theme_tokens import COLORS
from .workflow_operation_catalog import CATALOG


OPERATION_MIME = 'application/x-signallab-operation'
NODE_WIDTH = 220
ROW_HEIGHT = 24


class OperationTree(QTreeWidget):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.wordWrap():
            self.wrap_labels()

    def wrap_labels(self):
        metrics = self.fontMetrics()
        viewport_width = self.viewport().width()
        for index in range(self.topLevelItemCount()):
            group = self.topLevelItem(index)
            for item in (group, *(group.child(i) for i in range(group.childCount()))):
                depth = 1 if item is group else 2
                width = max(24, viewport_width - depth * self.indentation() - 12)
                bounds = metrics.boundingRect(0, 0, width, 10000, Qt.TextFlag.TextWordWrap, item.text(0))
                hint = QSize(width, bounds.height() + 12)
                if item.sizeHint(0) != hint:
                    item.setSizeHint(0, hint)

    def mimeTypes(self):
        return [OPERATION_MIME]

    def mimeData(self, items):
        from PySide6.QtCore import QMimeData
        payload = QMimeData()
        if items and (key := items[0].data(0,Qt.ItemDataRole.UserRole)) in CATALOG:
            payload.setData(OPERATION_MIME,key.encode('ascii'))
        return payload


def wire_path(a, b):
    bend = max(36.,abs(b.x()-a.x())*.42)
    path = QPainterPath(a)
    path.cubicTo(a+QPointF(bend,0),b-QPointF(bend,0),b)
    return path


class Port(QGraphicsEllipseItem):
    def __init__(self, node, index, label, position, color):
        super().__init__(-5,-5,10,10,node)
        self.node, self.index = node,index
        self.setPos(position)
        self.setZValue(2)
        self.setPen(QPen(QColor(color),1.7))
        self.setBrush(QBrush(QColor(color if index is None else COLORS['panel'])))
        self.setToolTip(label + (' · Arrastrá para conectar' if index is None else ' · Cable o clic derecho para cargar un resultado'))
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.CrossCursor if index is None else Qt.CursorShape.PointingHandCursor)
        self._normal_pen = QPen(self.pen())

    def set_missing(self, missing):
        self._normal_pen.setColor(QColor(COLORS['amber' if missing else 'green']))
        self._normal_pen.setWidthF(2.5 if missing else 1.7)
        self.setPen(self._normal_pen)
        self.setBrush(QBrush(QColor(COLORS['amber' if missing else 'panel'])))

    def hoverEnterEvent(self,event):
        pen=QPen(self._normal_pen);pen.setWidthF(3.)
        self.setPen(pen)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self,event):
        self.setPen(self._normal_pen)
        super().hoverLeaveEvent(event)


class Block(QGraphicsRectItem):
    def __init__(self, graph, key, title, result, inputs, *, source=False, primary=False, terminal=False):
        super().__init__(0, 0, NODE_WIDTH, 0)
        self.key,self.graph = key,graph
        self.labels = []
        self.accent = COLORS['green' if source or primary else 'blue']
        self.issue = False
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
                      QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setBrush(QBrush(QColor(COLORS['panel'])))
        self.apply_border()
        header = QGraphicsPathItem(self)
        header.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        header.setPen(QPen(Qt.PenStyle.NoPen))
        header.setBrush(QBrush(QColor(COLORS['chrome'])))
        self.title = title
        self.heading = self.text(title, 13, 6, 'text', bold=True)
        header_height = self.heading.boundingRect().height() + 12
        path = QPainterPath()
        path.addRoundedRect(QRectF(1, 1, NODE_WIDTH-2, header_height), 10, 10)
        header.setPath(path)
        stripe = QGraphicsRectItem(3, 9, 3, header_height - 18, self)
        stripe.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        stripe.setPen(QPen(Qt.PenStyle.NoPen))
        stripe.setBrush(QBrush(QColor(self.accent)))
        self.warning = QGraphicsSimpleTextItem('!', self)
        self.warning.setFont(QFont('', 11, QFont.Weight.Bold))
        self.warning.setBrush(QBrush(QColor(COLORS['input'])))
        bounds = self.warning.boundingRect()
        self.warning.setPos(NODE_WIDTH-16.5-bounds.width()/2, 12.5-bounds.height()/2)
        self.warning.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.warning.hide()
        self.warning_background = QGraphicsEllipseItem(NODE_WIDTH-26, 3, 19, 19, self)
        self.warning_background.setBrush(QBrush(QColor(COLORS['amber'])))
        self.warning_background.setPen(QPen(Qt.PenStyle.NoPen))
        self.warning_background.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.warning_background.stackBefore(self.warning)
        self.warning_background.hide()
        subtitle = self.text(result, 13, header_height + 7, 'muted')
        y = subtitle.pos().y() + subtitle.boundingRect().height() + 6
        self.inputs=[]
        for i,label in enumerate(inputs):
            item = self.text(label, 13, y, 'text')
            text_height = item.boundingRect().height()
            self.inputs.append(Port(self, i, label, QPointF(0, y + text_height / 2), COLORS['green']))
            y += text_height + 6
        self.setRect(0, 0, NODE_WIDTH, y + 3)
        self.output = None if terminal else Port(self, None, result, QPointF(NODE_WIDTH, y / 2), self.accent)
        self.description = f'{key}\n{title}\n{result}'
        self.setToolTip(self.description)

    def paint(self, painter, option, widget=None):
        painter.setPen(self.pen())
        painter.setBrush(self.brush())
        painter.drawRoundedRect(self.rect(), 11, 11)

    def text(self, text, x, y, token, *, bold=False):
        item = QGraphicsTextItem(self)
        self.labels.append(item)
        item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        font = QFont()
        font.setBold(bold)
        item.setFont(font)
        item.document().setDocumentMargin(0)
        item.setTextWidth(NODE_WIDTH - (43 if bold else 27))
        item.setPlainText(text)
        item.setDefaultTextColor(QColor(COLORS[token]))
        item.setPos(x,y)
        return item

    def apply_border(self):
        color = COLORS['amber'] if self.issue else self.accent if self.isSelected() else COLORS['border']
        self.setPen(QPen(QColor(color), 3 if self.issue else 2.4 if self.isSelected() else 1.15))

    def itemChange(self, change, value):
        if self.scene() is not None:
            if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.issue:
                # Include the warning glyph, port outlines and antialiased stroke in the dirty region.
                bounds = self.boundingRect().united(self.childrenBoundingRect())
                self.scene().update(self.mapRectToScene(bounds).adjusted(-4, -4, 4, 4))
            elif change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
                self.graph.update_edges(self.key)
            elif change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
                self.apply_border()
        return super().itemChange(change,value)


class Edge(QGraphicsPathItem):
    def __init__(self, source, target):
        super().__init__()
        self.source,self.target = source,target
        self.setZValue(-1)
        self.setPen(QPen(QColor(COLORS['blue']),1.8))
        self.setToolTip(f'{source.node.key} → {target.node.key} · {target.toolTip()}')
        self.update_path()

    def update_path(self):
        end = self.target.scenePos()
        path = wire_path(self.source.scenePos(),end)
        path.moveTo(end+QPointF(-12,-5))
        path.lineTo(end+QPointF(-3,0))
        path.lineTo(end+QPointF(-12,5))
        self.setPath(path)


class WorkflowCanvas(DiagramView):
    moved = Signal()
    selected = Signal(str)
    operationDropped = Signal(str,QPointF)
    connectPorts = Signal(str,str,int)
    removeConnection = Signal(str,int)
    choosePortRecord = Signal(str,int)

    def __init__(self):
        super().__init__()
        self.setObjectName('workflowCanvas')
        self.setScene(QGraphicsScene(self))
        self.setAccessibleName('Diagrama del flujo')
        self.setToolTip('Arrastrá de una salida a una entrada. Ctrl+rueda acerca o aleja. Clic derecho en un cable para quitarlo.')
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.nodes = {}
        self.edges = defaultdict(list)
        self._drag_port = None
        self._rubber_wire = None
        self._building = False
        self._draft = None
        self.grid_enabled = True
        self.overview_enabled = False
        self._undo = []
        self._redo = []
        self._before_move = None
        from .workflow_overview import WorkflowOverview
        self.overview = WorkflowOverview(self)
        self.scene().selectionChanged.connect(self._selection)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.overview.position()

    def toggle_overview(self, enabled):
        self.overview_enabled = enabled
        self.overview.position()

    def toggle_grid(self, enabled):
        self.grid_enabled = enabled
        self.viewport().update()

    def _selection(self):
        if not self._building and (items := self.scene().selectedItems()):
            self.selected.emit(items[0].key)

    def drawBackground(self, painter, rect):
        painter.fillRect(rect, QColor(COLORS['report']))
        if not self.grid_enabled:
            return
        step = 24 if self.transform().m11() >= .55 else 48
        dots = QPolygonF([QPointF(x,y)
                         for x in range(step*floor(rect.left()/step),int(rect.right())+1,step)
                         for y in range(step*floor(rect.top()/step),int(rect.bottom())+1,step)])
        color = QColor(COLORS['muted'])
        color.setAlpha(65)
        painter.setPen(QPen(color,1.2))
        painter.drawPoints(dots)

    def select(self, key):
        self._building = True
        try:
            self.scene().clearSelection()
            if key in self.nodes:
                self.nodes[key].setSelected(True)
        finally:
            self._building = False

    def positions(self):
        return {key:node.pos() for key,node in self.nodes.items()}

    def rebuild(self, draft, describe_source, *, selection='', positions=None):
        from .workflow_capabilities import LIVE_MONITORS
        old = self.positions() if positions is None else positions
        self._draft = draft
        self._undo.clear()
        self._redo.clear()
        self._before_move = None
        self._building = True
        self._drag_port = self._rubber_wire = None
        self.viewport().unsetCursor()
        self.nodes.clear()
        self.edges.clear()
        self.scene().clear()
        self.scene().setBackgroundBrush(QBrush(QColor(COLORS['report'])))
        try:
            for name in draft.inputs:
                self.add_block(Block(self,name,name,describe_source(name),(),source=True))
            for step in draft.steps:
                doc = CATALOG[step['operation']]
                result = doc.result
                if step['id'] in draft.outputs:
                    result = 'Salida · '+result
                inputs = [doc.input_name(i) for i in range(len(step['inputs']))]
                self.add_block(Block(self,step['id'],doc.name,result,inputs,primary=step['id'] in draft.outputs,
                                     terminal=step['operation'] in LIVE_MONITORS))
            for step in draft.steps:
                node = self.nodes[step['id']]
                for i, name in enumerate(step['inputs']):
                    if name in self.nodes and self.nodes[name].output is not None:
                        edge = Edge(self.nodes[name].output,node.inputs[i])
                        self.scene().addItem(edge)
                        self.edges[name].append(edge)
                        self.edges[node.key].append(edge)
            self.arrange(old)
        finally:
            self._building = False
        self.select(selection)

    def add_block(self, node):
        self.nodes[node.key] = node
        self.scene().addItem(node)

    def record_move(self, before):
        if not self._building and before is not None and before != self.positions():
            self._undo.append(before)
            del self._undo[:-40]
            self._redo.clear()
            self.moved.emit()

    def restore_positions(self, source, destination):
        if not source:
            return
        destination.append(self.positions())
        for key, point in source.pop().items():
            self.nodes[key].setPos(point)
        self.fit_scene(reset_zoom=False)

    def undo_layout(self):
        self.restore_positions(self._undo, self._redo)

    def redo_layout(self):
        self.restore_positions(self._redo, self._undo)

    def arrange_selection(self, mode):
        nodes = self.scene().selectedItems()
        if len(nodes) < 2:
            return
        before = self.positions()
        if mode == 'left':
            x = min(node.x() for node in nodes)
            for node in nodes:
                node.setX(x)
        elif mode == 'top':
            y = min(node.y() for node in nodes)
            for node in nodes:
                node.setY(y)
        elif mode == 'space' and len(nodes) >= 3:
            nodes.sort(key=lambda node: node.y())
            distance = nodes[-1].y() - nodes[0].y()
            gap = (distance - sum(node.rect().height() for node in nodes[:-1])) / (len(nodes) - 1)
            y = nodes[0].y()
            for node in nodes:
                node.setY(y)
                y += node.rect().height() + max(12, gap)
        self.record_move(before)

    def arrange(self, keep=None):
        if self._draft is None:
            return
        before = None if self._building else self.positions()
        keep = keep or {}
        depths = {name:0 for name in self._draft.inputs}
        for step in self._draft.steps:
            depths[step['id']] = 1 + max((depths.get(name,-1) for name in step['inputs']),default=-1)
        vertical = defaultdict(lambda:36.)
        occupied = [self.nodes[name].rect().translated(point) for name,point in keep.items() if name in self.nodes]
        for key,node in self.nodes.items():
            depth = depths[key]
            if key in keep:
                node.setPos(keep[key])
                continue
            point = QPointF(36+depth*(NODE_WIDTH+84),vertical[depth])
            while any(rect.intersects(node.rect().translated(point)) for rect in occupied):
                point += QPointF(0,ROW_HEIGHT)
            node.setPos(point)
            vertical[depth] = point.y()+node.rect().height()+34
        self.fit_scene(reset_zoom=False)
        self.record_move(before)

    def zoom(self, factor):
        if .2 <= self.transform().m11()*factor <= 4:
            self.scale(factor,factor)
            self.overview.refresh()

    def fit_scene(self, *, reset_zoom=True):
        bounds = self.scene().itemsBoundingRect().adjusted(-32,-32,32,32)
        self.scene().setSceneRect(bounds.united(QRectF(0,0,500,400)))
        if reset_zoom and self.nodes:
            self.resetTransform()
            scale = min(1.,max(.2,min(self.viewport().width()/bounds.width(),self.viewport().height()/bounds.height())))
            self.scale(scale,scale)
            self.centerOn(bounds.center())
        self.overview.refresh()

    def update_edges(self, name):
        for edge in self.edges.get(name,()):
            edge.update_path()

    def set_issues(self, names):
        for name,node in self.nodes.items():
            node.issue = name in names
            connected = {edge.target.index for edge in self.edges.get(name, ()) if edge.target.node is node}
            for port in node.inputs:
                port.set_missing(node.issue and port.index not in connected)
            node.warning_background.setVisible(node.issue)
            node.warning.setVisible(node.issue)
            message = names.get(name, '')
            node.setToolTip(f'{node.description}\n\n{message}' if message else node.description)
            node.apply_border()

    def mousePressEvent(self, event):
        target = self.itemAt(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton:
            self._before_move = self.positions()
        if event.button() == Qt.MouseButton.LeftButton and isinstance(target,Port) and target.index is None:
            self._drag_port = target
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
            self._rubber_wire = self.scene().addPath(QPainterPath(),QPen(QColor(COLORS['green']),2,Qt.PenStyle.DashLine))
            self._rubber_wire.setZValue(-1)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_port is not None:
            self._rubber_wire.setPath(wire_path(self._drag_port.scenePos(),self.mapToScene(event.position().toPoint())))
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.record_move(self._before_move)
            self._before_move = None
        if self._drag_port is None:
            super().mouseReleaseEvent(event)
            self.fit_scene(reset_zoom=False)
            return
        origin = self._drag_port.node.key
        self.scene().removeItem(self._rubber_wire)
        self._drag_port = self._rubber_wire = None
        self.viewport().unsetCursor()
        port = self.itemAt(event.position().toPoint())
        if isinstance(port,Port) and port.index is not None:
            self.connectPorts.emit(origin,port.node.key,port.index)
        event.accept()

    def contextMenuEvent(self, event):
        items = self.items(event.pos())
        edge = next((item for item in items if isinstance(item,Edge)),None)
        port = next((item for item in items if isinstance(item,Port) and item.index is not None),None)
        port = edge.target if edge is not None else port
        if port is None:
            super().contextMenuEvent(event)
            return
        menu = QMenu(self)
        load = menu.addAction('Cargar resultado del proyecto…')
        remove = menu.addAction('Desconectar entrada')
        remove.setEnabled(any(edge.target is port for edge in self.edges.get(port.node.key, ())))
        selected = menu.exec(event.globalPos())
        menu.deleteLater()
        if self.nodes.get(port.node.key) is not port.node:
            return
        if selected is load:
            self.choosePortRecord.emit(port.node.key,port.index)
        elif selected is remove:
            self.removeConnection.emit(port.node.key,port.index)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(OPERATION_MIME):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(OPERATION_MIME):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasFormat(OPERATION_MIME):
            key = bytes(event.mimeData().data(OPERATION_MIME)).decode('ascii',errors='replace')
            if key in CATALOG:
                self.operationDropped.emit(key,self.mapToScene(event.position().toPoint()))
                event.acceptProposedAction()
        else:
            super().dropEvent(event)
