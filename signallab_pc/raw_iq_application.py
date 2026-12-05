"""Shared explicit metadata contract for binary sample files without headers."""

from dataclasses import dataclass
from pathlib import Path

from .experimental_signal import ExperimentalClock, ExperimentalContext, _json_document
from .iq_encoding import IQEncoding
from .sigmf_storage import DEFAULT_MAX_BYTES, import_raw_iq


@dataclass(frozen=True,slots=True)
class RawIqRequest:
    datatype: str
    sample_rate_hz: float
    center_hz: float | None = None
    scale: float = 1.
    code_offset: float = 0.
    first_index: int = 0
    time_start_s: float | None = None
    amplitude_units: str | None = None

    def describe(self):
        encoding=IQEncoding(self.datatype,self.scale,self.code_offset)
        clock=ExperimentalClock(self.sample_rate_hz,self.first_index,self.time_start_s,'recorded')
        context=ExperimentalContext(
            clock,'iq' if encoding.complex else 'real',center_hz=self.center_hz,
            amplitude_units=self.amplitude_units if self.amplitude_units is not None else encoding.default_units,
            sample_format=encoding.datatype,scale=encoding.scale,device='raw recording',
            configuration_json=_json_document({'source':'raw binary','datatype':encoding.datatype,
                                               'scale':encoding.scale,'code_offset':encoding.code_offset}))
        return encoding,context


def archive_raw_record(source,destination,request:RawIqRequest,*,max_bytes=DEFAULT_MAX_BYTES,execution=None):
    """Import a user-selected raw file as a verified, reusable SigMF reference."""
    if not isinstance(request,RawIqRequest):
        raise TypeError('Indicá cómo interpretar el archivo binario.')
    encoding,context=request.describe()
    return import_raw_iq(Path(source),Path(destination),encoding,context,max_bytes=max_bytes,execution=execution)
