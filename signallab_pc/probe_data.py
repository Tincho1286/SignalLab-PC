"""Read plotted points without interpolation or changes to scientific data."""
from bisect import bisect_left
from dataclasses import dataclass
import numpy as np
from matplotlib.container import BarContainer, StemContainer
from matplotlib.collections import PathCollection
from .signal_plot import vertical_axis_name
from .uniform_axis import sample_coordinate, sample_index


def attach_signal(artists, source, component):
    targets=[artists.markerline] if isinstance(artists,StemContainer) else artists if isinstance(artists,(tuple,list)) else [artists]
    for artist in targets:artist._signallab_probe_source=(source,component)


@dataclass
class Trace:
    axis:object
    artist:object
    label:str
    x:np.ndarray
    y:np.ndarray
    spatial:bool=False

    def __post_init__(self):
        self._spatial_view=None
        self._magnetic_index = None
        self._step_style = getattr(self.artist,'get_drawstyle',lambda:'default')()
        self._descending = False
        self.valid=np.flatnonzero(np.isfinite(self.x))
        if self.spatial:
            self.sorted_x = np.empty(0)
            return
        self.sorted_x=self.x[self.valid]
        difference=np.diff(self.sorted_x)
        if difference.size and np.all(difference<=0):
            self._descending = np.any(difference<0)
            if self._descending:
                self.valid=self.valid[::-1];self.sorted_x=self.sorted_x[::-1]
        elif difference.size and not np.all(difference>=0):self.spatial=True

    @property
    def key(self):return id(self.artist)

    @property
    def sample_source(self):
        return getattr(self.artist, '_signallab_table_source', None) or getattr(self.artist, '_signallab_probe_source', None)

    def sample_point(self, index):
        source, component = self.sample_source
        coordinate = sample_coordinate(source, index)
        complete = getattr(self.artist, '_signallab_probe_values', None)
        if complete is not None:
            return coordinate, float(complete[2][index])
        value = source.values[index]
        if component == 'real':
            value = value.real
        elif component == 'imag':
            value = value.imag
        elif component == 'magnitude':
            value = abs(value)
        elif component == 'density_db':
            value = 10 * np.log10(value.real) if value.real > 0 else np.nan
        else:
            value = np.angle(value) if value else np.nan
        return coordinate, float(value)

    def point(self,x,y=None):
        curve=getattr(self.artist,'_signallab_probe_curve',None)
        if curve is not None:
            coordinates,values=curve
            descending=coordinates[-1]<coordinates[0];ordered=coordinates[::-1] if descending else coordinates
            base=getattr(self.axis,'_signallab_index_origin',0)
            native=int if ordered.dtype.kind in 'iu' else float
            def position(value):return native(value)-base
            if len(ordered)==1:
                display=self.axis.get_xaxis_transform().transform(((position(ordered[0]),0),(x,0)))
                distance=abs(display[0,0]-display[1,0])
                if not np.isfinite(distance) or distance>9*self.axis.figure.canvas.device_pixel_ratio:return None
            elif x<position(ordered[0]) or x>position(ordered[-1]):return None
            where=bisect_left(ordered,x,key=position) if base else int(np.searchsorted(ordered,x))
            ids=[i for i in (where-1,where) if 0<=i<len(ordered)]
            index=min(ids,key=lambda i:abs(position(ordered[i])-x));index=len(coordinates)-1-index if descending else index
            coordinate=int(coordinates[index]) if coordinates.dtype.kind in 'iu' else float(coordinates[index])
            point=coordinate,float(values[index])
            original=getattr(self.artist,'_signallab_scientific_y',None)
            return (*point,float(original[index])) if original is not None else point
        if self.sample_source is not None:
            source, _ = self.sample_source
            base = getattr(self.axis,'_signallab_index_origin',0)
            index = sample_index(source, x, base=base)
            return self.sample_point(index) if index is not None else None
        complete=getattr(self.artist,'_signallab_probe_values',None)
        if complete is not None:
            origin,step,values=complete
            end=origin+step*(len(values)-1)
            if len(values)>1 and not min(origin,end)<=x<=max(origin,end):return None
            index=min(max(int(np.floor((x-origin)/step+.5)),0),len(values)-1)
            return float(origin+index*step),float(values[index])
        if not self.valid.size:return None
        if self.spatial:
            # Scatter and complex-plane loops require a 2-D screen distance.
            if y is None:return None
            index=self.spatial_index(x,y)
            if index is None:return None
        else:
            if self.valid.size>1 and not self.sorted_x[0]<=x<=self.sorted_x[-1]:return None
            if self._step_style=='steps-post':
                if not self.sorted_x[0]<=x<=self.sorted_x[-1]:return None
                where=(int(np.searchsorted(self.sorted_x,x,side='left')) if self._descending else
                       int(np.searchsorted(self.sorted_x,x,side='right'))-1)
                index=self.valid[max(0,where)]
                return x,float(self.y[index]),int(index)
            where=int(np.searchsorted(self.sorted_x,x));candidates=[i for i in (where-1,where) if 0<=i<len(self.valid)]
            index=self.valid[min(candidates,key=lambda i:abs(self.sorted_x[i]-x))]
        base=getattr(self.axis,'_signallab_index_origin',None)
        coordinate=float(self.x[index]) if base is None else base+int(round(self.x[index]))
        return coordinate,float(self.y[index])

    def spatial_index(self,x,y):
        axis=self.axis
        target=axis.transData.transform((x,y))
        if not np.isfinite(target).all():return None
        # The index lives in pixel space so zoom, resize, or a different scale
        # must rebuild it. A fresh Trace is created when the source data changes.
        view=(axis.get_xlim(),axis.get_ylim(),axis.bbox.bounds,axis.get_xscale(),axis.get_yscale(),
              tuple(axis.transData.get_affine().get_matrix().flat))
        if self._spatial_view!=view:
            ids=self.valid[np.isfinite(self.y[self.valid])]
            points=axis.transData.transform(np.column_stack((self.x[ids],self.y[ids])))
            finite=np.isfinite(points).all(axis=1)
            self._ids,self._points=ids[finite],points[finite]
            self._tree=None
            if len(self._ids)>=512:
                from scipy.spatial import cKDTree
                self._tree=cKDTree(self._points)
            self._spatial_view=view
        if not len(self._ids):return None
        if self._tree is None:
            indices=np.arange(len(self._ids))
        else:
            distance,index=self._tree.query(target,k=2)
            if not np.isfinite(distance[0]):return None
            if distance[0]!=distance[1]:return self._ids[index[0]]
            # Preserve the original sample order for exact distance ties.
            indices=np.sort(self._tree.query_ball_point(target,np.nextafter(distance[0],np.inf)))
        offsets=self._points[indices]-target
        distance=np.sum(offsets*offsets,axis=1)
        return self._ids[indices[np.argmin(distance)]]

    def nearby_index(self, x, y):
        """Latch a drawn point inside a small logical-pixel radius."""
        if y is None:
            return None
        transform = self.axis.transData
        target = transform.transform((x, y))
        if not np.isfinite(target).all():
            self.reset_hover()
            return None
        ratio = self.axis.figure.canvas.device_pixel_ratio

        def within(index, distance):
            if index is None:
                return False
            point = transform.transform((self.x[index], self.y[index]))
            return self.axis.bbox.contains(*point) and np.hypot(*(point - target)) <= distance * ratio

        if within(self._magnetic_index, 14):
            return self._magnetic_index
        nearest = self.spatial_index(x, y)
        self._magnetic_index = nearest if within(nearest, 9) else None
        return self._magnetic_index

    def reset_hover(self):
        self._magnetic_index = None

    def magnetic_point(self, x, y):
        if not self.spatial:
            return self.point(x, y)
        index = self.nearby_index(x, y)
        if index is None:
            return None
        return float(self.x[index]), float(self.y[index]), int(index)

    def describe(self, point):
        if len(point)>2 and getattr(self.artist,'_signallab_scientific_y',None) is not None:
            return 'Marcador en el límite de la escala' if point[2]!=point[1] else ''
        if not self.spatial or len(point) < 3:
            return ''
        eye = getattr(self.artist, '_signallab_probe_eye', None)
        if eye is not None:
            segments, anchors, origin, sps = eye
            row, column = divmod(point[2], segments.shape[1])
            decision = origin + int(anchors[row])
            return f'Traza {row + 1} · Decisión n = {decision} · Muestra n = {decision + column - sps}'
        source = getattr(self.artist, '_signallab_spatial_source', None)
        if source is None:
            return 'Punto calculado'
        label, indices = source
        return f'{label} {indices[point[2]]}'

    def scientific_value(self, point):
        return point[2] if len(point)>2 and getattr(self.artist,'_signallab_scientific_y',None) is not None else point[1]


class PlanePointer:
    spatial = True

    def __init__(self,axis, *, fallback=False):
        self.axis=axis;self.artist=axis.patch;self.label=getattr(axis,'_signallab_plane_label','Posición en el plano')
        self.fallback = fallback
    @property
    def key(self):return id(self.axis.patch)
    def point(self,x,y=None):
        return (float(x),float(y)) if y is not None and np.isfinite([x,y]).all() else None

    def describe(self, point):
        return 'Posición libre'


class SampledPlane(PlanePointer):
    """Use the same pixel-space capture for scientific points in any plane."""

    def __init__(self, axis, label, x, y, revision):
        super().__init__(axis)
        self.label = label
        self.coordinates = x, y
        self.revision = revision
        self.samples = None

    def point(self, x, y=None):
        free = super().point(x, y)
        if free is None:
            self.reset_hover()
            return None
        if self.samples is None:
            self.samples = Trace(self.axis, self.artist, self.label, *self.coordinates, spatial=True)
        return self.samples.magnetic_point(x, y) or free

    def reset_hover(self):
        if self.samples is not None:
            self.samples.reset_hover()


class LocusPointer(SampledPlane):
    """Locate a computed pole on the full gain grid in screen coordinates."""

    def __init__(self, axis, study):
        roots = study.poles.ravel()
        super().__init__(axis, 'Lugar de raíces', roots.real, roots.imag, id(study))
        self.study = study

    def point(self, x, y=None):
        point = super().point(x, y)
        if point is not None and len(point) == 3:
            gain, branch = divmod(point[2], self.study.poles.shape[1])
            return (*point[:2], gain, branch)
        return point

    def describe(self, point):
        if len(point) == 2:
            return 'Posición libre'
        x, y, gain, branch = point
        text = f'Polo calculado · K = {self.study.gains[gain]:.10g} · Rama {branch + 1}'
        radius = float(np.hypot(x, y))
        if self.study.domain == 'analog' and radius > 0:
            return text + f' · ζ = {-x/radius:.6g} · ωₙ = {radius:.6g} rad/s'
        if self.study.domain == 'digital':
            return text + f' · |z| = {radius:.6g}'
        return text


class RootsPointer(SampledPlane):
    def __init__(self, axis, roots):
        from .pole_zero_marks import root_offsets

        zeros, poles = roots
        values = np.concatenate(roots)
        x, y = root_offsets(values, axis.name == 'polar').T
        super().__init__(axis, 'Polos y ceros', x, y, id(roots))
        self.values = values
        self.zeros, self.poles = zeros, poles

    def describe(self, point):
        if len(point) == 2:
            return super().describe(point)
        value = self.values[point[2]]
        zeros = np.count_nonzero(self.zeros == value)
        poles = np.count_nonzero(self.poles == value)
        labels = []
        if poles:
            labels.append(f'{poles} polos' if poles > 1 else 'Polo')
        if zeros:
            labels.append(f'{zeros} ceros' if zeros > 1 else 'Cero')
        return ' y '.join(labels) + f' · Raíz = {value:.8g}'


class SmithPointer(SampledPlane):
    def __init__(self, axis, network):
        frequency, reflection, references, constant = network
        super().__init__(axis, 'Reflexión de entrada', reflection.real, reflection.imag, id(network))
        self.frequency, self.reflection, self.references = frequency, reflection, references
        self.constant = constant

    def describe(self, point):
        if len(point) == 2:
            return super().describe(point)

        from .rf_line import smith_values

        index = point[2]
        frequency = self.frequency[index]
        impedance, admittance = smith_values(self.reflection[index])
        impedance, admittance = complex(impedance), complex(admittance)
        reference = self.references[index]
        def display(value, scale=1):
            if np.isinf(abs(value)):
                return '∞'
            if not np.isfinite(value):
                return 'No definido'
            return f'{value * scale:.7g}'

        note = f'{frequency:.10g} Hz'
        if self.constant and len(self.frequency) > 1:
            note += f' · Γ constante en {self.frequency[0]:.8g}–{self.frequency[-1]:.8g} Hz'
        return (f'{note} · Z = {display(impedance, reference)} Ω'
                f' · z = {display(impedance)} · y = {display(admittance)}')


def collect(figure):
    traces=[]
    from .interval_probe import bar_trace
    for axis in figure.axes:
        if getattr(axis, '_signallab_custom_cursor', False):
            continue
        if axis.name=='3d' or not axis.axison or getattr(axis,'_colorbar',None) is not None:continue
        if getattr(axis,'_signallab_plane',False):
            study = getattr(axis, '_signallab_locus', None)
            roots = getattr(axis, '_signallab_roots', None)
            smith = getattr(axis, '_signallab_smith', None)
            if study is not None:
                traces.append(LocusPointer(axis, study))
            elif smith is not None:
                traces.append(SmithPointer(axis, smith))
            elif roots is not None and any(values.size for values in roots):
                traces.append(RootsPointer(axis, roots))
            else:
                traces.append(PlanePointer(axis))
            continue
        stems={id(c.markerline):c for c in axis.containers if isinstance(c,StemContainer)}
        baselines={id(c.baseline) for c in axis.containers if isinstance(c,StemContainer)}
        has_spatial = False
        for artist in [*axis.lines,*axis.collections,*axis.images]:
            if getattr(artist,'_signallab_probe',False) or getattr(artist,'_signallab_reference',False) or not artist.get_visible() or artist.get_alpha()==0 or id(artist) in baselines:continue
            try:
                from .grid_probe import grid_trace
                grid=grid_trace(axis,artist)
                if grid is not None:traces.append(grid);continue
                eye=getattr(artist,'_signallab_probe_eye',None)
                if eye is not None:
                    coordinates=eye[0].reshape(-1,2)
                    x,y=coordinates[:,0],coordinates[:,1];spatial=True
                elif artist in axis.lines:
                    if artist.get_transform()!=axis.transData:continue
                    x=np.ma.filled(np.ma.asarray(artist.get_xdata(orig=False),dtype=float),np.nan)
                    y=np.ma.filled(np.ma.asarray(artist.get_ydata(orig=False),dtype=float),np.nan);spatial=False
                elif isinstance(artist,PathCollection) and artist.get_offset_transform()==axis.transData:
                    offsets=np.ma.filled(artist.get_offsets(),np.nan);x=offsets[:,0];y=offsets[:,1];spatial=True
                else:continue
                if np.ndim(x)!=1 or len(x)!=len(y) or not len(x):continue
                label=(stems[id(artist)].get_label() if id(artist) in stems else artist.get_label()) or ''
                if label.startswith('_'):label=vertical_axis_name(axis) or 'Traza '+str(len(traces)+1)
                trace = Trace(axis,artist,label,x,y,spatial)
                traces.append(trace)
                has_spatial |= trace.spatial
            except (ValueError,TypeError,IndexError):continue
        for container in axis.containers:
            if isinstance(container, BarContainer):
                trace = bar_trace(axis, container)
                if trace is not None:
                    traces.append(trace)
        if has_spatial:
            traces.append(PlanePointer(axis, fallback=True))
    return traces


def linked_eye_readings(traces, reference, point):
    eye = getattr(reference.artist, '_signallab_probe_eye', None)
    if eye is None or len(point) != 3:
        return {}
    index = point[2]
    related = {}
    for trace in traces:
        other = getattr(trace.artist, '_signallab_probe_eye', None)
        if trace is not reference and other is not None and other[1] is eye[1]:
            related[trace.key] = (float(trace.x[index]), float(trace.y[index]), index)
    return related


def compatible(axis,other):
    if axis is other:return True
    if axis.name!=other.name:return False
    if other in axis.get_shared_x_axes().get_siblings(axis):return True
    tag=getattr(axis,'_signallab_coordinate',None)
    return tag is not None and tag==getattr(other,'_signallab_coordinate',None)


def readings(traces,axis,x,y, *, magnetic=False):
    result={}
    base=getattr(axis,'_signallab_index_origin',0)
    local = False
    fallback = None
    for trace in traces:
        if getattr(trace, 'fallback', False):
            if magnetic and trace.axis is axis:
                fallback = trace
            continue
        linked=trace.axis is axis if getattr(trace,'cell_values',False) else compatible(axis,trace.axis)
        if linked:
            origin=getattr(trace.axis,'_signallab_index_origin',0)
            locate = trace.magnetic_point if magnetic and isinstance(trace, Trace) else trace.point
            point=locate(x+(base-origin),y if trace.axis is axis else None)
            if point is not None:
                result[trace.key]=point
                local |= trace.axis is axis
    if not local and fallback is not None:
        point = fallback.point(x, y)
        if point is not None:
            result[fallback.key] = point
    return result


def nearest_reading(traces, points, axis, x, y):
    """Pick the nearest readable point in screen space on the hovered panel."""
    local = [trace.key for trace in traces if trace.axis is axis and trace.key in points]
    if len(local) < 2:
        return next(iter(local), next(iter(points), None))
    base = getattr(axis, '_signallab_index_origin', 0)
    target = axis.transData.transform((x, y))
    coordinates = np.array([(points[key][0] - base, points[key][1]) for key in local])
    offsets = axis.transData.transform(coordinates) - target
    distances = np.hypot(offsets[:, 0], offsets[:, 1])
    finite = np.flatnonzero(np.isfinite(distances))
    return local[finite[distances[finite].argmin()]] if finite.size else local[0]


def trace_name(trace):
    panel = vertical_axis_name(trace.axis) or trace.axis.get_title()
    return f'{panel} · {trace.label}' if panel and panel != trace.label else trace.label
