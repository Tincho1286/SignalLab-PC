"""Portable exact code vectors for DSP, test fixtures and memory images."""

import csv
from dataclasses import dataclass
from fractions import Fraction
import io
import json
from pathlib import Path
import re
import struct

import numpy as np

from .atomic_file import atomic_binary_file, atomic_text_file, write_json
from .execution import ExecutionContext
from .filters import Transfer
from .fixed_application import format_document, read_format
from .fixed_point import OVERFLOW_POLICIES, FixedWord, cast
from .input_files import decode_finite_json, regular_binary_file
from .precision import Encoding
from .resources import ResourceLimitError


MAGIC=b'SLQ1'
MAX_WORD_BITS=4096
MAX_WORDS=524288
MAX_VECTORS=256
MAX_HEADER=65536
MAX_FILE=128*1024**2
_CSV_FIELDS=['vector','index','code','binary','hex']


@dataclass(frozen=True, slots=True)
class CodeVector:
    name: str
    encoding: Encoding
    codes: tuple[int,...]
    order: str

    def __post_init__(self):
        if not isinstance(self.name,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}',self.name):
            raise ValueError('El nombre del vector debe contener letras ASCII, números o un guion bajo.')
        if not isinstance(self.encoding,Encoding) or self.encoding.kind!='fixed' or self.encoding.width>MAX_WORD_BITS:
            raise ValueError('El vector requiere un formato de punto fijo.')
        if (not isinstance(self.order,str) or not 1<=len(self.order)<=100 or not isinstance(self.codes,tuple)
                or len(self.codes)>MAX_WORDS):
            raise ValueError('El vector debe indicar el orden y contener una cantidad admitida de códigos.')
        low,high=self.encoding.code_range
        if any(type(code) is not int or not low<=code<=high for code in self.codes):
            raise ValueError(f'El vector {self.name} contiene un código fuera del formato.')

    @property
    def bytes_per_word(self):
        return (self.encoding.width+7)//8

    def header(self):
        return {'name':self.name,'format':format_document(self.encoding),'count':len(self.codes),
                'word_bits':self.encoding.width,'order':self.order}

    def pattern(self,code):
        return code%(1<<self.encoding.width)


@dataclass(frozen=True, slots=True, init=False)
class EmbeddedBundle:
    vectors: tuple[CodeVector,...]
    byte_order: str
    _metadata: str

    def __init__(self,vectors,metadata=None,*,byte_order='little'):
        if (not isinstance(vectors,tuple) or not 1<=len(vectors)<=MAX_VECTORS
                or any(not isinstance(vector,CodeVector) for vector in vectors)):
            raise ValueError(f'El intercambio requiere de uno a {MAX_VECTORS} vectores.')
        if len({vector.name for vector in vectors})!=len(vectors):
            raise ValueError('Cada vector debe tener un nombre distinto.')
        if sum(len(vector.codes) for vector in vectors)>MAX_WORDS:
            raise ResourceLimitError(f'La suma de vectores admite hasta {MAX_WORDS} palabras.')
        if byte_order not in ('little','big') or metadata is not None and not isinstance(metadata,dict):
            raise ValueError('Indicá orden de bytes little o big y metadatos como un objeto.')
        serialized=json.dumps({} if metadata is None else metadata,allow_nan=False,ensure_ascii=True,separators=(',',':'))
        if len(serialized)>MAX_HEADER:
            raise ResourceLimitError('Los metadatos superan el presupuesto del encabezado.')
        object.__setattr__(self,'vectors',vectors)
        object.__setattr__(self,'byte_order',byte_order)
        object.__setattr__(self,'_metadata',serialized)

    @property
    def metadata(self):
        return decode_finite_json(self._metadata)

    def header(self):
        return {'format':'signallab-embedded','schema':1,'byte_order':self.byte_order,'metadata':self.metadata,
                'vectors':[vector.header() for vector in self.vectors]}

    def document(self):
        root=self.header()
        for row,vector in zip(root['vectors'],self.vectors,strict=True):row['codes']=list(vector.codes)
        return root

    def select(self,name):
        vectors=tuple(vector for vector in self.vectors if vector.name==name)
        if not vectors:raise ValueError('El vector elegido no está en el registro.')
        return EmbeddedBundle(vectors,self.metadata,byte_order=self.byte_order)


def _vector_header(row,*,with_codes=False):
    keys={'name','format','count','word_bits','order'}
    if with_codes:keys.add('codes')
    if (not isinstance(row,dict) or set(row)!=keys or type(row['count']) is not int
            or not 0<=row['count']<=MAX_WORDS):
        raise ValueError('El encabezado del vector está incompleto o excede la cantidad admitida.')
    encoding=read_format(row['format'])
    if type(row['word_bits']) is not int or row['word_bits']!=encoding.width:
        raise ValueError('La longitud de palabra no coincide con el formato.')
    return encoding


def _read_header(header,*,with_codes=False):
    if (not isinstance(header,dict) or set(header)!={'format','schema','byte_order','metadata','vectors'}
            or header['format']!='signallab-embedded' or type(header['schema']) is not int or header['schema']!=1
            or header['byte_order'] not in ('little','big') or not isinstance(header['metadata'],dict)
            or not isinstance(header['vectors'],list) or not 1<=len(header['vectors'])<=MAX_VECTORS):
        raise ValueError('El archivo no contiene un encabezado SignalLab de datos embebidos.')
    rows=header['vectors']
    encodings=[_vector_header(row,with_codes=with_codes) for row in rows]
    if sum(row['count'] for row in rows)>MAX_WORDS:
        raise ResourceLimitError('La cantidad de palabras supera el límite del intercambio.')
    return tuple(zip(rows,encodings,strict=True))


def bundle_from_document(document):
    vectors=[]
    for row,encoding in _read_header(document,with_codes=True):
        codes=row['codes']
        if not isinstance(codes,list) or len(codes)!=row['count']:
            raise ValueError('La cantidad de palabras no coincide con el encabezado.')
        vectors.append(CodeVector(row['name'],encoding,tuple(codes),row['order']))
    return EmbeddedBundle(tuple(vectors),document['metadata'],byte_order=document['byte_order'])


def bundle_from_calculation(document,*,byte_order='little'):
    if not isinstance(document,dict):
        raise ValueError('Elegí un registro de cálculo con códigos exactos.')
    kind=document.get('kind')
    if kind=='quantized-record':
        variables=read_format(document['profile']['format'])
        return EmbeddedBundle((CodeVector('samples',variables,tuple(document['codes']),'ascending n'),),
            {'operation':kind,'origin':document['origin'],'clock':document['clock'],'profile':document['profile'],
             'source_sha256':document['source_sha256']},byte_order=byte_order)
    if kind=='fixed-point':
        vectors=tuple(CodeVector(name,read_format(document[name]['format']),(int(document[name]['code']),),'scalar')
                      for name in ('output','product','accumulator') if document[name] is not None)
        return EmbeddedBundle(vectors,{'operation':kind,'request':document['request'],
                             'request_sha256':document['request_sha256']},byte_order=byte_order)
    if kind!='fixed-filter':
        raise ValueError('El registro no contiene códigos exactos para exportar.')
    request=document['request']
    formats={label:read_format(request['formats'][label]) for label in ('input','coefficient','state','output')}
    vectors=[
        CodeVector('input',formats['input'],tuple(document['input_codes']),'ascending n'),
        CodeVector('output',formats['output'],tuple(document['output_codes']),'ascending n'),
    ]
    for stage,row in enumerate(document['coefficients'],1):
        for prefix,order in [('b','b0, b1, ... ascending powers of z^-1'),('a','a1, a2, ... ascending powers of z^-1')]:
            codes=tuple(row[prefix+'_codes'])
            if codes:vectors.append(CodeVector(f'{prefix}{stage}',formats['coefficient'],codes,order))
    for name in ('initial_state_codes','final_state_codes'):
        codes=tuple(document[name])
        if codes:vectors.append(CodeVector(name,formats['state'],codes,'section order, then state_names'))
    return EmbeddedBundle(tuple(vectors),{'operation':kind,'origin':document['origin'],'clock':document['clock'],
                          **({'amplitude_units':document['amplitude_units']} if document.get('amplitude_units') else {}),
                          'request':request,'a0_implicit':1,'state_names':document['state_names'],
                          'system_sha256':document['system_sha256'],'source_sha256':document['source_sha256']},
                          byte_order=byte_order)


def bundle_from_project(project,identifier,*,byte_order='little',context=None):
    """Export exact words from a snapshot, checking provenance when present."""
    ctx=context if context is not None else ExecutionContext()
    snapshot=project.snapshot()
    record=snapshot._records.get(identifier)
    if (record is None or record['kind']!='calculation'
            or record['data'].get('kind') not in ('fixed-filter','fixed-point','quantized-record')):
        raise ValueError('Elegí un resultado guardado con palabras de punto fijo.')
    if 'verified_provenance' in record:
        snapshot._verify_record(record,ctx.checkpoint,{})
    # Read the internally owned payload without copying the state trace.
    bundle=bundle_from_calculation(record['data'],byte_order=byte_order)
    ctx.checkpoint()
    return bundle


def bundle_from_transfer(system,encoding,*,overflow='saturate',byte_order='little',context=None):
    ctx=context if context is not None else ExecutionContext()
    if not isinstance(system,Transfer) or system.domain!='digital' or system.advance:
        raise ValueError('El intercambio requiere un sistema digital causal sin avances.')
    if overflow not in OVERFLOW_POLICIES:
        raise ValueError('Elegí saturación, wraparound o rechazo.')
    groups=[(row[:3],row[4:]) for row in system.sos] if system.sos is not None else [(system.b,system.a[1:])]
    if len(groups)>MAX_VECTORS//2 or sum(len(b)+len(a) for b,a in groups)>MAX_WORDS:
        raise ResourceLimitError('La transferencia excede el límite de vectores o códigos.')
    if any(np.any(np.asarray(b).imag) or np.any(np.asarray(a).imag) for b,a in groups):
        raise ValueError('Exportá coeficientes reales de un sistema digital.')
    vectors=[]
    overflows=0
    for stage,(b,a) in enumerate(groups,1):
        for prefix,values in [('b',b),('a',a)]:
            if not len(values):continue
            codes=[]
            for index,value in enumerate(values):
                if index%512==0:ctx.checkpoint()
                result=cast(Fraction.from_float(float(value.real)),encoding,overflow)
                codes.append(result.word.code)
                overflows+=int(result.overflow)
            order=f'{prefix}{int(prefix=="a")}, … increasing powers of z^-1'
            vectors.append(CodeVector(f'{prefix}{stage}',encoding,tuple(codes),order))
    return EmbeddedBundle(tuple(vectors),{'operation':'transfer','structure':'sos' if system.sos is not None else 'polynomial',
                          'a0_implicit':1,'sample_period_s':system.sample_period_s,'overflow':overflow,
                          'overflows':overflows,'name':system.name},byte_order=byte_order)


def _format_header(bundle):
    text=json.dumps(bundle.header(),ensure_ascii=True,allow_nan=False,separators=(',',':'))
    if len(text)>MAX_HEADER:raise ResourceLimitError('La descripción excede el presupuesto de metadatos.')
    return text


def _bytes(vector,byte_order):
    for code in vector.codes:
        yield vector.pattern(code).to_bytes(vector.bytes_per_word,byte_order)


def _write_binary(path,bundle,header,ctx):
    payload_size=sum(len(vector.codes)*vector.bytes_per_word for vector in bundle.vectors)
    if payload_size+len(header)+8>MAX_FILE:raise ResourceLimitError('El archivo binario excede el presupuesto de intercambio.')
    with atomic_binary_file(path,before_commit=ctx.checkpoint) as stream:
        stream.write(MAGIC+struct.pack('<I',len(header))+header.encode('ascii'))
        for vector in bundle.vectors:
            chunks=bytearray()
            for index,data in enumerate(_bytes(vector,bundle.byte_order)):
                chunks.extend(data)
                if index%1024==1023:
                    ctx.checkpoint()
                    stream.write(chunks)
                    chunks.clear()
            stream.write(chunks)


def _write_csv(path,bundle,header,ctx):
    with atomic_text_file(path,newline='',before_commit=ctx.checkpoint) as stream:
        writer=csv.writer(stream)
        writer.writerow(('SignalLab Embedded',header))
        writer.writerow(_CSV_FIELDS)
        for vector in bundle.vectors:
            for index,code in enumerate(vector.codes):
                if index%512==0:ctx.checkpoint()
                word=FixedWord(vector.encoding,code)
                writer.writerow((vector.name,index,code,word.binary,word.hexadecimal))


def _write_hex(path,bundle,header,ctx):
    if len(bundle.vectors)!=1:raise ValueError('El archivo hexadecimal de memoria requiere seleccionar un solo vector.')
    vector=bundle.vectors[0]
    with atomic_text_file(path,before_commit=ctx.checkpoint) as stream:
        stream.write('// SignalLab Embedded '+header+'\n')
        for index,code in enumerate(vector.codes):
            if index%512==0:ctx.checkpoint()
            stream.write(FixedWord(vector.encoding,code).hexadecimal+'\n')


def _write_c(path,bundle,header,ctx):
    header=header.replace('*/','* /')
    byte_order=bundle.byte_order
    with atomic_text_file(path,before_commit=ctx.checkpoint) as stream:
        stream.write('#pragma once\n#include <stdint.h>\n/* '+header+' */\n')
        for index,vector in enumerate(bundle.vectors):
            prefix=f'sl_{index}_{vector.name}'
            stream.write(f'#define {prefix}_COUNT {len(vector.codes)}u\n')
            stream.write(f'#define {prefix}_WORD_BITS {vector.encoding.width}u\n')
            stream.write(f'#define {prefix}_FRAC_BITS {vector.encoding.fractional_bits}u\n')
            stream.write(f'#define {prefix}_SIGNED {int(vector.encoding.signed)}u\n')
            stream.write(f'#define {prefix}_LITTLE_ENDIAN {int(byte_order=="little")}u\n')
            if not vector.codes:continue
            stream.write(f'static const uint8_t {prefix}[] = {{\n')
            pending=[]
            for code_index,word in enumerate(_bytes(vector,byte_order)):
                if code_index%512==0:ctx.checkpoint()
                pending.extend(f'0x{byte:02X}' for byte in word)
                while len(pending)>=12:
                    stream.write('    '+', '.join(pending[:12])+',\n')
                    del pending[:12]
            if pending:stream.write('    '+', '.join(pending)+',\n')
            stream.write('};\n')


def export_embedded(path,bundle,*,context=None):
    ctx=context if context is not None else ExecutionContext()
    suffix=Path(path).suffix.lower()
    header=_format_header(bundle)
    if suffix not in ('.csv','.bin','.hex','.h','.json'):
        raise ValueError('Elegí .json, .csv, .bin, .hex o .h.')
    def per_word(vector):
        bits=vector.encoding.width
        hex_digits=(bits+3)//4
        decimal_digits=(bits*302)//1000+2
        return {'.csv':bits+hex_digits+decimal_digits+len(vector.name)+16,
                '.bin':vector.bytes_per_word,'.hex':hex_digits+1,'.h':7*vector.bytes_per_word,
                '.json':decimal_digits+24}[suffix]
    estimate=sum(len(vector.codes)*per_word(vector) for vector in bundle.vectors)
    if estimate+4*len(header)>MAX_FILE:
        raise ResourceLimitError('La combinación de longitud y formato excede el presupuesto de intercambio.')
    ctx.require(min(estimate,MAX_FILE)+len(header))
    if suffix=='.json':
        write_json(path,bundle.document(),checkpoint=ctx.checkpoint)
        return
    writer={'.csv':_write_csv,'.bin':_write_binary,'.hex':_write_hex,'.h':_write_c}[suffix]
    writer(path,bundle,header,ctx)


def _read_binary(stream,size,ctx):
    prefix=stream.read(8)
    if len(prefix)!=8 or prefix[:4]!=MAGIC:raise ValueError('El encabezado binario no es SLQ1.')
    length=struct.unpack('<I',prefix[4:])[0]
    if not 1<=length<=MAX_HEADER or length+8>size:raise ValueError('El tamaño de encabezado es inválido.')
    header=decode_finite_json(stream.read(length).decode('ascii'))
    specs=_read_header(header)
    if length+8+sum(row['count']*((encoding.width+7)//8) for row,encoding in specs)!=size:
        raise ValueError('El tamaño del binario no coincide con los vectores.')
    vectors=[]
    for row,encoding in specs:
        width=(encoding.width+7)//8
        codes=[]
        for index in range(row['count']):
            if index%1024==0:ctx.checkpoint()
            raw=stream.read(width)
            if len(raw)!=width:raise ValueError('El binario se truncó durante la lectura.')
            pattern=int.from_bytes(raw,header['byte_order'])
            if pattern>=1<<encoding.width:raise ValueError('Los bits de relleno deben ser cero.')
            code=pattern-(1<<encoding.width) if encoding.signed and pattern>=1<<(encoding.width-1) else pattern
            codes.append(code)
        vectors.append(CodeVector(row['name'],encoding,tuple(codes),row['order']))
    if stream.read(1):raise ValueError('El archivo cambió durante la lectura.')
    return EmbeddedBundle(tuple(vectors),header['metadata'],byte_order=header['byte_order'])


def _read_csv(text,ctx):
    reader=csv.reader(text,strict=True)
    first=next(reader,[])
    if len(first)!=2 or first[0]!='SignalLab Embedded' or len(first[1])>MAX_HEADER or next(reader,[])!=_CSV_FIELDS:
        raise ValueError('El CSV no contiene los campos de intercambio de SignalLab.')
    header=decode_finite_json(first[1])
    specs=_read_header(header)
    vectors=[]
    for row,encoding in specs:
        codes=[]
        for index in range(row['count']):
            if index%512==0:ctx.checkpoint()
            entry=next(reader,[])
            if len(entry)!=5 or entry[:2]!=[row['name'],str(index)]:
                raise ValueError('El orden de códigos del CSV no coincide con el encabezado.')
            word=FixedWord.from_pattern(encoding,'0x'+entry[4])
            if str(word.code)!=entry[2] or word.binary!=entry[3]:
                raise ValueError('El código decimal, binario y hexadecimal del CSV deben coincidir.')
            codes.append(word.code)
        vectors.append(CodeVector(row['name'],encoding,tuple(codes),row['order']))
    if next(reader,None) is not None:raise ValueError('El CSV contiene filas fuera de los vectores declarados.')
    return EmbeddedBundle(tuple(vectors),header['metadata'],byte_order=header['byte_order'])


def _read_hex(text,ctx):
    label='// SignalLab Embedded '
    line=text.readline(MAX_HEADER+len(label)+2).strip()
    if not line.startswith(label):raise ValueError('El hexadecimal requiere un encabezado de ancho y signo.')
    header=decode_finite_json(line[len(label):])
    specs=_read_header(header)
    if len(specs)!=1:raise ValueError('El hexadecimal requiere un solo vector.')
    (row,encoding),=specs
    codes=[]
    for index in range(row['count']):
        if index%512==0:ctx.checkpoint()
        data=text.readline((encoding.width+3)//4+3).strip()
        codes.append(FixedWord.from_pattern(encoding,'0x'+data).code)
    if text.read(1):raise ValueError('Hay palabras hexadecimales fuera del vector declarado.')
    return EmbeddedBundle((CodeVector(row['name'],encoding,tuple(codes),row['order']),),header['metadata'],byte_order=header['byte_order'])


def import_embedded(path,*,context=None):
    ctx=context if context is not None else ExecutionContext()
    suffix=Path(path).suffix.lower()
    with regular_binary_file(path,'Elegí un archivo regular de códigos.') as (stream, info):
        if info.st_size>MAX_FILE:raise ResourceLimitError('El archivo supera el presupuesto de intercambio.')
        with ctx.reserve(8*info.st_size):
            if suffix=='.bin':return _read_binary(stream,info.st_size,ctx)
            if suffix=='.json':
                from .input_files import _read_utf8
                return bundle_from_document(decode_finite_json(_read_utf8(stream,info.st_size,ctx.checkpoint)))
            with io.TextIOWrapper(stream,encoding='utf-8-sig',newline='') as text:
                try:
                    if suffix=='.csv':return _read_csv(text,ctx)
                    if suffix=='.hex':return _read_hex(text,ctx)
                except csv.Error as exc:
                    raise ValueError('El CSV no tiene una estructura válida.') from exc
    raise ValueError('Usá .json, .csv, .bin o .hex para importar códigos.')
