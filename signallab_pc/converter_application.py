"""Publish converter outputs and their calibration reports together."""

from dataclasses import dataclass
import json

import numpy as np

from .converter_spectrum import ConverterSpectrumRequest, analyze_converter
from .converters import ADCModel, ADCRequest, ConverterScale, DACModel, DACRequest, hold_dac, sample_adc
from .execution import ExecutionContext
from .input_files import decode_finite_json
from .model import Signal
from .operation_provenance import content_digest, encoded_digest, verify_inputs
from .oversampling import OversamplingRequest, study_oversampling


def _converter_model(document, model_type):
    if not isinstance(document,dict) or not isinstance(document.get('scale'),dict):
        raise ValueError('El modelo del convertidor requiere su escala.')
    settings=dict(document)
    settings['scale']=ConverterScale(**settings['scale'])
    field='transition_errors' if model_type is ADCModel else 'level_errors'
    if field in settings:
        if not isinstance(settings[field],list):
            raise ValueError('Cargá los desvíos como una lista ordenada.')
        settings[field]=tuple(settings[field])
    return model_type(**settings)


def read_converter_request(document):
    if (not isinstance(document,dict) or set(document)!={'schema','operation','request'}
            or type(document['schema']) is not int or document['schema']!=1 or not isinstance(document['request'],dict)):
        raise ValueError('El estudio requiere schema 1, operation y request.')
    settings=dict(document['request'])
    match document['operation']:
        case 'adc':
            settings['model']=_converter_model(settings.get('model'),ADCModel)
            if 'times_s' in settings:
                if not isinstance(settings['times_s'],list):raise ValueError('Los instantes deben ser una lista.')
                settings['times_s']=tuple(settings['times_s'])
            return ADCRequest(**settings)
        case 'dac':
            settings['model']=_converter_model(settings.get('model'),DACModel)
            return DACRequest(**settings)
        case 'metrics':
            return ConverterSpectrumRequest(**settings)
        case 'oversampling':
            return OversamplingRequest.from_document(settings)
    raise ValueError('Elegí una solicitud de ADC, DAC, medidas FFT o sobremuestreo.')


@dataclass(frozen=True, slots=True)
class ConverterRun:
    outputs: tuple[Signal,...]
    names: tuple[str,...]
    source_hash: str
    output_hashes: tuple[str,...]
    _report_json: str

    @property
    def report(self):
        return decode_finite_json(self._report_json)


def run_converter(source,request,*,context=None):
    ctx=context if context is not None else ExecutionContext()
    checksum=content_digest(source,ctx.checkpoint)
    if isinstance(request,ADCRequest):
        adc=sample_adc(source,request,context=ctx)
        outputs,names=(adc.signal,adc.codes),('analog_samples','codes')
        if np.isfinite(adc.error).all():
            error=adc.signal.copy_with(values=adc.error,name='Error del ADC',metadata={**adc.signal.metadata,'operation':'converter_adc_error'})
            if 'observation_times_s' in error.metadata:
                error.metadata['observation_times_s']=error.metadata['observation_times_s'].copy()
            outputs,names=(*outputs,error),(*names,'error')
        report=adc.report
    elif isinstance(request,DACRequest):
        dac=hold_dac(source,request,context=ctx)
        outputs,names=(dac.waveform,dac.levels),('waveform','levels')
        report=dac.report
    elif isinstance(request,ConverterSpectrumRequest):
        spectrum=analyze_converter(source,request,context=ctx)
        step=spectrum.data['frequency_spacing_hz']
        output=Signal(spectrum.scaled_bin_power,0,step,'Hz','Potencia por bin · convertidor','frequency',metadata={
            'operation':'converter_spectrum','power_normalization':'P/scale²',
            'power_reference_scale':spectrum.data['power_reference_scale'],
            'window':request.window,'sample_rate_hz':spectrum.data['sample_rate_hz'],
        })
        outputs,names=(output,),('spectrum',)
        report=spectrum.data
    elif isinstance(request,OversamplingRequest):
        study=study_oversampling(source,request,context=ctx)
        outputs,names=(study.output,study.error,study.density),('oversampled','error','density')
        if study.decimated is not None:
            outputs,names=(*outputs,study.decimated),(*names,'decimated')
        report=study.data
    else:
        raise ValueError('La solicitud de convertidor es desconocida.')
    output_hashes=tuple(content_digest(value,ctx.checkpoint) for value in outputs)
    verify_inputs((source,),(checksum,),ctx.checkpoint)
    report={**report,'source_sha256':checksum,'outputs':dict(zip(names,output_hashes,strict=True))}
    return ConverterRun(outputs,names,checksum,output_hashes,json.dumps(report,allow_nan=False))


def store_converter(project,source,result,*,source_id=None,source_parents=(),context=None,tool=None):
    ctx=context if context is not None else ExecutionContext()
    verify_inputs((source,*result.outputs),(result.source_hash,*result.output_hashes),ctx.checkpoint)
    document=result.report
    operation={'adc':'Simulación de ADC','dac':'Simulación de DAC',
               'converter-spectrum':'Medidas de convertidores','oversampling':'Sobremuestreo y ruido'}[document['kind']]
    with project.stage_records(before_commit=ctx.checkpoint) as staged:
        key=source_id
        if key is None:
            parents=tuple(dict.fromkeys(source_parents))
            if any(parent not in staged._records for parent in parents):
                raise ValueError('El origen de la entrada ya no está en el proyecto.')
            hashes=tuple(staged._record_digest(staged._records[parent],ctx.checkpoint) for parent in parents)
            key=staged.add(source,parents=parents,operation='Entrada de convertidor',tool=tool,
                           verification=(result.source_hash,hashes,ctx.checkpoint))
        receipts={name:staged.add(value,operation=operation,tool=tool,parents=[key],
                                  verification=(digest,(result.source_hash,),ctx.checkpoint))
                  for name,value,digest in zip(result.names,result.outputs,result.output_hashes,strict=True)}
        report=staged.add(document,title=operation,operation=operation,parents=list(receipts.values()),tool=tool,
                          verification=(encoded_digest('calculation',document,ctx.checkpoint),result.output_hashes,ctx.checkpoint))
    return {'source_id':key,'report_id':report,'outputs':receipts}
