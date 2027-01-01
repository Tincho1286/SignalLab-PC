"""A single figure launcher in the header of each results/report area."""
import weakref
from dataclasses import dataclass
from shiboken6 import isValid
from PySide6.QtCore import Qt,QEvent,QSize,QRect
from PySide6.QtWidgets import (QToolButton,QMenu,QTabWidget,QAbstractButton,QDialog,QDialogButtonBox,
                               QFormLayout,QLabel,QMessageBox,QVBoxLayout,QListWidget,QListWidgetItem)


def style_launcher(button):
    button.setText('Abrir gráfico');button.setObjectName('plotLauncher')
    button.setProperty('plotLauncher',True);button.setMinimumWidth(0)
    if isinstance(button,QToolButton):button.setAutoRaise(False)
    button.setAccessibleName('Abrir gráfico del resultado')


def install_result_button(tabs,button):
    """Tools that must sample a formula keep their original, validated action."""
    style_launcher(button);tabs._signallab_custom_plot_action=button
    bar=getattr(tabs,'result_action_bar',None)
    if bar is not None:bar.add_action(button,'graph')
    else:tabs.setCornerWidget(button,Qt.Corner.TopRightCorner)


def _alive(reference):
    value=reference()
    return value if value is not None and isValid(value) else None


class SplitPlotButton(QToolButton):
    def sizeHint(self):
        base=super().sizeHint();extra=36 if self.property('hasPlotChoices') else 0
        icon_width=self.iconSize().width()+4 if not self.icon().isNull() else 0
        return QSize(max(base.width(),self.fontMetrics().horizontalAdvance(self.text())+28+extra+icon_width),max(base.height(),self.fontMetrics().height()+14,32))

    def minimumSizeHint(self):return self.sizeHint()


class FormulaPlotButton(SplitPlotButton):
    """Sample the current result or configure its plotting interval."""
    def __init__(self, parent, description):
        super().__init__(parent)
        self.setProperty('hasPlotChoices', True)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.setToolTip('Abrí el gráfico con el intervalo actual. La flecha permite cambiar el intervalo y la resolución.')
        menu = QMenu(self)
        self.setMenu(menu)
        menu.addAction('Intervalo del gráfico…', self.open_settings)
        self.settings = QDialog(parent)
        self.settings.setWindowTitle('Intervalo del gráfico')
        self.settings.setMinimumWidth(345)
        root = QVBoxLayout(self.settings)
        note = QLabel(description)
        note.setWordWrap(True)
        root.addWidget(note)
        self.form = QFormLayout()
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        root.addLayout(self.form)
        actions = QDialogButtonBox()
        close = actions.addButton('Cerrar', QDialogButtonBox.ButtonRole.RejectRole)
        close.clicked.connect(self.settings.hide)
        plot = actions.addButton('Abrir gráfico', QDialogButtonBox.ButtonRole.ActionRole)
        plot.setObjectName('primary')
        plot.setDefault(True)
        plot.clicked.connect(self.click)
        root.addWidget(actions)
        self.setEnabled(False)

    def open_settings(self):
        self.settings.show()
        self.settings.raise_()
        self.settings.activateWindow()

    def invalid_interval(self, error):
        self.open_settings()
        QMessageBox.warning(self.settings, 'Revisá el intervalo del gráfico', str(error))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange and not self.isEnabled() and hasattr(self, 'settings'):
            self.settings.hide()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.settings.hide()


@dataclass(frozen=True)
class PlotChoice:
    caption: str
    reference: weakref.ReferenceType
    launcher: object = None
    entry: tuple | None = None
    route: tuple | None = None

    def window(self):
        window = getattr(_alive(self.reference), '_signallab_window', None)
        return window if window is not None and isValid(window) else None

    def position(self, geometry):
        window = self.window()
        if geometry is not None and window is not None and not window.isMaximized() and not window.isFullScreen():
            window.setGeometry(geometry)

    def open(self, geometry):
        source = _alive(self.reference)
        if source is None:
            return
        if isinstance(source, QAbstractButton):
            # Formula tools and diagrams own their validation and sampling.
            if source.isEnabled():
                source.click()
            return
        if not isValid(self.launcher) or self.entry not in self.launcher.available():
            return

        def present():
            from .plot_view import enlarge_plot, ensure_figure_window
            canvas = _alive(self.reference)
            if canvas is None or not isValid(self.launcher) or self.entry not in self.launcher.available():
                return
            ensure_figure_window(canvas)
            self.position(geometry)
            enlarge_plot(canvas, self.launcher)

        self.launcher.open_entry(self.entry, present)


def choose_document_plots(window):
    choices = []
    seen = set()
    for index in range(window.documents.count()):
        page = window.views.get(window.documents.tabData(index))
        if page is None:
            continue
        title = window.documents.tabText(index)
        for launcher in page.findChildren(PlotLauncher):
            for choice in launcher.choices(launcher.tool_title() or title):
                source = _alive(choice.reference)
                if source is not None and source not in seen:
                    seen.add(source)
                    choices.append(choice)
        for tabs in page.findChildren(QTabWidget):
            button = getattr(tabs, '_signallab_custom_plot_action', None)
            if button is not None and isValid(button) and button.isEnabled() and button not in seen:
                seen.add(button)
                choices.append(PlotChoice(title, weakref.ref(button), route=_tool_route(tabs)))
    choose_plots(window, choices)


def choose_plots(parent, choices):
    if not choices:
        QMessageBox.information(parent, 'Gráficos', 'Calculá un resultado con figura para abrir sus gráficos.')
        return
    dialog = QDialog(parent)
    dialog.setWindowTitle('Abrir varios gráficos')
    dialog.resize(460, min(500, 110 + 34 * len(choices)))
    layout = QVBoxLayout(dialog)
    listing = QListWidget()
    listing.setAccessibleName('Gráficos disponibles')
    listing.setWordWrap(True)
    listing.setAlternatingRowColors(True)
    windows = [choice.window() for choice in choices]
    already_open = any(window is not None and window.isVisible() for window in windows)
    for index, choice in enumerate(choices):
        item = QListWidgetItem(choice.caption)
        item.setToolTip(choice.caption)
        window = windows[index]
        selected = window is not None and window.isVisible()
        checked = selected or index < 2 and not already_open
        item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        listing.addItem(item)
    layout.addWidget(listing, 1)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Cancelar')
    select_all = buttons.addButton('Seleccionar todos', QDialogButtonBox.ButtonRole.ActionRole)
    open_button = buttons.addButton('Abrir selección', QDialogButtonBox.ButtonRole.AcceptRole)
    open_button.setObjectName('primary')
    open_button.setDefault(True)
    layout.addWidget(buttons)

    def selected_entries():
        return [choice for i, choice in enumerate(choices) if listing.item(i).checkState() == Qt.CheckState.Checked]

    def mark_all():
        for index in range(listing.count()):
            listing.item(index).setCheckState(Qt.CheckState.Checked)

    select_all.clicked.connect(mark_all)
    listing.itemChanged.connect(lambda: open_button.setEnabled(bool(selected_entries())))
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    selection = selected_entries() if accepted else []
    dialog.deleteLater()
    if selection:
        open_plots(parent, selection)


def open_plots(parent, choices):
    """Open the original canvases, retaining their independent controls and cursors."""
    area = parent.screen().availableGeometry()
    columns = min(2, len(choices)) if area.width() >= 780 else 1
    rows = min((len(choices) + columns - 1) // columns, max(1, area.height() // 340))
    width, height = area.width() // columns, area.height() // rows
    desktop = parent.window()
    pending = iter(enumerate(choices))

    def advance():
        if not isValid(desktop):
            return
        for index, choice in pending:
            row, column = divmod(index % (rows * columns), columns)
            target = None
            if len(choices) > 1:
                target = QRect(area.x() + column * width, area.y() + row * height, width - 18, height - 40)
            previous = getattr(desktop, '_figure_route', None)
            workers = getattr(desktop, '_workers', ())
            busy = bool(workers)
            try:
                desktop._figure_route = choice.route
                choice.open(target)
            finally:
                desktop._figure_route = previous
            if not busy and workers:
                # The desktop runs one scientific task at a time. Only continue
                # once its result has been delivered to the originating document.
                def resume(worker, _result, item=choice, geometry=target):
                    if not worker.cancel_event.is_set() and not worker.delivery_error:
                        if isinstance(_alive(item.reference), QAbstractButton):
                            item.position(geometry)
                        advance()

                workers[0].signals.finished.connect(resume, Qt.ConnectionType.QueuedConnection)
                return
            if isinstance(_alive(choice.reference), QAbstractButton):
                choice.position(target)

    advance()


def _tool_route(widget):
    while widget is not None:
        route = getattr(widget, 'tool_item', None)
        if route:
            return route
        widget = widget.parentWidget()
    return None


class PlotLauncher(SplitPlotButton):
    def __init__(self,parent):
        super().__init__(parent);style_launcher(self);self.entries=[];self._refreshing=False;self._observed_tabs=weakref.WeakSet()
        self.setToolTip('Abrir la figura del resultado. Usá la flecha para elegir una o varias figuras.')
        self.menu=QMenu(self);self.setMenu(self.menu);self.menu.aboutToShow.connect(self.rebuild)
        self.clicked.connect(self.open_default);self.setEnabled(False)
    def register(self,canvas,routes,label):
        if any(_alive(entry[0]) is canvas for entry in self.entries):return
        self.entries.append((weakref.ref(canvas),[(weakref.ref(tabs),weakref.ref(page)) for tabs,page in routes],label))
        if isinstance(canvas,QAbstractButton):canvas.installEventFilter(self)
        for tabs,_ in routes:
            if tabs in self._observed_tabs:continue
            self._observed_tabs.add(tabs)
            tabs.tabBar().installEventFilter(self)
            tabs.currentChanged.connect(self.refresh)
        canvas._signallab_plot_action_refresh=self.refresh;self.refresh()

    def tool_title(self):
        route = _tool_route(self)
        return route[0] if route else ''
    def available(self):
        result=[]
        for entry in self.entries:
            canvas=_alive(entry[0])
            if canvas is None:
                continue
            ready = (canvas.isEnabled() if isinstance(canvas, QAbstractButton)
                     else getattr(canvas, '_signallab_has_plot_result', False)
                     or callable(getattr(canvas, '_signallab_prepare_plot', None)))
            if not ready:
                continue
            path=[]
            visible=True
            for tabs_ref,page_ref in entry[1]:
                tabs,page=_alive(tabs_ref),_alive(page_ref)
                if tabs is None or page is None:visible=False;break
                index=tabs.indexOf(page)
                if index<0 or not tabs.isTabVisible(index) or not tabs.isTabEnabled(index):visible=False;break
                path.append(index)
            if visible:result.append((tuple(reversed(path)), entry))
        return [entry for _, entry in sorted(result, key=lambda item: item[0])]
    def refresh(self,*_):
        if self._refreshing:return
        self._refreshing=True
        try:
            entries=self.available();self.setEnabled(bool(entries))
            multiple=len(entries)>1
            if self.property('hasPlotChoices')!=multiple:
                self.setProperty('hasPlotChoices',multiple);self.style().unpolish(self);self.style().polish(self);self.updateGeometry()
            self.setMenu(self.menu if multiple else None)
            self.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup if multiple else QToolButton.ToolButtonPopupMode.DelayedPopup)
            for reference, _, _ in self.entries:
                canvas = _alive(reference)
                window = getattr(canvas, '_signallab_window', None)
                if window is not None and window.isVisible():
                    self.sync_window(canvas, entries)
        finally:self._refreshing=False
    def eventFilter(self,watched,event):
        if watched.property('resultGraphCaptured') and event.type() in (QEvent.Type.Show,QEvent.Type.ShowToParent):watched.hide()
        if event.type() in (QEvent.Type.Show,QEvent.Type.LayoutRequest,QEvent.Type.Resize,QEvent.Type.EnabledChange):self.refresh()
        return super().eventFilter(watched,event)
    def open_default(self):
        entries=self.available()
        if entries:self.open_entry(max(entries,key=self.active_path_score))

    @staticmethod
    def active_path_score(entry):
        # A report and its figures can be siblings inside the active operation.
        # Match the operation before considering its individual result views.
        depth=0
        for tabs_ref,page_ref in reversed(entry[1]):
            tabs=_alive(tabs_ref)
            if tabs is None or tabs.currentWidget() is not _alive(page_ref):break
            depth+=1
        return depth
    def open_entry(self, entry, present=None):
        canvas=_alive(entry[0])
        if canvas is not None:
            if isinstance(canvas,QAbstractButton):canvas.click();return
            from .plot_view import enlarge_plot
            if present is None:
                present = lambda: enlarge_plot(canvas, self)
            prepare = getattr(canvas, '_signallab_prepare_plot', None)
            if prepare is None:
                present()
            else:
                prepare(present)

    def switch_figure(self, source, entry):
        canvas = _alive(entry[0])
        if canvas is None or canvas is source.canvas:
            return

        def replace():
            if not source.isVisible():
                return
            from .plot_view import enlarge_plot, ensure_figure_window
            target = ensure_figure_window(canvas)
            if target is None:
                return
            if not target.isVisible() and not source.isMaximized() and not target.isMaximized():
                target.setGeometry(source.geometry())
            target.focus_action.setChecked(source.focus_action.isChecked())
            enlarge_plot(canvas, self)
            source.hide()

        self.open_entry(entry, replace)

    def sync_window(self, canvas, entries=None):
        window = canvas._signallab_window
        title = self.tool_title()
        if title and window.windowTitle() == 'Gráfico · SignalLab':
            from .plot_view import set_figure_title
            set_figure_title(canvas, title + ' · SignalLab')
        options = []
        for entry, label in self.labeled_entries(self.available() if entries is None else entries):
            sibling = _alive(entry[0])
            if sibling is not None and callable(getattr(sibling, '_signallab_build_window', None)):
                options.append((entry, 'Resultado' if label == 'Gráfico' and title else label, sibling is canvas))
        window.set_figure_choices(options, lambda entry: self.switch_figure(window, entry), self.open_entry)

    @staticmethod
    def labeled_entries(entries):
        used = {}
        for entry in entries:
            label = entry[2] or 'Resultado'
            used[label] = used.get(label, 0) + 1
            yield entry, label if used[label] == 1 else label + ' · ' + str(used[label])

    def rebuild(self):
        self.menu.clear()
        entries = list(self.labeled_entries(self.available()))
        for entry, label in entries:
            self.menu.addAction(label,lambda checked=False,item=entry:self.open_entry(item))
        if len(entries) > 1:
            self.menu.addSeparator()
            self.menu.addAction('Abrir varios gráficos…', self.choose_multiple)

    def choices(self, title=''):
        route = _tool_route(self)
        for entry, label in self.labeled_entries(self.available()):
            caption = label
            if title:
                caption = title if label in ('Resultado', 'Gráfico') else f'{title} · {label}'
            yield PlotChoice(caption, entry[0], self, entry, route)

    def choose_multiple(self):
        choose_plots(self, list(self.choices()))


def install_context_actions(surface,dock):
    """Diagrams share the figure launcher; their original handlers stay intact."""
    for button in surface.content.findChildren(QAbstractButton):
        label=button.property('resultGraphAction')
        if not label or button.property('resultGraphCaptured'):continue
        launcher=getattr(surface,'graph_launcher',None)
        if launcher is None:launcher=PlotLauncher(surface);surface.graph_launcher=launcher;dock.set_graph(launcher)
        routes=[];node=button.parentWidget()
        while node is not None and node is not surface:
            if isinstance(node,QTabWidget):
                for index in range(node.count()):
                    page=node.widget(index)
                    if page.isAncestorOf(button):routes.append((node,page));break
            node=node.parentWidget()
        button.setProperty('resultGraphCaptured',True);launcher.register(button,routes,label);button.hide()


def bind_canvas(canvas,origin):
    scope=origin
    while scope is not None and scope.objectName()!='resultSurface':scope=scope.parentWidget()
    if scope is not None and not hasattr(scope,'action_dock'):scope=None
    routes=[];ancestor=origin
    # Result tabs describe figures. Outer compact-layout tabs only host the
    # surface temporarily and are removed when the window becomes wide.
    while ancestor is not None and ancestor is not scope:
        if getattr(ancestor,'tool_item',None) is not None:break
        if isinstance(ancestor,QTabWidget):
            for index in range(ancestor.count()):
                page=ancestor.widget(index)
                if page is origin or page.isAncestorOf(origin):routes.append((ancestor,page));break
        ancestor=ancestor.parentWidget()
    custom=next((tabs._signallab_custom_plot_action for tabs,_ in routes if getattr(tabs,'_signallab_custom_plot_action',None) is not None),None)
    if custom is not None:
        canvas._signallab_plot_action_scope = custom
        canvas._signallab_explicit_plot = True
        return
    if scope is not None:
        launcher=getattr(scope,'graph_launcher',None)
        if launcher is None:launcher=PlotLauncher(scope);scope.graph_launcher=launcher;scope.action_dock.set_graph(launcher)
        label=getattr(canvas,'_signallab_plot_label',None) or (' · '.join(tabs.tabText(tabs.indexOf(page)) for tabs,page in reversed(routes)) if routes else 'Resultado')
        for tabs,_ in routes:
            tabs._signallab_plot_actions=launcher
            if not hasattr(tabs,'result_action_bar'):tabs.result_action_bar=scope.action_dock.current_bar()
        canvas._signallab_explicit_plot = True
        canvas._signallab_plot_action_scope=launcher;launcher.register(canvas,routes,label);return
    if routes:
        tabs,page=routes[-1];launcher=getattr(tabs,'_signallab_plot_actions',None)
        if launcher is None:
            launcher=PlotLauncher(tabs);tabs._signallab_plot_actions=launcher
            bar=getattr(tabs,'result_action_bar',None)
            if bar is not None:bar.add_action(launcher,'graph')
            else:tabs.setCornerWidget(launcher,Qt.Corner.TopRightCorner)
        label=tabs.tabText(tabs.indexOf(page))
    else:
        launcher=getattr(origin,'_signallab_plot_actions',None)
        if launcher is None:
            launcher=PlotLauncher(origin);origin._signallab_plot_actions=launcher
            layout=origin.layout()
            if hasattr(layout,'insertWidget'):layout.insertWidget(0,launcher,0,Qt.AlignmentFlag.AlignRight)
            else:layout.addWidget(launcher)
        label='Resultado'
    canvas._signallab_plot_action_scope=launcher
    launcher.register(canvas,routes,label)
