"""Dependency-free metadata shared by workflow engines and documentation."""


class WorkflowParameterError(ValueError):
    """A rejected value with its schema key, independent of the displayed language."""

    def __init__(self, parameter, message):
        super().__init__(message)
        self.parameter = parameter


LIVE_PAIRS = frozenset(('compare','signal_sum','signal_product'))
LIVE_PROCESSORS = frozenset(('exp_filter','apply_fir','exp_convert','idft','exp_interval','exp_normalize',
                            'exp_wavelet','exp_stft','fixed_realize','fixed_signal','state_simulate','state_trajectory',
                            'signal_gain','signal_taper','spectral_filter')) | LIVE_PAIRS
LIVE_ANALYSES = frozenset(('dft','psd','exp_stft','measure','exp_measure','stat_fit'))
LIVE_RESOURCES = frozenset(('design_fir','design_rc','discretize_bilinear','state_from_transfer','state_feedback',
                            'state_feedback_model','signal_window'))
REPLAY_SOURCES = frozenset(('exp_generate','random_iid','communications_signal','fixed_signal','state_trajectory'))
LIVE_GENERATORS = frozenset(('exp_generate','stream_generate'))
LIVE_MONITORS = frozenset(('scope_time','scope_frequency','scope_iq'))
LIVE_OPERATIONS = LIVE_PROCESSORS | LIVE_ANALYSES | LIVE_GENERATORS | LIVE_MONITORS
