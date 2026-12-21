"""Channel operations over immutable project records, independent of Qt."""
from dataclasses import dataclass
import re
from uuid import uuid4

from .jobs import checkpoint
from .resources import ensure_working_set
from .signal_semantics import require_temporal
from .system_clock import validate_clock_group


OPERATIONS={
    'dft':'DFT centrada', 'idft':'DFT inversa', 'stft':'STFT y espectrogramas',
    'compare':'Comparar con referencia',
    'statistics':'Medidas por canal',
    'analytic':'Señal analítica', 'hilbert':'Transformada de Hilbert', 'envelope':'Envolvente',
    'crop':'Extraer intervalo común', 'filter':'Filtrar por bloques', 'resample':'Remuestrear L/M',
    'shift':'Desplazar en muestras', 'reverse':'Reflejar respecto de n = 0',
    'scale':'Ajustar amplitud',
    'normalize':'Normalizar el pico a 1', 'wavelet':'Reducir ruido con wavelets',
    'duplicate':'Duplicar', 'extract':'Extraer como señal independiente',
}


def validate_view(view,kind):
    if kind!='signal' or not isinstance(view,dict) or view.keys()-{'visible','selected','color'}:
        raise ValueError('Configuración de canal incompatible.')
    if any(type(view[k]) is not bool for k in ('visible','selected') if k in view):
        raise ValueError('La visibilidad y la selección requieren valores booleanos.')
    if 'color' in view and (not isinstance(view['color'],str) or not re.fullmatch('#[0-9a-fA-F]{6}',view['color'])):
        raise ValueError('Indicá un color RGB de seis dígitos hexadecimales.')


def aligned(first,other,*,same_units=False):
    """Require identical sample positions. Never interpolate or truncate implicitly."""
    for sample in (first,other):
        require_temporal(sample)
    if (first.domain,first.units,first.origin,first.step,len(first.values))!=(
            other.domain,other.units,other.origin,other.step,len(other.values)):
        raise ValueError('Los ejes o las duraciones difieren. Alineá los canales antes de compararlos.')
    if first.domain=='discrete':
        validate_clock_group((first,other),require_matching_fields=True)
    if same_units and first.metadata.get('amplitude_units')!=other.metadata.get('amplitude_units'):
        raise ValueError('Las unidades de amplitud difieren. Usá escalas separadas.')


def statistics(source):
    require_temporal(source)
    if source.domain=='discrete':
        from .experimental_measurements import measure_record
        result=measure_record(source,maximum_peaks=0)
        return dict(mean=result['mean'],rms=result['rms'],power=result['average_power'],
                    energy=result['record_energy'],scope='Suma sobre muestras')
    from .record_measurements import analyze
    result=analyze(source)
    return dict(mean=result['mean'],scope=result['scope'],**result['measures'])


def _measure_batch(base,rows):
    """Measure each record on its own support without combining unlike domains."""
    entries=[]
    lines=['Medidas independientes por canal']
    for i,row in enumerate(rows):
        checkpoint(i/len(rows))
        source=base.get(row['id'])
        try:
            result=statistics(source)
        except ValueError as exc:
            raise ValueError(f"{row['title']} · {exc}") from exc
        amplitude=source.metadata.get('amplitude_units') or 'unidad sin declarar'
        entries.append(dict(source={'result_id':row['id']},title=row['title'],domain=source.domain,
                            amplitude_units=amplitude,measures=result))
        lines.extend(['',f"{i+1} · {row['title']} · {row['count']} muestras · {amplitude}",
                      f"Media {complex(*result['mean']):.7g} · RMS {result['rms']['text']}",
                      f"Potencia media {result['power']['text']} · Energía {result['energy']['text']}",
                      result['scope']])
    prepared=base.snapshot()
    key=prepared.add(dict(report='\n'.join(lines),calculated_data=dict(schema=1,channels=entries)),
                     title=OPERATIONS['statistics'],operation='channel_statistics',parents=[r['id'] for r in rows])
    checkpoint(1.)
    return ChannelBatch(base,prepared,(key,))


def _selection(project,keys):
    keys=tuple(keys)
    if not keys or len(keys)!=len(set(keys)):
        raise ValueError('Seleccioná al menos un canal y evitá repetirlo.')
    catalog={row['id']:row for row in project.channel_headers()}
    if any(k not in catalog for k in keys):
        raise ValueError('La selección incluye un registro ausente o archivado.')
    rows=[catalog[k] for k in keys]
    ensure_working_set(sum(row['count'] for row in rows),live_arrays=5)
    return rows


@dataclass
class ChannelBatch:
    base: object
    prepared: object
    keys: tuple

    def commit(self,project):
        project.publish_prepared(self.prepared,based_on=self.base,before_commit=checkpoint)
        return self.keys


def channel_plan(rows,profile='auto',*,length=None,overlap=None,nfft=None):
    from .stft_profiles import plan_stft
    if not rows or any(row['kind']!='temporal' for row in rows):
        raise ValueError('Marcá señales temporales para preparar la STFT.')
    first=rows[0]
    for row in rows[1:]:
        if any(first[k]!=row[k] for k in ('count','domain','units','step','origin')):
            raise ValueError('Para compartir la grilla de STFT, alineá antes los canales.')
    if first['domain']=='continuous':
        rate=1/first['step']
    else:
        from types import SimpleNamespace
        clocks=(SimpleNamespace(origin=row['origin'],metadata=row['metadata'],sample_count=row['count'])
                for row in rows)
        rate=validate_clock_group(clocks,require_matching_fields=True)
    return plan_stft(first['count'],rate=rate,profile=profile,channels=len(rows),
                     length=length,overlap=overlap,nfft=nfft)


def prepare_batch(project,keys,operation,*,interval=None,system=None,profile='auto',block_size=8192,ratio=(1,1),
                  reference_key=None,stft_settings=None,delay=None,gain=None,offset=0):
    """Prepare a complete set of outputs. The owner explicitly commits it once."""
    from . import operations
    base=project.snapshot()
    if operation=='compare':
        from .channel_analysis import compare
        return compare(base,keys,reference_key)
    rows=_selection(base,keys)
    if operation=='statistics':
        return _measure_batch(base,rows)
    if operation not in OPERATIONS:
        raise ValueError('Operación de canales desconocida.')
    prepared=base.snapshot()
    outputs=[]
    group=uuid4().hex
    reference=None
    transfer=base.get(system) if operation=='filter' and system else None
    if operation=='filter' and (transfer is None or base.describe(system)['kind']!='system'):
        raise ValueError('Elegí un filtro digital del proyecto.')
    if operation=='resample':
        if len(ratio)!=2 or any(type(v) is not int or v<1 for v in ratio):
            raise ValueError('Los factores L y M deben ser enteros positivos.')
        ensure_working_set(sum((row['count']*ratio[0]+ratio[1]-1)//ratio[1] for row in rows),live_arrays=5)
    if operation=='stft':
        from .stft_storage import pack,attach
        from .experimental_time_frequency import analyze_stft
        plan=channel_plan(rows,profile,**(stft_settings or {}))
    for index,row in enumerate(rows):
        checkpoint(index/len(rows))
        key=row['id']
        value=base.get(key)
        parents=[key]
        name=row['title']
        title=f'{OPERATIONS[operation]} · {name}'
        try:
            if operation=='idft':
                if value.metadata.get('operation')!='DFT':
                    raise ValueError('Seleccioná exclusivamente espectros DFT completos.')
                out=operations.idft(value,restore_origin=True)
            elif operation in ('extract','duplicate'):
                out=value
            else:
                require_temporal(value)
                if operation=='dft':
                    out=operations.dft(value,centered=True,phase_reference='sample_indices')
                elif operation in ('analytic','hilbert','envelope'):
                    from .dsp_extensions import analytic_signal
                    out=analytic_signal(value)[('analytic','hilbert','envelope').index(operation)]
                elif operation in ('crop','resample','shift','reverse','scale'):
                    if reference is None:
                        reference=value
                    else:
                        aligned(reference,value)
                    if operation in ('shift','reverse','scale'):
                        if operation=='shift':
                            out=operations.shift(value,delay)
                        elif operation=='reverse':
                            out=operations.reverse(value)
                        else:
                            if gain is None:
                                raise ValueError('Indicá la ganancia de amplitud.')
                            if offset and index:
                                aligned(reference,value,same_units=True)
                            out=operations.scale_amplitude(value,gain,offset=offset)
                        _edited_metadata(value,out,operation)
                    elif operation=='crop':
                        from .signal_segment import extract
                        if not interval:
                            raise ValueError('Indicá el inicio y el final del intervalo.')
                        out=extract(value,*interval)
                    else:
                        from .sampling import resample_rational
                        out=resample_rational(value,*ratio)
                        for field in ('amplitude_units','center_frequency_hz'):
                            if field in value.metadata:
                                out.metadata[field]=value.metadata[field]
                elif operation=='normalize':
                    from .experimental_measurements import normalize_record
                    out=normalize_record(value)
                elif operation=='filter':
                    from .experimental_dsp import filter_record
                    parents.append(system)
                    out=filter_record(value,transfer,block_size=block_size)
                elif operation=='wavelet':
                    from .wavelet_study import study_wavelet,WaveletRequest
                    out=study_wavelet(value,WaveletRequest(mode='denoise')).signal
                elif operation=='stft':
                    if reference is None:
                        reference=value
                    else:
                        aligned(reference,value,same_units=True)
                    transform=analyze_stft(value,plan.length,plan.overlap,plan.nfft,'hann')
                    transform['metadata']['analysis_profile']=plan.profile
                    out=attach(pack(transform),key,title+'\n'+plan.describe())
                    del transform
            if operation!='stft':
                meta=out.metadata
                for field in ('channel_group','channel_id','channel_index','channel_count','channel_orientation'):
                    meta.pop(field,None)
                if operation!='extract':
                    meta.update(channel_group=group,channel_id=uuid4().hex,channel_index=index+1,
                                channel_count=len(rows))
                out.name=title
            outputs.append(prepared.add(out,title=title,operation=OPERATIONS[operation],parents=parents))
        except ValueError as exc:
            raise ValueError(f'{name} · {exc}') from exc
    if operation!='stft':
        prepared.set_channel_views({key:{'visible':False} for key in outputs})
    checkpoint(1.)
    return ChannelBatch(base,prepared,tuple(outputs))


def _edited_metadata(source, result, operation):
    """Keep the original acquisition in the parent, not as a calibration of derived data."""
    meta = result.metadata
    for field in ('core_provenance','calculated_formula','temporal_formula','inverse_model',
                  'derivation','derivation_operation','period_samples','period_s'):
        meta.pop(field,None)
    if 'experimental' in meta:
        from dataclasses import replace
        from .experimental_signal import SampleBlock
        first = SampleBlock.from_signal(source,stop=1)
        context = first.context
        if operation=='scale':
            representation = 'iq' if result.values.imag.any() else context.representation
            context = replace(context,representation=representation,full_scale=None,
                              calibrated_watts_per_unit2=None)
        context.clock.validate(int(result.origin),len(result.values))
        meta.update(context.signal_metadata(int(result.origin),first.discontinuity,first.lost_before))


def plot_inputs(project,keys,*,linked=True,shared_units=False):
    rows=_selection(project,keys)
    signals=[]
    for index,row in enumerate(rows):
        checkpoint(index/len(rows))
        value=project.get(row['id'])
        if linked and signals:
            reference=signals[0]
            if reference.domain=='frequency' and value.domain=='frequency':
                if (reference.units,reference.origin,reference.step,len(reference.values))!=(
                        value.units,value.origin,value.step,len(value.values)):
                    raise ValueError('Las grillas de frecuencia difieren. Elegí ejes independientes.')
                if shared_units and reference.metadata.get('amplitude_units')!=value.metadata.get('amplitude_units'):
                    raise ValueError('Las unidades de amplitud difieren.')
            else:
                aligned(reference,value,same_units=shared_units)
        signals.append(value)
    return tuple(zip(rows,signals,strict=True))


def load_maps(project,keys):
    """Prepare calibrated maps from committed coefficients, without another FFT."""
    from .experimental_time_frequency import stft_view_data
    from .stft_storage import restore
    from .stft_profiles import sample_rate
    views=[]
    headers={row['id']:row for row in project.headers()}
    reference=None
    for index,key in enumerate(keys):
        checkpoint(index/len(keys))
        transform=restore(project,key)
        source=transform['source']
        if reference is None:
            reference=source
        else:
            aligned(reference,source,same_units=True)
        hz=sample_rate(source) is not None
        dtmf=transform['metadata'].get('analysis_profile')=='dtmf'
        sides='one-sided' if dtmf and hz and not source.values.imag.any() else 'centered'
        view=stft_view_data(transform,sides=sides,scale='power_db',frequency_unit='hz' if hz else 'rad',physical=hz)
        parent=headers[key]['parents'][0]
        views.append((headers[parent]['title'],view.coordinates,view.frequencies,view.magnitude,
                      view.metadata['time_units'],view.metadata['frequency_units'],
                      view.metadata['hop']/(sample_rate(source) if hz else 1)))
        del view,transform
    return views
