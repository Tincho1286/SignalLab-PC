"""Console access to the individual DSP application services."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments, add_session_arguments, load_input, run_command
from .dsp_application import (
    FIRDesignRequest, FIRRequest, IDFTRequest, MedianRequest, PSDRequest, ResampleRequest, SavitzkyGolayRequest, apply_fir, apply_median,
    calculate_idft, design_fir, estimate_psd, resample, store_fir_design, store_signal,
)
from .filters import Transfer
from .fir_band_design import FIRBandDesignRequest
from .input_files import read_json
from .project import Project


def _design(args, context):
    project = Project()
    if args.operation == 'fir-bands':
        if args.request.resolve() == args.output.resolve():
            raise ValueError('Usá un archivo de salida distinto de la entrada.')
        request = FIRBandDesignRequest.from_document(read_json(args.request, checkpoint=context.checkpoint))
    elif args.operation=='savitzky':
        request=SavitzkyGolayRequest(args.taps,args.degree,args.derivative,args.period)
    else:
        request = FIRDesignRequest(args.kind,args.taps,args.f1,args.f2,args.window,args.beta)
    design = design_fir(request,context)
    model, specification = store_fir_design(project,design,execution=context)
    session.save(args.output,project,session.empty_workspace(),checkpoint=context.checkpoint)
    return {'result_id':model, 'specification_id':specification}


def _execute(args, context):
    project, workspace, source = load_input(args,context)
    filter_model = None
    if args.operation == 'idft':
        result = calculate_idft(IDFTRequest(source,not args.zero_origin),context)
    elif args.operation == 'fir':
        filter_model = project.get(args.filter_record) if args.filter_record else Transfer(args.coefficients,[1])
        if not isinstance(filter_model,Transfer):
            raise ValueError('El registro seleccionado debe ser un filtro.')
        result = apply_fir(FIRRequest(source,filter_model,args.mode),context)
    elif args.operation == 'resample':
        converted = resample(ResampleRequest(source,args.up,args.down,rate=args.rate,start=args.start,
                                             half_width=args.half_width,beta=args.beta,boundary=args.boundary,
                                             override_clock=args.override_clock,return_filter=True),context)
        result,filter_model = converted.signal,converted.antialias
    elif args.operation=='median':
        result=apply_median(MedianRequest(source,args.window,args.boundary),context)
    else:
        result = estimate_psd(PSDRequest(source,args.rate,args.method,args.segment,args.overlap,
                                         args.window,args.beta,args.remove_mean,args.sidedness,
                                         maximum_lag=args.max_lag,nfft=args.nfft,time_bandwidth=args.bandwidth,
                                         tapers=args.tapers,ar_order=args.ar_order),context)
    context.checkpoint()
    parent = args.record or project.add(source,operation='Entrada DSP')
    model_id = getattr(args,'filter_record',None)
    if filter_model is not None and model_id is None:
        model_id = project.add(filter_model,operation='Coeficientes FIR',
                               parents=(parent,) if args.operation=='resample' else ())
    parents = (parent,) if model_id is None else (parent,model_id)
    result_id = store_signal(project,result,parents=parents,execution=context)
    receipt = {'source_id':parent,'result_id':result_id,'filter_id':model_id}
    if getattr(args,'white_confidence',None) is not None:
        from .statistical_spectra import white_noise_confidence
        from .statistics_results import store_statistics
        bounds = white_noise_confidence(result,model=args.white_confidence,coverage=args.coverage,execution=context)
        _, key = store_statistics(project,bounds,((result,result_id,()),),'Intervalos de densidad',execution=context)
        receipt['confidence_id'] = key
    session.save(args.output,project,workspace,checkpoint=context.checkpoint)
    return receipt


def _stream(args, context):
    from .multirate_application import RatePipelineRequest, process_rates, store_rates

    if args.request.resolve() == args.output.resolve():
        raise ValueError('Usá un archivo de salida distinto de la entrada.')
    request=RatePipelineRequest.from_document(read_json(args.request,checkpoint=context.checkpoint))
    project,workspace,source=load_input(args,context)
    result=process_rates(source,request,context=context)
    receipt=store_rates(project,source,result,source_id=args.record,context=context)
    session.save(args.output,project,workspace,before_commit=context.checkpoint,checkpoint=context.checkpoint)
    return receipt


def _converter(args, context):
    from .converter_application import read_converter_request, run_converter, store_converter

    if args.request.resolve()==args.output.resolve():
        raise ValueError('Usá un archivo de salida distinto de la entrada.')
    request=read_converter_request(read_json(args.request,checkpoint=context.checkpoint))
    project,workspace,source=load_input(args,context)
    result=run_converter(source,request,context=context)
    receipt=store_converter(project,source,result,source_id=args.record,context=context)
    session.save(args.output,project,workspace,before_commit=context.checkpoint,checkpoint=context.checkpoint)
    return receipt


def _filter_profile(args,context):
    from .filter_profiles import condition_sos,selective_profile
    from .operation_provenance import content_digest,encoded_digest

    project=Project()
    parents=()
    parent_hashes=()
    if args.operation=='sos':
        if args.system.resolve()==args.output.resolve():
            raise ValueError('Usá un archivo de salida distinto del filtro de entrada.')
        source=Transfer.from_document(read_json(args.system,checkpoint=context.checkpoint))
        balanced=condition_sos(source,order=args.order,scaling=args.scaling,context=context)
        parent_hashes=(content_digest(source,context.checkpoint),)
        parents=(project.add(source,operation='Cascada original',verification=(parent_hashes[0],(),context.checkpoint)),)
        result=balanced.transfer
        report=balanced.report
    else:
        result=selective_profile(args.method,args.omega,args.q,sample_period_s=args.period,context=context)
        report={'method':args.method,'omega_rad_per_sample':args.omega,'q':args.q,'sample_period_s':args.period}
    result_hash=content_digest(result,context.checkpoint)
    with project.stage_records(before_commit=context.checkpoint) as staged:
        key=staged.add(result,operation='Diseño de filtro digital',parents=parents,
                       verification=(result_hash,parent_hashes,context.checkpoint))
        spec=staged.add(report,title='Especificación de filtro digital',operation='Diseño de filtro digital',parents=[key],
                        verification=(encoded_digest('calculation',report,context.checkpoint),(result_hash,),context.checkpoint))
    session.save(args.output,project,session.empty_workspace(),before_commit=context.checkpoint,checkpoint=context.checkpoint)
    return {'result_id':key,'specification_id':spec}


def main(argv):
    parser = ArgumentParser(prog='signallab-pc dsp')
    commands = parser.add_subparsers(dest='operation',required=True)
    idft = commands.add_parser('idft')
    idft.add_argument('--zero-origin',action='store_true')
    fir = commands.add_parser('fir')
    coefficients = fir.add_mutually_exclusive_group(required=True)
    coefficients.add_argument('--coefficients',type=float,nargs='+')
    coefficients.add_argument('--filter-record',help='ID de un FIR guardado en --session.')
    fir.add_argument('--mode',choices=('same','full'),default='same')
    rate_change = commands.add_parser('resample')
    rate_change.add_argument('--up',type=int,required=True)
    rate_change.add_argument('--down',type=int,required=True)
    rate_change.add_argument('--rate',type=float)
    rate_change.add_argument('--start',type=float)
    rate_change.add_argument('--half-width',type=int,default=10)
    rate_change.add_argument('--beta',type=float,default=5.0)
    rate_change.add_argument('--boundary',choices=('zero','line'),default='zero')
    rate_change.add_argument('--override-clock',action='store_true')
    psd = commands.add_parser('psd')
    psd.add_argument('--rate',type=float)
    psd.add_argument('--method',choices=('welch','periodogram','legacy','bartlett','blackman_tukey','multitaper','ar'),default='welch')
    psd.add_argument('--segment',type=int,default=256)
    psd.add_argument('--overlap',type=int,default=128)
    psd.add_argument('--window',choices=('boxcar','hann','hamming','blackman','kaiser'),default='hann')
    psd.add_argument('--beta',type=float,default=5.0)
    psd.add_argument('--remove-mean',action='store_true')
    psd.add_argument('--max-lag',type=int,help='Retardo máximo en Blackman–Tukey.')
    psd.add_argument('--nfft',type=int,help='Bins para Blackman–Tukey, multitaper y AR.')
    psd.add_argument('--bandwidth',type=float,help='Producto tiempo-ancho de banda NW en multitaper.')
    psd.add_argument('--tapers',type=int,help='Cantidad de ventanas DPSS en multitaper.')
    psd.add_argument('--ar-order',type=int,help='Orden del estimador autorregresivo.')
    psd.add_argument('--sidedness',choices=('one-sided','two-sided'),default='two-sided')
    psd.add_argument('--white-confidence',choices=('real_gaussian_white','proper_complex_gaussian_white'),
                     help='Modelo gaussiano blanco de media cero para intervalos por bin.')
    psd.add_argument('--coverage',type=float,default=.95)
    median=commands.add_parser('median',help='Aplicar mediana deslizante a una señal real.')
    median.add_argument('--window',type=int,default=3)
    median.add_argument('--boundary',choices=('nearest','symmetric','zero'),default='nearest')
    for command in (idft,fir,rate_change,psd,median):
        add_session_arguments(command)
        command.set_defaults(execute=_execute)
    design = commands.add_parser('fir-design')
    add_output_arguments(design)
    design.add_argument('--kind',choices=('lowpass','highpass','bandpass','bandstop'),required=True)
    design.add_argument('--taps',type=int,required=True)
    design.add_argument('--f1',type=float,required=True,help='Corte en ciclos/muestra.')
    design.add_argument('--f2',type=float,help='Segundo corte en ciclos/muestra.')
    design.add_argument('--window',choices=('boxcar','hann','hamming','blackman','kaiser','bartlett'),default='hamming')
    design.add_argument('--beta',type=float,default=8.6)
    design.set_defaults(execute=_design)
    bands = commands.add_parser('fir-bands', help='Diseñar FIR multibanda, Hilbert, diferenciador o half-band.')
    bands.add_argument('--request',type=Path,required=True,help='Solicitud de bandas en rad/muestra.')
    add_output_arguments(bands)
    bands.set_defaults(execute=_design)
    smooth=commands.add_parser('savitzky',help='Diseñar un FIR Savitzky–Golay.')
    smooth.add_argument('--taps',type=int,required=True)
    smooth.add_argument('--degree',type=int,required=True)
    smooth.add_argument('--derivative',type=int,default=0)
    smooth.add_argument('--period',type=float)
    add_output_arguments(smooth)
    smooth.set_defaults(execute=_design)
    profile=commands.add_parser('selective-filter',help='Diseñar notch, resonador o peine digital.')
    profile.add_argument('--method',choices=('notch','resonator','comb_notch','comb_peak'),required=True)
    profile.add_argument('--omega',type=float,required=True,help='Centro o separación en rad/muestra.')
    profile.add_argument('--q',type=float,required=True)
    profile.add_argument('--period',type=float)
    add_output_arguments(profile)
    profile.set_defaults(execute=_filter_profile)
    sos=commands.add_parser('sos',help='Acondicionar una cascada SOS existente.')
    sos.add_argument('--system',type=Path,required=True)
    sos.add_argument('--order',choices=('keep','radius','peak','least_growth'),default='radius')
    sos.add_argument('--scaling',choices=('keep','balanced'),default='balanced')
    add_output_arguments(sos)
    sos.set_defaults(execute=_filter_profile)
    stream = commands.add_parser('rate-stream',help='Procesar una cadena de etapas polifásicas y CIC.')
    stream.add_argument('--request',type=Path,required=True,help='Plan de bloques y etapas en JSON.')
    add_session_arguments(stream)
    stream.set_defaults(execute=_stream)
    converter = commands.add_parser('converter',help='Simular ADC/DAC o medir calidad de conversión por FFT.')
    converter.add_argument('--request',type=Path,required=True,help='Modelo y parámetros de convertidor en JSON.')
    add_session_arguments(converter)
    converter.set_defaults(execute=_converter)
    return run_command(parser,argv,None,'No se pudo completar la operación DSP')
