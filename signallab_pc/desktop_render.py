"""Keep document changes in a single desktop update."""

from functools import wraps


def document_transition(method):
    """Hold the current document's paint until the next view is assembled."""
    @wraps(method)
    def present(window, *args, **kwargs):
        stack = window.stack
        enabled = stack.updatesEnabled()
        if enabled:
            stack.setUpdatesEnabled(False)
        try:
            return method(window, *args, **kwargs)
        finally:
            if enabled:
                stack.setUpdatesEnabled(True)
    return present
