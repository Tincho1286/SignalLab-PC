"""Linked A/B data cursors, with a separate readable measurement table."""
from collections import Counter
from math import ceil, floor, hypot, isfinite
import numpy as np
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QActionGroup, QColor, QIcon, QImage, QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QMenu,QPushButton,QToolButton,QTableWidget,QTableWidgetItem,QHeaderView,QSizePolicy,QToolTip
from matplotlib.colors import to_hex
from matplotlib.lines import Line2D
from matplotlib.artist import Artist
from matplotlib.backend_bases import MouseButton
from .probe_data import (LocusPointer, Trace, collect, compatible, figure_revision, linked_eye_readings, nearest_reading,
                         readable_axes, readings, trace_name)
from .signal_plot import horizontal_axis_name, vertical_axis_name
from .theme_tokens import COLORS as C
from .uniform_axis import sample_index


def number(value):
    if isinstance(value,(int,np.integer)):return str(value)
    if np.isinf(value):return '−∞' if value<0 else '∞'
    return 'No definido' if not isfinite(value) else format(value,'.12g')


def _ordinate(trace,point):
    return trace.scientific_value(point) if isinstance(trace,Trace) else point[1]


def _measurement(trace,point):
    if getattr(trace,'projected',False):return trace.measurement(point)
    values=(point[0],_ordinate(trace,point))
    return values+(point[2],) if getattr(trace,'cell_values',False) else values


class ProbeArtist(Artist):
    """An overlay, deliberately excluded from Axes.relim and trace discovery."""
    _signallab_probe=True
    def __init__(self,axis,line):
        super().__init__();self.line=line;self.set_animated(True);self.set_visible(False);self.set_in_layout(False);self.set_zorder(100)
        axis.add_artist(self);line.axes=axis;line.set_figure(axis.figure);line.set_clip_path(axis.patch)
    def draw(self,renderer):
        if self.get_visible():self.line.draw(renderer)
    def set_data(self,x,y):self.line.set_data(x,y)
    def set_xdata(self,x):self.line.set_xdata(x)


class ProbeReadout(QLabel):
    def event(self,event):
        if event.type()==QEvent.Type.ToolTip and self.text():
            QToolTip.showText(event.globalPos(),self.text(),self)
            return True
        return super().event(event)


class FractionalCanvasPaint(QObject):
    """Keep one physical raster origin while Qt clips to the dirty region."""

    def eventFilter(self, canvas, event):
        if event.type() != QEvent.Type.Paint or float(canvas.device_pixel_ratio).is_integer():
            return False
        canvas._draw_idle()
        renderer = getattr(canvas, 'renderer', None)
        if renderer is None:
            return False
        buffer = renderer.buffer_rgba()
        height, width, _ = buffer.shape
        image = QImage(buffer, width, height, buffer.strides[0], QImage.Format.Format_RGBA8888)
        image.setDevicePixelRatio(canvas.device_pixel_ratio)
        with QPainter(canvas) as painter:
            painter.eraseRect(event.rect())
            painter.drawImage(QPoint(0, 0), image)
            canvas._draw_rect_callback(painter)
        return True


class PlotProbe:
    def __init__(self,canvas,toolbar,layout):
        self.canvas=canvas;self.toolbar=toolbar;self.traces=[];self.signature=None;self.background=None
        self._fractional_paint = FractionalCanvasPaint(canvas)
        canvas.installEventFilter(self._fractional_paint)
        self.a=None;self.b=None;self.live={};self.active_axis=None;self.artists=[];self.enabled=True;self.exporting=False;self._dragging=None;self.inspector=None;self.readings_dock=None
        self._pending_motion=None
        self._overlay_bounds={}
        self._active_artists={}
        self._axis_traces={}
        self._linked_traces={}
        self._axis_labels={}
        self._readout_buttons=None
        self._has_sample_source=False
        self._cell_columns=False
        self._motion_frame=QTimer(canvas)
        self._motion_frame.setSingleShot(True)
        self._motion_frame.setTimerType(Qt.TimerType.PreciseTimer)
        self._motion_frame.timeout.connect(self.update_motion_frame)
        self._table_frame=QTimer(canvas)
        self._table_frame.setSingleShot(True)
        self._table_frame.timeout.connect(self.refresh_reading_panel)
        self.a_key = self.b_key = self.live_key = None
        self.unavailable_key = None
        self.preferred_trace = None
        self.trace_by_key = {}
        self.curve_actions = {}
        self.last_position = None
        self.sample = None
        self.sample_points = {}
        self.widget=QWidget();self.widget.setObjectName('cursorPanel');box=QVBoxLayout(self.widget);box.setContentsMargins(8,4,8,6);box.setSpacing(4)
        from .figure_controls import WrappedControls
        strip=QWidget();policy=QSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Minimum);policy.setHeightForWidth(True);strip.setSizePolicy(policy);row=WrappedControls(strip);row.setContentsMargins(0,0,0,0)
        self.hint=ProbeReadout();self.hint.setObjectName('cursorReadout');self.hint.setAccessibleName('Coordenadas del cursor');self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setToolTip('Mové el mouse para leer un punto. En un gráfico de análisis, un clic fija A y otro fija B. En un editor, usá los botones Fijar A/B.')
        self.hint.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        box.addWidget(self.hint)
        self.curve_button = QToolButton()
        self.curve_button.setObjectName('cursorCurveMenu')
        self.curve_button.setAccessibleName('Elegir la curva de referencia del cursor')
        self.curve_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.curve_menu = QMenu(self.curve_button)
        self.curve_group = QActionGroup(self.curve_menu)
        self.curve_button.setMenu(self.curve_menu)
        self.curve_button.hide()
        self.pin_a=QPushButton('Fijar A');self.pin_b=QPushButton('Fijar B');self.reset=QPushButton('Seguir');self.pin_b.setEnabled(False)
        self.table_toggle=QToolButton();self.table_toggle.setText('Tabla A/B');self.table_toggle.setCheckable(True);self.table_toggle.setToolTip('Mostrar las lecturas de todos los paneles. Se abre al fijar el primer cursor.')
        self.copy=QPushButton('Copiar');self.copy.setToolTip('Copiar las lecturas con toda la precisión disponible, como tabla.');self.copy.clicked.connect(self.copy_values)
        self.to_values = QPushButton('Ver en Valores')
        self.to_values.setToolTip('Abre la fila de una lectura o muestra marcada en la tabla del resultado.')
        self.to_values.clicked.connect(self.open_values)
        self.remove_sample = QPushButton('Quitar marca')
        self.remove_sample.clicked.connect(self.clear_sample)
        for button in (self.curve_button,self.pin_a,self.pin_b,self.reset,self.table_toggle,self.copy,self.to_values,self.remove_sample):row.addWidget(button)
        box.addWidget(strip)
        self.sample_note = QLabel()
        self.sample_note.setObjectName('sampleReadout')
        self.sample_note.setTextFormat(Qt.TextFormat.PlainText)
        self.sample_note.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        box.addWidget(self.sample_note)
        self.table=QTableWidget(0,7);self.table.setHorizontalHeaderLabels(['Panel / traza','x A','y A','x B','y B','Δx (B−A)','Δy (B−A)'])
        self.table.setObjectName('cursorTable');self.table.setAccessibleName('Mediciones de los cursores A y B');self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers);self.table.verticalHeader().hide();self.table.verticalHeader().setDefaultSectionSize(24)
        header=self.table.horizontalHeader()
        header.setDefaultSectionSize(108)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self.table.setToolTip('A y B leen puntos de las trazas, sin interpolar. Los valores completos están en la descripción de cada celda. Δy usa la representación dibujada; una fase principal puede saltar 2π. Seguir libera ambos cursores.');box.addWidget(self.table);layout.addWidget(self.widget)
        self.set_inline_table_height()
        from PySide6.QtGui import QAction
        self.action=QAction('Cursores',toolbar);self.action.setCheckable(True);self.action.setChecked(True);self.action.setToolTip('Leer puntos y medir diferencias con cursores A/B. Clic fija A; otro clic o Mayús+clic fija B. Esc libera los cursores.');toolbar.addAction(self.action)
        self.inspect_action=QAction('Curvas y medidas',toolbar);self.inspect_action.setCheckable(True);self.inspect_action.setToolTip('Ver la definición de una curva, medir sus extremos y ubicar un punto.');self.inspect_action.toggled.connect(self.set_inspector_visible);toolbar.addAction(self.inspect_action)
        from .design import icon
        self.action.setIcon(icon('cursor'));self.inspect_action.setIcon(icon('measure'))
        self.action.toggled.connect(self.toggle);self.pin_a.clicked.connect(lambda:self.pin('a'));self.pin_b.clicked.connect(lambda:self.pin('b'));self.reset.clicked.connect(self.clear)
        self.table_toggle.toggled.connect(lambda _:self.refresh_reading_panel());self.table_toggle.clicked.connect(self.open_readings_tab);self.refresh_reading_panel()
        for event,handler in [('draw_event',self.drawn),('resize_event',self.resized),('motion_notify_event',self.motion),('axes_leave_event',self.leave_axis),('figure_leave_event',self.leave_axis),('button_press_event',self.press),('button_release_event',self.release),('key_press_event',self.key)]:canvas.mpl_connect(event,handler)
        canvas._signallab_probe=self

    def copy_values(self):
        from PySide6.QtWidgets import QApplication
        self.flush_motion()
        self.build_readings_table()
        headers=[self.table.horizontalHeaderItem(c).text() for c in range(self.table.columnCount())]
        rows=['\t'.join(headers)]
        for r in range(self.table.rowCount()):rows.append('\t'.join(self.table.item(r,c).toolTip() if self.table.item(r,c).text()!='—' else '' for c in range(self.table.columnCount())))
        QApplication.clipboard().setText('\n'.join(rows))

    def toggle(self,enabled):
        self.enabled=enabled;self.widget.setVisible(enabled)
        if not enabled:
            self.discard_motion()
        self.paint()

    def clear(self):
        self.release(None);self.flush_motion();self.a=None;self.b=None;self.a_key=None;self.b_key=None;self.update()

    def refresh_curve_choices(self):
        self.curve_menu.clear()
        self.curve_actions.clear()
        ordinary = [trace for trace in self.traces if isinstance(trace, Trace)]
        counts = Counter(trace.axis for trace in ordinary)
        choices = [trace for trace in ordinary if counts[trace.axis] > 1]
        self.curve_button.setVisible(bool(choices))
        if not choices:
            self.preferred_trace = None
            return
        auto = self.curve_menu.addAction('Automática · más cercana al puntero')
        self.curve_actions[None] = auto
        self.curve_menu.addSeparator()
        for trace in choices:
            action = self.curve_menu.addAction(trace_name(trace))
            if hasattr(trace.artist, 'get_color'):
                swatch = QPixmap(14, 8)
                swatch.fill(QColor(to_hex(trace.artist.get_color())))
                action.setIcon(QIcon(swatch))
            self.curve_actions[trace.key] = action
        for key, action in self.curve_actions.items():
            action.setCheckable(True)
            self.curve_group.addAction(action)
            action.triggered.connect(lambda checked=False, chosen=key: self.choose_curve(chosen))
        if self.preferred_trace not in self.curve_actions:
            self.preferred_trace = None
        self.update_curve_button()

    def update_curve_button(self):
        trace = self.trace_by_key.get(self.preferred_trace)
        name = trace.label if trace is not None else 'Automática'
        label = self.curve_button.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 124)
        self.curve_button.setText(f'Curva · {label}')
        self.curve_button.setToolTip(f'Curva de referencia · {trace_name(trace) if trace is not None else name}')
        self.curve_actions[self.preferred_trace].setChecked(True)

    def choose_curve(self, key):
        if key not in self.curve_actions:
            return
        self.preferred_trace = key
        self.update_curve_button()
        if self.last_position is not None:
            self.read_position(*self.last_position)
        if key is not None and self.inspector is not None and self.inspector.isVisible():
            self.inspector.select_trace(key)
        self.update()

    def refresh_reading_panel(self, *, defer_table=False):
        self.update_readout()
        dock = self.readings_dock
        reading_tab = dock is not None and dock.tabs.currentWidget() is dock.readings_page
        opened = reading_tab if dock is not None else self.table_toggle.isChecked()
        if opened and defer_table:
            if not self._table_frame.isActive():self._table_frame.start(80)
            return
        self._table_frame.stop()
        if opened:
            self.build_readings_table()
        rows = self.table.rowCount() if opened else 0
        # Cursor enter/leave notifications must never change the space the
        # table takes from the canvas. Only an explicit toggle changes it.
        self.table.setVisible(opened)
        if dock is not None:
            dock.readings_hint.setVisible(not rows)

    def set_inline_table_height(self):
        height = self.table.horizontalHeader().sizeHint().height()
        height += 3 * self.table.verticalHeader().defaultSectionSize()
        height += self.table.horizontalScrollBar().sizeHint().height() + 4
        self.table.setFixedHeight(height)

    def set_readout(self, text):
        if self.hint.text()!=text:
            self.hint.setText(text)

    def update_readout(self):
        has_live,has_fixed,has_sample=bool(self.live),self.a is not None,bool(self.sample_points)
        table=getattr(self.canvas,'_signallab_sample_table',None)
        state=has_live,has_fixed,has_sample,table is not None and self._has_sample_source
        if state!=self._readout_buttons:
            self._readout_buttons=state
            self.pin_a.setEnabled(has_live)
            self.pin_b.setEnabled(has_fixed and has_live)
            self.reset.setEnabled(has_fixed)
            self.copy.setEnabled(has_fixed or has_live)
            self.to_values.setVisible(state[-1])
            self.to_values.setEnabled(has_sample or has_live or has_fixed)
            self.remove_sample.setVisible(has_sample)
            self.sample_note.setVisible(has_sample)
        if self._dragging == 'a':
            status = 'Moviendo A'
        elif self._dragging == 'b':
            status = 'Moviendo B'
        elif self.a is not None and self.b is not None:
            status = 'A y B fijos'
        elif self.a is not None:
            status = 'A fijo · B libre'
        else:
            status = 'Lectura libre'
        if self._dragging == 'a':
            points, key = self.a, self.a_key
        else:
            points, key = (self.b, self.b_key) if self.b is not None else (self.live, self.live_key)
        trace = self.trace_by_key.get(key)
        if trace is None or not points or key not in points:
            empty = 'Usá Fijar A/B para medir en el editor' if getattr(self.canvas,'_signallab_editable',False) else 'Mové el puntero sobre la figura'
            unavailable = self.trace_by_key.get(self.unavailable_key)
            text = f'{unavailable.label} · Sin punto en esta posición' if unavailable is not None else empty if self.a is None else status
            self.set_readout(text)
            return
        axis = trace.axis
        point = points[key]
        label,ordinate=self._axis_labels.get(axis,('x','y'))
        reference = f'  ·  {trace.label}' if key in self.curve_actions or isinstance(trace, Trace) and trace.spatial else ''
        measures=_measurement(trace,point)
        reading = f'{status}{reference}  ·  {label} = {number(measures[0])}  ·  {ordinate} = {number(measures[1])}'
        if getattr(trace,'cell_values',False):
            prefix=trace.label if getattr(trace,'projected',False) else 'Valor'
            reading += f'  ·  {prefix} = '+number(measures[2])
        describe = None if getattr(trace,'projected',False) else getattr(trace, 'describe', None)
        context = describe(point) if describe is not None else ''
        if context:
            reading += '  ·  ' + context
        self.set_readout(reading)

    def dock_readings(self, inspector):
        if inspector is self.readings_dock:
            return
        if self.readings_dock is not None:
            self.readings_dock.tabs.currentChanged.disconnect(self.readings_tab_changed)
        self.readings_dock = inspector
        if inspector is None:
            self.widget.layout().addWidget(self.table)
            self.set_inline_table_height()
            self.table_toggle.setToolTip('Mostrar las lecturas debajo del gráfico.')
        else:
            self.table.setMinimumHeight(0)
            self.table.setMaximumHeight(inspector.maximumHeight())
            inspector.readings_layout.addWidget(self.table, 1)
            inspector.tabs.currentChanged.connect(self.readings_tab_changed)
            self.table_toggle.setToolTip('Abrir las lecturas A/B en Curvas y medidas.')
        self.refresh_reading_panel()

    def readings_tab_changed(self, _):
        self.refresh_reading_panel()

    def open_readings_tab(self):
        if self.readings_dock is not None:
            self.readings_dock.tabs.setCurrentWidget(self.readings_dock.readings_page)
            self.table_toggle.setChecked(True)

    def open_inspector(self):
        if self.inspect_action.isChecked():
            self.set_inspector_visible(True)
        else:
            self.inspect_action.setChecked(True)

    def set_inspector_visible(self, visible):
        window = self.canvas._signallab_window
        embedded = hasattr(window, 'attach_inspector')
        if visible and self.inspector is None:
            from .plot_inspector_dialog import PlotInspector
            self.inspector = PlotInspector(self, window, embedded=embedded)
            self.inspector.dismissed.connect(lambda: self.inspect_action.setChecked(False))
            if embedded:
                window.attach_inspector(self.inspector)
        if self.inspector is None:
            return
        if embedded:
            if visible:
                window.focus_action.setChecked(False)
                if not window.isVisible():
                    from .plot_view import enlarge_plot
                    enlarge_plot(self.canvas, window)
            window.show_inspector(visible)
        else:
            self.inspector.setVisible(visible)
            if visible:
                self.inspector.raise_()
                self.inspector.activateWindow()

    def focus(self,trace,coordinate,target='live'):
        from .plot_inspection import nearest
        if trace.key not in {t.key for t in self.traces}:raise ValueError('La figura cambió. Elegí nuevamente la curva.')
        if target not in ('live','a','b'):raise ValueError('Cursor no reconocido.')
        if target=='b' and self.a is None:raise ValueError('Primero colocá el cursor A.')
        index,x,y=nearest(trace,coordinate);base=getattr(trace.axis,'_signallab_index_origin',0);position=x-base
        self.action.setChecked(True)
        self.active_axis = trace.axis
        self.live = readings(self._axis_traces.get(trace.axis, ()), trace.axis, position, y)
        self.live.update(readings(self._linked_traces.get(trace.axis, ()), trace.axis, position, y, magnetic=True))
        self.last_position = trace.axis, position, y
        self.live[trace.key] = x, y
        self.live_key = trace.key
        self.unavailable_key = None
        if target=='live':self.a=None;self.b=None;self.a_key=None;self.b_key=None;self.pin_b.setEnabled(False)
        elif target=='a':
            first_pin=self.a is None
            self.a=dict(self.live)
            self.a_key = self.live_key
            if first_pin:self.table_toggle.setChecked(True)
        else:self.b=dict(self.live);self.b_key=self.live_key
        self.pan_to(trace.axis, position)
        self.update();self.canvas.draw_idle();return index,x,y

    def pan_to(self, axis, position):
        low, high = axis.get_xlim()
        if min(low, high) <= position <= max(low, high):
            return
        if axis.get_xscale() == 'log' and position <= 0:
            return
        transform = axis.xaxis.get_transform()
        first, last, center = transform.transform(np.array([low, high, position]))
        shift = center - (first / 2 + last / 2)
        with np.errstate(over='ignore', invalid='ignore'):
            bounds = transform.inverted().transform(np.array([first + shift, last + shift]))
        if np.isfinite(bounds).all() and bounds[0] != bounds[1]:
            self.toolbar.push_current()
            axis.set_xlim(*bounds)
            self.toolbar.push_current()

    def refresh_sample(self):
        self.sample_points = {}
        if self.sample is None:
            return
        series, values, row = self.sample
        table = self.canvas._signallab_sample_table
        if series >= len(table.signals) or table.signals[series].values is not values:
            self.sample = None
            return
        for trace in self.traces:
            link = getattr(trace, 'sample_source', None)
            if link is not None and table.series_index(link[0]) == series:
                self.sample_points[trace.key] = trace.sample_point(row)
        if not self.sample_points:
            self.sample = None

    def focus_sample(self, source, row):
        series = self.canvas._signallab_sample_table.series_index(source)
        if series < 0 or not 0 <= row < source.values.size:
            return False
        self.sample = (series, source.values, row)
        self.refresh_sample()
        if not self.sample_points:
            return False
        trace = next(item for item in self.traces if item.key in self.sample_points)
        coordinate = self.sample_points[trace.key][0]
        self.action.setChecked(True)
        self.pan_to(trace.axis, coordinate - getattr(trace.axis, '_signallab_index_origin', 0))
        self.update()
        self.canvas.draw_idle()
        return True

    def clear_sample(self):
        self.sample = None
        self.sample_points.clear()
        self.update()

    def available_value_rows(self, table):
        readings_by_label = (('Muestra marcada', self.sample_points), ('Cursor A', self.a),
                             ('Cursor B', self.b), ('Lectura', self.live))
        traces = sorted(self.traces, key=lambda trace: trace.axis is not self.active_axis)
        rows = {}
        for label, points in readings_by_label:
            if not points:
                continue
            for trace in traces:
                link = getattr(trace, 'sample_source', None)
                if link is None or trace.key not in points:
                    continue
                source, component = link
                series = table.series_index(source)
                if series < 0:
                    continue
                coordinate = points[trace.key][0]
                row = sample_index(source, coordinate)
                if row is not None and (series, row) not in rows:
                    caption = f'{label} · {table.selector.itemText(series)} · {number(coordinate)}'
                    rows[series, row] = (caption, source, row, component)
        return list(rows.values())

    def open_values(self):
        table = getattr(self.canvas, '_signallab_sample_table', None)
        if table is None:
            return
        rows = self.available_value_rows(table)
        if not rows:
            self.hint.setText('Las lecturas actuales no tienen una fila en Valores.')
            return
        if len(rows) == 1:
            selected = rows[0]
        else:
            menu = QMenu(self.to_values)
            entries = {menu.addAction(row[0]): row for row in rows}
            selected = entries.get(menu.exec(self.to_values.mapToGlobal(self.to_values.rect().bottomLeft())))
            menu.deleteLater()
        if selected is not None and table.show_plot_sample(*selected[1:]):
            window = table.window()
            self.canvas._signallab_window.hide()
            window.raise_()
            window.activateWindow()
            table.table.setFocus()

    def resized(self,event):
        self.background=None
        self.discard_motion()

    def pin(self,which):
        self.flush_motion()
        if not self.live:return
        if which=='a':
            first_pin=self.a is None
            self.a=dict(self.live);self.a_key=self.live_key;self.b=None;self.b_key=None
            if first_pin:self.table_toggle.setChecked(True)
        elif self.a is not None:
            if self.a.keys()&self.live.keys():
                self.b=dict(self.live);self.b_key=self.live_key
            else:
                self.a=dict(self.live);self.a_key=self.live_key;self.b=None;self.b_key=None
        self.update()

    def key(self,event):
        if event.key=='escape':self.clear()
        elif self.enabled and event.key in ('left','right') and not self.toolbar.mode:
            for target,points,key in (('b',self.b,self.b_key),('a',self.a,self.a_key),('live',self.live,self.live_key)):
                trace=self.trace_by_key.get(key)
                if trace is not None and not getattr(trace,'spatial',True) and points is not None and key in points:
                    from .plot_inspection import adjacent
                    try:self.focus(trace,adjacent(trace,points[trace.key][0],-1 if event.key=='left' else 1),target)
                    except ValueError:pass
                    break

    def press(self,event):
        if not self.can_read(event) or event.button!=1 or getattr(self.canvas,'_signallab_editable',False):return
        if event.inaxes.name=='3d' or (getattr(event.inaxes,'_signallab_owns_click',False) and event.key!='shift'):
            return
        hits=[]
        tolerance=7*self.canvas.device_pixel_ratio
        if event.key!='shift':
            for target,points,key in (('a',self.a,self.a_key),('b',self.b,self.b_key)):
                if not points or key not in points:continue
                local=next((trace for trace in self._axis_traces.get(event.inaxes,()) if trace.key in points),None)
                if local is None:continue
                trace=self.trace_by_key[key]
                coordinate=points[key][0]
                y=points[key if trace.axis is event.inaxes else local.key][1]
                base=getattr(event.inaxes,'_signallab_index_origin',0)
                if trace.spatial:
                    px, py = event.inaxes.transData.transform((coordinate-base,y))
                    distance = hypot(px-event.x,py-event.y)
                    if distance <= tolerance:
                        hits.append((distance,target))
                    continue
                pixel=event.inaxes.get_xaxis_transform().transform((coordinate-base,.5))
                distance=abs(pixel[0]-event.x)
                if distance<=tolerance:
                    plotted_y=event.inaxes.transData.transform((coordinate-base,y))[1]
                    vertical=min(abs(plotted_y-event.y),100) if np.isfinite(plotted_y) else 100
                    hits.append((distance+vertical/1000,target))
        if hits:
            self.discard_motion()
            self._dragging=min(hits)[1]
            key = self.a_key if self._dragging == 'a' else self.b_key
            spatial = getattr(self.trace_by_key.get(key), 'spatial', False)
            self.canvas.setCursor(Qt.CursorShape.SizeAllCursor if spatial else Qt.CursorShape.SizeHorCursor)
            return
        self.motion(event,force=True)
        if self.a is None:self.pin('a')
        elif self.b is None or event.key=='shift':self.pin('b')
        else:self.pin('a')

    def release(self,event):
        if self._dragging is not None:
            pending=self.discard_motion()
            latest=event if self.can_read(event) else pending
            if latest is not None:
                self.read_position(latest.inaxes,latest.xdata,latest.ydata)
                self.save_drag_position()
            self._dragging=None
            self.canvas.unsetCursor()
            self.update()

    def save_drag_position(self):
        if self.live:
            if self._dragging=='a':self.a=dict(self.live);self.a_key=self.live_key
            else:self.b=dict(self.live);self.b_key=self.live_key

    def read_position(self, axis, x, y):
        self.active_axis = axis
        self.last_position = axis, x, y
        local=self._axis_traces.get(axis,())
        linked=self._linked_traces.get(axis,())
        points = readings(local, axis, x, y, magnetic=True)
        reference = self.a_key if self._dragging == 'a' else self.b_key if self._dragging == 'b' else self.preferred_trace
        self.unavailable_key = None
        requested = self.trace_by_key.get(reference)
        automatic_drag = (self._dragging is not None and getattr(requested, 'spatial', False)
                          and reference!=self.preferred_trace)
        if requested is not None and compatible(axis,requested.axis) and not automatic_drag:
            if requested.axis is not axis:
                points.update(readings((requested,),axis,x,y,magnetic=True))
            if reference not in points:
                self.live, self.live_key = {}, None
                self.unavailable_key = reference
                return
        else:
            reference = nearest_reading(local, points, axis, x, y)
        if reference is None:
            self.live,self.live_key={},None
            return
        trace = self.trace_by_key.get(reference)
        point = points[reference]
        position = x if trace.spatial else point[0]-getattr(axis,'_signallab_index_origin',0)
        # Resolve linked panels once, after selecting the anchor on the hovered panel.
        if position!=x:
            others=(candidate for candidate in local if candidate is not trace and not candidate.spatial)
            points={key:value for key,value in points.items() if self.trace_by_key[key].spatial}
            points.update(readings(others,axis,position,y,magnetic=True))
        points.update(readings(linked,axis,position,y,magnetic=True))
        points[reference]=point
        if getattr(trace.artist,'_signallab_probe_eye',None) is not None:
            points.update(linked_eye_readings(linked,trace,point))
        self.live, self.live_key = points, reference

    def can_read(self,event):
        return (event is not None and self.enabled and not self.toolbar.mode and
                event.inaxes in self._axis_traces and event.xdata is not None and event.ydata is not None)

    def motion(self,event,force=False):
        if not self.can_read(event):return
        if getattr(getattr(self.canvas,'_signallab_root_editor',None),'drag',None) is not None:return
        if event.inaxes.name=='3d' and getattr(event,'buttons',None):return
        if force:
            self.discard_motion()
            self.apply_motion(event)
            return
        if self._motion_frame.isActive() or (self.b is not None and self._dragging is None):
            self._pending_motion=event
        else:
            self._motion_frame.start(16)
            self.apply_motion(event,defer_table=True)

    def discard_motion(self):
        self._motion_frame.stop()
        event,self._pending_motion=self._pending_motion,None
        return event

    def leave_axis(self,event):
        self.discard_motion()
        for trace in self._axis_traces.get(event.inaxes or self.active_axis,()):
            reset = getattr(trace, 'reset_hover', None)
            if reset is not None:
                reset()
        self.live={}
        self.live_key=None
        self.last_position=None
        self.update()

    def flush_motion(self):
        event=self.discard_motion()
        if self.can_read(event):
            self.apply_motion(event,defer_table=True)

    def update_motion_frame(self):
        event,self._pending_motion=self._pending_motion,None
        if self.can_read(event) and (self.b is None or self._dragging is not None):
            self._motion_frame.start(16)
            self.apply_motion(event,defer_table=True)

    def apply_motion(self,event,*,defer_table=False):
        previous=(self.active_axis,self.live,self.live_key,self.unavailable_key)
        self.read_position(event.inaxes,event.xdata,event.ydata)
        if not self.live:
            if self.b is not None:return
            if previous!=(self.active_axis,self.live,self.live_key,self.unavailable_key):self.update(defer_table=defer_table)
            if self.unavailable_key is not None:return
            text=('Acercá el cursor a un vértice de la malla para leerlo.' if event.inaxes.name=='3d'
                  else event.inaxes.format_coord(event.xdata,event.ydata))
            for image in event.inaxes.images:
                value=image.get_cursor_data(event)
                if value is not None:text+=' · Valor de celda: '+image.format_cursor_data(value)
            self.set_readout(text);return
        if self._dragging is not None:
            buttons=getattr(event,'buttons',None)
            pressed=MouseButton.LEFT in (buttons or ()) or getattr(event,'button',None)==MouseButton.LEFT
            if not pressed:
                self.release(event)
                return
            else:self.save_drag_position()
            self.update(defer_table=defer_table)
        elif self.b is None and previous!=(self.active_axis,self.live,self.live_key,self.unavailable_key):self.update(defer_table=defer_table)

    def _refresh_live_traces(self,signature,traces):
        """Replace live measurements without rebuilding markers or ending a drag."""
        if len(traces)!=len(self.traces) or any((old.key,old.axis,type(old),old.spatial)!=(new.key,new.axis,type(new),new.spatial)
                                              for old,new in zip(self.traces,traces)):
            return False
        self.signature=signature;self.traces=traces
        self.trace_by_key={trace.key:trace for trace in traces}
        axes=dict.fromkeys(trace.axis for trace in traces)
        self._axis_traces={axis:tuple(trace for trace in traces if trace.axis is axis) for axis in axes}
        self._linked_traces={axis:tuple(trace for trace in traces if trace.axis is not axis and compatible(axis,trace.axis)) for axis in axes}
        for points in (self.a,self.b,self.live):
            if not points:continue
            for key,point in points.items():
                trace=self.trace_by_key.get(key)
                if trace is None:continue
                if getattr(trace,'cell_values',False):
                    reading=trace.point(point[0],point[1])
                    points[key]=(*point[:2],reading[2] if reading is not None else float('nan'))
                elif not trace.spatial:
                    reading=trace.point(point[0])
                    points[key]=(point[0],*reading[1:]) if reading is not None else (point[0],float('nan'))
        return True

    def drawn(self,event):
        if self.exporting:return
        # A queued MouseEvent was mapped with the view before this draw.
        self.discard_motion()
        signature=figure_revision(self.canvas.figure)
        if signature!=self.signature and getattr(self.canvas,'_signallab_live',False) and self.signature is not None:
            self._refresh_live_traces(signature,collect(self.canvas.figure))
        if signature!=self.signature:
            traces=collect(self.canvas.figure)
            self.release(None)
            for artist in self.artists:
                try:artist.remove()
                except (ValueError,NotImplementedError):pass
            self.signature=signature;self.traces=traces;self.artists=[];self.guides={};self.markers={};self.a=None;self.b=None;self.live={};self.table.setRowCount(0);self.pin_b.setEnabled(False)
            self.horizontal_guides = {}
            self.related_poles = {}
            self.a_key = self.b_key = self.live_key = None
            self.unavailable_key = None
            self.last_position = None
            self.trace_by_key = {trace.key: trace for trace in traces}
            axes=dict.fromkeys(trace.axis for trace in traces)
            self._axis_traces={axis:tuple(trace for trace in traces if trace.axis is axis) for axis in axes}
            self._linked_traces={axis:tuple(trace for trace in traces if trace.axis is not axis and compatible(axis,trace.axis)) for axis in axes}
            self._has_sample_source=any(getattr(trace,'sample_source',None) for trace in traces)
            self._active_artists={}
            self.refresh_curve_choices()
            styles = [(C['blue'], 'o'), (C['amber'], 'o')]
            # Values can be linked after the first draw without changing
            # the figure revision. Reserve its marker for eligible traces.
            if self._has_sample_source:
                styles.append((C['green'], 'D'))
            for trace in traces:
                locus = isinstance(trace, LocusPointer)
                projected=getattr(trace,'projected',False)
                if trace.axis not in self.guides and not projected:
                    self.guides[trace.axis]=[self.artist(trace.axis,[0,0],[0,1],color,transform=trace.axis.get_xaxis_transform(),linestyle='--',linewidth=.85) for color,_ in styles]
                facecolor = 'none' if locus else C['panel']
                self.markers[trace.key]=[self.artist(trace.axis,[],[],color,linestyle='none',marker=shape,markersize=6,markerfacecolor=facecolor,markeredgewidth=1.5) for color,shape in styles]
                if trace.spatial and not projected and trace.axis not in self.horizontal_guides:
                    axis = trace.axis
                    self.horizontal_guides[axis] = [self.artist(axis,[0,1],[0,0],color,
                        transform=axis.get_yaxis_transform(),linestyle='--',linewidth=.85) for color,_ in styles]
                if locus:
                    axis = trace.axis
                    self.related_poles[axis] = [self.artist(axis,[],[],color,linestyle='none',
                        marker='D',markersize=5,markerfacecolor='none') for color,_ in styles]
            self.refresh_sample()
        traces=self.traces
        for points in (self.a,self.b,self.live):
            if points:
                for key,point in points.items():
                    trace=self.trace_by_key[key]
                    if getattr(trace,'projected',False):points[key]=trace.reproject(point)
        self._axis_labels={axis:(horizontal_axis_name(axis) or 'x',
                                 vertical_axis_name(axis) or 'y') for axis in self._axis_traces}
        self.update_sample_note()
        axes = self.canvas.figure.axes
        cursor_visible = not axes or any(readable_axes(self.canvas.figure))
        self.inspect_action.setEnabled(bool(traces) and cursor_visible)
        if not cursor_visible and self.inspect_action.isChecked():
            self.inspect_action.setChecked(False)
        self.action.setVisible(cursor_visible);self.widget.setVisible(self.enabled and cursor_visible)
        self.table_toggle.setEnabled(bool(traces));self.refresh_reading_panel()
        self.paint_over_frame(getattr(event,'renderer',None))

    def paint_over_frame(self,renderer):
        try:self.background=np.asarray(renderer.buffer_rgba()).copy()
        except (AttributeError,RuntimeError):self.background=None
        # The backend is already painting this draw event. Draw overlays into
        # its renderer without calling QWidget.repaint recursively via blit.
        self._overlay_bounds={}
        self.paint(blit=False)

    def artist(self,axis,x,y,color,**kwargs):
        kwargs.setdefault('transform',axis.transData)
        line=Line2D(x,y,color=color,**kwargs);artist=ProbeArtist(axis,line);self.artists.append(artist);return artist

    def update_sample_note(self):
        if self.sample_points:
            trace = next(trace for trace in self.traces if trace.key in self.sample_points)
            source, _ = trace.sample_source
            coordinate = self.sample_points[trace.key][0]
            if source.domain == 'discrete':
                axis = 'k' if source.units in ('k', 'bin k') else 'n'
                position = f'{axis} = {number(coordinate)}'
            else:
                position = f'{number(coordinate)} {source.units}'.rstrip()
            series = self.sample[0]
            label = self.canvas._signallab_sample_table.selector.itemText(series)
            text = f'Muestra en Valores · {label} · {position}'
            self.sample_note.setText(text)
            self.sample_note.setToolTip(text)

    def update(self, *, defer_table=False):
        self.update_sample_note()
        self.refresh_reading_panel(defer_table=defer_table)
        self.paint()

    def build_readings_table(self):
        a=self.a if self.a is not None else self.live;b=self.b if self.b is not None else self.live if self.a is not None else {}
        keys=[trace.key for trace in self.traces if trace.key in a or trace.key in b]
        cell_values=any(getattr(trace,'cell_values',False) for trace in self.traces)
        if cell_values!=self._cell_columns:
            self._cell_columns=cell_values
            self.table.setColumnCount(4 if cell_values else 7)
            self.table.setHorizontalHeaderLabels(['Traza / medida','A','B','B−A'] if cell_values else ['Panel / traza','x A','y A','x B','y B','Δx (B−A)','Δy (B−A)'])
            header=self.table.horizontalHeader();header.setStretchLastSection(not cell_values)
            header.setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch if cell_values else QHeaderView.ResizeMode.ResizeToContents)
        rows=[]
        for key in keys:
            trace=self.trace_by_key[key];first=a.get(key);second=b.get(key)
            if cell_values:
                axis_name = vertical_axis_name(trace.axis)
                labels=[horizontal_axis_name(trace.axis) or 'x',axis_name or 'y']
                if getattr(trace,'cell_values',False):labels.append('Valor · '+trace.label)
                a_values=_measurement(trace,first) if first else None
                b_values=_measurement(trace,second) if second else None
                for component,label in enumerate(labels):
                    va=a_values[component] if a_values else None
                    vb=b_values[component] if b_values else None
                    delta=vb-va if va is not None and vb is not None and np.isfinite((va,vb)).all() else None
                    rows.append([trace.label+' · '+label if component<2 else label,va,vb,delta])
            else:
                ax,ay=(first[0],_ordinate(trace,first)) if first else (None,None)
                bx,by=(second[0],_ordinate(trace,second)) if second else (None,None)
                delta=by-ay if first and second and np.isfinite((ay,by)).all() else None
                rows.append([trace_name(trace),ax,ay,bx,by,bx-ax if first and second else None,delta])
        self.table.setUpdatesEnabled(False)
        try:
            if self.table.rowCount()!=len(rows):self.table.setRowCount(len(rows))
            for row,values in enumerate(rows):
                for column,value in enumerate(values):
                    text=value if column==0 else '—' if value is None else number(value)
                    tooltip=str(value) if column==0 else 'Sin punto compatible' if value is None else str(value) if isinstance(value,(int,np.integer)) else format(value,'.17g')
                    item=self.table.item(row,column)
                    if item is None:
                        item=QTableWidgetItem(text);item.setToolTip(tooltip);self.table.setItem(row,column,item)
                    else:
                        if item.text()!=text:item.setText(text)
                        if item.toolTip()!=tooltip:item.setToolTip(tooltip)
        finally:
            self.table.setUpdatesEnabled(True)

    def paint(self,blit=True):
        if self.exporting:return
        layers={}
        if self.enabled:
            first=(self.a,self.a_key) if self.a is not None else (self.live,self.live_key)
            second=(self.b,self.b_key) if self.b is not None else (self.live,self.live_key) if self.a is not None else ({},None)
            for slot,(points,key) in enumerate((first,second,(self.sample_points,None))):
                guided=set()
                marked=set()
                anchor=points.get(key)
                is_live=(self.a is None if slot==0 else self.b is None) if slot<2 else False
                keys=(list(points) if anchor is None else [key,*(other for other in points if other!=key)])
                for trace_key in keys:
                    point=points[trace_key]
                    trace=self.trace_by_key[trace_key];axis=trace.axis
                    base=getattr(axis,'_signallab_index_origin',0)
                    x,y=point[0]-base,point[1]
                    locus=isinstance(trace,LocusPointer)
                    if axis in self.guides and axis not in guided:
                        guide_x=anchor[0]-base if anchor is not None else x
                        layers[self.guides[axis][slot]]=((guide_x,guide_x),(0,1),None)
                        guided.add(axis)
                    if axis not in marked and isfinite(y) and not (is_live and getattr(self.canvas,'_signallab_editable',False)):
                        size=(17 if locus else 8) if trace_key==key else 6
                        layers[self.markers[trace_key][slot]]=((x,),(y,),size)
                        marked.add(axis)
                    if trace_key==key and axis in self.horizontal_guides and isfinite(y):
                        layers[self.horizontal_guides[axis][slot]]=((0,1),(y,y),None)
                    if locus and len(point)>2:
                        gain,branch=point[2:]
                        poles=trace.study.poles[gain]
                        others=poles[np.isfinite(poles)&(np.arange(poles.size)!=branch)]
                        if others.size:
                            layers[self.related_poles[axis][slot]]=(tuple(others.real),tuple(others.imag),None)
        previous=self._active_artists
        if blit and layers==previous:return
        changed=list(previous.keys()-layers.keys())
        for artist in changed:
            artist.set_visible(False)
        for artist,state in layers.items():
            if previous.get(artist)!=state:
                x,y,size=state
                artist.set_data(x,y)
                if size is not None:artist.line.set_markersize(size)
                if artist not in previous:artist.set_visible(True)
                changed.append(artist)
        self._active_artists=layers
        if self.background is None:return
        try:
            self.paint_regions(blit,changed)
        except (RuntimeError,AttributeError):self.background=None

    def paint_regions(self,repaint,changed):
        renderer=self.canvas.get_renderer()
        frame=np.asarray(renderer.buffer_rgba())
        if frame.shape!=self.background.shape:
            self.background=None
            return
        height,width,_=frame.shape
        visible={}
        previous=self._overlay_bounds
        stale=set(changed)
        pad=renderer.points_to_pixels(3)
        for artist in self._active_artists:
            if repaint and artist in previous and artist not in stale:
                visible[artist]=previous[artist]
                continue
            extent=artist.line.get_window_extent(renderer)
            if not all(map(isfinite,extent.extents)):continue
            x0,y0,x1,y1=extent.extents
            ax0,ay0,ax1,ay1=artist.axes.bbox.extents
            px0,py0=max(0,floor(max(ax0,x0-pad))),max(0,floor(max(ay0,y0-pad)))
            px1,py1=min(width,ceil(min(ax1,x1+pad))),min(height,ceil(min(ay1,y1+pad)))
            if px1>px0 and py1>py0:visible[artist]=(px0,py0,px1,py1)
        regions=QRegion()
        redraw=set(visible)
        if repaint:
            # Restore only pixels touched by changed overlays. Add intersecting
            # stationary overlays transitively so alpha and crossings remain exact.
            dirty={rect for artist in stale for rect in (previous.get(artist),visible.get(artist)) if rect is not None}
            redraw=set(stale)&visible.keys()
            pending=set(visible)-redraw
            def intersects(a,b):return a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]
            while pending and dirty:
                touched={artist for artist in pending if any(intersects(visible[artist],rect) for rect in dirty)}
                if not touched:break
                pending-=touched;redraw|=touched;dirty.update(visible[artist] for artist in touched)
            dpr=self.canvas.device_pixel_ratio
            for x0,y0,x1,y1 in dirty:
                top,bottom=height-y1,height-y0
                frame[top:bottom,x0:x1]=self.background[top:bottom,x0:x1]
                left,logical_top=floor(x0/dpr),floor(top/dpr)
                regions|=QRegion(QRect(left,logical_top,ceil(x1/dpr)-left,ceil(bottom/dpr)-logical_top))
        for artist in visible:
            if artist in redraw:artist.axes.draw_artist(artist)
        self._overlay_bounds=visible
        if not regions.isEmpty():self.canvas.update(regions)

    def before_export(self):
        self.exporting=True
        state=[artist.get_visible() for artist in self.artists]
        for artist in self.artists:artist.set_visible(False)
        return state

    def after_export(self,state):
        self.exporting=False
        for artist,visible in zip(self.artists,state):artist.set_visible(visible)
        self.background=None;self.canvas.draw_idle()
