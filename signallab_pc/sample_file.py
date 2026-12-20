"""Bounded, seekable sample imports for WAV and numeric NPY arrays."""
from dataclasses import dataclass
import os
from pathlib import Path
from struct import unpack_from
from uuid import uuid4

import numpy as np

from .execution import ExecutionContext
from .input_files import regular_binary_file
from .model import Signal
from .numpy_exchange import _AXES, _read_layout
from .resources import ensure_working_set
from .system_clock import validate_clock_resolution


@dataclass(frozen=True)
class SampleFile:
    path: Path
    stamp: tuple
    offset: int
    shape: tuple
    dtype: np.dtype
    fortran: bool = False
    rate: int | None = None
    bits: int | None = None

    def dimensions(self, rows=None):
        if len(self.shape)==1:
            return self.shape[0],1
        if self.rate and rows:
            raise ValueError('En WAV cada trama contiene una muestra por canal.')
        if rows is None and not self.rate:
            if min(self.shape)>1:
                raise ValueError('Indicá si los canales de la matriz ocupan filas o columnas.')
            rows=self.shape[0]==1
        return self.shape[::-1] if rows else self.shape


def _stamp(info):
    return info.st_dev,info.st_ino,info.st_mtime_ns,info.st_size


def _bytes(stream,n):
    block=stream.read(n)
    if len(block)!=n:
        raise ValueError('El archivo está incompleto.')
    return block


def _wav(stream,size,ctx):
    signature,total,kind=unpack_from('<4sI4s',_bytes(stream,12))
    if (signature,kind)!=(b'RIFF',b'WAVE') or total+8!=size:
        raise ValueError('Se necesita un WAV RIFF completo, PCM o IEEE flotante.')
    fmt=data=None
    while stream.tell()<size:
        ctx.checkpoint()
        tag,n=unpack_from('<4sI',_bytes(stream,8))
        start=stream.tell()
        if start+n>size:
            raise ValueError('El bloque WAV está truncado.')
        if tag==b'fmt ':
            if fmt is not None or n<16:
                raise ValueError('Cabecera de audio WAV ambigua o incompleta.')
            fmt=_bytes(stream,min(n,40))
        elif tag==b'data':
            if data is not None or not n:
                raise ValueError('Se necesita un único bloque de audio no vacío.')
            data=start,n
        stream.seek(start+n+(n%2 if start+n<size else 0))
    if fmt is None or data is None:
        raise ValueError('Falta el formato o el audio del WAV.')
    codec,channels,rate,speed,stride,bits=unpack_from('<HHIIHH',fmt)
    if codec==65534:
        if (len(fmt)<40 or unpack_from('<HH',fmt,16)!=(22,bits)
                or fmt[28:]!=bytes.fromhex('00001000800000aa00389b71')):
            raise ValueError('Formato extensible o precisión WAV no compatibles.')
        codec=unpack_from('<I',fmt,24)[0]
    dtype={(1,8):'u1',(1,16):'<i2',(1,24):'V3',(1,32):'<i4',(3,32):'<f4',(3,64):'<f8'}.get((codec,bits))
    if not dtype:
        raise ValueError('Usá PCM de 8, 16, 24 o 32 bits o audio flotante de 32 o 64 bits.')
    if not rate or not channels or stride!=channels*(bits//8) or speed!=stride*rate or data[1]%stride:
        raise ValueError('Reloj, canales o longitud de trama WAV inconsistentes.')
    return data[0],(data[1]//stride,channels),np.dtype(dtype),False,rate,bits


def _layout(path,stream,info,ctx):
    if path.suffix.lower()=='.wav':
        return SampleFile(path,_stamp(info),*_wav(stream,info.st_size,ctx))
    shape,fortran,dtype=_read_layout(stream,info.st_size,matrix=True)
    return SampleFile(path,_stamp(info),stream.tell(),shape,dtype,fortran)


def inspect_samples(path,execution=None):
    ctx=execution or ExecutionContext()
    ctx.checkpoint()
    with regular_binary_file(path,'Elegí un archivo WAV o NPY regular.') as (stream,info):
        return _layout(Path(path),stream,info,ctx)


def _decode(block,dtype):
    if dtype.kind=='V':
        b=np.frombuffer(block,dtype=np.uint8).reshape(-1,3).astype(np.int32)
        word=b[:,0] | (b[:,1]<<8) | (b[:,2]<<16)
        return (word ^ 0x800000)-0x800000
    return np.frombuffer(block,dtype=dtype)


def _wide_frame(stream,start,width,channels,ctx):
    # A transposed NPY may have millions of channel columns but only a few selected.
    raw=bytearray(len(channels)*width)
    for i,index in enumerate(channels):
        if i%1024==0:
            ctx.checkpoint()
        stream.seek(start+index*width)
        raw[i*width:(i+1)*width]=_bytes(stream,width)
    return raw


def _read(stream,source,rows,channels,first,stop,ctx):
    count,total=source.dimensions(rows)
    width=source.dtype.itemsize
    output=np.empty((len(channels),stop-first),np.complex128)
    planar=source.fortran!=rows
    stride=1 if planar else total
    chunk=max(1,262144//(width*stride))
    for i,ch in enumerate(channels if planar else (0,)):
        stream.seek(source.offset+width*(ch*count+first*stride))
        for start in range(0,stop-first,chunk):
            ctx.checkpoint(int(90*(i+start/(stop-first))/(len(channels) if planar else 1)))
            end=min(stop-first,start+chunk)
            if stride*width>262144:
                position=source.offset+(first+start)*stride*width
                values=_decode(_wide_frame(stream,position,width,channels,ctx),source.dtype)[:,None]
            else:
                raw=_decode(_bytes(stream,(end-start)*stride*width),source.dtype)
                if planar:
                    values=raw[None,:]
                else:
                    values=raw.reshape(-1,total).T
                    if not isinstance(channels,range):
                        values=values[list(channels)]
            if source.dtype.kind in 'iu' and width==8:
                if int(values.max())>2**53 or int(values.min())<-(2**53):
                    raise ValueError('Hay enteros fuera del rango exacto garantizado (±2⁵³).')
            if not np.isfinite(values).all():
                raise ValueError('El intervalo seleccionado contiene muestras no finitas.')
            target=output[i:i+1] if planar else output
            target[:,start:end]=values
    if source.bits==8:
        output-=128
    return output


def working_bytes(samples,channels):
    """Allow for the decoded array, signal and project copies, channel headers and read buffers."""
    return channels*(samples*80+10240)+4*1024**2


def read_samples(source, execution=None, *, rows=None, channels=None, interval=None, project=False,
                 domain='discrete', origin=0, step=None, units=None, rate=None, amplitude_units=''):
    """Zero-based channel numbers and half-open interval. Never merge audio channels."""
    from .project import Project
    ctx=execution or ExecutionContext()
    ctx.checkpoint()
    count,total=source.dimensions(rows)
    if rows is None:
        rows=not source.rate and len(source.shape)==2 and source.shape[0]==1
    if type(rows)!=bool or (rows and len(source.shape)==1):
        raise ValueError('La orientación por filas requiere una matriz.')
    first,stop=(0,count) if interval is None else interval
    if type(first)!=int or type(stop)!=int or not 0<=first<stop<=count:
        raise ValueError('Revisá los extremos del intervalo de muestras.')
    if channels is None and total>1 and not project:
        raise ValueError('Elegí un canal para esta entrada o importá todos desde el proyecto.')
    indices=range(total) if channels is None else tuple(channels)
    if not indices or (len(indices)>1 and not project):
        raise ValueError('Elegí un canal para la entrada.')
    estimate=ensure_working_set(working_bytes(stop-first,len(indices)),bytes_per_sample=1,live_arrays=1)
    if channels is not None and (any(type(i)!=int or not 0<=i<total for i in indices)
                                 or len(set(indices))!=len(indices)):
        raise ValueError('Elegí canales válidos sin repetirlos.')
    if domain not in _AXES or (units is not None and units not in _AXES[domain]):
        raise ValueError('El eje y sus unidades son incompatibles.')
    if source.rate:
        if domain=='frequency' or rate not in (None,source.rate):
            raise ValueError('Usá el reloj temporal del WAV. Para cambiarlo, remuestreá después.')
        rate=source.rate
    if rate is not None:
        if domain=='frequency' or type(rate) not in (float,int) or not np.isfinite(rate) or rate<=0:
            raise ValueError('Se requiere una frecuencia de muestreo temporal positiva y finita.')
        validate_clock_resolution(0.,rate,count)
        if domain=='continuous':
            if step not in (None,1/rate):
                raise ValueError('El paso temporal difiere del reloj del archivo.')
            step=1/rate
    if step is None and domain!='discrete':
        raise ValueError('Indicá el paso del eje.')
    step=1 if step is None else step
    group=uuid4().hex
    staged=Project() if project else None
    with ctx.reserve(estimate),regular_binary_file(source.path,'Archivo no disponible.') as (stream,info):
        if source!=_layout(source.path,stream,info,ctx):
            raise ValueError('El archivo cambió. Volvé a abrir la vista previa.')
        matrix=_read(stream,source,rows,indices,first,stop,ctx)
        if _stamp(os.fstat(stream.fileno()))!=source.stamp:
            raise ValueError('El archivo cambió durante la lectura.')
        for j,index in enumerate(indices):
            ctx.checkpoint(90+10*j//len(indices))
            meta=dict(source_file=source.path.name,source_interval=[first,stop],source_shape=list(source.shape),
                      source_dtype=source.dtype.str if not source.rate else f'WAV {source.bits} bits')
            if domain=='discrete' and rate is not None:
                meta.update(sample_rate_hz=rate,time_start_s=first/rate)
            if source.rate:
                meta.update(wav_bits=source.bits,wav_encoding='float' if source.dtype.kind=='f' else 'PCM',
                            wav_zero_code=128 if source.bits==8 else 0)
            if amplitude_units or source.rate:
                meta['amplitude_units']=amplitude_units or ('FS' if source.dtype.kind=='f' else 'cuentas PCM')
            title=source.path.stem
            if total>1:
                title+=f' · canal {index+1}'
                meta.update(channel_group=group,channel_id=uuid4().hex,channel_index=index+1,
                            channel_count=total,channel_orientation='rows' if rows else 'columns')
                meta['row' if rows else 'column']=index+1
            signal=Signal(matrix[j],origin+first*step,step,units or _AXES[domain][0],title,domain,metadata=meta)
            if project:
                staged.add(signal,operation='Importación de '+source.path.name)
        ctx.checkpoint(100)
    return staged if project else signal
