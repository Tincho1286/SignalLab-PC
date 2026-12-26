"""Check one Windows/Linux candidate against the cumulative Phase 09 gate."""

import argparse
import json
from pathlib import Path
import re

from check_quality_gate_02c import PLATFORMS, read, within_threshold
from check_quality_gate_06 import _bounded
from check_quality_gate_08 import evaluate as evaluate_phase_eight


BASELINE = {'windows-2022': (90.62, 78.66), 'ubuntu-22.04': (90.58, 78.65)}
DESKTOP_BASELINE = Path(__file__).resolve().parents[1] / 'docs/engineering/phase_09/desktop-baseline-2.6.3.json'
PREVIEW_BASELINE = DESKTOP_BASELINE.with_name('preview-baseline-2.7.0.json')
DEPENDENCY_LOCK = Path(__file__).resolve().parents[1] / 'requirements-lock.txt'
PROJECT_BITS = (512, 4096)
CAMPAIGN_SAMPLES = (1024, 4096)
CAMPAIGN_REPLICAS = (32, 128)
POOL_BYTES = 256 * 1024**2
PROCESS_BYTES = 1024**3
PROFILE_SECONDS = 30
PROJECT_STAGES = {'rf_link', 'typed_transfer', 'fourier_workflow', 'report', 'json_save', 'json_reopen',
                  'slproj_save', 'slproj_reopen', 'replay'}
CAMPAIGN_STAGES = {'write_prefix', 'register_prefix', 'reopen_catalog', 'resume', 'uninterrupted'}
CRITICAL = (
    'workflow_application.py', 'workflow_inputs.py', 'comparison_application.py',
    'project_catalog.py', 'project_campaign.py', 'cas_numerical.py',
    'fourier_workflow.py', 'embedded_workflow.py', 'link_workflow.py',
    'state_workflow.py', 'statistics_workflow.py',
)
TEST_REQUIREMENTS = {
    'A · FIR': (
        'test_project_workflows.ProjectWorkflowTests.test_filter_demonstrator_against_closed_form_impulse_response',
        'test_project_workflows.ProjectWorkflowTests.test_fir_selector_and_preflight_conserve_filter_semantics',
        'test_project_reporting.ProjectReportingTests.test_fir_report_is_regenerable_and_preserves_measurements_and_equations',
    ),
    'Fourier · Intercambio entre métodos': (
        'test_workbench_fourier_variants.FourierVariantContracts.test_inverse_dtft_roundtrip_keeps_the_shifted_period_of_the_spectrum',
        'test_workbench_fourier_variants.FourierVariantContracts.test_partial_drafts_and_spectral_dirac_keep_the_algebraic_input',
    ),
    'Workbench · Copia entre herramientas': (
        'test_workbench_variant_inputs.VariantInputContracts.test_frequency_or_diagram_definition_leaves_temporal_draft_intact',
        'test_workbench_variant_inputs.VariantInputContracts.test_copy_rejects_incompatible_samples_before_replacing_the_draft',
        'test_workbench_variant_inputs.VariantInputContracts.test_state_copy_preserves_a_continuous_draft_and_rejects_discrete_discretization',
    ),
    'B · Comunicaciones': (
        'test_project_link_workflow.ProjectLinkWorkflowTests.test_bpsk_errors_and_evm_match_a_constant_phase_inversion',
        'test_project_link_workflow.ProjectLinkWorkflowTests.test_incomplete_receivers_are_selectable_only_for_available_waveforms',
        'test_project_link_workflow.ProjectLinkWorkflowTests.test_quality_rejects_different_receiver_clocks_and_estimated_pilots',
    ),
    'C · RF y comunicaciones': (
        'test_project_link_workflow.ProjectLinkWorkflowTests.test_rf_loading_noise_conversion_saved_lineage_and_headless_replay',
        'test_project_link_workflow.ProjectLinkWorkflowTests.test_rf_cascade_preflight_compares_the_full_grid_and_keeps_zero_hz',
        'test_workbench_results.WorkbenchResultContracts.test_rf_workflow_binds_a_verified_network_and_shows_the_calibration',
    ),
    'D · DSP embebido': (
        'test_project_embedded_workflow.ProjectEmbeddedWorkflowTests.test_rc_discretization_quantization_temporal_comparison_and_exact_codes',
        'test_project_embedded_workflow.ProjectEmbeddedWorkflowTests.test_fixed_workflow_checks_exact_resource_shape_before_running',
        'test_project_embedded_workflow.ProjectEmbeddedWorkflowTests.test_highpass_mapping_and_improper_source_are_distinguished',
        'test_project_embedded_workflow.ProjectEmbeddedWorkflowTests.test_unavailable_float_reference_and_overflow_remain_atomic',
        'test_workbench_results.WorkbenchResultContracts.test_embedded_workflow_exports_from_the_saved_result_actions',
    ),
    'E · Control': (
        'test_project_state_workflow.ProjectStateWorkflowTests.test_continuous_control_and_actuator_sensitivity_match_independent_functions',
        'test_project_state_workflow.ProjectStateWorkflowTests.test_lqr_and_discrete_period_use_the_same_feedback_path',
        'test_project_state_workflow.ProjectStateWorkflowTests.test_simulation_rejects_implicit_resampling_and_exports_typed_mimo_input',
        'test_project_state_workflow.ProjectStateWorkflowTests.test_simulation_validates_continuous_units_and_uses_derived_fir_axis',
    ),
    'F · CAS y cálculo numérico': (
        'test_cas_numerical_handoff.CasNumericalHandoffTests.test_symbolic_domain_is_enforced_and_integral_returns_approximate',
        'test_cas_numerical_handoff.CasNumericalHandoffTests.test_exported_spectrum_preserves_disjoint_bands_and_open_exact_endpoints',
        'test_cas_numerical_handoff.CasNumericalHandoffTests.test_derivative_uses_the_cas_coordinate_and_rejects_incomplete_points',
        'test_cas_numerical_handoff.CasNumericalHandoffTests.test_headless_cli_reuses_saved_equation',
        'test_workbench_cas_controls.WorksheetControlContracts.test_matrix_from_cas_reaches_the_solver_and_roundtrips_as_approximate',
    ),
    'G · Incertidumbre': (
        'test_project_statistics_workflow.ProjectStatisticsWorkflowTests.test_stationary_filter_psd_and_conditional_uncertainties_against_independent_oracles',
        'test_project_statistics_workflow.ProjectStatisticsWorkflowTests.test_marginal_preflight_matches_reopened_records_by_identity',
        'test_project_statistics_workflow.ProjectStatisticsWorkflowTests.test_zero_filter_marginal_is_an_exact_point_mass',
        'test_project_statistics_workflow.ProjectStatisticsWorkflowTests.test_bootstrap_event_and_one_sided_density_retain_their_units',
        'test_workbench_results.WorkbenchResultContracts.test_statistical_workflow_reports_model_and_observed_uncertainty_in_results',
    ),
    'H · Proyecto multidisciplinario': (
        'test_project_multidisciplinary.MultidisciplinaryProjectTests.test_link_spectrum_roundtrip_preserves_clock_and_projects_keep_the_workflow',
        'test_project_reporting.ProjectReportingTests.test_notebook_runs_as_plain_python_and_preserves_both_disciplines',
        'test_workbench_results.WorkbenchResultContracts.test_fourier_workflow_reuses_named_iq_record_from_a_saved_experiment',
        'test_workbench_help_catalog.HelpCatalogContracts.test_library_runs_rf_and_fourier_with_one_verified_source_and_reuses_the_experiment',
    ),
    'I · Paridad de interfaces': (
        'test_workbench_results.WorkbenchResultContracts.test_state_feedback_workflow_matches_python_and_headless_cli',
        'test_project_comparison.ProjectComparisonTests.test_project_cli_replays_the_python_calculation_without_qt',
        'test_project_comparison.ProjectComparisonTests.test_physical_comparison_keeps_common_decimal_times_at_different_sample_rates',
        'test_project_workflows.ProjectWorkflowTests.test_preflight_is_identical_in_python_and_headless_cli',
    ),
    'J · Recuperación': (
        'test_project_campaign.ProjectCampaignTests.test_registered_monte_carlo_resumes_only_missing_replicas_and_reopens',
        'test_project_campaign.ProjectCampaignTests.test_communications_resume_adopts_existing_archive_and_matches_uninterrupted',
        'test_project_campaign.ProjectCampaignTests.test_resume_from_legacy_monte_carlo_and_keep_the_native_files_intact',
        'test_workbench_results.WorkbenchResultContracts.test_result_catalog_incorporates_and_resumes_a_verified_campaign',
    ),
    'Interoperabilidad de archivos': (
        'test_math_numpy_exchange.NumpyExchangeTests.test_numpy_v2_big_endian_vector_and_explicit_axis',
        'test_math_numpy_exchange.NumpyExchangeTests.test_npy_input_and_export_cross_the_cli_boundary_without_qt',
        'test_workbench_signal_import.SignalImportContracts.test_numpy_picker_requires_an_axis_and_exports_both_interchange_formats',
        'test_health_exchange.HealthExchangeContracts.test_own_csv_preserves_descending_axis_and_complex_values',
        'test_math_input_integrity.InputIntegrityTests.test_mat_classic_compressed_and_hdf_numeric_selection',
        'test_touchstone_rf_storage.TouchstoneTests.test_export_preserves_nonreciprocal_matrices_and_port_references',
        'test_math_scientific_storage.ScientificStorageTests.test_complex_values_large_integer_origin_clock_and_metadata_roundtrip',
    ),
    'Persistencia y atomicidad': (
        'test_project_catalog.ProjectCatalogTests.test_organization_survives_both_formats_and_keeps_verified_results',
        'test_project_workflows.ProjectWorkflowTests.test_cancel_after_prepare_and_memory_pressure_preserve_catalog',
        'test_project_workflows.ProjectWorkflowTests.test_prepared_batch_keeps_unrelated_writes_and_checks_parent_identity',
        'test_project_workflows.ProjectWorkflowTests.test_replay_refuses_a_workflow_report_without_verified_inputs',
        'test_project_comparison.ProjectComparisonTests.test_transfer_comparison_uses_the_same_frequencies_and_verified_order',
        'test_project_reporting.ProjectReportingTests.test_cancelled_report_keeps_previous_export',
        'test_math_numpy_exchange.NumpyExchangeTests.test_cancellation_preserves_previous_exports_for_all_signal_formats',
        'test_math_project_archive.ProjectArchiveTests.test_disk_and_permission_failures_leave_valid_checkpoint_and_allow_retry',
        'test_math_cas_session.CasSessionContractTests.test_headless_archive_reads_cas_contract_without_qt_or_symbolic_evaluation',
        'test_math_historical_project.HistoricalProjects.test_project_versions_reopen_with_clock_and_transitive_provenance',
    ),
}


def phase_nine_version(version):
    return isinstance(version, str) and re.fullmatch(r'2\.7\.(?:0|[1-9][0-9]*)', version) is not None


def upgrade_fixture(version):
    if not phase_nine_version(version):
        raise ValueError('Se requiere una versión Preview 2.7.x.')
    patch = int(version.rsplit('.', 1)[1])
    return f'2.7.{patch - 1}' if patch else '2.6.3'


UX_TEST_REQUIREMENTS = {
    '09B · Constructor y reloj': (
        'test_workflow_builder.WorkflowBuilderTests.test_real_workbench_commits_one_atomic_run_with_clock_and_replay',
        'test_workflow_builder.WorkflowBuilderTests.test_real_cancel_discards_staged_dft_and_leaves_the_draft_editable',
        'test_workflow_builder.WorkflowBuilderTests.test_workbench_runs_and_reopens_five_cross_domain_studies',
        'test_project_workflows.ProjectWorkflowTests.test_preflight_preserves_clocks_through_inverse_and_rejects_missing_time',
    ),
    '09B · Búsqueda y Biblioteca': (
        'test_workbench_navigation.WorkbenchNavigationContracts.test_find_dft_length_from_search_and_reveal_existing_field',
        'test_workbench_help_catalog.HelpCatalogContracts.test_catalog_refreshes_drawn_diagrams_in_every_theme_and_keeps_context',
    ),
    '09B · Medición científica': (
        'test_measurement_views.MeasurementUi.test_constellation_cursor_releases_and_reacquires_original_sample_with_guides',
        'test_measurement_views.MeasurementUi.test_eye_cursor_keeps_the_same_trajectory_in_i_and_q',
        'test_measurement_views.MeasurementUi.test_histogram_cursor_reports_exact_interval_density_and_count',
        'test_measurement_views.MeasurementUi.test_cursor_keeps_infinite_rf_value_separate_from_its_visible_marker',
    ),
}


def assess_suite(suite, *, include_ux=False):
    records = suite.get('records', [])
    cases_by_id = {row['id']: row.get('passed') is True for row in records}
    unique_complete = (
        suite.get('passed') is True and suite.get('complete_discovery_coverage') is True
        and suite.get('tests') == len(records) == len(cases_by_id) and len(records) >= 1736
        and all(cases_by_id.values())
    )
    requirements = {**TEST_REQUIREMENTS, **UX_TEST_REQUIREMENTS} if include_ux else TEST_REQUIREMENTS
    demonstrators = {
        topic: {case: cases_by_id.get(case, False) for case in cases}
        for topic, cases in requirements.items()
    }
    snapshot = suite.get('source_snapshot', {})
    valid_snapshot = set(snapshot) == {'mathematics', 'application', 'tests_and_tools'} and all(
        isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) for value in snapshot.values()
    )
    return {
        'checks': {
            'complete_suite_and_test_identity': unique_complete and valid_snapshot,
            'demonstrators_and_transaction_regressions': unique_complete and all(
                all(cases.values()) for cases in demonstrators.values()),
        },
        'demonstrators': demonstrators,
        'source_snapshot': snapshot,
        'test_ids': sorted(cases_by_id),
    }


def assess_coverage(coverage, platform):
    files = {name.replace('\\', '/'): item['summary'] for name, item in coverage.get('files', {}).items()}
    total = within_threshold(coverage.get('totals', {}), 85, 75)
    critical = {name: within_threshold(files.get(f'signallab_pc/{name}', {}), 90, 85) for name in CRITICAL}
    changes = {
        key: round(100 * row['covered'] / row['total'] - reference, 3) if row['total'] else None
        for (key, row), reference in zip(total.items(), BASELINE[platform], strict=True)
    }
    return {
        'checks': {
            'phase_09_global_coverage': all(row['state'] == 'pass' for row in total.values()),
            'phase_09_critical_coverage': all(row['state'] == 'pass' for cells in critical.values() for row in cells.values()),
        },
        'global_coverage': total,
        'critical': critical,
        'global_difference_from_2_6_3_points': changes,
    }


def qualified_portable(smoke, bundle, platform, version):
    suffix = '.exe' if platform == 'windows-2022' else '-linux-x86_64.tar.gz'
    name = f'SignalLab-PC-{version}{suffix}'
    binary = bundle.get('files', {}).get(name, {})
    checksum = smoke.get('sha256')
    executable = smoke.get('executable_check', {})
    return (
        smoke.get('filename') == name
        and isinstance(checksum, str) and re.fullmatch(r'[0-9a-f]{64}', checksum) is not None
        and checksum == binary.get('sha256')
        and executable.get('ok') is True and executable.get('frozen') is True
        and all(executable.get('checks', {}).get(key) is True for key in (
            'packaged_project_workflows', 'packaged_signal_exchange', 'packaged_workflow_library'))
    )


def qualified_qt_wheels(inventory, platform):
    """Bind the packaged QtCore and Shiboken bytes to the official locked wheels."""
    windows = platform == 'windows-2022'
    suffix = 'win_amd64.whl' if windows else 'manylinux_2_34_x86_64.whl'
    binaries = {'PySide6_Essentials': 'qt6core.dll' if windows else 'libqt6core.so.6',
                'shiboken6': 'shiboken.pyd' if windows else 'shiboken.abi3.so'}
    expected = {}
    for line in DEPENDENCY_LOCK.read_text(encoding='utf-8').splitlines():
        name, _, reference = line.partition(' @ ')
        url, _, sha = reference.partition('#sha256=')
        checksum = sha.partition(' ; ')[0]
        if name in binaries and url.startswith('https://files.pythonhosted.org/packages/') and url.endswith(suffix):
            if re.fullmatch(r'[0-9a-f]{64}', checksum):
                expected[name] = (url, checksum)
    if set(expected) != set(binaries):
        return False
    entries = inventory.get('native_files', [])
    for package, binary in binaries.items():
        matches = [origin for row in entries if row['path'].replace('\\', '/').rsplit('/', 1)[-1].lower() == binary
                   for origin in row['sources'] if origin.get('package') == package and origin.get('source') == 'PyPI']
        if len(matches) != 1 or (matches[0].get('wheel_url'), matches[0].get('wheel_sha256')) != expected[package]:
            return False
    return True


def _qualified_trial(trial, scale):
    return (trial.get('scale') == scale and trial.get('verified') is True and trial.get('headless') is True
            and _bounded(trial.get('elapsed_seconds'), PROFILE_SECONDS)
            and _bounded(trial.get('peak_rss_bytes'), PROCESS_BYTES)
            and _bounded(trial.get('peak_reserved_bytes'), POOL_BYTES))


def _qualified_stages(trial, stages):
    times = trial.get('seconds', {})
    return set(times) == stages and all(_bounded(seconds, PROFILE_SECONDS) for seconds in times.values())


def assess_resources(report, candidate, platform):
    matches_run = (report.get('schema') == 1 and report.get('phase') == '09' and report.get('commit') == candidate
                   and report.get('clean_checkout') is True and report.get('threads') == 1
                   and str(report.get('platform', '')).startswith(PLATFORMS[platform]))
    profiles = report.get('profiles', {})
    projects, campaigns = profiles.get('project', []), profiles.get('campaign', [])
    cancellation = report.get('cancellation', {})
    return {
        'phase_09_resource_candidate': matches_run,
        'phase_09_integrated_project_profile': matches_run and len(projects) == 2 and all(
            _qualified_trial(row, scale) and _qualified_stages(row, PROJECT_STAGES)
            and row.get('bits') == bits and row.get('waveform_samples') == bits * 8 + 73
            and type(row.get('project_records')) is int and row['project_records'] > 1
            and _bounded(row.get('report_bytes'), PROCESS_BYTES)
            and set(archives := row.get('archive_bytes', {})) == {'json', 'slproj'}
            and all(_bounded(size, PROCESS_BYTES) for size in archives.values())
            for scale, (row, bits) in enumerate(zip(projects, PROJECT_BITS, strict=True), 1)
        ),
        'phase_09_campaign_recovery_profile': matches_run and len(campaigns) == 2 and all(
            _qualified_trial(row, scale) and _qualified_stages(row, CAMPAIGN_STAGES)
            and row.get('replicas') == replicas and row.get('samples_per_replica') == samples
            and row.get('prefix_replicas') == row.get('executed_replicas') == replicas // 2
            and _bounded(row.get('archive_bytes'), PROCESS_BYTES)
            for scale, (row, replicas, samples) in enumerate(zip(campaigns, CAMPAIGN_REPLICAS, CAMPAIGN_SAMPLES, strict=True), 1)
        ),
        'phase_09_atomic_cancellation_profile': matches_run and _qualified_trial(cancellation, 1)
        and _bounded(cancellation.get('workflow_seconds_after_request'), 1.5, empty=True)
        and all(cancellation.get(key) is True for key in ('discarded', 'archive_preserved', 'retry', 'budget_rejected')),
    }


def compare_desktop(current, reference, reference_key='baseline_2_6_3'):
    def named_measurements(row):
        unchanged = ('seconds_startup', 'warm_navigation_median_seconds', 'warm_navigation_max_seconds',
                     'seconds_render', 'peak_rss_bytes')
        return {**{name: row.get(name) for name in unchanged},
                **{f'cold_open_{name}_seconds': value for name, value in row.get('cold_open_seconds', {}).items()}}

    actual, baseline = named_measurements(current), named_measurements(reference)
    return {metric: {reference_key: before, 'candidate': after, 'ratio': round(after / before, 4)}
            for metric, before in baseline.items() if _bounded(before, PROCESS_BYTES)
            and _bounded(after := actual.get(metric), PROCESS_BYTES)}


def evaluate(folder, candidate, version, *, from_previous=None,rf_supplement=None):
    previous = evaluate_phase_eight(folder, candidate, version, from_previous=from_previous or upgrade_fixture(version),
                              rf_supplement=rf_supplement)
    baseline = json.loads(DESKTOP_BASELINE.read_bytes())
    preview = json.loads(PREVIEW_BASELINE.read_bytes()) if version != '2.7.0' else None
    platforms = {}
    for platform in PLATFORMS:
        folders = sorted(path for path in folder.glob('engineering-*') if path.is_dir() and f'-{platform}-' in path.name)
        science = assess_suite(read(folders, 'integral-checks.json') or {}, include_ux=preview is not None)
        coverage = assess_coverage(read(folders, 'coverage.json') or {}, platform)
        package = read(folders, 'packaged-smoke.json') or {}
        native = read(folders, 'native-inventory.json') or {}
        resources = read(folders, 'integrated-platform-performance.json') or {}
        inherited = previous['platforms'][platform]
        bundle = inherited['candidate_bundle'] or {}
        desktop = compare_desktop(inherited['resources'].get('desktop', {}), baseline['platforms'][platform])
        checks = {
            'cumulative_phase_08': all(inherited['checks'].values()),
            'packaged_workflows_and_exchange': qualified_portable(package, bundle, platform, version),
            'phase_09_official_qt_wheel_origins': qualified_qt_wheels(native, platform),
            'phase_09_desktop_comparison': len(desktop) == 11,
            **science.pop('checks'),
            **coverage.pop('checks'),
            **assess_resources(resources, candidate, platform),
        }
        platforms[platform] = {
            'checks': checks, **science, **coverage,
            'resources': resources, 'desktop_comparison_2_6_3': desktop,
            'candidate_bundle': inherited['candidate_bundle'], 'phase_08': inherited,
        }
        if preview is not None:
            reference = preview['platforms'][platform]
            previous_desktop = compare_desktop(inherited['resources'].get('desktop', {}), reference['desktop'],
                                               'baseline_2_7_0')
            platforms[platform]['desktop_comparison_2_7_0'] = previous_desktop
            platforms[platform]['global_difference_from_2_7_0_points'] = {
                key: round(100 * row['covered'] / row['total'] - reference['coverage'][key], 3)
                if row['total'] else None for key, row in coverage['global_coverage'].items()
            }
            checks['phase_09b_desktop_comparison'] = len(previous_desktop) == 11
    windows, linux = platforms.values()
    same_suite = bool(windows['source_snapshot'] and windows['test_ids']) and all(
        windows[key] == linux[key] for key in ('source_snapshot', 'test_ids')
    )
    passed = previous['automated_passed'] and same_suite and all(
        all(row['checks'].values()) for row in platforms.values()
    )
    return {
        'schema': 1, 'phase': '09', 'commit': candidate, 'version': version,
        'automated_passed': passed, 'same_suite_on_both_platforms': same_suite,
        'desktop_reference': {key: baseline[key] for key in ('version', 'commit', 'gate_sha256')},
        'platforms': platforms, 'combined_native_coverage': previous['combined_native_coverage'],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--version', required=True)
    args = parser.parse_args()
    report = evaluate(args.input, args.candidate, args.version)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'quality-gate-09.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    lines = [
        '# Quality Gate de Fase 09', '', f'SHA `{args.candidate}` · {args.version} Preview', '',
        'Aprobado' if report['automated_passed'] else 'Pendiente', '',
        '| Plataforma | Control | Resultado |', '| --- | --- | --- |',
        f"| Ambas | Mismas pruebas y fuentes | {'Aprobado' if report['same_suite_on_both_platforms'] else 'Pendiente'} |",
    ]
    labels = {'lines': 'líneas', 'branches': 'ramas'}
    for module, metrics in report['combined_native_coverage'].items():
        for metric, coverage in metrics.items():
            state = 'Aprobado' if coverage['state'] == 'pass' else 'Pendiente'
            lines.append(f"| Ambas | Cobertura nativa de {labels[metric]} en `{module}` | {state} · "
                         f"{coverage['covered']}/{coverage['total']} · mínimo {coverage['goal']} % |")
    for platform, evidence in report['platforms'].items():
        for check, passed in evidence['checks'].items():
            lines.append(f"| {platform} | {check} | {'Aprobado' if passed else 'Pendiente'} |")
        for metric, difference in evidence['global_difference_from_2_6_3_points'].items():
            lines.append(f'| {platform} | Diferencia global en {metric} frente a 2.6.3 (puntos) | {difference} |')
        for metric, difference in evidence.get('global_difference_from_2_7_0_points', {}).items():
            lines.append(f'| {platform} | Diferencia global en {metric} frente a 2.7.0 (puntos) | {difference} |')
    lines.extend(['', '### Rendimiento de escritorio comparado con 2.6.3', '',
                  '| Plataforma | Medición | 2.6.3 | Candidato | Razón |', '| --- | --- | --- | --- | --- |'])
    for platform, evidence in report['platforms'].items():
        for metric, values in evidence['desktop_comparison_2_6_3'].items():
            lines.append(f"| {platform} | {metric} | {values['baseline_2_6_3']:.5g} | {values['candidate']:.5g} | {values['ratio']:.4g} |")
    if args.version != '2.7.0':
        lines.extend(['', '### Rendimiento de escritorio comparado con 2.7.0', '',
                      '| Plataforma | Medición | 2.7.0 | Candidato | Razón |',
                      '| --- | --- | --- | --- | --- |'])
        for platform, evidence in report['platforms'].items():
            for metric, values in evidence['desktop_comparison_2_7_0'].items():
                lines.append(f"| {platform} | {metric} | {values['baseline_2_7_0']:.5g} | {values['candidate']:.5g} | {values['ratio']:.4g} |")
    (args.output / 'quality-gate-09.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return 0 if report['automated_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
