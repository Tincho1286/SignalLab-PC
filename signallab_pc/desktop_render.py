"""Keep document changes in a single desktop update."""

from functools import wraps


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
