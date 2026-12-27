"""Read plotted points without interpolation or changes to scientific data."""
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from math import hypot, isfinite
import numpy as np
from matplotlib.container import BarContainer, StemContainer
from matplotlib.collections import PathCollection, QuadMesh
from .signal_plot import vertical_axis_name
from .phase_display import phase_floor
from .uniform_axis import sample_coordinate, sample_index


def attach_signal(artists, source, component):
    targets=[artists.markerline] if isinstance(artists,StemContainer) else artists if isinstance(artists,(tuple,list)) else [artists]
    floor = phase_floor(source) if component == 'phase' else 0.0
    for artist in targets:
        artist._signallab_probe_source=(source,component)
        artist._signallab_phase_floor=floor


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
        self._repeated_x = False
        self.valid=np.flatnonzero(np.isfinite(self.x))
        if self.spatial:
            self.sorted_x = np.empty(0)
            return
        self.sorted_x=self.x[self.valid]
        difference=np.diff(self.sorted_x)
        self._repeated_x = bool(np.any(difference==0))
        if difference.size and np.all(difference<=0):
            self._descending = np.any(difference<0)
            if self._descending:
                self.valid=self.valid[::-1];self.sorted_x=self.sorted_x[::-1]
        elif difference.size and not np.all(difference>=0):self.spatial=True

    def nearest_x(self, ordered, after, coordinate, x):
        first = max(0, after-1)
        second = min(after, len(ordered)-1)
        left, right = coordinate(ordered[first]), coordinate(ordered[second])
        if self.axis.get_xscale() == 'linear':
            return first if x-left <= right-x or after == len(ordered) else second
        # A log/symlog scale changes which stored point is closest on screen.
        transform = self.axis.xaxis.get_transform()
        a, b, current = transform.transform(np.array([left, right, x]))
        return first if abs(current-a) <= abs(b-current) else second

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
            value = np.angle(value) if abs(value) > getattr(self.artist,'_signallab_phase_floor',0.) else np.nan
        return coordinate, float(value)

    def point(self,x,y=None):
        if not isfinite(x):
            return None
        # Holds retain all their vertices. Resolve the plateau before looking
        # up a nearby sample, which could belong to the next time interval.
        if not self.spatial and self._step_style.startswith('steps') and self.valid.size>1:
            if not self.sorted_x[0]<=x<=self.sorted_x[-1]:return None
            if self._step_style=='steps-mid':
                right=int(np.searchsorted(self.sorted_x,x))
                left=max(0,right-1)
                # Matplotlib constructs the midpoint in data coordinates.
                midpoint=self.sorted_x[left]*.5+self.sorted_x[right]*.5
                where=left if x<midpoint else right
            elif (self._step_style=='steps-post') != self._descending:
                where=int(np.searchsorted(self.sorted_x,x,side='right'))-1
            else:
                where=int(np.searchsorted(self.sorted_x,x,side='left'))
            index=int(self.valid[where])
            return x,float(self.y[index]),index
        curve=getattr(self.artist,'_signallab_probe_curve',None)
        if curve is not None:
            coordinates,values=curve
            descending=coordinates[-1]<coordinates[0];ordered=coordinates[::-1] if descending else coordinates
            base=getattr(self.axis,'_signallab_index_origin',0)
            native=int if ordered.dtype.kind in 'iu' else float
            def position(value):return native(value)-base
            if len(ordered)==1:
                if not self.single_x_hit(position(ordered[0]),x):return None
            elif x<position(ordered[0]) or x>position(ordered[-1]):return None
            # NumPy promotes an entire integer axis when searching for a float.
            where=bisect_left(ordered,x,key=position)
            index=self.nearest_x(ordered,where,position,x);index=len(coordinates)-1-index if descending else index
            coordinate=int(coordinates[index]) if coordinates.dtype.kind in 'iu' else float(coordinates[index])
            point=coordinate,float(values[index])
            original=getattr(self.artist,'_signallab_scientific_y',None)
            return (*point,float(original[index])) if original is not None else point
        if self.sample_source is not None:
            source, _ = self.sample_source
            base = getattr(self.axis,'_signallab_index_origin',0)
            if source.values.size == 1:
                index = 0 if self.single_x_hit(sample_coordinate(source,0)-base,x) else None
            else:
                index = sample_index(source, x, base=base)
                if index is not None and self.axis.get_xscale()!='linear':
                    neighbors=range(max(0,index-1),min(source.values.size,index+2))
                    coordinates=[sample_coordinate(source,row)-base for row in neighbors]
                    pixels=self.axis.xaxis.get_transform().transform(np.array([*coordinates,x]))
                    index=neighbors.start+int(np.argmin(abs(pixels[:-1]-pixels[-1])))
            return self.sample_point(index) if index is not None else None
        complete=getattr(self.artist,'_signallab_probe_values',None)
        if complete is not None:
            origin,step,values=complete
            end=origin+step*(len(values)-1)
            if len(values)==1:
                return (float(origin),float(values[0])) if self.single_x_hit(origin,x) else None
            if not min(origin,end)<=x<=max(origin,end):return None
            index=min(max(int(np.floor((x-origin)/step+.5)),0),len(values)-1)
            if self.axis.get_xscale()!='linear':
                neighbors=range(max(0,index-1),min(len(values),index+2))
                coordinates=[origin+step*row for row in neighbors]
                pixels=self.axis.xaxis.get_transform().transform(np.array([*coordinates,x]))
                index=neighbors.start+int(np.argmin(abs(pixels[:-1]-pixels[-1])))
            return float(origin+index*step),float(values[index])
        if not self.valid.size:return None
        if self.spatial:
            # Scatter and complex-plane loops require a 2-D screen distance.
            if y is None:return None
            index=self.spatial_index(x,y)
            if index is None:return None
        else:
            if self.valid.size==1 and not self.single_x_hit(self.sorted_x[0],x):return None
            if self.valid.size>1 and not self.sorted_x[0]<=x<=self.sorted_x[-1]:return None
            where=int(np.searchsorted(self.sorted_x,x))
            nearest=self.nearest_x(self.sorted_x,where,float,x)
            index=self.valid[nearest]
            if y is not None and self._repeated_x:
                coordinate=self.sorted_x[nearest]
                start,stop=np.searchsorted(self.sorted_x,coordinate,side='left'),np.searchsorted(self.sorted_x,coordinate,side='right')
                if stop-start>1:
                    options=self.valid[start:stop]
                    values=self.y[options]
                    valid=np.isfinite(values)
                    if valid.any():
                        projected=self.axis.yaxis.get_transform().transform(np.r_[values[valid],y])
                        index=options[valid][np.argmin(abs(projected[:-1]-projected[-1]))]
        base=getattr(self.axis,'_signallab_index_origin',None)
        coordinate=float(self.x[index]) if base is None else base+int(round(self.x[index]))
        return coordinate,float(self.y[index])

    def single_x_hit(self, coordinate, x):
        transform = self.axis.get_xaxis_transform()
        points = transform.transform(((coordinate, 0), (x, 0)))
        distance = abs(points[0,0]-points[1,0])
        return isfinite(distance) and distance <= 9*self.axis.figure.canvas.device_pixel_ratio

    def spatial_view(self):
        axis=self.axis
        # The index lives in pixel space so zoom, resize, or a different scale
        # must rebuild it. A fresh Trace is created when the source data changes.
        view=(axis.get_xlim(),axis.get_ylim(),axis.bbox.bounds,axis.get_xscale(),axis.get_yscale())
        if axis.name=='polar':view+=axis.get_theta_offset(),axis.get_theta_direction(),axis.get_rorigin()
        if self._spatial_view!=view:
            ids=self.valid[np.isfinite(self.y[self.valid])]
            points=axis.transData.transform(np.column_stack((self.x[ids],self.y[ids])))
            lowx,lowy,highx,highy=axis.bbox.extents
            shown=((points[:,0]>=lowx)&(points[:,0]<=highx)&(points[:,1]>=lowy)&(points[:,1]<=highy))
            if axis.name=='polar':
                shown[shown]=axis.patch.contains_points(points[shown],radius=1e-6)
            self._ids,self._points=ids[shown],points[shown]
            self._tree=None
            # A fresh scatter view (including a live frame) can be cheaper
            # to scan directly than to construct and query a spatial tree.
            if len(self._ids) >= 8192:
                from scipy.spatial import cKDTree
                self._tree=cKDTree(self._points,leafsize=24,compact_nodes=False,balanced_tree=False)
            self._spatial_view=view
            self.reset_hover()

    def nearest_screen(self, target, radius):
        if not len(self._ids):return None
        if self._tree is not None:
            distance,index=self._tree.query(target,k=2,distance_upper_bound=np.nextafter(radius,np.inf))
            if not isfinite(distance[0]):return None
            if distance[0]!=distance[1]:return int(index[0]),distance[0]
            # Preserve the original sample order for exact distance ties.
            tied=self._tree.query_ball_point(target,np.nextafter(distance[0],np.inf))
            return min(tied,default=int(index[0])),distance[0]
        offsets=self._points-target
        distances=np.hypot(offsets[:,0],offsets[:,1])
        index=int(np.argmin(distances))
        return (index,distances[index]) if distances[index]<=radius else None

    def spatial_index(self,x,y):
        self.spatial_view()
        target=self.axis.transData.transform((x,y))
        result=self.nearest_screen(target,float('inf')) if all(map(isfinite,target)) else None
        return self._ids[result[0]] if result is not None else None

    def nearby_index(self, x, y):
        """Latch a drawn point inside a small logical-pixel radius."""
        if y is None:
            return None
        target = self.axis.transData.transform((x, y))
        if not all(map(isfinite,target)):
            self.reset_hover()
            return None
        ratio = self.axis.figure.canvas.device_pixel_ratio

        self.spatial_view()
        nearest = self.nearest_screen(target, 9*ratio)
        if self._magnetic_index is not None:
            distance = hypot(*(self._points[self._magnetic_index]-target))
            if distance <= 14*ratio and (nearest is None or distance <= nearest[1]+1.5*ratio):
                return self._ids[self._magnetic_index]
        self._magnetic_index = nearest[0] if nearest is not None else None
        return self._ids[self._magnetic_index] if nearest is not None else None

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
        self.zeros,self.poles=Counter(zeros),Counter(poles)

    def describe(self, point):
        if len(point) == 2:
            return super().describe(point)
        value = self.values[point[2]]
        zeros,poles=self.zeros[value],self.poles[value]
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
        gamma = self.reflection[index]
        impedance, admittance = smith_values(gamma)
        impedance, admittance = complex(impedance), complex(admittance)
        # The numerical network uses NaN for unbounded quantities. Distinguish
        # the two ideal terminations from other unrepresentable values.
        if gamma == 1:
            impedance = float('inf')
        elif gamma == -1:
            admittance = float('inf')
        reference = self.references[index]
        def display(value, scale=1):
            if np.isinf(abs(value)):
                return '∞'
            if not np.isfinite(value):
                return 'No definido'
            if value.imag == 0:
                return f'{value.real * scale:.7g}'
            return f'{value * scale:.7g}'

        note = f'{frequency:.10g} Hz'
        if self.constant and len(self.frequency) > 1:
            note += f' · Γ constante en {self.frequency[0]:.8g}–{self.frequency[-1]:.8g} Hz'
        return (f'{note} · Z = {display(impedance, reference)} Ω'
                f' · z = {display(impedance)} · y = {display(admittance)}')


class WireframePointer(PlanePointer):
    """Find rendered mesh vertices in screen space and report their 3D data."""
    cell_values = True
    projected = True

    def __init__(self, axis, vertices):
        super().__init__(axis)
        self.label=axis.get_zlabel() or 'Altura de la malla'
        self.vertices=vertices
        self.projection=None
        self.samples=None

    def sync_projection(self):
        matrix=self.axis.M
        if matrix is None:return
        signature=matrix.tobytes()
        if signature!=self.projection:
            from mpl_toolkits.mplot3d.proj3d import proj_transform
            x,y,_=proj_transform(*self.vertices.T,matrix)
            self.samples=Trace(self.axis,self.artist,self.label,x,y,spatial=True)
            self.projection=signature

    def point(self, x, y=None):
        self.sync_projection()
        return self.samples.magnetic_point(x,y) if self.samples is not None else None

    def reproject(self, point):
        self.sync_projection()
        index=point[2]
        return float(self.samples.x[index]),float(self.samples.y[index]),index

    def measurement(self, point):
        return tuple(map(float,self.vertices[point[2]]))

    def reset_hover(self):
        if self.samples is not None:self.samples.reset_hover()


def attach_wireframe(axis, x, y, z, stride):
    nrows,ncols=z.shape
    shown=np.zeros(z.shape,dtype=bool)
    shown[::stride,:]=True;shown[-1,:]=True
    shown[:,::stride]=True;shown[:,-1]=True
    shows_value=shown&np.isfinite(z)
    axis._signallab_wireframe=np.column_stack((x[shows_value],y[shows_value],z[shows_value]))


def readable_axes(figure):
    return (axis for axis in figure.axes if axis.get_visible() and getattr(axis,'_colorbar',None) is None
            and not getattr(axis,'_signallab_custom_cursor',False) and
            (hasattr(axis,'_signallab_wireframe') if axis.name=='3d' else axis.axison))


def trace_artists(axis):
    baselines={id(c.baseline) for c in axis.containers if isinstance(c,StemContainer)}
    return (artist for artist in [*axis.lines,*axis.collections,*axis.images]
            if not getattr(artist,'_signallab_probe',False) and not getattr(artist,'_signallab_reference',False)
            and artist.get_visible() and artist.get_alpha()!=0 and id(artist) not in baselines)


def figure_revision(figure):
    """Check stored data identities before reconstructing traces after a redraw."""
    from matplotlib.lines import Line2D
    from matplotlib.image import AxesImage

    def artist_revision(artist):
        data=getattr(artist,'_signallab_probe_curve',None)
        if data is not None:return tuple(map(id,data)),id(getattr(artist,'_signallab_scientific_y',None))
        data=getattr(artist,'_signallab_probe_values',None)
        if data is not None:return id(data),
        data=getattr(artist,'_signallab_probe_eye',None)
        if data is not None:return id(data),
        source=getattr(artist,'_signallab_table_source',None) or getattr(artist,'_signallab_probe_source',None)
        if isinstance(artist,Line2D):
            return id(artist.get_xdata()),id(artist.get_ydata()),id(source),artist.get_drawstyle()
        if isinstance(artist,AxesImage):return id(artist.get_array()),tuple(artist.get_extent()),artist.origin,id(getattr(artist,'_signallab_cell_centers',None))
        if isinstance(artist,QuadMesh):return id(artist.get_array()),id(artist.get_coordinates()),id(getattr(artist,'_signallab_cell_centers',None))
        if isinstance(artist,PathCollection):return id(artist.get_offsets()),
        return ()

    result=[]
    for axis in readable_axes(figure):
        tags=tuple(id(getattr(axis,'_signallab_'+name,None)) for name in ('locus','roots','smith','wireframe'))
        charts=()
        if not getattr(axis,'_signallab_plane',False) and axis.name!='3d':
            bars=tuple((id(container),container.get_label(),tuple(
                (patch.get_x(),patch.get_y(),patch.get_width(),patch.get_height(),patch.get_visible())
                for patch in container.patches)) for container in axis.containers if isinstance(container,BarContainer))
            charts=tuple((id(artist),artist.get_label(),artist_revision(artist)) for artist in trace_artists(axis)),bars
        result.append((id(axis),getattr(axis,'_signallab_coordinate',None),
                       getattr(axis,'_signallab_index_origin',None),tags,charts))
    return tuple(result)


def collect(figure):
    traces=[]
    from .interval_probe import bar_trace
    for axis in readable_axes(figure):
        if axis.name=='3d':
            vertices=axis._signallab_wireframe
            if vertices.size:traces.append(WireframePointer(axis,vertices))
            continue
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
        has_spatial = False
        for artist in trace_artists(axis):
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
    if not local:return next((key for key, point in points.items() if isfinite(point[1])),None)
    if len(local)==1:return local[0] if isfinite(points[local[0]][1]) else None
    base = getattr(axis, '_signallab_index_origin', 0)
    target = axis.transData.transform((x, y))
    coordinates = np.array([(points[key][0] - base, points[key][1]) for key in local])
    offsets = axis.transData.transform(coordinates) - target
    distances = np.hypot(offsets[:, 0], offsets[:, 1])
    finite = np.flatnonzero(np.isfinite(distances))
    return local[finite[distances[finite].argmin()]] if finite.size else None


def trace_name(trace):
    panel = vertical_axis_name(trace.axis) or trace.axis.get_title()
    return f'{panel} · {trace.label}' if panel and panel != trace.label else trace.label
