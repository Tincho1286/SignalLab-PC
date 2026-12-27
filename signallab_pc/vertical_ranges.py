"""Manual limits in the units of the measurement, independent of plot rebuilds."""

from dataclasses import dataclass
import math
import re


@dataclass(frozen=True)
class Ordinate:
    quantity: str
    db: bool = False
    factor: int = 20
    reference: float = 1.
    multiplier: float = 1.

    def convert(self, bounds, target):
        """Convert between compatible displays, retaining the original bounds."""
        if self.quantity != target.quantity or self.factor != target.factor:
            return None
        if self == target:
            return bounds
        low, high = bounds
        if not self.db and target.db and high <= 0:
            return None
        try:
            if self.db and target.db:
                delta = self.factor * (math.log10(self.reference) - math.log10(target.reference))
                result = low+delta, high+delta
            elif self.db:
                result = tuple(self.reference * 10**(v/self.factor) for v in bounds)
            elif target.db:
                def level(value):
                    return self.factor * (math.log10(value) - math.log10(target.reference))
                top = level(high)
                # Zero has no finite logarithm. Use the display floor while
                # retaining the user's exact zero in the original range.
                result = (level(low) if low > 0 else min(-300., top-60.), top)
            else:
                result = tuple(value * target.multiplier / self.multiplier for value in bounds)
        except (OverflowError, ValueError):
            return None
        if not all(math.isfinite(value) for value in result) or result[0] >= result[1]:
            return None
        return result


def ordinate(axis):
    """Use explicit units when available, otherwise identify the plotted quantity."""
    from .signal_plot import vertical_axis_name

    declared = getattr(axis, '_signallab_ordinate', None)
    if declared is not None:
        return declared
    label = vertical_axis_name(axis).casefold().strip()
    db = bool(re.search(r'\bdb\b', label))
    if label.startswith(('módulo', 'magnitud', '|h|', '|x|', 'amplitud')):
        quantity = 'relative_magnitude' if 'relativ' in label else 'magnitude'
        return Ordinate(quantity, db)
    if label.startswith(('potencia', 'densidad', 'psd', 'energía')):
        return Ordinate(re.split(r'\s*(?:\(db|en db|· db)', label)[0].strip(), db, 10)
    return Ordinate(label or axis.get_title())


def range_key(axis, unit):
    # Two panels showing the same measurement still have independent limits.
    position = 0
    for other in axis.figure.axes:
        if other is axis:
            break
        if getattr(other, '_colorbar', None) is not None:
            continue
        other_unit = ordinate(other)
        if other_unit.quantity == unit.quantity and other_unit.db == unit.db:
            position += 1
    return unit.quantity, position


def remember_range(axis, mode, bounds):
    figure = axis.figure
    if not hasattr(figure, '_signallab_vertical_ranges'):
        figure._signallab_vertical_ranges = {}
    ranges = figure._signallab_vertical_ranges
    unit = ordinate(axis)
    key = range_key(axis, unit)
    if mode == 'manual':
        ranges[key] = unit, tuple(bounds)
    elif mode == 'full':
        ranges[key] = unit, None
    else:
        ranges.pop(key, None)
    # The same axes can be reused by a representation selector.
    axis._signallab_restored_range = None


def restore_ranges(figure):
    """Apply saved limits to newly built axes, never on every repaint."""
    from .plot_scale import set_vertical_range, vertical_axes

    ranges = getattr(figure, '_signallab_vertical_ranges', {})
    if not ranges:
        return
    for axis in vertical_axes(figure):
        unit = ordinate(axis)
        saved = ranges.get(range_key(axis, unit))
        if saved is None or getattr(axis, '_signallab_restored_range', None) == (unit, saved):
            continue
        previous, bounds = saved
        if bounds is None:
            set_vertical_range(axis, 'full', remember=False)
        else:
            converted = previous.convert(bounds, unit)
            if converted is not None:
                set_vertical_range(axis, 'manual', converted, remember=False)
        axis._signallab_restored_range = unit, saved
