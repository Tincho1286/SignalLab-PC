"""Numerical Popov–Belevitch–Hautus tests for internal state models."""

import numpy as np

from .jobs import checkpoint
from .resources import ensure_working_set


MAX_PBH_STATES = 64


def _component_scale(matrix):
    return max(float(np.max(abs(matrix.real))), float(np.max(abs(matrix.imag))))


def _deficiency(a, channels, pole, identity, matrix_scale, channel_scale):
    scale = max(matrix_scale, channel_scale, abs(pole.real), abs(pole.imag))
    if scale == 0:
        return 'deficient'
    shifted = (pole.real / scale + 1j * (pole.imag / scale)) * identity - (
        a.real / scale + 1j * (a.imag / scale)
    )
    normalized = channels.real / scale + 1j * (channels.imag / scale)
    block = np.concatenate((shifted, normalized), axis=1)
    singular = np.linalg.svd(block, compute_uv=False)
    threshold = max(block.shape) * np.finfo(float).eps * singular[0]
    if singular[-1] > 8 * threshold:
        return 'full'
    if singular[-1] <= threshold:
        return 'deficient'
    return 'uncertain'


def modal_coverage(model, poles):
    """Test the nondecaying modes of (A,B) and (C,A) in the model's coordinates."""
    size = model.states
    if len(poles) != size:
        return dict(stabilizable=None, detectable=None, nondecaying_modes=[])
    if not size:
        return dict(stabilizable=True, detectable=True, nondecaying_modes=[])
    if size > MAX_PBH_STATES:
        return dict(stabilizable=None, detectable=None, nondecaying_modes=[],
                    modal_notice=f'El perfil PBH admite hasta {MAX_PBH_STATES} estados.')
    ensure_working_set(size * (size + max(model.inputs, model.outputs)), live_arrays=12)
    identity = np.eye(size)
    matrix_scale = _component_scale(model.A)
    input_scale, output_scale = _component_scale(model.B), _component_scale(model.C)
    scale = max(1., matrix_scale) if model.dt is not None else matrix_scale
    boundary_tolerance = 10 * np.finfo(float).eps * size * scale
    status = {'stabilizable': True, 'detectable': True}
    modes = []
    for pole in np.unique(poles):
        checkpoint()
        metric = abs(pole) - 1 if model.dt is not None else pole.real
        if metric < -boundary_tolerance:
            continue
        row = {'pole': [float(pole.real), float(pole.imag)], 'near_boundary': abs(metric) <= boundary_tolerance}
        for key, a, channels, coupling_scale in (
            ('stabilizable', model.A, model.B, input_scale),
            ('detectable', model.A.T, model.C.T, output_scale),
        ):
            try:
                rank = _deficiency(a, channels, pole, identity, matrix_scale, coupling_scale)
            except np.linalg.LinAlgError:
                rank = 'uncertain'
            row[key] = rank
            if status[key] is not False:
                if rank == 'deficient' and (metric == 0 or metric > boundary_tolerance):
                    status[key] = False
                elif rank != 'full':
                    status[key] = None
        modes.append(row)
    return dict(**status, nondecaying_modes=modes)
