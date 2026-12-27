"""Draw maxima within the visible pixel budget, retaining the exact measurement grid."""
from math import ceil, floor

import numpy as np
from matplotlib.image import AxesImage
from matplotlib.transforms import Bbox, TransformedBbox
from matplotlib.ticker import Locator


DTMF_TONES = (697, 770, 852, 941, 1209, 1336, 1477, 1633)


class ToneLocator(Locator):
    """Label actual reference frequencies without overlapping in short panels."""
    def __call__(self):
        low,high=sorted(self.axis.get_view_interval())
        spacing=(high-low)/max(1,self.axis.get_tick_space())
        ticks=[]
        for tone in DTMF_TONES:
            if low<=tone<=high and (not ticks or tone-ticks[-1]>=spacing):
                ticks.append(tone)
        if len(ticks)<2:
            return np.linspace(low,high,max(2,min(5,self.axis.get_tick_space())))
        return np.asarray(ticks)


def occupied_frequencies(image, *, scale):
    """Find the outer occupied bins without changing the matrix or its color scale."""
    grid = image._signallab_scientific_grid
    frequencies = image._signallab_cell_centers[1]
    full = tuple(image.get_extent()[2:])
    peak_by_bin = np.max(grid, axis=1)
    if not scale.endswith('_db'):
        with np.errstate(divide='ignore'):
            peak_by_bin = (20 if scale == 'amplitude' else 10) * np.log10(peak_by_bin)
    peak = float(np.max(peak_by_bin))
    if not np.isfinite(peak):
        return full
    # A broadband record with no distinct peaks needs the full band. For
    # sparse spectra, use the maximum over time to retain transient tones.
    floor_db = float(np.median(peak_by_bin))
    if peak - floor_db < 18:
        return full
    # The partially padded edge frames can have weak sidelobes all the way
    # to Nyquist. Keep the main bands and distinct weaker local peaks.
    active = np.flatnonzero(peak_by_bin >= max(peak - 40, floor_db + 10))
    from scipy.signal import find_peaks
    tones, _ = find_peaks(peak_by_bin, height=max(peak - 60, floor_db + 10), prominence=6)
    if tones.size:
        active = np.union1d(active, tones)
    if not active.size:
        return full
    first, last = int(active[0]), int(active[-1])
    margin = max(2, ceil((last - first + 1) * .05))
    spacing = frequencies[1] - frequencies[0]
    return (max(full[0], frequencies[first] - (margin + .5)*spacing),
            min(full[1], frequencies[last] + (margin + .5)*spacing))


def configure_frequency_range(axis, image, *, scale, dtmf=False):
    """Keep all bins addressable, including those outside the automatic view."""
    from .plot_scale import set_vertical_range

    axis._signallab_auto_y = occupied_frequencies(image, scale=scale)
    axis._signallab_full_y = tuple(image.get_extent()[2:])
    set_vertical_range(axis, 'auto', remember=False)
    if not dtmf:
        return
    axis.yaxis.set_major_locator(ToneLocator())
    image.set_cmap('inferno')
    for tone in DTMF_TONES:
        if tone<=axis._signallab_full_y[1]:
            line=axis.axhline(tone,color='white',lw=.55,ls=':',alpha=.32)
            line._signallab_reference=True


def _interval(bounds, low, high, count, pixels):
    step = (high-low)/count
    first, last = sorted(bounds)
    start = max(0, floor((first-low)/step))
    stop = min(count, ceil((last-low)/step))
    if start >= stop:
        return None
    size = min(stop-start, max(1, ceil(pixels*(stop-start)*step/(last-first))))
    return start, stop, size, low+start*step, low+stop*step


def _pool(values, axis, size):
    length = values.shape[axis]
    if length == size:
        return values
    starts = np.rint(np.arange(size)*(length/size)).astype(np.intp)
    return np.maximum.reduceat(values, starts, axis=axis)


class SpectrogramImage(AxesImage):
    """One cached display tile per map, independent of the full measurement grid."""
    def __init__(self, axes, grid, centers, extent, limits):
        super().__init__(axes, origin='lower', interpolation='nearest', cmap='viridis')
        self._signallab_cell_centers = centers
        self._signallab_scientific_grid = grid
        self._signallab_tiled = True
        self._tile_key = None
        self.set_clim(*limits)
        self.set_data(np.zeros((1, 1)))
        axes.add_image(self)
        self.set_clip_path(axes.patch)
        self.set_extent(extent)

    def make_image(self, renderer, magnification=1., unsampled=False):
        grid = self._signallab_scientific_grid
        left, right, bottom, top = self.get_extent()
        axes = self.axes
        x = _interval(axes.get_xlim(), left, right, grid.shape[1], axes.bbox.width*magnification)
        y = _interval(axes.get_ylim(), bottom, top, grid.shape[0], axes.bbox.height*magnification)
        if x is None or y is None:
            return None, 0, 0, None
        key = (x, y, self.norm.vmin)
        if key != self._tile_key:
            tile = grid[y[0]:y[1], x[0]:x[1]]
            # Reduce the more compressed dimension first to limit scratch memory.
            order = sorted((0, 1), key=lambda i: (y, x)[i][2]/tile.shape[i])
            for dimension in order:
                tile = _pool(tile, dimension, (y, x)[dimension][2])
            self.set_data(np.maximum(tile, self.norm.vmin))
            self._tile_key = key
        # Same projection as AxesImage, with the tile bounds instead of the full extent.
        bbox = Bbox.from_extents(x[3], y[3], x[4], y[4])
        output = TransformedBbox(bbox, self.get_transform())
        return self._make_image(self.get_array(), bbox, output, self.get_clip_box() or axes.bbox,
                                magnification, unsampled=unsampled)
