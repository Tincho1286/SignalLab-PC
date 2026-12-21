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


def focus_dtmf(axis,image):
    """Zoom the axes only. Preserve all bins for readout, panning and export."""
    high=min(1800.,image.get_extent()[3])
    if high<=500:
        return
    axis.set_ylim(500.,high)
    axis.yaxis.set_major_locator(ToneLocator())
    image.set_cmap('inferno')
    for tone in DTMF_TONES:
        if tone<=high:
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
    """One cached display tile per map. Axis limits always describe the full grid."""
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
