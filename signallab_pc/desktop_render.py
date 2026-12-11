"""Keep document changes in a single desktop update."""

from functools import wraps

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


def document_transition(method):
    """Present a complete document, not intermediate geometry or selectors."""
    @wraps(method)
    def present(window, *args, **kwargs):
        enabled = window.updatesEnabled()
        if enabled:
            window.setUpdatesEnabled(False)
        try:
            return method(window, *args, **kwargs)
        finally:
            if enabled:
                window.setUpdatesEnabled(True)
    return present


def prepare_recent_views(window, announce):
    """Warm real desktop pages at the initial work area size."""
    from .tool_catalog import BY_KEY
    from .workspaces import ROUTES

    prepared_documents = set()
    buffer = QImage()
    for key in window.recent_tools:
        entry = BY_KEY[key]
        if entry['key'] in prepared_documents:
            continue
        route = ROUTES[key]
        announce(len(prepared_documents), entry['title'])
        _, document, view = window.prepare_tool(route, entry)
        document.select_page(window.pages[route])
        view.resize(window.stack.contentsRect().size())
        view.ensurePolished()
        ratio = view.devicePixelRatioF()
        size = view.size()*ratio
        if buffer.size() != size:
            buffer = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
            buffer.setDevicePixelRatio(ratio)
        buffer.fill(Qt.GlobalColor.transparent)
        view.render(buffer)
        window._preloaded_tools.add(route)
        prepared_documents.add(entry['key'])
        if len(prepared_documents) == 2:
            break
