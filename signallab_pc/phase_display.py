"""Display policy only. Never modify spectral coefficients or inferred signal power."""
import numpy as np


def phase_floor(source):
    """Relative FFT roundoff guide, independent of axis units and decimation."""
    if getattr(source, 'metadata', {}).get('operation') != 'DFT':
        return 0.0
    data = source.values
    # Bound the scratch space even for long transforms. Run once per view, never per point.
    peak = 0.0
    for start in range(0, data.size, 65536):
        part = data[start:start+65536]
        peak = max(peak, float(np.max(np.abs(part.real))), float(np.max(np.abs(part.imag))))
    stages = max(1, (int(data.size)-1).bit_length())
    return peak * (4 * np.finfo(float).eps * stages)


def display_phase(source, values):
    return np.where(np.abs(values) > phase_floor(source), np.angle(values), np.nan)
