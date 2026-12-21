"""Frequency ticks and a bounded zoom navigator for live SDR spectra."""

import math

import numpy as np
from matplotlib.backend_bases import MouseButton
from matplotlib.colors import to_rgba
from matplotlib.patches import Rectangle
from matplotlib.ticker import Formatter, MaxNLocator

from .theme_tokens import COLORS
from .live_plot_range import LiveRange


class FrequencyTicks(Formatter):
    """Human-readable SI ticks without an offset or scientific multiplier.

    Plot data remain in hertz. Precision follows visible tick separation so
    nearby RF frequencies remain distinguishable at deep zoom.
    """
    def __init__(self):
        self.unit = 'Hz'
        self.factor = 1.
        self.decimals = 0

    def set_locs(self, locs):
        super().set_locs(locs)
        values = np.asarray(locs, dtype=float)
        if not len(values):
            return
        maximum = float(np.max(np.abs(values)))
        self.factor, self.unit = next(((factor, unit) for factor, unit in (
            (1e12, 'THz'), (1e9, 'GHz'), (1e6, 'MHz'), (1e3, 'kHz'),
        ) if maximum >= factor), (1., 'Hz'))
        gaps = np.diff(np.sort(values))
        gaps = gaps[gaps > 0]
        if gaps.size:
            self.decimals = min(15, max(0, math.ceil(-math.log10(float(gaps.min())/self.factor))+1))
        else:
            self.decimals = 3

    def __call__(self, value, pos=None):
        scaled = value/self.factor
        text = f'{scaled:.{self.decimals}f}'
        if '.' in text:
            text = text.rstrip('0').rstrip('.')
        return (text if text != '-0' else '0').replace('-', '−')+' '+self.unit


class FrequencyLocator(MaxNLocator):
    def __call__(self):
        # SI labels are longer than ordinary ticks. Keep them separated
        # when the viewport shrinks, including deep RF zoom.
        self.set_params(nbins=max(2, min(7, int(self.axis.get_tick_space()/2.5))))
        return super().__call__()


def frequency_ticks(axis):
    axis.xaxis.set_major_locator(FrequencyLocator(nbins=5, min_n_ticks=2))
    axis.xaxis.set_major_formatter(FrequencyTicks())


def overview_samples(x, y, budget=1536):
    """Bound the miniature spectrum's draw cost while retaining narrow peaks."""
    if len(x) <= budget:
        return x, y
    block = math.ceil(len(x)/max(1, budget//2))
    count = len(x)//block*block
    groups = y[:count].reshape(-1, block)
    starts = np.arange(0, count, block)
    finite = np.isfinite(groups)
    minimum = starts + np.argmin(np.where(finite, groups, np.inf), axis=1)
    maximum = starts + np.argmax(np.where(finite, groups, -np.inf), axis=1)
    indices = np.sort(np.column_stack((minimum, maximum)), axis=1).ravel()
    if count < len(x):
        tail = y[count:]
        finite = np.isfinite(tail)
        indices = np.r_[indices, np.sort([count+np.argmin(np.where(finite, tail, np.inf)),
                                          count+np.argmax(np.where(finite, tail, -np.inf))])]
    indices = np.unique(np.r_[0, indices, len(x)-1])
    return x[indices], y[indices]


class SpectrumNavigator:
    """Select, move and resize a viewport without changing the receiver or FFT."""
    def __init__(self, canvas, toolbar):
        self.canvas = canvas
        self.toolbar = toolbar
        self.main = self.overview = self.line = self.region = None
        self.full = (0., 1.)
        self.minimum_width = 0.
        self.fractions = (0., 1.)
        self._drag = None
        self._syncing = False
        self._connection = None
        self._range = LiveRange()
        self._range_initialized = False
        self._events = [canvas.mpl_connect(name, callback) for name, callback in (
            ('button_press_event', self.press), ('motion_notify_event', self.motion),
            ('button_release_event', self.release), ('scroll_event', self.scroll))]

    def detach(self, *, reset=False):
        if self.main is not None and self._connection is not None:
            self.main.callbacks.disconnect(self._connection)
        self.main = self.overview = self.line = self.region = None
        self._connection = self._drag = None
        self._range.reset()
        self._range_initialized = False
        if reset:
            self.fractions = (0., 1.)

    @property
    def artists(self):
        return () if self.line is None else (self.region, self.line)

    def mount(self, main, overview, full, bin_spacing):
        self.main, self.overview = main, overview
        self.full = tuple(map(float, full))
        width = self.full[1]-self.full[0]
        self.minimum_width = min(width, max(2*bin_spacing, width*1e-9))
        overview.set_navigate(False)
        overview._signallab_custom_cursor = True
        overview.set_yticks([])
        overview.set_title('Banda completa · arrastrá para seleccionar; doble clic para restablecer',
                           loc='left', fontsize=8, pad=3, color=COLORS['muted'])
        overview.tick_params(axis='x', labelsize=8)
        overview.set_xlim(*self.full)
        frequency_ticks(main)
        frequency_ticks(overview)
        self.line = overview.plot([], [], color=COLORS['cyan'], linewidth=.8, animated=True)[0]
        self.region = Rectangle((self.full[0], 0), width, 1,
                                transform=overview.get_xaxis_transform(), animated=True,
                                facecolor=to_rgba(COLORS['accent'], .18), edgecolor=COLORS['accent'],
                                linewidth=1.3, zorder=2)
        overview.add_patch(self.region)
        self.region.set_in_layout(False)
        self._connection = main.callbacks.connect('xlim_changed', self.sync_limits)
        self.apply(self.full[0]+self.fractions[0]*width, self.full[0]+self.fractions[1]*width)

    def bounded(self, low, high):
        low, high = sorted((float(low), float(high)))
        start, stop = self.full
        width = min(stop-start, max(self.minimum_width, high-low))
        low = min(max((low+high-width)/2, start), stop-width)
        return low, low+width

    def apply(self, low, high):
        if self.main is not None:
            self.main.set_xlim(*self.bounded(low, high))

    def sync_limits(self, axis):
        if self._syncing or self.main is None:
            return
        low, high = self.bounded(*axis.get_xlim())
        self._syncing = True
        try:
            if axis.get_xlim() != (low, high):
                axis.set_xlim(low, high)
        finally:
            self._syncing = False
        self.region.set_x(low)
        self.region.set_width(high-low)
        origin, end = self.full
        self.fractions = ((low-origin)/(end-origin), (high-origin)/(end-origin))
        self.canvas.draw_idle()

    def update(self, x, y, *, reset_scale=False, nonnegative=False):
        if self.overview is None:
            return
        self.line.set_data(*overview_samples(x, y))
        valid = np.isfinite(y)
        finite = y if valid.all() else y[valid]
        low, high = (float(finite.min()), float(finite.max())) if finite.size else (-1., 1.)
        limits = self._range.limits(self.overview.get_ylim(),low,high,
                                    force=reset_scale or not self._range_initialized,
                                    nonnegative=nonnegative)
        if limits is not None:
            self.overview.set_ylim(*limits)
        self._range_initialized = True

    def visible_slice(self, frequencies):
        if self.main is None:
            return slice(None)
        low, high = self.main.get_xlim()
        return slice(max(0, int(np.searchsorted(frequencies, low))-1),
                     min(len(frequencies), int(np.searchsorted(frequencies, high, side='right'))+1))

    def press(self, event):
        if (self.overview is None or event.inaxes is not self.overview or
                event.button != MouseButton.LEFT or event.xdata is None):
            return
        if event.dblclick:
            self._drag = None
            self.apply(*self.full)
            return
        low, high = self.main.get_xlim()
        tolerance = (self.full[1]-self.full[0])*8/max(self.overview.bbox.width,1)
        full = high-low >= (self.full[1]-self.full[0])*.999
        x = event.xdata
        if full or event.key == 'shift' or not low-tolerance <= x <= high+tolerance:
            mode = 'select'
        elif abs(x-low) <= tolerance:
            mode = 'left'
        elif abs(x-high) <= tolerance:
            mode = 'right'
        else:
            mode = 'move'
        self._drag = (mode, x, low, high, event.x)

    def motion(self, event):
        if self._drag is None or event.x is None or event.y is None:
            return
        mode, start, low, high, pixel = self._drag
        if abs(event.x-pixel) < 4:
            # Returning to the press point cancels an already drawn preview.
            if self.main.get_xlim() != (low, high):
                self.apply(low, high)
            return
        x = self.overview.transData.inverted().transform((event.x, event.y))[0]
        x = min(max(x, self.full[0]), self.full[1])
        if mode == 'select':
            self.apply(start, x)
        elif mode == 'move':
            self.apply(low+x-start, high+x-start)
        elif mode == 'left':
            self.apply(min(x, high-self.minimum_width), high)
        else:
            self.apply(low, max(x, low+self.minimum_width))

    def release(self, event):
        if self._drag is not None:
            self.motion(event)
            self._drag = None

    def scroll(self, event):
        if self.overview is None or event.inaxes is not self.overview or event.xdata is None or not event.step:
            return
        low, high = self.main.get_xlim()
        width = high-low
        new_width = width * (.8 if event.step > 0 else 1.25)
        x = event.xdata
        anchor = (x-low)/width if low <= x <= high else .5
        self.apply(x-anchor*new_width, x+(1-anchor)*new_width)
