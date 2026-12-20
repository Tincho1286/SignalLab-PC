"""Measure the synthetic DTMF case in a fresh process, excluding Qt rendering."""
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter

from check_resource_limits import peak_rss
import numpy as np
import scipy

from signallab_pc import project_archive, stft_storage, stft_tools
from signallab_pc.dsp_extensions import time_frequency
from signallab_pc.model import Signal
from signallab_pc.project import Project


def profile():
    t = np.arange(543743)/48000
    samples = np.sin(2*np.pi*697*t) + np.sin(2*np.pi*1209*t)
    source = Signal(samples, metadata={'sample_rate_hz':48000, 'time_start_s':0.})
    project = Project()
    with TemporaryDirectory() as directory:
        path = Path(directory)/'dtmf.slproj'
        initial = peak_rss()
        start = perf_counter()
        transform = time_frequency(source, 32, 16, 128, 'hann', boundary='centered')
        computed = perf_counter()
        parent = project.add(source)
        data = stft_storage.attach(stft_storage.pack(transform), parent, 'STFT')
        key = project.add(data, operation='STFT', parents=[parent])
        stored = perf_counter()
        increment = peak_rss() - initial
        project.save(path)
        saved = perf_counter()
        loaded, _ = project_archive.load(path)
        recovered = stft_storage.restore(loaded, key)
        reopened = perf_counter()
        if not np.array_equal(recovered['values'], transform['values']):
            raise AssertionError('STFT coefficients changed on disk')
        inverse = stft_tools.synthesize(recovered)
        error = float(np.max(np.abs(inverse.values-source.values)))
        np.testing.assert_allclose(inverse.values, source.values, atol=1e-13, rtol=0)
        return dict(os=platform.platform(), python=platform.python_version(), numpy=np.__version__,
                    scipy=scipy.__version__, shape=transform['values'].shape, compute_s=computed-start,
                    registration_s=stored-computed, peak_increment_mib=increment/2**20,
                    size_bytes=path.stat().st_size, save_s=saved-stored, reopen_s=reopened-saved,
                    inverse_max_error=error)


if __name__ == '__main__':
    print(json.dumps(profile(), indent=2))
