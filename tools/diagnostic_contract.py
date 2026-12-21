"""Minimum evidence required of the current SignalLab application."""

REQUIRED_CHECKS = frozenset({
    'fft_roundtrip',
    'lti_recurrence',
    'bilinear',
    'exact_fourier_runtime',
    'symbolic_runtime',
    'packaged_update_verification',
    'state_space_simulation_and_project',
    'digital_delay_transfer_roundtrip',
    'toolbox_menu_and_matplotlib',
    'packaged_rf_network_and_project',
    'packaged_embedded_dsp',
    'packaged_numerical_engineering',
    'packaged_project_workflows',
    'packaged_experimental_without_drivers',
    'packaged_signal_exchange',
    'packaged_rf_workbench',
    'packaged_contextual_help_and_examples',
    'packaged_converter_help',
    'packaged_numerical_help',
    'packaged_workflow_library',
    'packaged_probability_and_project',
    'packaged_communications_link_and_project',
    'packaged_channel_chain',
    'bounded_mat_worker_and_scientific_project',
    'packaged_cas_session',
    'sampling_plot_and_report_layout',
    'project_picker_search_and_selection',
    'formatted_report_preserves_text',
    'packaged_symbolic_measures_and_window',
    'expression_measure_menu',
})


def validate_diagnostic(report, *, frozen=True, require_sdr=False):
    if not isinstance(report, dict) or report.get('ok') is not True or report.get('frozen') is not frozen:
        raise ValueError('Unexpected diagnostic status or runtime')
    checks = report.get('checks')
    if not isinstance(checks, dict):
        raise ValueError('Missing diagnostic checks')
    required = REQUIRED_CHECKS | {'packaged_sdr_runtime'} if require_sdr else REQUIRED_CHECKS
    failed = required.difference(checks) | {name for name, value in checks.items() if value is not True}
    if failed:
        raise ValueError('Missing or failed checks: ' + ', '.join(sorted(failed)))
