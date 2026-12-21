"""Compare saved objects on explicit common coordinates, independent of Qt."""
import math
import numpy as np
from .model import Signal
from .filters import Transfer
from .signal_semantics import comparison_traits,is_discrete_plot


def compatible_descriptions(a,b):
    if a['kind']!=b['kind'] or a.get('domain')!=b.get('domain'):
        return False
    if a['kind']=='signal':
        if (a['units'],a['data_kind'])!=(b['units'],b['data_kind']):
            return False
        traits=a['comparison_traits']
        return traits[2]!='invalid' and traits==b['comparison_traits']
    if a['kind']=='system':
        first,second=a['sample_period_s'],b['sample_period_s']
        if first is None or second is None:
            return first is second
        return math.isclose(first,second,rel_tol=1e-12,abs_tol=0)
    return False


def compatible(a,b):
    def describe(value):
        if isinstance(value,Signal):
            kind=value.data_kind
            return dict(kind='signal',domain=value.domain,units=value.units,data_kind=kind,
                        comparison_traits=comparison_traits(value.domain,kind,value.metadata))
        if isinstance(value,Transfer):
            return dict(kind='system',domain=value.domain,sample_period_s=value.sample_period_s)
        return None
    left,right=describe(a),describe(b)
    return left is not None and right is not None and compatible_descriptions(left,right)


def _project(value,top=(),bottom=()):
    import math
    if value==0:return 0.
    mantissa,exponent=math.frexp(value)
    for factor in top:
        part,shift=math.frexp(float(factor));mantissa*=part;exponent+=shift
    for factor in bottom:
        part,shift=math.frexp(float(factor));mantissa/=part;exponent-=shift
    try:result=math.ldexp(mantissa,exponent)
    except OverflowError:return None
    return result if np.isfinite(result) and result!=0 else None


def _divide(values,scale):
    # Divide real components separately: complex division by subnormal reals
    # can overflow its reciprocal even when the normalized values are finite.
    result=np.empty_like(values,dtype=complex)
    result.real=values.real/scale;result.imag=values.imag/scale
    return result


def errors(a,b):
    a=np.asarray(a,dtype=complex);b=np.asarray(b,dtype=complex)
    finite=np.isfinite(a)&np.isfinite(b);a=a[finite];b=b[finite]
    if not a.size:return {'count':0,'relative_max':None,'absolute_max':None,'rms':None}
    scale=float(max(np.max(abs(a.real)),np.max(abs(a.imag)),np.max(abs(b.real)),np.max(abs(b.imag))))
    if scale==0:return {'count':int(a.size),'relative_max':0.,'absolute_max':0.,'rms':0.}
    with np.errstate(over='ignore',invalid='ignore',under='ignore'):delta=b-a
    if np.isfinite(delta).all():
        delta_scale=float(max(np.max(abs(delta.real)),np.max(abs(delta.imag))))
        if delta_scale==0:return {'count':int(a.size),'relative_max':0.,'absolute_max':0.,'rms':0.}
        delta=_divide(delta,delta_scale)
    else:
        delta_scale=scale;delta=_divide(b,scale)-_divide(a,scale)
    size=abs(delta);maximum=float(size.max());rms=float(np.sqrt(np.mean(size**2)))
    reference=float(max(abs(_divide(a,scale)).max(),abs(_divide(b,scale)).max()))
    return {'count':int(a.size),'relative_max':_project(maximum,(delta_scale,),(scale,reference)),
            'absolute_max':_project(maximum,(delta_scale,)),'rms':_project(rms,(delta_scale,))}


def physical_clock(metadata, count):
    from .system_clock import validate_clock_resolution, require_uniform_grid
    require_uniform_grid(metadata)
    from .sampling import positive_finite
    rate=metadata.get('sample_rate_hz');start=metadata.get('time_start_s')
    if rate is None or start is None:raise ValueError('Para comparar en segundos, ambas entradas deben registrar Fs y el instante de la primera muestra.')
    rate=positive_finite(rate,'Fs registrada')
    validate_clock_resolution(start,rate,count)
    return float(start), rate


def physical_axis(source):
    start, rate = physical_clock(source.metadata, source.values.size)
    return start+(1/rate)*np.arange(source.values.size,dtype=float)


def common_clock_samples(clock_a, count_a, clock_b, count_b):
    """Match independently rounded clock coordinates without resampling either record."""
    start_a, rate_a = physical_clock(clock_a, count_a)
    start_b, rate_b = physical_clock(clock_b, count_b)
    left = start_a + (1/rate_a)*np.arange(count_a, dtype=float)
    right = start_b + (1/rate_b)*np.arange(count_b, dtype=float)
    upper = np.searchsorted(right, left).clip(0, right.size - 1)
    lower = np.maximum(upper - 1, 0)
    with np.errstate(over='ignore'):
        nearest = np.where(abs(left - right[lower]) <= abs(left - right[upper]), lower, upper)
        difference = abs(left - right[nearest])
    start_scale = max(abs(left[0]), abs(right[0]))
    scale = np.maximum(np.maximum(abs(left), abs(right[nearest])), start_scale)
    # Include roundoff in the start and accumulated time. The cap keeps
    # the acceptance windows smaller than the spacing of the faster grid.
    quantum = np.maximum(scale - np.nextafter(scale, 0.), math.ulp(0.))
    limit = .25 / max(rate_a, rate_b)
    indices = np.flatnonzero(difference <= np.minimum(2 * quantum, limit))
    return left[indices], indices, nearest[indices]


def _common_physical_samples(first, second):
    return common_clock_samples(first.metadata, first.values.size, second.metadata, second.values.size)


def compare(a,b,start=0.,stop=np.pi,count=2001,*,alignment='index'):
    if not compatible(a,b):
        raise ValueError('La comparación requiere la misma clase, dominio, unidades, convención y normalización. Los sistemas digitales deben registrar relojes compatibles.')
    from .resources import ensure_working_set
    if isinstance(a,Signal):
        ensure_working_set(a.values.size+b.values.size,live_arrays=12)
        a,b=a.copy_with(),b.copy_with()
        clock_note=None
        if alignment not in ('index','physical') or alignment=='physical' and a.domain!='discrete':
            raise ValueError('La comparación por reloj físico requiere dos secuencias discretas.')
        if a.domain=='discrete' and alignment=='index':
            from .system_clock import validate_discrete_clocks
            try:validate_discrete_clocks(a,b)
            except ValueError as exc:clock_note=str(exc)+' Las diferencias calculadas aquí corresponden sólo a los índices n.'
            low=max(a.origin,b.origin);high=min(a.origin+a.values.size-1,b.origin+b.values.size-1)
            n=max(0,int(high-low+1));coordinates=np.arange(n,dtype=np.int64)+low;one=a.values[low-a.origin:low-a.origin+n];two=b.values[low-b.origin:low-b.origin+n]
        else:
            if alignment == 'physical':
                coordinates, i, j = _common_physical_samples(a, b)
            else:
                coordinates, i, j = np.intersect1d(a.axis, b.axis, return_indices=True)
            one, two = a.values[i], b.values[j]
        metrics=errors(one,two)
        from .comparison_trace import capture
        unit='s' if alignment=='physical' else a.units
        label='Tiempo físico (s)' if alignment=='physical' else 'Índice k' if a.units in ('k','bin k') else 'Índice n' if a.domain=='discrete' else 'Coordenada ('+a.units+')'
        trace=capture(coordinates,one,two,units=unit,label=label,discrete=is_discrete_plot(a),index=a.domain=='discrete' and alignment=='index')
        from .distributions import dirac_terms
        impulses=None;impulse_trace=None
        if a.domain in ('continuous','frequency'):
            left=dict(dirac_terms(a));right=dict(dirac_terms(b))
            positions=sorted(left.keys() | right.keys())
            if positions:
                from itertools import islice
                weights_a=np.array([left.get(position,0j) for position in positions])
                weights_b=np.array([right.get(position,0j) for position in positions])
                impulse_trace=capture(positions,weights_a,weights_b,units=a.units,label='Posición del impulso ('+a.units+')',discrete=True)
                impulses={'metrics':errors(weights_a,weights_b),'terms_a':len(left),'terms_b':len(right),
                          'different_positions':sum(left.get(t,0j)!=right.get(t,0j) for t in positions),
                          'first_differences':[[t,[float(u.real),float(u.imag)],[float(v.real),float(v.imag)]]
                                               for t,u,v in islice((item for item in zip(positions,weights_a,weights_b)
                                                                    if item[1]!=item[2]),12)]}
        match_rule = ('Los instantes físicos comunes se emparejan con una tolerancia de redondeo acotada.'
                      if alignment == 'physical' else 'Se comparan sólo coordenadas almacenadas exactamente coincidentes.')
        scope = match_rule + ' Se conservan las muestras originales, su amplitud y fase. Una ausencia de puntos comunes no significa igualdad.'
        return {'trace':trace,'impulse_trace':impulse_trace,'metrics':metrics,'signals':(a,b),'alignment':alignment,'clock_note':clock_note,'impulses':impulses,'scope':scope,'units':a.units,'domain':a.domain}
    from .frequency_analysis import frequency_grid
    from .system_conditions import record
    w=frequency_grid(start,stop,count);one=a.response(w);two=b.response(w)
    from .comparison_trace import capture
    unit='rad/muestra' if a.domain=='digital' else 'rad/s'
    trace=capture(w,one,two,units=unit,label='Frecuencia angular ('+unit+')')
    return {'trace':trace,'metrics':errors(one,two),'omega':w,'frequency_interval':[float(start),float(stop)],'frequency_count':int(count),'responses':(one,two),'systems':(a,b),'conditions':(record(a),record(b)),'units':'rad/muestra' if a.domain=='digital' else 'rad/s','domain':'frequency','scope':'Ambas fórmulas se evalúan en las mismas frecuencias. La interpretación como respuesta de Fourier depende de la ROC de cada sistema. Las métricas excluyen puntos no finitos y no prueban máximos entre frecuencias.'}


def summary(data):
    from .result_summary import Summary,Section,Formula,number
    m=data['metrics']
    alignment=data.get('alignment')
    rows=[('Coordenadas comunes finitas',str(m['count']))]
    if data.get('domain')=='discrete':
        modes={'experimental':'Modelo–experimento (s)', 'physical':'Instantes físicos (s)', 'index':'Índices n'}
        rows.insert(0,('Alineación',modes.get(alignment,'Índices n')))
    for key,label in [('absolute_max','Máximo |B−A|'),('rms','RMS de B−A'),('relative_max','Máximo relativo a la mayor amplitud de A/B')]:rows.append((label,number(m[key]) if m[key] is not None else 'Fuera de rango float64' if m['count'] else 'No disponible'))
    sections=[Section('Diferencias sobre coordenadas comunes',rows=rows,formulas=[Formula('e = B-A','e = B − A')],paragraphs=[data['scope']])]
    if data.get('clock_note'):sections.append(Section('Reloj físico',paragraphs=[data['clock_note']]))
    if basis:=data.get('experimental_basis'):
        from .experimental_comparison import summary_sections
        sections.extend(summary_sections(basis))
    impulses=data.get('impulses')
    if impulses:
        maximum=impulses['metrics']['absolute_max']
        differences=impulses['first_differences']
        details=[(number(t)+' '+data['units'],'A = '+number(complex(*a))+' · B = '+number(complex(*b))) for t,a,b in differences]
        sections.append(Section('Impulsos de Dirac',rows=[
            ('Impulsos en A',str(impulses['terms_a'])),('Impulsos en B',str(impulses['terms_b'])),
            ('Posiciones con pesos distintos',str(impulses['different_positions'])),
            ('Máxima diferencia de peso',number(maximum) if maximum is not None else 'Fuera de rango'),*details],
            paragraphs=['Las diferencias de pesos se miden por separado. La lista muestra hasta doce posiciones.']))
    trace=data.get('trace')
    if trace is not None:
        sections.append(Section('Puntos de la diferencia',rows=[('Coordenadas comunes',len(trace['coordinates'])),('Pares no definidos',trace['undefined_count']),('Restas fuera de rango numérico',trace['overflow_count'])]))
    for index,condition in enumerate(data.get('conditions',())):sections.append(Section('Sistema '+('A' if index==0 else 'B'),rows=[('ROC',condition['roc']),('Causalidad',condition['causality']),('BIBO',condition['bibo_stability'])],paragraphs=[condition['frequency_interpretation']]))
    return Summary('Comparación de resultados',sections)


