"""Keep document changes in a single desktop update."""

from functools import wraps

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


def document_transition(method):
    """Present a complete document, not intermediate geometry or selectors."""
    @wraps(method)
    def present(window, *args, **kwargs):
        # These documents already have their real widgets and painted layouts.
        # Qt coalesces their synchronous selection into the next paint event.
        # Disabling the entire window would traverse every hidden cached form.
        if window._all_tools_prepared:
            return method(window, *args, **kwargs)
        enabled = window.updatesEnabled()
        if enabled:
            window.setUpdatesEnabled(False)
        try:
            return method(window, *args, **kwargs)
        finally:
            if enabled:
                window.setUpdatesEnabled(True)
    return present


def prepare_desktop_views(window, announce):
    """Construct and paint the actual widgets retained by desktop navigation."""
    from .cas_reference import CAS_ROUTE
    from .tool_catalog import BY_KEY, DETAIL_ENTRIES
    from .workflow_desktop import prepare_workflow_builder
    from .workspaces import ROUTES

    total = len(DETAIL_ENTRIES) + 4
    window.ensurePolished()
    # Layout and paint the hidden desktop first so scroll areas have the real
    # startup geometry, including the selected interface scale and DPI.
    buffer = QImage()

    def paint(widget):
        nonlocal buffer
        widget.ensurePolished()
        ratio = widget.devicePixelRatioF()
        size = widget.size()*ratio
        if buffer.size() != size or buffer.devicePixelRatio() != ratio:
            buffer = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
            buffer.setDevicePixelRatio(ratio)
        buffer.fill(Qt.GlobalColor.transparent)
        widget.render(buffer)

    paint(window)
    work_size = window.stack.contentsRect().size()
    documents = {}
    for index, detail in enumerate(DETAIL_ENTRIES):
        key = detail['key']
        route = ROUTES[key]
        if window._all_tools_prepared and route in window.pages and getattr(window.pages[route], '_desktop_configured', False):
            continue
        announce(index, total, detail['title'])
        already_built = route in window.pages
        _, document, view = window.prepare_tool(route, BY_KEY[key])
        documents.setdefault(document, document.current_page)
        document.select_page(window.pages[route])
        view.resize(work_size)
        paint(view)
        if not already_built:
            window._preloaded_tools.add(route)

    # The temporary paint selection must not become the default operation
    # when a document containing several variants is opened for the first time.
    for document, selected in documents.items():
        if selected is not None:
            document.select_page(selected)
        else:
            document.current_page = document.current_route = None

    announce(total - 4, total, 'Calculadora CAS')
    new_cas = CAS_ROUTE not in window.pages
    window.ensure_cas()
    view = window.views[CAS_ROUTE]
    view.resize(work_size)
    paint(view)
    if new_cas:
        window._preloaded_tools.add(CAS_ROUTE)

    for index, category in enumerate(('Proyecto', 'Biblioteca'), total - 3):
        announce(index, total, 'Resultados' if category == 'Proyecto' else category)
        view = window.views[window.prepare_menu(category)]
        view.resize(work_size)
        paint(view)

    announce(total - 1, total, 'Constructor de flujos')
    builder = getattr(window, '_workflow_builder', None)
    if builder is None or builder.project is window.project:
        paint(prepare_workflow_builder(window))
    window._all_tools_prepared = True
