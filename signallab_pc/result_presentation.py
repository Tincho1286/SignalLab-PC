"""Select the freshly calculated report, independently of result tab order."""

from PySide6.QtWidgets import QStackedWidget, QTabWidget


_PRIMARY = {'informe', 'definición y resultados', 'expresión y condiciones',
            'resultado', 'solución', 'algebraico', 'estadísticas'}
_SUPPLEMENTARY = {'desarrollo', 'datos del cálculo', 'paso a paso'}


def _tab_path(report, surface):
    """Find enabled result tabs concealing the report, from outer to inner.

    Inactive tab pages may be hidden by Qt; explicitly hidden views and
    inactive non-tab stacks (e.g. another operation) are not candidates.
    """
    path = []
    widget = report
    while widget is not surface:
        parent = widget.parentWidget()
        if parent is None:
            return None
        if isinstance(parent, QStackedWidget):
            tabs = parent.parentWidget()
            if isinstance(tabs, QTabWidget) and tabs.indexOf(widget) >= 0:
                index = tabs.indexOf(widget)
                if not tabs.isTabVisible(index) or not tabs.isTabEnabled(index):
                    return None
                path.append((tabs, index))
            elif parent.currentWidget() is not widget or widget.isHidden():
                return None
        elif widget.isHidden():
            return None
        widget = parent
    return tuple(reversed(path))


def show_primary_report(surface, reports):
    """Reveal a new scientific report, not stale reports or technical details.

    The originating calculation supplies only reports it has updated. This
    also works for nested results, such as control studies within LTI analysis.
    """
    candidates = []
    for report in reports:
        path = _tab_path(report, surface)
        if path is None:
            continue
        if not path:
            # An updated report is already part of the main result surface.
            return report
        tabs, index = path[-1]
        title = tabs.tabText(index).strip().casefold()
        if title in _SUPPLEMENTARY:
            continue
        rank = (0 if title in _PRIMARY else 1, len(path),
                sum(t.currentIndex() != i for t, i in path))
        candidates.append((rank, path, report))
    if not candidates:
        return None
    _, path, report = min(candidates, key=lambda candidate: candidate[0])
    for tabs, index in path:
        tabs.setCurrentIndex(index)
    return report
