"""Export provenanced numerical records or convert portable code files."""

from argparse import ArgumentParser
from pathlib import Path

from . import session
from .cli_session import add_output_arguments,run_command
from .embedded_exchange import EmbeddedBundle,bundle_from_calculation,bundle_from_transfer,export_embedded,import_embedded
from .filters import Transfer
from .fixed_application import read_format
from .input_files import read_json


def _execute(args,context):
    if bool(args.session)!=bool(args.record):
        raise ValueError('Indicá --session y --record juntos.')
    if any(path is not None and path.resolve()==args.output.resolve() for path in (args.session,args.input,args.word_format)):
        raise ValueError('Usá un archivo de salida distinto de las entradas.')
    if args.input is not None:
        if args.word_format is not None:
            raise ValueError('Un archivo de palabras ya tiene un formato registrado.')
        bundle=import_embedded(args.input,context=context)
        if args.byte_order is not None:
            bundle=EmbeddedBundle(bundle.vectors,bundle.metadata,byte_order=args.byte_order)
    else:
        project,_=session.load(args.session,checkpoint=context.checkpoint)
        value=project.get(args.record)
        if isinstance(value,Transfer):
            if args.word_format is None:
                raise ValueError('Para cuantizar los coeficientes, indicá --word-format.')
            encoding=read_format(read_json(args.word_format,checkpoint=context.checkpoint))
            try:
                bundle=bundle_from_transfer(value,encoding,overflow=args.overflow,byte_order=args.byte_order or 'little',
                                            context=context)
            except OverflowError as exc:
                raise ValueError(str(exc)) from exc
        else:
            if args.word_format is not None:raise ValueError('El registro ya contiene su formato exacto.')
            bundle=bundle_from_calculation(value,byte_order=args.byte_order or 'little')
    if args.vector:bundle=bundle.select(args.vector)
    export_embedded(args.output,bundle,context=context)
    return {'byte_order':bundle.byte_order,'vectors':[vector.header() for vector in bundle.vectors]}


def main(argv):
    parser=ArgumentParser(prog='signallab-pc embedded',description='Intercambio exacto de palabras, coeficientes y estados.')
    options=parser.add_mutually_exclusive_group(required=True)
    options.add_argument('--session',type=Path,help='Proyecto con el resultado a exportar.')
    options.add_argument('--input',type=Path,help='Archivo portable de códigos a convertir.')
    parser.add_argument('--record',help='Identificador del resultado dentro de la sesión.')
    parser.add_argument('--word-format',type=Path,help='Formato IQ o UIQ en JSON para cuantizar una transferencia.')
    parser.add_argument('--overflow',choices=('saturate','wrap','error'),default='saturate')
    parser.add_argument('--byte-order',choices=('little','big'))
    parser.add_argument('--vector',help='Seleccionar un vector para exportar.')
    add_output_arguments(parser)
    return run_command(parser,argv,_execute,'No se pudieron guardar los datos embebidos')
