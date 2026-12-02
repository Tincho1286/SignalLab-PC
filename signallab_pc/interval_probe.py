"""Read a histogram bin or a bar from the original plotted intervals."""

import numpy as np

from .signal_plot import vertical_axis_name


class BarTrace:
    spatial = False

    def __init__(self, axis, container, left, right, values):
        self.axis = axis
        self.container = container
        self.artist = container.patches[0]
        self.left = left
        self.right = right
        self.x = left / 2 + right / 2
        self.y = values
        self.visible=tuple(patch.get_visible() for patch in container.patches)
        label = container.get_label()
        self.label = label if label and not label.startswith('_') else (vertical_axis_name(axis) or 'Barras')
        self.histogram = getattr(container, '_signallab_histogram', None)
        self.revision = (len(values), hash(left.tobytes()), hash(right.tobytes()), hash(values.tobytes()),
                         id(self.histogram))

    @property
    def key(self):
        return id(self.container)

    def point(self, x, y=None):
        if not np.isfinite(x) or not self.left[0] <= x <= self.right[-1]:
            return None
        index = int(np.searchsorted(self.left, x, side='right')) - 1
        if not self.visible[index] or x > self.right[index] or x == self.right[index] and index < len(self.x) - 1:
            return None
        return float(self.x[index]), float(self.y[index]), index

    def describe(self, point):
        index = point[2]
        if self.histogram is not None:
            close = ']' if index == len(self.x) - 1 else ')'
            interval = f'Intervalo [{self.left[index]:.7g}, {self.right[index]:.7g}{close}'
            counts = self.histogram[1]
            return interval + f' · Recuento = {counts[index]}' if counts is not None else interval
        label = self.axis.format_xdata(point[0])
        return f'Categoría · {label}' if self.axis.xaxis.get_units() is not None else ''


def bar_trace(axis, container):
    if container.orientation not in (None, 'vertical') or not container.patches:
        return None
    patches = container.patches
    data = np.asarray([(bar.get_x(), bar.get_width(), bar.get_y() + bar.get_height())
                       for bar in patches], dtype=float)
    if not np.isfinite(data).all() or np.any(data[:, 1] <= 0):
        return None
    left, widths, values = data.T
    right = left + widths
    histogram = getattr(container, '_signallab_histogram', None)
    if histogram is not None:
        edges, _ = histogram
        left, right = edges[:-1], edges[1:]
    if np.any(left[1:] < right[:-1]) or np.any(left >= right):
        return None
    return BarTrace(axis, container, left, right, values)
