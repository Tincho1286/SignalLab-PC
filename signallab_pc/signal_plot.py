"""Convención común de muestras, curvas y discontinuidades de fase."""
from bisect import bisect_left, bisect_right

import numpy as np
from .signal_semantics import is_discrete_plot


def plot_indices(values, budget=60000):
    """Reduce visual density while retaining real, imaginary and modulus extrema.

    Work in NumPy batches rather than a Python loop over each visual bucket.
    The selected indices and original sample order are unchanged.
    """
    values=np.asarray(values)
    count=values.size
    if count<=budget:return np.arange(count,dtype=np.int64)
    blocks=max(1,(budget-2)//6)
    width=(count+blocks-1)//blocks
    full=count//width
    chosen=[np.array([0,count-1],dtype=np.int64)]
    batch=max(1,1_048_576//width)
    for first in range(0,full,batch):
        stop=min(full,first+batch)
        chunk=values[first*width:stop*width].reshape(-1,width)
        starts=np.arange(first,stop,dtype=np.int64)*width
        with np.errstate(over='ignore'):
            magnitude=np.hypot(chunk.real,chunk.imag)
        for component in (chunk.real,chunk.imag,magnitude):
            chosen.extend((starts+np.argmin(component,axis=1),starts+np.argmax(component,axis=1)))
    if full*width<count:
        segment=values[full*width:]
        with np.errstate(over='ignore'):
            magnitude=np.hypot(segment.real,segment.imag)
        for component in (segment.real,segment.imag,magnitude):
            chosen.append(full*width+np.array([np.argmin(component),np.argmax(component)],dtype=np.int64))
    return np.unique(np.concatenate(chosen))


def _bucket_extrema(matrix):
    """Avoid two full contiguous copies when reducing strided I/Q views."""
    if matrix.flags.c_contiguous:
        return np.argmin(matrix,axis=1),np.argmax(matrix,axis=1)
    count,width=matrix.shape
    block=max(1,65536//width)
    minima=np.empty(count,dtype=np.intp)
    maxima=np.empty_like(minima)
    for offset in range(0,count,block):
        rows=slice(offset,offset+block)
        part=np.ascontiguousarray(matrix[rows])
        np.argmin(part,axis=1,out=minima[rows])
        np.argmax(part,axis=1,out=maxima[rows])
        del part
    return minima,maxima


def _envelope_indices(y,start,end,budget):
    """First/last and extrema of each bucket, in original traversal order."""
    size=end-start
    if size<=budget:return np.arange(start,end,dtype=np.int64)
    width=(size+max(1,(budget-2)//2)-1)//max(1,(budget-2)//2)
    count=size//width
    matrix=y[start:start+count*width].reshape(count,width)
    offsets=np.arange(count,dtype=np.int64)*width+start
    minima,maxima=_bucket_extrema(matrix)
    chosen=[np.array([start,end-1]),offsets+minima,offsets+maxima]
    if start+count*width<end:
        tail=y[start+count*width:end]
        chosen.append(start+count*width+np.array([np.argmin(tail),np.argmax(tail)]))
    return np.unique(np.concatenate(chosen))


def _display_budget(axis, discrete):
    return max(1000,min(24000,int(max(axis.bbox.width,300)*(3 if discrete else 5))))


def _stem_vertices(x,y):
    """Each vertical path ends with a gap. Never join neighboring samples."""
    points=np.empty((3*len(x),2),dtype=float)
    points[0::3,0]=points[1::3,0]=x
    points[0::3,1]=0.
    points[1::3,1]=y
    points[2::3]=np.nan
    return points


def _dense_stems(axis,x,y,color,label,channel_panel=False):
    from matplotlib.container import StemContainer
    from matplotlib.collections import LineCollection
    if channel_panel:
        from .channel_stems import ChannelStems
        collection=ChannelStems
    else:
        collection=LineCollection
    stems=collection([_stem_vertices(x,y)],colors=[color],linewidths=.9,label='_nolegend_')
    stems.get_paths()[0].should_simplify=False
    # Only the markers and the zero baseline contribute to autoscaling.
    axis.add_collection(stems,autolim=False)
    marker,=axis.plot(x,y,linestyle='none',marker='o',color=color,markersize=3,label='_nolegend_')
    baseline,=axis.plot([x[0],x[-1]],[0.,0.],linestyle='none',marker='none',label='_nolegend_')
    container=StemContainer((marker,stems,baseline),label=label)
    axis.add_container(container)
    return container


class AdaptiveSamples:
    """Visual-only envelope with exact scientific arrays behind the artist."""
    def __init__(self,axis,x,y,*,discrete=False,base=0):
        self.axis,self.x,self.y,self.discrete,self.base=axis,x,y,discrete,base
        self._extent=None
        self.artist=None

    def is_reduced(self, line):
        if self._extent is None:
            return False
        start, stop, _ = self._extent
        return len(line.get_xdata()) < stop - start

    def select(self, bounds=None, *, skip_unchanged=False):
        budget=_display_budget(self.axis,self.discrete)
        if bounds is None:
            start,end=0,len(self.x)
        else:
            low,high=sorted(bounds)
            # A large integer origin is subtracted only for plotting, not for readings.
            low,high=low+self.base,high+self.base
            native=int if self.x.dtype.kind in 'iu' else float
            start=max(0,bisect_left(self.x,float(low),key=native)-1)
            end=min(len(self.x),bisect_right(self.x,float(high),key=native)+1)
            if end<=start or high<self.x[0] or low>self.x[-1]:
                self._extent=None
                return np.empty(0,dtype=np.int64)
        if skip_unchanged and self._extent==(start,end,budget):
            return None
        self._extent=start,end,budget
        return _envelope_indices(self.y,start,end,budget)

    def data(self,indices):
        x=self.x[indices]
        if self.base:x=np.asarray([int(value)-self.base for value in x],dtype=float)
        return x,self.y[indices]

    def bind(self,artist):
        from matplotlib.container import StemContainer
        self.artist=artist
        marker=artist.markerline if isinstance(artist,StemContainer) else artist
        marker._signallab_probe_curve=(self.x,self.y)
        marker._signallab_adaptive=self
        self.axis.callbacks.connect('xlim_changed',self.refresh)
        self.axis.figure.canvas.mpl_connect('resize_event',self.refresh)

    def refresh(self,*_):
        from matplotlib.container import StemContainer
        artist=self.artist
        marker=artist.markerline if isinstance(artist,StemContainer) else artist
        if marker.axes is not self.axis:return
        indices=self.select(self.axis.get_xlim(),skip_unchanged=True)
        if indices is None:return
        x,y=self.data(indices)
        marker.set_data(x,y)
        if isinstance(artist,StemContainer):
            artist.stemlines.set_segments([_stem_vertices(x,y)] if len(x) else [])
            if len(x):
                artist.stemlines.get_paths()[0].should_simplify=False


def _adaptive_data(axis,x,y,source,component,discrete,phase):
    # Existing tool-level coarse previews can be restored to full resolution
    # if and only if their coordinates and component refer to the same signal.
    if phase:return None
    if source is not None and component in ('real','imag','magnitude') and len(source.values)>len(x) and len(x)>1:
        full_x=source.axis
        if x[0]==full_x[0] and x[-1]==full_x[-1]:
            full_y=(source.values.real if component=='real' else source.values.imag if component=='imag' else abs(source.values))
            ids=np.searchsorted(full_x,x)
            if np.all(ids<len(full_x)) and np.array_equal(full_x[ids],x) and np.array_equal(full_y[ids],y):
                x,y=full_x,full_y
    if (len(x)<=_display_budget(axis,discrete) or len(x)!=len(y) or not np.isfinite(x).all() or not np.isfinite(y).all()
            or not np.all(x[1:]>x[:-1])):return None
    # Leave very large integer-origin paths to the precise index renderer.
    if x.dtype.kind in 'iu' and max(abs(int(x[0])),abs(int(x[-1])))>=2**53:return None
    base=getattr(axis,'_signallab_index_origin',0) or 0
    if base:return None
    return AdaptiveSamples(axis,x,y,discrete=discrete)


def horizontal_axis_name(axis):
    """Shared panels usually display the coordinate and its unit only on the bottom row."""
    if axis.get_xlabel():
        return axis.get_xlabel()
    return next((s.get_xlabel() for s in axis.get_shared_x_axes().get_siblings(axis) if s.get_xlabel()), '')


def vertical_axis_name(axis):
    text = axis.get_ylabel()
    original, rendered = getattr(axis.yaxis.label, '_signallab_axis_text', (text, text))
    return original if text == rendered else text

def plot_samples(axis,x,y,*,discrete=False,label=None,color=None,phase=False,source=None,component=None,channel_panel=False):
    x=np.asarray(x);y=np.asarray(y)
    adaptive=_adaptive_data(axis,x,y,source,component,discrete,phase)
    if adaptive is not None:
        x,y=adaptive.data(adaptive.select())
    if not discrete or len(x)==0:
        if phase and len(x)>1:
            # Separar el salto de rama sin borrar ninguna muestra válida.
            cuts=np.flatnonzero(np.isfinite(y[:-1]) & np.isfinite(y[1:]) & (abs(np.diff(y))>np.pi))+1
            x=np.insert(x.astype(float),cuts,np.nan);y=np.insert(y.astype(float),cuts,np.nan)
        held=source is not None and source.domain=='continuous' and source.metadata.get('operation') in ('response_input','selected_record','record_dc','record_ac') and source.metadata.get('input_interpolation')=='hold'
        held=held or source is not None and source.domain=='continuous' and source.metadata.get('operation') in ('reconstruction','reconstruction_study') and source.metadata.get('method')=='zoh'
        if held and adaptive is not None:
            # A zero-order hold changes at every sample; retain all of its steps.
            x,y=adaptive.x,adaptive.y;adaptive=None
        artists=axis.step(x,y,where='post',label=label,color=color) if held else axis.plot(x,y,label=label,color=color)
        if adaptive is not None:adaptive.bind(artists[0])
        if source is not None and component is not None:
            from .probe_data import attach_signal
            attach_signal(artists,source,component)
        return artists
    base=getattr(axis,'_signallab_index_origin',None)
    if base is None and x.dtype.kind in 'iu' and max(abs(int(x.min())),abs(int(x.max())))>=2**53:
        from matplotlib.container import StemContainer
        siblings=axis.get_shared_x_axes().get_siblings(axis)
        if any(isinstance(item,StemContainer) for sibling in siblings for item in sibling.containers):
            raise ValueError('Separá las señales con orígenes muy distantes para distinguir cada índice en el gráfico.')
        base=int(x[0])
        for sibling in siblings:sibling._signallab_index_origin=base
    if base is not None:
        indices=[int(index)-base for index in x]
        if any(abs(index)>=2**53 for index in indices):
            raise ValueError('El rango conjunto del gráfico no permite distinguir todos los índices.')
        x=np.asarray(indices,dtype=float)
    color=color or axis._get_lines.get_next_color()
    if adaptive is not None or len(x)>=512:
        result=_dense_stems(axis,x,y,color,label,channel_panel and adaptive is not None)
    else:
        result=axis.stem(x,y,linefmt=color,markerfmt='o',basefmt=' ',label=label)
    result.markerline.set_color(color);result.markerline.set_markersize(3)
    result.stemlines.set_color(color);result.stemlines.set_linewidth(.9)
    if adaptive is not None:adaptive.bind(result)
    axis.axhline(0,color='#617187',linewidth=.6,zorder=0)
    if source is not None and component is not None:
        from .probe_data import attach_signal
        attach_signal(result,source,component)
    return result


def update_sample_component(artists,source,component,values):
    """Replace only amplitudes for the same time base, including exact probe data."""
    from matplotlib.container import StemContainer
    from .probe_data import attach_signal

    stems=isinstance(artists,StemContainer)
    marker=artists.markerline if stems else artists[0]
    adaptive=getattr(marker,'_signallab_adaptive',None)
    if adaptive is not None:
        adaptive.y=values
        adaptive._extent=None
        marker._signallab_probe_curve=(adaptive.x,values)
        adaptive.refresh()
    else:
        marker.set_ydata(values)
        if stems:
            x=marker.get_xdata()
            if len(x)>=512:
                artists.stemlines.set_segments([_stem_vertices(x,values)])
                artists.stemlines.get_paths()[0].should_simplify=False
            else:
                segments=np.zeros((len(x),2,2))
                segments[:,:,0]=np.asarray(x)[:,None]
                segments[:,1,1]=values
                artists.stemlines.set_segments(segments)
    attach_signal(artists,source,component)
    return marker.axes


from fractions import Fraction
from matplotlib.ticker import MaxNLocator, ScalarFormatter, FuncFormatter, Locator

class IndexLocator(MaxNLocator):
    """Keep integer sample coordinates even when zooming below one sample."""
    def __init__(self):
        super().__init__(nbins=9,integer=True,min_n_ticks=1)
    def tick_values(self,vmin,vmax):
        return np.unique(np.rint(super().tick_values(vmin,vmax)))

class SampleMarkLocator(Locator):
    """One mark per integer while individual marks are visually distinguishable."""
    def __call__(self):
        return self.tick_values(*self.axis.get_view_interval())
    def tick_values(self,vmin,vmax):
        low,high=sorted((vmin,vmax));first=int(np.ceil(low));last=int(np.floor(high))
        # Drawing millions of coincident ticks is neither readable nor useful.
        # This affects display only; zoom restores every individual index.
        capacity=max(2,int(self.axis.axes.bbox.width/4)) if self.axis is not None else 1000
        step=max(1,int(np.ceil((last-first+1)/capacity)))
        first=((first+step-1)//step)*step
        return np.arange(first,last+1,step,dtype=float)


def _sample_coordinate(axis,symbol):
    from matplotlib.container import StemContainer
    def describe(x,y):
        if x is None or not np.isfinite(x):return ''
        index=int(np.floor(x+.5));parts=[]
        for container in axis.containers:
            if not isinstance(container,StemContainer):continue
            coordinates=np.asarray(container.markerline.get_xdata())
            values=np.asarray(container.markerline.get_ydata())
            adaptive=getattr(container.markerline,'_signallab_adaptive',None)
            if adaptive is not None:
                coordinates,values=adaptive.x,adaptive.y
                where=int(np.searchsorted(coordinates,index))
                hit=[where] if where<len(coordinates) and coordinates[where]==index else []
            else:hit=np.flatnonzero(coordinates==index)
            if len(hit):
                label=container.get_label()
                if not label or label.startswith('_'):label=axis.get_ylabel() or 'valor'
                value=values[hit[0]]
                parts.append(f'{label} = {value:.7g}' if np.isfinite(value) else f'{label}: no definido')
        physical=index+getattr(axis,'_signallab_index_origin',0)
        return f'{symbol} = {physical}'+(' · '+'; '.join(parts) if parts else ' · sin muestra dibujada en este índice')
    return describe


class AngularLocator(MaxNLocator):
    """Adaptive angular ticks in radians, expressed as multiples of pi."""
    def __init__(self):
        super().__init__(nbins=7, steps=[1, 2, 2.5, 5, 10])
    def tick_values(self, vmin, vmax):
        return super().tick_values(vmin/np.pi, vmax/np.pi)*np.pi

def _pi_label(value, position=None):
    ratio=value/np.pi
    if abs(ratio)<1e-12:return '0'
    fraction=Fraction(float(ratio)).limit_denominator(64)
    if abs(float(fraction)-ratio)>1e-9:return f'{ratio:.5g}π'
    n,d=fraction.numerator,fraction.denominator
    prefix='−' if n<0 else ''
    numerator=('' if abs(n)==1 else str(abs(n)))+'π'
    return prefix+numerator+('' if d==1 else '/'+str(d))

def configure_axis(axis, *, discrete_index=False, units='', label=None, index_symbol='n'):
    """Choose ticks by coordinate meaning, never by whether a curve uses stems."""
    tag=('integer',index_symbol,units) if discrete_index else ('coordinate',units,label) if units else None
    for sibling in axis.get_shared_x_axes().get_siblings(axis):sibling._signallab_coordinate=tag
    if axis.get_xscale()=='linear':
        if discrete_index:
            axis.xaxis.set_major_locator(IndexLocator())
            axis.xaxis.set_minor_locator(SampleMarkLocator())
            base=getattr(axis,'_signallab_index_origin',None)
            if base is None:
                formatter = ScalarFormatter(useOffset=False)
            else:
                formatter = FuncFormatter(lambda tick, _: str(int(round(tick))).replace('-', '−'))
                formatter.set_offset_string(f'{base:+d}'.replace('-', '−'))
            axis.xaxis.set_major_formatter(formatter)
        elif units=='rad/muestra':
            axis.xaxis.set_major_locator(AngularLocator())
            axis.xaxis.set_major_formatter(FuncFormatter(_pi_label))
        else:
            axis.xaxis.set_major_locator(MaxNLocator(nbins=8))
            axis.xaxis.set_major_formatter(ScalarFormatter(useOffset=False))
    if discrete_index:
        for sibling in axis.get_shared_x_axes().get_siblings(axis):
            sibling.tick_params(axis='x',which='minor',bottom=True,length=3,width=.7)
            sibling.tick_params(axis='x',which='major',bottom=True,length=5)
            sibling.format_coord=_sample_coordinate(sibling,index_symbol)
    axis.tick_params(axis='both',labelsize=9)
    if label is not None:axis.set_xlabel(label)

def configure_signal_axis(axis, source):
    units=source.units;discrete=source.domain=='discrete'
    operation=source.metadata.get('operation','')
    if discrete:
        label='Coeficiente k (entero)' if units in ('k','bin k') or operation=='DFT' else 'Índice n (muestras)'
        if 'correlation' in operation:label='Retardo k (muestras)'
    elif source.domain=='continuous':
        label='Retardo τ (s)' if 'correlation' in operation else 'Tiempo t (s)'
    elif units=='rad/muestra':label='Frecuencia angular ω (rad/muestra)'
    elif units=='rad/s':label='Frecuencia angular Ω (rad/s)'
    else:label=units
    configure_axis(axis,discrete_index=discrete,units=units,label=label,
                   index_symbol='k' if units in ('k','bin k') or 'correlation' in operation else 'n')
    bounds=source.metadata.get('evaluation_bounds',source.metadata.get('frequency_bounds'))
    if isinstance(bounds,(tuple,list)) and len(bounds)==2 and all(
            isinstance(value,(int,float)) and np.isfinite(value) for value in bounds) and bounds[0]<bounds[1]:
        axis.set_xlim(*bounds)
    elif source.metadata.get('dft_order')=='centered' and units=='rad/muestra':
        axis.set_xlim(-np.pi,np.pi)


def validate_overlay(signals):
    """Overlay coordinates only when their domains and units have the same meaning."""
    if not signals:return
    reference=signals[0]
    if any(source.domain!=reference.domain or source.units!=reference.units for source in signals[1:]):
        raise ValueError('Para superponer señales, sus ejes deben tener el mismo dominio y unidades. Convertí primero los datos: no se mezclan índices, segundos, Hz o radianes en un mismo eje.')


def configure_frequency_overlay(axes,signals):
    validate_overlay(signals)
    if not signals or any(source.domain!='frequency' for source in signals):
        raise ValueError('La comparación requiere espectros sobre un eje de frecuencia común.')
    # Use complete source axes, not a decimated display or the phase's valid subset.
    edges=[edge for source in signals for edge in (source.origin,source.origin+source.step*(source.values.size-1))]
    low,high=min(edges),max(edges)
    if low==high:
        width=abs(signals[0].step);low-=width/2;high+=width/2
    for axis in axes:
        configure_signal_axis(axis,signals[0]);axis.set_xlim(low,high)


def plot_impulse_areas(axis, terms, label):
    """Draw the area of a distribution separately from its ordinary values."""
    if not terms:
        return
    positions = np.array([position for position, _ in terms])
    weights = np.array([weight for _, weight in terms])
    plot_samples(axis, positions, weights.real, discrete=True, label=label+' · área real')
    if np.any(weights.imag):
        plot_samples(axis, positions, weights.imag, discrete=True, label=label+' · área imaginaria')
    axis.set_ylabel('Área Dirac')
    axis.grid(alpha=.2)
