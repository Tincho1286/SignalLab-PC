"""PyVISA transport with a shared protocol implementation for native and isolated use."""

from contextlib import contextmanager
from importlib import import_module
from time import monotonic

from .assets.native_visa import InstrumentError, VisaTransport, discover, load_api, open_native, valid_timeout, visa_address
from .execution import ExecutionContext
from .resources import ResourceLimitError


def _load_api():
    return load_api(import_module)


def discover_visa(*, backend='ivi', execution=None, api=None):
    """Enumerate resources without opening them (direct adapter API)."""
    ctx=execution or ExecutionContext()
    ctx.checkpoint()
    api=api if api is not None else _load_api()
    try:
        return discover(api,backend,ctx.checkpoint)
    except InstrumentError as error:
        if error.code=='resources':
            raise ResourceLimitError(str(error)) from error
        raise


@contextmanager
def open_visa(resource, *, backend='ivi', timeout_ms=3000, execution=None, api=None):
    """Open a direct transport for explicit low-level/injected backend use."""
    address=visa_address(resource)
    timeout_ms=valid_timeout(timeout_ms)
    ctx=execution or ExecutionContext()
    ctx.checkpoint()
    api=api if api is not None else _load_api()
    if ctx.deadline is not None:
        timeout_ms=min(timeout_ms,max(1,int((ctx.deadline-monotonic())*1000)))
    with open_native(api,address,backend,timeout_ms,ctx.checkpoint) as transport:
        yield transport
