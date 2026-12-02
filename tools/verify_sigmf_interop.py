"""Cross-read two recordings with the independent SigMF-Python implementation."""

from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import sigmf

from signallab_pc.iq_encoding import IQEncoding
from signallab_pc.sigmf_storage import copy_sigmf, open_sigmf, save_sigmf


def verify(directory):
    expected = np.array([.125-.25j, -.5+.75j, 1j, -.25-.5j], dtype=np.complex64)
    fixture = sigmf.fromarray(expected)
    fixture.sample_rate = 4_096.
    fixture.add_capture(0, metadata={'core:frequency': 433e6, 'core:datetime': '2026-12-02T10:00:00Z'})
    fixture.add_annotation(1, 2, metadata={'core:label': 'Two samples'})
    fixture.tofile(directory/'external.sigmf-meta')

    external = open_sigmf(directory/'external.sigmf-meta')
    signal = external.read_signal()
    np.testing.assert_array_equal(signal.values, expected)
    assert signal.metadata['sample_rate_hz'] == 4_096.
    assert signal.metadata['center_frequency_hz'] == 433e6
    assert external.index.document['annotations'][0]['core:label'] == 'Two samples'

    copy_path = directory/'copy.sigmf'
    copy_receipt = copy_sigmf(external, copy_path)
    copied = sigmf.fromfile(copy_path)
    copied.validate()
    np.testing.assert_array_equal(copied.read_samples(), expected)
    assert copied.get_annotations() == fixture.get_annotations()
    assert copied.get_captures() == fixture.get_captures()
    assert copy_receipt['dataset_sha512'] == external.dataset_sha512

    own_path = directory/'signallab.sigmf'
    receipt = save_sigmf(signal, own_path, IQEncoding('cf32_le'), block_size=3)
    ours = sigmf.fromfile(own_path)
    ours.validate()
    np.testing.assert_array_equal(ours.read_samples(), expected)
    assert ours.sample_rate == 4_096.
    assert ours.get_captures()[0]['core:frequency'] == 433e6
    assert ours.get_captures()[0]['core:datetime'] == '2026-12-02T10:00:00Z'
    return {'reference_implementation': 'SigMF-Python', 'version': version('SigMF'), 'samples': len(expected),
            'sample_rate_hz': 4_096., 'sample_format': 'cf32_le', 'center_hz': 433e6, 'dataset_sha512': receipt['dataset_sha512'],
            'verified': ['external pair decoded', 'archive copied without recoding', 'independent schema validation',
                         'samples, clock, metadata and annotations checked']}


if __name__ == '__main__':
    with TemporaryDirectory() as directory:
        print(json.dumps(verify(Path(directory)), indent=2))
