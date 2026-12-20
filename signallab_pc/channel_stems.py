"""Screen-only rendering of unresolved stems in temporal channel panels."""
import numpy as np
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.collections import LineCollection


class ChannelStems(LineCollection):
    """Draw the union of vertical strokes in each occupied screen column.

    A single baseline makes this union an interval, even with mixed signs.
    Markers, cursor samples, exported paths and zoomed-in stems stay separate.
    """
    def draw(self,renderer):
        axis=self.axes
        if (axis is None or not self.get_visible() or axis.figure.canvas.is_saving()
                or not isinstance(renderer,RendererAgg) or not self.get_transform().is_affine
                or len(self.get_paths())!=1 or len(self.get_colors())!=1
                or self.get_colors()[0,3]!=1 or self.get_path_effects()
                or not 1<=renderer.points_to_pixels(self.get_linewidths()[0])<=1.5):
            return super().draw(renderer)
        vertices=self.get_paths()[0].vertices
        bounds=np.rint(axis.bbox.extents).astype(int)
        left,bottom,right,top=bounds
        width,height=right-left,top-bottom
        if width<1 or height<1 or width*height>2000000 or len(vertices)<3*width:
            return super().draw(renderer)
        transform=self.get_transform()
        tips=transform.transform(vertices[1::3])
        baseline=transform.transform(vertices[0])[1]-bottom
        if not np.isfinite(tips).all() or not np.isfinite(baseline):
            return super().draw(renderer)
        visible=(tips[:,0]>=left)&(tips[:,0]<right)
        if np.count_nonzero(visible)<width:
            return super().draw(renderer)
        columns=(tips[visible,0]-left).astype(np.intp)
        levels=tips[visible,1]-bottom
        low=np.full(width,baseline)
        high=low.copy()
        np.minimum.at(low,columns,levels)
        np.maximum.at(high,columns,levels)
        # Agg consumes rows from the bottom up. Unoccupied columns have
        # low == high and remain transparent, including gaps between bursts.
        rows=np.arange(height)[:,None]+.5
        image=np.empty((height,width,4),dtype=np.uint8)
        image[:]=np.rint(self.get_colors()[0]*255)
        image[:,:,3]=((rows>=low)&(rows<high))*np.uint8(255)
        gc=renderer.new_gc()
        try:
            self._set_gc_clip(gc)
            renderer.draw_image(gc,left,bottom,image)
        finally:
            gc.restore()
        self.stale=False
