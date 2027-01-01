"""Input and result surfaces with one compact-screen navigation pattern."""
from PySide6.QtCore import QEvent,Qt,QSize,QTimer,Signal
from shiboken6 import isValid
from PySide6.QtWidgets import QWidget,QFrame,QVBoxLayout,QHBoxLayout,QLabel,QScrollArea,QSplitter,QTabWidget,QBoxLayout,QSizePolicy,QFormLayout,QPushButton,QApplication
from .active_stack import ActiveStack,ActiveTabs
from .desktop_metrics import INPUT_WIDTH, SPLITTER_WIDTH, SURFACE_GAP, SURFACE_MARGIN, WORKSPACE_MARGIN


class InputFormPage(QWidget):
    """Propagate the height of nested, wrapping editors to the scroll area."""

    def __init__(self, parent):
        super().__init__(parent)
        self._height_update = QTimer(self)
        self._height_update.setSingleShot(True)
        self._height_update.timeout.connect(self.reserve_height)
        self._forms = []

    def event(self, event):
        handled = super().event(event)
        if event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.Show, QEvent.Type.Resize):
            self._height_update.start(0)
        return handled

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.Resize):
            self._height_update.start(0)
        return super().eventFilter(watched, event)

    def reserve_height(self):
        layout = self.layout()
        # A layout request already invalidates the size hints. Invalidating
        # the page again here would schedule another request on every tick.
        height = max(layout.minimumSize().height(), layout.minimumHeightForWidth(self.width()))
        if self.minimumHeight() != height:
            self.setMinimumHeight(height)
        for form in self._forms:
            if isValid(form) and form.parentWidget().isVisible():
                self.refresh_rows(form)

    @staticmethod
    def refresh_rows(form):
        # QFormLayout can keep the previous row offsets after the surrounding
        # splitter changes width. Reflow only when adjacent rows intersect.
        bottom = -1
        for row in range(form.rowCount()):
            items = (form.itemAt(row, role) for role in (form.ItemRole.LabelRole, form.ItemRole.FieldRole))
            rectangles = [item.geometry() for item in items if item is not None and not item.isEmpty()]
            if not rectangles:
                continue
            if min(rect.top() for rect in rectangles) <= bottom:
                form.invalidate()
                form.activate()
                return
            bottom = max(rect.bottom() for rect in rectangles)


class Surface(QFrame):
    def __init__(self,title,caption,content,scroll=False,*,parent=None):
        super().__init__(parent);self.setObjectName('workspaceSurface');self.setMinimumWidth(0);root=QVBoxLayout(self);root.setContentsMargins(SURFACE_MARGIN,SURFACE_MARGIN,SURFACE_MARGIN,SURFACE_MARGIN);root.setSpacing(SURFACE_GAP)
        self.header=QHBoxLayout();self.title=QLabel(title);self.title.setObjectName('surfaceTitle');self.header.addWidget(self.title,1);root.addLayout(self.header);self.caption=QLabel(caption);self.caption.setObjectName('surfaceCaption');self.caption.setWordWrap(True);root.addWidget(self.caption)
        fields = None
        if scroll and not isinstance(content, QScrollArea):
            inner=content.layout()
            if inner is not None:
                for i in range(inner.count()):
                    candidate=inner.itemAt(i).widget()
                    if isinstance(candidate,QScrollArea) and candidate.widget() is not None:
                        body=candidate.takeWidget()
                        inner.replaceWidget(candidate,body)
                        candidate.deleteLater()
            fields = content
            content = QScrollArea(self)
            content.setWidgetResizable(True)
        elif scroll and content.widget() is not None:
            fields = content.takeWidget()
        content.setMinimumWidth(0)
        if isinstance(content,QScrollArea):content.setFrameShape(QFrame.Shape.NoFrame);content.setMinimumHeight(0);content.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        root.addWidget(content,1);self.content=content
        if fields is not None:
            form_page = InputFormPage(content.viewport())
            form_page.setObjectName('workspaceInputForm')
            form_box = QVBoxLayout(form_page)
            form_box.setContentsMargins(0, 0, 0, 0)
            form_box.setSpacing(0)
            content.setWidget(form_page)
            # Inherit the final viewport style before moving the whole form.
            form_box.addWidget(fields, 1)
            # A nested form can change its height while its wrapper keeps the
            # same width. Forward these requests to the scrollable page.
            fields.installEventFilter(form_page)
            form_page._forms = fields.findChildren(QFormLayout)
            for form in form_page._forms:
                form.parentWidget().installEventFilter(form_page)
        if scroll:
            for form in content.findChildren(QFormLayout):form.setProperty('stackFields',True)
    def minimumSizeHint(self):return QSize(0,max(100 if self.title.isHidden() else 180,super().minimumSizeHint().height()))


class ToolWorkspace(QWidget):
    expansionChanged = Signal(bool)

    def __init__(self,inputs,results,parent=None,*,titles=('Datos de entrada','Resultado'),captions=('', '')):
        super().__init__(parent);self.setObjectName('toolWorkspace');self.setProperty('workspaceLayout',True);self.compact=None;self.result_preferred=False;self.titles=titles;self.wide_sizes=[INPUT_WIDTH,790]
        self.output_expanded = False
        self._input_width_chosen = False
        self._width_pending = False
        self._width_basis = None
        self._compact_index_before_expansion = None
        self._height_pending = False
        self.handoff = None
        self.input_issue = None
        self.has_result = False
        root=QVBoxLayout(self);root.setContentsMargins(WORKSPACE_MARGIN,0,WORKSPACE_MARGIN,8);self.modes=ActiveStack();root.addWidget(self.modes)
        self.split=QSplitter(Qt.Orientation.Horizontal);self.split.setObjectName('toolSplit');self.split.setChildrenCollapsible(False);self.split.setHandleWidth(SPLITTER_WIDTH);self.modes.addWidget(self.split)
        self.split.splitterMoved.connect(self.remember_input_width)
        self.tabs=ActiveTabs();self.tabs.setObjectName('workspaceModes');self.modes.addWidget(self.tabs)
        self.tabs.currentChanged.connect(self.schedule_height)
        # Wait for real geometry before mounting in the splitter or in the tabs.
        self.inputs=Surface(titles[0],captions[0],inputs,True,parent=self)
        self.results=Surface(titles[1],captions[1],results,parent=self)
        self.input_transition = QLabel()
        self.input_transition.setObjectName('muted')
        self.input_transition.setWordWrap(True)
        self.input_transition.hide()
        self.inputs.layout().insertWidget(2, self.input_transition)
        self.edit_inputs = QPushButton('Editar entradas')
        self.edit_inputs.setToolTip('Volver a los datos de este cálculo para ajustarlos y recalcular.')
        self.edit_inputs.clicked.connect(self.edit_current_inputs)
        self.edit_inputs.hide()
        self.results.header.addWidget(self.edit_inputs)
        self._width_body=self.inputs.content.widget()
        self._width_body.installEventFilter(self)
        self.results.installEventFilter(self)
        self.inputs.setObjectName('inputSurface');self.results.setObjectName('resultSurface')
    def minimumSizeHint(self):return QSize(300,max(160 if self.compact else 240,self.modes.minimumSizeHint().height()+12))
    def sizeHint(self):return QSize(1040,620)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        # A scrollbar must not repeatedly flip between the two workspace layouts.
        self.switch_mode(self.width() < (888 if self.compact else 870))
        if event.oldSize().width() != event.size().width():
            self.schedule_width()
            self.schedule_height()

    def showEvent(self,event):
        if self.compact is None:
            self.switch_mode(self.width() < 870)
        super().showEvent(event)

    def remember_input_width(self, *_):
        self._input_width_chosen = True

    def schedule_width(self):
        if not (self.compact or self.output_expanded or self._input_width_chosen or self._width_pending):
            self._width_pending = True
            QTimer.singleShot(0, self, self.fit_input_width)

    def fit_input_width(self):
        self._width_pending = False
        if self.compact or self.output_expanded or self._input_width_chosen:
            return
        viewport = self.inputs.content
        body = viewport.widget() if isinstance(viewport, QScrollArea) else viewport
        if body is None:
            return
        margins = self.inputs.layout().contentsMargins()
        chrome = margins.left() + margins.right() + 18
        available = self.split.width() - self.split.handleWidth()
        # Wider forms may need more than half the workspace. Reserve enough
        # space for the result actions and let the input pane take the balance.
        result_space = max(380, int(available * .4))
        width = min(available - result_space, max(INPUT_WIDTH, body.minimumSizeHint().width() + chrome))
        if width > 0 and (width, available) != self._width_basis:
            self._width_basis = width, available
            self.split.setSizes([width, available - width])

    def eventFilter(self, watched, event):
        # Qt may dispatch events during destruction, after the Python-side
        # attributes have been released. Don't walk the widget hierarchy on
        # unrelated events (including ChildRemoved during disposal).
        if event.type()==QEvent.Type.LayoutRequest:
            if watched is getattr(self,'results',None):self.schedule_height()
            elif watched is getattr(self,'_width_body',None):self.schedule_width()
        return super().eventFilter(watched, event)

    def schedule_height(self, *_):
        if not self._height_pending:
            self._height_pending = True
            QTimer.singleShot(0, self, self.reserve_results_height)

    def reserve_results_height(self):
        self._height_pending = False
        minimum = self.minimumSizeHint().height()
        if self.minimumHeight() != minimum:
            self.setMinimumHeight(minimum)
    def switch_mode(self,compact):
        if compact==self.compact:return
        focused=QApplication.focusWidget()
        if focused is not None and QWidget.window(focused) is not self.window():focused=None
        focused_surface=0 if focused is not None and self.inputs.isAncestorOf(focused) else 1 if focused is not None and self.results.isAncestorOf(focused) else None
        if self.compact is False and compact:
            sizes=self.split.sizes()
            if all(size>0 for size in sizes):self.wide_sizes=sizes
        self.compact=compact
        margin = 6 if compact else WORKSPACE_MARGIN
        self.layout().setContentsMargins(margin,0,margin,8)
        self.edit_inputs.setVisible(self.has_result and not compact)
        self._width_basis=None
        for surface in (self.inputs,self.results):
            surface.title.setVisible(not compact)
            surface.caption.setVisible(not compact and bool(surface.caption.text()))
            margins = (8, 6, 8, 6) if compact else (SURFACE_MARGIN,)*4
            surface.layout().setContentsMargins(*margins)
            surface.layout().setSpacing(SURFACE_GAP)
        if compact:
            for surface,title in zip((self.inputs,self.results),self.titles):self.tabs.addTab(surface,title)
            self.modes.setCurrentWidget(self.tabs)
            self.tabs.tabBar().setVisible(not self.output_expanded)
            index = focused_surface if focused_surface is not None else int(self.result_preferred)
            self.tabs.setCurrentIndex(1 if self.output_expanded else index)
        else:
            while self.tabs.count():self.tabs.removeTab(0)
            self.split.addWidget(self.inputs);self.split.addWidget(self.results);self.modes.setCurrentWidget(self.split);self.inputs.setVisible(not self.output_expanded);self.results.show();self.split.setStretchFactor(0,0);self.split.setStretchFactor(1,1);self.split.setSizes(self.wide_sizes)
            self.schedule_width()
        if focused_surface is not None and focused.isVisibleTo(self):focused.setFocus(Qt.FocusReason.OtherFocusReason)

    def set_output_expanded(self, expanded):
        if expanded == self.output_expanded:
            return
        if expanded:
            self._compact_index_before_expansion = self.tabs.currentIndex() if self.compact else None
            if not self.compact and all(self.split.sizes()):
                self.wide_sizes = self.split.sizes()
        self.output_expanded = expanded
        if self.compact:
            self.tabs.tabBar().setVisible(not expanded)
            previous = self._compact_index_before_expansion
            self.tabs.setCurrentIndex(1 if expanded or previous is None else previous)
        else:
            self.inputs.setVisible(not expanded)
            if not expanded:
                self.split.setSizes(self.wide_sizes)
                self._width_basis=None
                self.schedule_width()
        self.tabs.updateGeometry()
        self.modes.updateGeometry()
        self.updateGeometry()
        self.expansionChanged.emit(expanded)

    def show_inputs(self):
        self.set_output_expanded(False)
        if self.compact:
            self.tabs.setCurrentIndex(0)

    def edit_current_inputs(self):
        self.show_inputs()
        self.inputs.content.verticalScrollBar().setValue(0)
        self.inputs.content.setFocus()

    def show_input_transition(self, note):
        self.show_inputs()
        self.input_transition.setText(note)
        self.input_transition.setVisible(bool(note))

    def show_input_issue(self, message, field=None, *, reveal=True):
        if self.input_issue is None:
            from .input_issue import InputIssue
            self.input_issue = InputIssue(self)
            self.inputs.layout().insertWidget(2, self.input_issue)
            tray = getattr(self.window(), 'tray', None)
            if tray is not None:
                self.input_issue.changed.connect(tray.refresh)
        self.input_issue.show_issue(message, field, reveal)

    def clear_input_issue(self):
        if self.input_issue is not None:
            self.input_issue.clear()

    def show_handoff(self, card):
        form = self.inputs.content.widget().layout()
        if self.handoff is not None:
            form.removeWidget(self.handoff)
            self.handoff.hide()
            self.handoff.deleteLater()
        self.handoff=card
        form.insertWidget(0,card)
        card.show()

    def show_results(self):
        self.has_result=True
        self.result_preferred=True
        self.input_transition.hide()
        self.edit_inputs.setVisible(not self.compact)
        if self.compact:self.tabs.setCurrentIndex(1)


def install(page):
    """Adapt the two-column containers used by the existing tool families."""
    if getattr(page,'workspace',None) is not None:return page.workspace
    panel=getattr(page,'panel',page)
    native=getattr(panel,'workspace',None)
    if isinstance(native,ToolWorkspace):return configure_surfaces(page,panel,native)
    layout=panel.layout()
    outer=page.layout()
    if outer is not None and any(isinstance(outer.itemAt(i).widget(),QSplitter) for i in range(outer.count())):panel=page;layout=outer
    if layout is None or not layout.count() or layout.count()==1 and not isinstance(layout.itemAt(0).widget(),QSplitter):panel=page;layout=page.layout()
    if layout is None:return None
    widgets=[layout.itemAt(i).widget() for i in range(layout.count()) if layout.itemAt(i).widget() is not None]
    split=next((widget for widget in widgets if isinstance(widget,QSplitter) and widget.count()==2 and widget.orientation()==Qt.Orientation.Horizontal),None)
    if split is not None:
        inputs,results=split.widget(0),split.widget(1);inputs.setParent(panel);results.setParent(panel);layout.removeWidget(split);split.deleteLater()
        for i in reversed(range(layout.count())):
            item=layout.itemAt(i);extra=item.layout()
            if extra is not None and extra.property('resultActionsRow'):
                layout.takeAt(i);extra.setParent(None);holder=QWidget(results);holder.setLayout(extra);results.layout().insertWidget(0,holder)
    elif isinstance(layout,QBoxLayout) and layout.direction()==QBoxLayout.Direction.LeftToRight and layout.count()==2:
        if any(layout.itemAt(i).widget() is None and layout.itemAt(i).layout() is None for i in range(2)):return None
        parts=[layout.takeAt(0),layout.takeAt(0)];surfaces=[]
        for part in parts:
            if part.widget() is not None:surfaces.append(part.widget())
            elif part.layout() is not None:
                container=QWidget(panel);inner=part.layout();inner.setParent(None);container.setLayout(inner);surfaces.append(container)
            else:
                for previous in parts:layout.addItem(previous)
                return None
        inputs,results=surfaces
    else:return None
    layout.setContentsMargins(0,0,0,0);workspace=ToolWorkspace(inputs,results,panel)
    if isinstance(layout,QBoxLayout):layout.setDirection(QBoxLayout.Direction.TopToBottom)
    layout.addWidget(workspace)
    configure_surfaces(page,panel,workspace)
    # Register the calculation command during navigation, before Qt processes a layout event.
    workspace.show()
    return workspace


def configure_surfaces(page,panel,workspace):
    page.workspace=workspace;panel.setMinimumWidth(0)
    for description in workspace.inputs.findChildren(QLabel, 'taskDescription'):
        description.setProperty('compactTool',True)
        form=description.parentWidget().layout()
        if isinstance(form,QFormLayout):
            form.setRowVisible(description,False)
        else:
            description.hide()
    from .tool_flow import install as install_input_sections
    install_input_sections(page)
    context=getattr(page,'context',None)
    if context is not None:
        kind=page.tool_item[1]
        for button in workspace.inputs.findChildren(QPushButton):
            text=button.property('actionTitle') or button.text()
            redundant=kind=='fourier' and text.startswith(('Exportar resultado CSV','Guardar resultado JSON')) or kind=='systems' and text.startswith('Exportar respuesta CSV')
            if redundant:button.hide()
            elif kind=='symbolic' and text.startswith('Guardar resultado y supuestos'):
                parent=button.parentWidget();form=parent.layout()
                if form is not None:form.removeWidget(button)
                button.setText('Exportar resultado…');button.setToolTip('Guardar el resultado algebraico junto con su entrada, condiciones y supuestos.');context.output.actions.replace_action('export',button);button.setEnabled(False);context.result_export_actions=[button]
    from .result_selector import install as install_selector
    for tabs in workspace.results.findChildren(QTabWidget):install_selector(tabs)
    from .result_action_dock import install as install_action_dock
    install_action_dock(workspace.results)
    from .result_state import ResultState
    for state in workspace.findChildren(ResultState):
        if state.property('inlineResultState'):continue
        visible=not state.isHidden();previous=state.parentWidget().layout()
        if isinstance(previous,QFormLayout) and previous.indexOf(state)>=0:previous.takeRow(state)
        elif previous is not None:previous.removeWidget(state)
        workspace.results.layout().insertWidget(2,state);state.setVisible(visible)
    return workspace
