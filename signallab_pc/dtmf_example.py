"""Reference recording for the interactive MATLAB exercise and engineering checks."""
from pathlib import Path

from .jobs import checkpoint


def create_example(folder):
    """Create a new MAT in the caller's temporary directory, never overwrite a file."""
    import numpy as np
    from scipy.io import savemat

    checkpoint()
    time = np.arange(543743)/48000
    tone = np.sin(2*np.pi*697*time)+np.sin(2*np.pi*1209*time)
    samples = np.column_stack((tone,np.roll(tone,17)*.75))
    checkpoint()
    path = Path(folder)/'DTMF_sintetico.mat'
    with path.open('xb') as stream:
        savemat(stream,{'t':time,'x':samples},do_compression=True)
    checkpoint()
    return path
