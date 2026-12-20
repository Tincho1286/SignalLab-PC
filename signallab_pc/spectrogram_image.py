"""Draw maxima within the visible pixel budget, retaining the exact measurement grid."""
from math import ceil, floor

import numpy as np
from matplotlib.image import AxesImage
from matplotlib.transforms import Bbox, TransformedBbox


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
