"""Measure DFT/IDFT through the DSP boundary and through the worksheet."""
import argparse
import json
import os
from pathlib import Path
import platform
from statistics import median
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('OMP_NUM_THREADS', '1')


def measure(sizes):
    import numpy as np
    import sympy
    from check_resource_limits import peak_rss
    from signallab_pc.cas_engine import calculate
    from signallab_pc.cas_import import import_result
    from signallab_pc.cas_transfer import payload
    from signallab_pc.dft_application import DFTRequest, calculate_dft
    from signallab_pc.dsp_application import IDFTRequest, calculate_idft
    from signallab_pc.model import Signal

    results = {}
    for size in sizes:
        rng = np.random.default_rng(37)
        source = Signal(rng.normal(size=size) + 1j*rng.normal(size=size), -27,
                        metadata={'sample_rate_hz':8000.})
        state = import_result({'cell':1,'payload':payload(source)})['state']
        trials = []
        for _ in range(4):
            start = perf_counter()
            spectrum = calculate_dft(DFTRequest(source)).spectrum
            inverse = calculate_idft(IDFTRequest(spectrum))
            base = perf_counter()-start
            np.testing.assert_allclose(inverse.values, source.values, rtol=1e-12, atol=1e-12)
            start = perf_counter()
            dft = calculate({'source':'dft(r1)','cell':2,'state':state})
            idft = calculate({'source':'idft(r2)','cell':3,'state':dft['state']})
            worksheet = perf_counter()-start
            assert idft['sample_record']['header']['origin'] == -27
            trials.append({'base':base,'worksheet':worksheet})
        trials = trials[1:]
        results[str(size)] = {'trials':trials,'median':{k:median(t[k] for t in trials) for k in trials[0]}}
    if any(name.startswith(('PySide6','PyQt6')) for name in sys.modules):
        raise RuntimeError('El perfil cargó Qt.')
    return {'system':platform.platform(),'cpu':platform.processor(),'python':sys.version.split()[0],
            'numpy':np.__version__,'sympy':sympy.__version__,'peak_rss_bytes':peak_rss(),'sizes':results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--sizes', nargs='+', type=int, default=[16,128,512])
    args = parser.parse_args()
    result = json.dumps(measure(args.sizes), indent=2)
    if args.output is not None:
        args.output.write_text(result+'\n', encoding='utf-8')
    else:
        print(result)


if __name__ == '__main__':
    main()
