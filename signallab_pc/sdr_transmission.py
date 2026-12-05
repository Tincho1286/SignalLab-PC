"""One explicitly confirmed finite burst and its local, non-replayable receipt."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from threading import Event

import numpy as np

from .execution import ExecutionContext
from .experimental_signal import SampleBlock, _finite, concatenate_blocks
from .jobs import OperationCancelled
from .model import Signal
from .operation_provenance import content_digest
from .sdr_device import SdrConfiguration, SdrError


@dataclass(frozen=True,slots=True)
class BurstResult:
    receipt: dict
    loopback: Signal | None = None


def validate_burst(source,request,maximum_seconds,*,physical):
    if not isinstance(source,Signal) or not isinstance(request,SdrConfiguration):
        raise ValueError('Elegí una señal temporal y una configuración de ráfaga.')
    maximum=_finite(maximum_seconds,'Duración máxima',positive=True)
    count=len(source.values)
    if maximum>1 or not 1<=count<=1_000_000 or count/request.sample_rate_hz>maximum:
        raise ValueError('La ráfaga debe caber en el plazo elegido, hasta 1 s y 1.000.000 de muestras.')
    context=SampleBlock.from_signal(source,stop=1).context
    if request.sample_rate_hz!=context.clock.sample_rate_hz or ((not physical or context.center_hz is not None)
            and request.center_hz!=context.center_hz):
        raise ValueError('La frecuencia central y Fs deben coincidir con las del registro.')
    if physical:
        if request.center_hz is None:
            raise ValueError('Indicá explícitamente la frecuencia central TX.')
        if request.gain_db is None or request.agc:
            raise ValueError('Indicá la ganancia manual TX en dB.')
        if context.amplitude_units not in ('arbitrary','1','normalized','FS'):
            raise ValueError('Para TX físico, usá muestras I/Q adimensionales normalizadas.')
        if not np.isfinite(source.values).all() or max(np.abs(source.values.real).max(),np.abs(source.values.imag).max())>1.:
            raise ValueError('Las componentes I y Q deben estar en [−1,1].')
    return count,maximum


def transmit_record(device,source,request,*,confirmed=False,maximum_seconds=.25,stop=None,execution=None):
    if confirmed is not True:
        raise SdrError('confirmation','Confirmá una única ráfaga antes de abrir el dispositivo.')
    physical=not device.descriptor.virtual
    count,maximum=validate_burst(source,request,maximum_seconds,physical=physical)
    ctx=execution or ExecutionContext();stop=stop or Event()
    if stop.is_set():
        raise OperationCancelled('Ráfaga detenida antes de abrir el dispositivo.')
    digest=content_digest(source,ctx.checkpoint)
    started=datetime.now(timezone.utc).isoformat()
    loopback=None
    ctx.checkpoint()
    if physical and (prepare:=getattr(device,'prepare_transmission',None)) is not None:
        prepare()
    device.open()
    failure=None
    try:
        if stop.is_set():
            raise OperationCancelled('Ráfaga detenida antes de configurar el dispositivo.')
        if physical:
            result=device.transmit_burst(request,source,confirmed=True,maximum_seconds=maximum,execution=ctx,stop=stop)
            configuration=result.configuration
            accepted=result.accepted_samples
        else:
            configuration=device.configure(request)
            if stop.is_set():
                raise OperationCancelled('Loopback detenido antes de transmitir.')
            accepted=device.transmit_loopback(source,confirmed=True,max_seconds=maximum,execution=ctx)
            device.start_rx(execution=ctx)
            def blocks():
                while True:
                    if stop.is_set():
                        raise OperationCancelled('Loopback detenido; no se guardó un registro parcial.')
                    ctx.checkpoint()
                    block=device.read(execution=ctx)
                    if block is None:return
                    if stop.is_set():
                        raise OperationCancelled('Loopback detenido; no se guardó un registro parcial.')
                    yield block
            if stop.is_set():
                raise OperationCancelled('Loopback detenido antes de recibir.')
            loopback=concatenate_blocks(blocks(),name='Loopback digital · RX',context=ctx,max_samples=count)
            if stop.is_set():
                raise OperationCancelled('Loopback detenido; no se guardó un registro parcial.')
            if len(loopback.values)!=count:
                raise SdrError('stream','El loopback no entregó la cantidad completa de muestras.')
        if type(accepted) is not int or not 0<=accepted<=count or not physical and accepted!=count:
            raise SdrError('response','La cantidad de muestras aceptadas no coincide con la ráfaga autorizada.')
        telemetry=asdict(device.telemetry)
    except BaseException as error:
        failure=error
        raise
    finally:
        try:
            device.close()
        except Exception as error:
            if failure is None:
                raise
            failure.add_note('Falló el cierre del dispositivo: '+str(error))
    receipt={'operation':'sdr_burst_receipt','mode':'physical' if physical else 'digital_loopback',
             'device':asdict(device.descriptor),'source_sha256':digest,'requested_samples':count,
             'accepted_samples':accepted,'maximum_seconds':maximum,'configuration':asdict(configuration),
             'finish':'completed' if accepted==count else 'user_stop','telemetry':telemetry,
             'started_utc':started,'finished_utc':datetime.now(timezone.utc).isoformat()}
    return BurstResult(receipt,loopback)
