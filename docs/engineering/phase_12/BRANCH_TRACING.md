# Comprobación de la instrumentación de ramas

Se detectó una discrepancia al revisar el informe de Windows de `16fb45e`. Las diez pruebas de `test_symbolic_dispatch_contracts` pasaban, incluidas las que exigen un error para datos inválidos. Sin embargo, el trazador predeterminado no registraba varias salidas excepcionales en líneas con una guarda y un `raise`.

## Contraste sobre el mismo código

En Windows con CPython 3.14.10 y coverage 7.17.5 se ejecutaron esas diez pruebas por separado bajo cada trazador. En los tres casos se identificaron las mismas 584 líneas ejecutables y 328 ramas posibles de `symbolic.py`. Se comprobaron los arcos de salida de las líneas 131, 138, 275, 276 y 500 del archivo de esa revisión.

| Trazador | Pruebas aprobadas | Salidas excepcionales registradas de las cinco comprobadas |
| --- | ---: | ---: |
| SysMonitor | 10 | 0 |
| CTracer | 10 | 5 |
| PyTracer | 10 | 5 |

El control adicional ejecuta dos solicitudes independientes de análisis de sistemas. Con dominio analógico la ganancia debe ser 2 y solo debe recorrerse la continuación normal de la guarda. Con un dominio desconocido se exige el rechazo por dominio y solo debe observarse su salida excepcional. SysMonitor informó la continuación normal en ambos casos. CTracer y PyTracer distinguieron correctamente ambos recorridos.

## Reproducción

Desde la raíz del proyecto, en PowerShell, con el entorno de pruebas activo, ejecutá lo siguiente.

```powershell
foreach ($core in 'sysmon','pytrace','ctrace') {
    $env:COVERAGE_CORE = $core
    python -B -X utf8 tools/check_branch_tracing.py
}
Remove-Item Env:COVERAGE_CORE
```

La línea base usa CTracer y ejecuta el control antes de la suite integral. Una discrepancia impide aceptar la medición. Las observaciones de calibración se mantienen en memoria y no se combinan con los resultados. El inventario, las exclusiones, los umbrales y la medición independiente de funciones permanecen iguales.

Los informes anteriores conservan sus cifras originales. No se puede sumar el número de salidas pendientes al total cubierto ni deducir la mejora global a partir de estos cinco casos. La comparación para la RC1 exige mediciones integrales nuevas y concordantes de Windows y Linux sobre un mismo candidato.

## Diagnóstico local para RC2

Sobre `e2553be`, las pruebas dirigidas en Windows con CTracer alcanzaron **53 ramas que figuraban pendientes en RC1**. La comparación usa los pares de líneas de origen y destino del archivo `coverage.json` del candidato `5f0b404`. Cuando cambió un archivo, se compararon solamente los extremos que conservan su texto en la nueva revisión. Los arcos de código nuevo se medirán con el inventario de RC2.

| Componente | Ramas pendientes en RC1 | Ramas de ese conjunto ejercitadas | Pruebas aprobadas |
| --- | ---: | ---: | ---: |
| `periodic_fourier.py` | 43 | 13 | 7 |
| `fourier_bands.py` | 27 | 8 | 7 |
| `numerical_application.py` | 44 | 32 | 40 |

En Fourier, la comprobación de una sola muestra en el centro de cada tramo omitía rampas que cruzan cero allí. El motor ahora contrasta la expresión y busca valores interiores que acrediten actividad. También verifica los polos de cada tramo antes de intentar una transformada genérica. La prueba distingue los extremos y el interior de un período de un polo situado fuera de él. Las líneas coincidentes del tren de pulsos y el coseno se verificaron por su amplitud compleja y por los valores medios en los saltos.

La aplicación numérica ahora valida las dimensiones del sistema antes de compilar las fórmulas. Las solicitudes de campos e interpolación informan los datos faltantes. Se comprobó la solución de Poisson en una malla rectangular con el campo exacto x² + y² y se recuperó el resultado desde un proyecto. Newton y L-BFGS-B se contrastaron con los mínimos libre y restringido de una misma función cuadrática.

Para reproducir los lotes desde la raíz del repositorio en PowerShell, con el entorno de pruebas instalado:

```powershell
$env:PYTHONPATH = 'tools;tests;.'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:COVERAGE_CORE = 'ctrace'
$periodic = @('mixed_periodic_components_add_coincident_lines_and_preserve_jump_limits',
    'causal_ramp_is_not_a_zero_tail_and_shifted_cycle_preserves_phase',
    'periodic_poles_are_rejected_before_the_generic_transform',
    'bilateral_laplace_of_multiple_continuous_cycles',
    'gated_periodic_transforms_respect_the_actual_support',
    'fourier_of_a_window_and_a_periodic_tail',
    'unilateral_laplace_of_shifted_pulse_uses_a_complete_cycle') |
    ForEach-Object { "test_symbolic_fourier.SymbolicFourierTests.test_$_" }
python -B -X utf8 -m coverage run --branch --data-file=.coverage.periodic --include=signallab_pc/periodic_fourier.py -m unittest $periodic
python -B -X utf8 -m coverage run --branch --data-file=.coverage.bands --include=signallab_pc/fourier_bands.py -m unittest test_fourier_gain_bands
python -B -X utf8 -m coverage run --branch --data-file=.coverage.numerical --include=signallab_pc/numerical_application.py -m unittest test_numerical_pde test_numerical_optimization test_numerical_roots test_numerical_interpolation test_numerical_calculus
```

Estos resultados identifican rutas verificadas en los tres componentes. La cobertura global de RC2 requiere una medición integral en cada plataforma con el mismo SHA.

### Segundo lote de transformadas y CAS

Las pruebas de `868b089`, `e998023` y `e4990fe` ejercitaron **43 ramas adicionales** que figuraban pendientes en la medición de RC1. Se compararon los mismos pares de líneas en los archivos de producción. Los 96 recorridos identificados entre ambos lotes corresponden a componentes diferentes. El recuento se limita a los arcos de RC1 y excluye el código nuevo.

## Recurrencias y filtros

En Windows se ejercitaron **32 ramas adicionales** de la base `5f0b404`. Se compararon los pares de líneas que mantienen el mismo texto en ambos extremos. El total de 128 corresponde a recorridos identificados en pruebas dirigidas. El porcentaje global requiere una nueva medición del candidato.

| Motor | Ramas pendientes en RC1 | Ejercitadas | Contraste |
| --- | ---: | ---: | --- |
| `difference_equations.py` | 27 | 7 | Sumas por ciclo, respuesta con historial, segmentos finitos y polos aislados. |
| `equation_checks.py` | 7 | 1 | Residuo y muestra contrastada con la suma directa de la entrada. |
| `filter_profiles.py` | 27 | 24 | Ganancia evaluada con polinomios complejos, derivada de un cúbico, mediana en los extremos y límites de las cascadas SOS. |

La recurrencia perdía la parte irracional al convertir a doble precisión antes de restar el historial. Con entrada constante 10⁴⁰ + √2, historial 10⁴⁰ y realimentación −1, la primera muestra pasó de 3,04 × 10²³ a √2. El cálculo conserva la precisión hasta la resta y revisa la magnitud de los términos que se cancelan en cada muestra. Ambos métodos se comprobaron con entradas reales y complejas.

El diseño de filtros comprueba el ancho de banda y la estabilidad de los coeficientes redondeados. El acondicionamiento SOS valida la región de convergencia y la ganancia de cada prefijo antes de construir la cascada. La guía explica la separación de los peines y la posición de los picos.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.eqnext --include=signallab_pc/difference_equations.py,signallab_pc/equation_checks.py -m unittest test_math_recurrence_workflows test_discrete_gate_support
python -B -X utf8 -m coverage run --branch --data-file=.coverage.filt --include=signallab_pc/filter_profiles.py -m unittest test_filter_profiles
```

Pasaron 32 pruebas de recurrencias y 12 de filtros.

## Gráficos y cursores

Se ejercitaron **80 ramas adicionales** que figuraban pendientes en la medición de Windows de `5f0b404`. Con este lote se identificaron 208 recorridos del inventario de RC1 en las pruebas dirigidas. Los porcentajes se calcularán sobre el inventario del nuevo candidato.

| Componente | Ramas pendientes en RC1 | Ejercitadas | Comprobación |
| --- | ---: | ---: | --- |
| `probe_data.py` | 45 | 35 | Lecturas en escala logarítmica, puntos coincidentes, polos, ceros, carta de Smith y proyecciones 3D. |
| `plot_probe.py` | 44 | 12 | Navegación desde Valores, cambio de curva, fijación de A y B y recuperación tras cambiar de resultado. |
| `signal_plot.py` | 27 | 20 | Retención de orden cero, muestras densas, índices mayores que 2⁵³ y superposición de espectros. |
| `plot_inspection.py` | 11 | 4 | Extremos entre discontinuidades, retardos y límites de lectura. |
| `grid_probe.py` | 8 | 6 | Lectura de celdas y rechazo de mallas sin correspondencia rectangular. |
| `visible_curve.py` | 4 | 3 | Validación de la rejilla antes de incorporar la curva a la figura. |

La carta de Smith distingue las terminaciones ideales. En Γ = 1 informa Z infinita y en Γ = −1 informa admitancia infinita. El cursor reserva el marcador de Valores para las series que admiten navegación desde la tabla, aunque se vincule después del primer dibujo. Las flechas siguen el sentido visible del eje incluso cuando las muestras están almacenadas en orden descendente.

Pasaron 115 pruebas de gráficos y controles de escritorio con Qt offscreen y tres comprobaciones de RF. Las pruebas de representación incluyeron el rótulo «Coordenadas del plano» en una línea y el selector común «Representación».

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.cursor5 --include=signallab_pc/plot_inspection.py,signallab_pc/visible_curve.py,signallab_pc/grid_probe.py,signallab_pc/probe_data.py,signallab_pc/signal_plot.py,signallab_pc/plot_probe.py -m unittest test_plot_inspection.Samples test_plot_inspection.Interaction test_dense_stems test_measurement_views test_curve_reading test_figure_representations
python -B -X utf8 -m unittest test_rf_workbench.RFWorkbenchTests.test_matching_chart_contains_smith_grid_and_reflection_marker test_rf_line_matching.RFLineTests.test_smith_curves_keep_constant_component_and_physical_point test_rf_line_matching.RFLineTests.test_open_short_and_standing_wave_nodes
```

## Métodos numéricos

Se compararon las 49 pruebas existentes en `14f5626` con el conjunto ampliado de 68 pruebas sobre el mismo código de producción. Las primeras ejercitaron 32 ramas pendientes en RC1 y las nuevas aportaron otras 56. El recuento acumulado de recorridos identificados en Windows asciende a 296.

| Componente | Pendientes en RC1 | Ejercitadas |
| --- | ---: | ---: |
| `numerical_application.py` | 44 | 41 |
| `numerical_calculus.py` | 9 | 9 |
| `numerical_optimization.py` | 9 | 6 |
| `numerical_pde.py` | 6 | 5 |
| `numerical_interpolation.py` | 9 | 7 |
| `numerical_roots.py` | 6 | 6 |
| `numeric_formula.py` | 8 | 8 |
| `numerical_linear.py` | 6 | 6 |

En el intervalo [10¹⁶, 10¹⁶ + 2] la cuadratura adaptativa y Gauss devolvían cero con error estimado cero para el integrando (x − 10¹⁶)². Los nodos interiores se redondeaban a un extremo. Ambos métodos ahora detectan el problema y sugieren cambiar el origen. En la variable u = x − 10¹⁶ se verificó el resultado 8/3. La derivación direccional también comprueba cada coordenada desplazada antes de evaluar la función.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.numtest3 --include=signallab_pc/numerical_application.py,signallab_pc/numerical_calculus.py,signallab_pc/numerical_optimization.py,signallab_pc/numerical_pde.py,signallab_pc/numerical_interpolation.py,signallab_pc/numerical_roots.py,signallab_pc/numeric_formula.py,signallab_pc/numerical_linear.py -m unittest test_numerical_calculus test_numerical_optimization test_numerical_pde test_numerical_roots test_numerical_interpolation test_numerical_linear test_numerical_workflow.NumericalWorkflowTests
```

## Informes y transferencia entre herramientas

En Windows pasaron 22 pruebas dirigidas. Se identificaron 60 recorridos adicionales del inventario de RC1. El acumulado de los lotes de diagnóstico asciende a 356. El recuento conserva el criterio de comparar los extremos de cada arco por su texto.

| Componente | Pendientes en RC1 | Ejercitadas |
| --- | ---: | ---: |
| `result_summary.py` | 43 | 34 |
| `result_expressions.py` | 29 | 26 |

El informe de ajuste recupera la unidad desde los datos del registro de entrada y admite el campo de los proyectos anteriores. El CAS comprueba el dominio de la transferencia antes de habilitar el análisis como H(s) o H(z). Se verificaron la referencia de fase, la síntesis de series, la asignación de los retardos k y τ, la procedencia al cargar fórmulas en el escritorio y la distinción entre espectros ordinarios y distribuciones. Los barridos con tres réplicas reportaron el intervalo de EVM y omitieron el intervalo de BER cuando todas las réplicas coincidían.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.rrep6 --include=signallab_pc/result_summary.py,signallab_pc/result_expressions.py -m unittest test_result_reporting test_project_campaign.ProjectCampaignTests.test_resume_from_legacy_monte_carlo_and_keep_the_native_files_intact test_project_campaign.ProjectCampaignTests.test_communications_resume_adopts_existing_archive_and_matches_uninterrupted test_sigmf_storage.SigmfTests.test_atomic_archive_restart_and_roundtrip_reference test_workbench_variant_inputs.VariantInputContracts.test_reuse_menu_routes_formula_and_rejects_unavailable_spectra test_workbench_variant_inputs.VariantInputContracts.test_frequency_and_correlation_handoffs_keep_the_correct_variable test_project_statistics_workflow.ProjectStatisticsWorkflowTests.test_stationary_filter_psd_and_conditional_uncertainties_against_independent_oracles test_fixed_filter.FixedFilterTests.test_negative_pole_produces_exact_period_two_with_zero_input test_project_campaign.ProjectCampaignTests.test_repeated_sweep_reports_confidence_only_for_replicated_points test_parameter_support.ParameterSupport.test_worksheet_reuses_closed_branch_only_in_its_own_annulus test_cas_worksheet.CasWorksheetTests.test_bilateral_z_preserves_both_roc_edges_and_the_inverse_after_reimport test_cas_worksheet.CasWorksheetTests.test_temporal_export_respects_open_discrete_and_restricted_continuous_domains
```

## Navegación y datos de entrada

Pasaron 15 pruebas en Windows con Qt offscreen. Se ejercitaron 91 ramas adicionales de RC1. El acumulado asciende a 447 recorridos distintos en los lotes locales.

| Componente | Pendientes en RC1 | Ejercitadas |
| --- | ---: | ---: |
| `workbench.py` | 74 | 31 |
| `toolbox.py` | 111 | 21 |
| `channel_manager.py` | 33 | 19 |
| `desktop_keys.py` | 10 | 9 |
| `tool_browser.py` | 9 | 8 |
| `tool_search.py` | 5 | 3 |

Al seleccionar una sección del explorador, el cambio de área reconstruía el árbol. El manejador intentaba expandir un elemento que Qt ya había eliminado. Ahora el cambio de área termina tras la reconstrucción. Se comprobaron la navegación entre documentos, la persistencia de los borradores, la búsqueda por parámetro, los atajos, la procedencia de las fórmulas y la exportación de canales. Los archivos recuperados conservan las muestras y el paso del eje.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.wnav6 --include=signallab_pc/workbench.py,signallab_pc/toolbox.py,signallab_pc/ui.py,signallab_pc/tool_search.py,signallab_pc/tool_browser.py,signallab_pc/channel_manager.py,signallab_pc/problem_document.py,signallab_pc/tool_workspace.py,signallab_pc/desktop_keys.py,signallab_pc/input_handoff.py -m unittest test_desktop_navigation test_channels.DesktopChannels.test_workspace_batch_view_and_history test_frontend_workspace.Frontend.test_task_search_accepts_keyboard_selection_and_filters_the_cas test_frontend_workspace.Frontend.test_search_distinguishes_transform_and_response_entry_points test_workbench_error_recovery.CalculationDeliveryContracts.test_hilbert_does_not_register_a_failed_input_and_preserves_its_source_after_recovery
```

## Distribuciones y soportes periódicos

Pasaron 26 pruebas en Windows. Se ejercitaron 83 ramas adicionales de RC1. El recuento acumulado de los lotes dirigidos alcanza 530. Los resultados se contrastaron con sumas geométricas, áreas de impulsos, derivadas del núcleo y valores en los bordes de los intervalos.

| Componente | Pendientes en RC1 | Ejercitadas |
| --- | ---: | ---: |
| `impulse_pairs.py` | 31 | 15 |
| `symbolic.py` | 31 | 5 |
| `periodic_generalized.py` | 22 | 9 |
| `periodic_comb_inverse.py` | 26 | 5 |
| `gated_impulse_trains.py` | 24 | 12 |
| `periodic_support.py` | 5 | 1 |
| `periodic_signals.py` | 26 | 22 |
| `z_direct_pairs.py` | 26 | 14 |

Al pasar una comparación directamente a seno, coseno o tangente, el analizador podía terminar con un error interno de SymPy. Ahora explica que la función necesita un escalar y propone usar una expresión por tramos. Se verificaron además los pesos de las derivadas de Dirac con escala negativa, la periodicidad de los trenes, la distinción entre colas divergentes y sumas pendientes y la recuperación de pulsos a partir de un peine espectral.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.dist4 --include=signallab_pc/impulse_pairs.py,signallab_pc/symbolic.py,signallab_pc/periodic_generalized.py,signallab_pc/periodic_comb_inverse.py,signallab_pc/gated_impulse_trains.py,signallab_pc/periodic_support.py,signallab_pc/periodic_signals.py,signallab_pc/z_direct_pairs.py,signallab_pc/local_limits.py -m unittest test_distribution_boundaries test_math_algebra_workflows.ContinuousDistributionContracts test_cas_worksheet.CasWorksheetTests.test_angular_fourier_round_trip_preserves_units_and_support test_cas_worksheet.CasWorksheetTests.test_fourier_periodic_reference_recovers_the_signal_and_its_edges test_z_fourier_boundary.UnitCircle.test_growth_is_not_pending_or_a_transfer_on_the_unit_circle
```

| Componente | Ramas pendientes en RC1 | Ramas ejercitadas en este lote |
| --- | ---: | ---: |
| `laplace_algebra.py` | 27 | 14 |
| `cas_transforms.py` | 28 | 16 |
| `inverse_dtft_algebra.py` | 16 | 1 |
| `z_algebra.py` | 10 | 2 |
| `z_inverse.py` | 15 | 1 |
| `cas_z.py` | 15 | 8 |
| `z_series_inverse.py` | 16 | 1 |

Los cuatro lotes aprobaron 4, 7, 11 y 5 pruebas respectivamente. [Resultados y oráculos matemáticos](TRANSFORMS.md). Para reproducirlos en la misma configuración local:

```powershell
$laplace = 'test_math_laplace_cas_coverage.RationalTimeLaplaceContracts.test_'
$sheet = 'test_math_laplace_cas_coverage.WorksheetScopeContracts.test_'
$z = 'test_math_preventive.PreventiveContracts.test_'
$cas = 'test_cas_worksheet.CasWorksheetTests.test_'
python -B -X utf8 -m coverage run --branch --data-file=.coverage.lapcas --include=signallab_pc/laplace_algebra.py,signallab_pc/cas_transforms.py -m unittest "${laplace}vertical_line_separates_algebraic_poles_with_close_real_parts" "${laplace}bilateral_rejects_invalid_axes_roc_and_nonrational_phase" "${sheet}pending_transforms_keep_the_integrand_and_support_after_reopening" "${sheet}sequence_domain_excludes_only_integer_poles_on_the_selected_support"
python -B -X utf8 -m coverage run --branch --data-file=.coverage.chirp --include=signallab_pc/inverse_dtft_algebra.py -m unittest test_algebraic_carriers
python -B -X utf8 -m coverage run --branch --data-file=.coverage.zcas --include=signallab_pc/z_algebra.py,signallab_pc/z_inverse.py,signallab_pc/cas_z.py -m unittest test_z_inverse "${z}bilateral_symbolic_geometric_tails_reject_an_empty_annulus" "${z}z_radial_intersection_for_one_sided_and_bilateral_sums" "${cas}z_inverse_respects_holes_on_either_side_of_the_annulus" "${cas}z_inverse_retains_parameter_assumptions_and_degenerate_coefficients" "${cas}z_boundary_spectrum_is_available_without_an_open_roc"
python -B -X utf8 -m coverage run --branch --data-file=.coverage.zseries --include=signallab_pc/z_series_inverse.py -m unittest "${z}reciprocal_z_fractional_offsets_survive_both_transforms" "${z}reciprocal_z_tails_round_trip_with_support" "${z}mixed_z_inverse_intersects_regions_and_sums_samples" "${z}z_continuation_does_not_invent_ordinary_step_dtft" "${z}causal_reciprocal_tail_has_conditional_dtft"
```

## Análisis de sistemas y comunicaciones

Sobre el código de producción de `a56946b` pasaron cinco pruebas dirigidas en Windows. Se ejercitaron 45 ramas pendientes de RC1 en tres archivos que conservan el código de esa versión.

| Pruebas | Ramas de RC1 ejercitadas | Comportamiento verificado |
| --- | ---: | --- |
| Análisis de sistemas y frecuencia | 32 | Nyquist y Nichols para 1/(1+s), actualización tras cambiar la ganancia, recuperación de coeficientes complejos y cancelación del reloj de un retardo discreto |
| Comunicaciones | 13 | Intervalos binomiales de BER y SER, EVM indefinida por energía nula, validación de ejes y exportación completa de un barrido bidimensional |

El inventario actual incluye 37.632 ramas en 703 archivos. Para estimar el avance se conservaron los recorridos de RC1 en archivos intactos y se cotejaron los extremos por texto en los modificados. Se agregaron los recorridos de los lotes de Windows mediante unión de pares de líneas. La proyección para Linux usa su propia base de RC1 y los mismos casos locales. Las cifras se refieren a los lotes disponibles y pueden variar cuando se ejecute el conjunto integral.

```powershell
$system = 'test_workbench_system_surfaces.SystemSurfaceContracts.test_'
$radio = 'test_communications_desktop.CommunicationsDesktopTests.test_'
python -B -X utf8 -m coverage run --branch --data-file=.coverage.sys1 --include=signallab_pc/system_analysis_panel.py,signallab_pc/realization_state.py,signallab_pc/realization_graph.py,signallab_pc/frequency_analysis.py -m unittest "${system}loop_plots_share_the_response_and_invalidate_only_after_recalculation" "${system}system_picker_preserves_exact_inputs_and_complex_coefficients" "${system}simulation_cancellation_and_clock_for_a_discrete_delay"
python -B -X utf8 -m coverage run --branch --data-file=.coverage.com1 --include=signallab_pc/communications_panel.py,signallab_pc/communications_sweep.py,signallab_pc/communications_metrics.py -m unittest "${radio}quality_report_distinguishes_few_errors_from_an_undefined_evm" "${radio}sweep_validates_extra_axes_and_exports_every_combination"
```

## Cuantización de registros

En Windows pasaron tres pruebas de escritorio. Se ejercitaron 28 de las 46 ramas pendientes en `precision_panel.py` al medir RC1. La comparación de perfiles verifica los códigos de saturación y de vuelta modular sobre las mismas cuatro muestras. El barrido conserva el origen de la señal, elimina perfiles repetidos y rechaza longitudes inválidas antes de registrar cambios. La tabla conserva el punto binario y muestra el valor completo al consultar el detalle.

```powershell
$fixed = 'test_fixed_application.FixedApplicationTests.test_'
python -B -X utf8 -m coverage run --branch --data-file=.coverage.pre2 --include=signallab_pc/precision_panel.py -m unittest "${fixed}quantization_profiles_and_rejected_edits_preserve_the_record" "${fixed}coefficient_table_preserves_binary_point_and_full_tooltip" "${fixed}desktop_action_uses_same_contract_and_keeps_its_draft"
```

## Flujos, adquisición, CAS y medidas

Las 18 pruebas dirigidas pasaron en Windows sobre el código de producción de `aaa72ec`. Se identificaron **52 ramas adicionales** respecto a los lotes anteriores. Las cuatro ramas de Fourier alcanzadas al medir los ciclos ya figuraban en las pruebas de señales periódicas y se contaron una sola vez.

| Componente | Ramas adicionales | Oráculo o condición verificada |
| --- | ---: | --- |
| Constructor de flujos | 17 | Renombrar una red conserva la referencia. Una entrada incompatible o una edición cancelada conserva el borrador. |
| Procesamiento en vivo | 2 | Reconstrucción de bloques complejos con índice inicial negativo y respuesta al impulso de un FIR de tres coeficientes. |
| Registros experimentales | 10 | Correspondencia de Fs, origen y frecuencia central, límite de metadatos en bytes, rechazo de desbordes y recuperación del estado anterior. |
| CAS y transferencia | 20 | Fracciones exactas, aproximaciones, matrices y medidas, diagnóstico de referencias circulares y recuperación de la última celda válida. |
| Energía y potencia | 3 | Sumas inclusivas de ciclos parciales, energía de una banda ideal según Parseval y cancelación de tonos equivalentes en tiempo discreto. |

Para repetir las pruebas dirigidas con el entorno indicado anteriormente:

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.wb1 --include=signallab_pc/workflow_builder.py -m unittest test_workflow_builder.WorkflowBuilderTests.test_reference_rename_preserves_the_network_and_removal_invalidates_the_plan test_workflow_builder.WorkflowBuilderTests.test_filter_reuses_the_selected_input_and_never_rebinds_an_incompatible_clock test_workflow_builder.WorkflowBuilderTests.test_live_replay_reports_unbound_filter_and_recovers_without_publishing test_workflow_builder.WorkflowBuilderTests.test_cancelled_stage_selection_and_output_edits_leave_the_draft_consistent
python -B -X utf8 -m coverage run --branch --data-file=.coverage.lw1 --include=signallab_pc/live_workflow.py -m unittest test_live_workflow.LiveWorkflowTests.test_live_windows_reject_incompatible_analyses_and_recover_exact_origin test_live_workflow.LiveWorkflowTests.test_live_fir_requires_a_causal_same_length_filter_and_an_independent_resource
python -B -X utf8 -m coverage run --branch --data-file=.coverage.dsp2 --include=signallab_pc/experimental_dsp.py,signallab_pc/experimental_signal.py -m unittest test_experimental_dsp.ExperimentalDspTests.test_clocked_record_slice_keeps_origin_and_rejects_context_substitution test_experimental_dsp.ExperimentalDspTests.test_block_schema_rejects_unrepresentable_clocks_and_real_iq_mismatch test_experimental_dsp.ExperimentalDspTests.test_filter_rejects_overflow_without_poisoning_the_previous_state test_experimental_dsp.ExperimentalDspTests.test_conversion_requires_an_explicit_tail_policy_and_a_positive_record
python -B -X utf8 -m coverage run --branch --data-file=.coverage.casn2 --include=signallab_pc/cas_engine.py,signallab_pc/cas_transfer.py,signallab_pc/cas_import.py -m unittest test_cas_worksheet.CasWorksheetTests.test_invalid_commands_keep_the_sheet_usable_and_the_last_result_exact test_cas_worksheet.CasWorksheetTests.test_saved_constants_and_incompatible_sheet_versions test_cas_numerical_handoff.CasNumericalHandoffTests.test_measurements_keep_exact_and_approximate_values_distinct_on_import test_cas_numerical_handoff.CasNumericalHandoffTests.test_array_shapes_and_complex_components_survive_transfer test_cas_numerical_handoff.CasNumericalHandoffTests.test_circular_references_and_unavailable_results_do_not_enter_the_cas
python -B -X utf8 -m coverage run --branch --data-file=.coverage.eng2 --include=signallab_pc/measures_symbolic.py,signallab_pc/periodic_fourier.py -m unittest test_expression_measures.ExpressionMeasureTests.test_partial_cycles_and_gated_intervals_include_only_active_samples test_expression_measures.ExpressionMeasureTests.test_periodic_energy_keeps_nonzero_origins_and_zero_signals test_expression_measures.ExpressionMeasureTests.test_bilateral_energy_of_ideal_bands_and_colliding_harmonics
```

## Diagramas, redes y modelos temporales

El cambio de pestaña dejaba pendiente un ajuste automático. Si el usuario elegía un zoom manual antes de que se procesara ese ajuste, la vista cambiaba de escala al recibir el siguiente evento. El editor cancela el ajuste pendiente cuando se modifica el zoom con los botones o con la rueda. La prueba reproduce esa secuencia y verifica que el diagrama mantiene su función de transferencia.

En Windows pasaron 13 pruebas del editor y sus conexiones, cuatro de redes RF y seis de modelos temporales. Se contrastaron el lazo con realimentación negativa, la restauración de la ganancia exacta, el intercambio Touchstone con impedancia de 75 Ω, la tensión estacionaria sobre una línea sin pérdidas y la varianza de las innovaciones calculada sobre el tramo de entrenamiento.

## Medición de los cálculos en hilos de Qt

Con CTracer, una solicitud de análisis de sistemas ejecutada directamente produjo 119 arcos en `symbolic.py`. La misma solicitud ejecutada por el trabajador real de Qt devolvió la misma ganancia y produjo cero arcos registrados en ese archivo. El grupo de hilos de Qt crea sus hilos fuera de `threading.Thread`, que instala el trazador de Python al iniciarse.

El ejecutor de la línea base instala el trazador activo en cada hilo de Qt que carece de uno. El cambio se limita al proceso de pruebas. Se conservan los archivos medidos, las ramas posibles y los criterios de aceptación. El control previo contrasta tanto la ganancia de 2 como el rechazo de un dominio desconocido en ejecución directa y a través de Qt. Los dos recorridos deben coincidir en ambas modalidades. Los datos de calibración se mantienen en memoria y se descartan antes de medir la suite.

En Windows se verificaron los dos recorridos con CTracer y pasaron las tres pruebas de integridad de la línea base. El primer lote de 15 pruebas de escritorio con el trazador activo comprobó resultados, validación de entradas y recuperación. La medición integral en Windows y Linux determinará el efecto global.

En un segundo lote la prueba de DTFT completó las verificaciones de las muestras y del eje, pero falló al retirar el directorio temporal. El cierre podía aplazarse por un guardado de recuperación en curso. La preparación de las pruebas ahora espera la finalización de ese guardado y comprueba que se haya liberado el bloqueo antes de eliminar la ventana. Se repitió la prueba con los métodos algebraico y numérico y se verificó la transferencia al CAS de la DFT, la transformada Z y la correlación.

```powershell
$env:COVERAGE_CORE = 'ctrace'
python -B -X utf8 tools/check_branch_tracing.py
python -B -X utf8 -m unittest test_baseline_integrity
python -B -X utf8 -m unittest test_workbench_diagram_exchange test_realization.RealizationGraphTests test_arma_desktop
```

## Potencia de señales con envolvente creciente

La densidad de energía de √(1+t²) cos(t) contiene una componente de frecuencia cero proporcional a 1+t². El motor abandonaba el análisis cuando encontraba un coeficiente racional de grado positivo. La integración genérica podía devolver una energía indefinida aunque la energía y el promedio cuadrático divergen.

El cálculo ahora agrupa las frecuencias equivalentes y compara los grados en cada semieje. Si el término de frecuencia cero de grado d tiene coeficiente dominante positivo y los armónicos restantes tienen grado menor o igual, su integral o suma crece como R^(d+1). Los términos de frecuencia no nula crecen a lo sumo como R^d. Dividir por la duración de la ventana conserva la divergencia para d positivo. En discreto se eliminan primero las cancelaciones entre frecuencias separadas por un múltiplo de 2π.

Pasaron 12 pruebas de energía y potencia en Windows. Se comprobaron también los casos con potencia finita, los pares seno y coseno con energía finita y la suma bilateral de una secuencia con una cota explícita del resto. Los lotes de navegación, correlación, cuadratura y bandas de Fourier verificaron la conservación de los borradores, la fase y el soporte de los impulsos, los cortes de integración y la distinción entre una vista parcial y una definición periódica.

```powershell
$env:COVERAGE_CORE = 'ctrace'
python -B -X utf8 -m coverage run --branch --data-file=.coverage.growth2 --include=signallab_pc/oscillatory_measures.py,signallab_pc/harmonic_measures.py,signallab_pc/measures_symbolic.py -m unittest test_growth_measures test_expression_measures.ExpressionMeasureTests.test_oscillatory_envelopes_have_exact_zero_power test_expression_measures.ExpressionMeasureTests.test_global_energy_and_power_with_mixed_tails test_expression_measures.ExpressionMeasureTests.test_harmonic_power_without_requiring_a_period test_expression_measures.ExpressionMeasureTests.test_cosine_power_preserves_phase_at_exact_discrete_aliases test_expression_measures.ExpressionMeasureTests.test_zero_and_unbounded_power test_expression_measures.ExpressionMeasureTests.test_bilateral_energy_of_ideal_bands_and_colliding_harmonics
python -B -X utf8 -m coverage run --branch --data-file=.coverage.corr1 --include=signallab_pc/continuous_algebra.py -m unittest test_correlation_variants.CorrelationVariantsTests.test_algebraic_preview_tracks_one_sided_support_and_impulse_weights test_correlation_variants.CorrelationVariantsTests.test_periodic_nonharmonic_signals_use_the_actual_integral test_correlation_variants.CorrelationVariantsTests.test_periodic_algebraic_correlations_use_only_matching_harmonics
python -B -X utf8 -m coverage run --branch --data-file=.coverage.q1 --include=signallab_pc/numeric_integration.py -m unittest test_numeric_signal_measures.NumericSignalMeasures.test_quadrature_respects_symbolic_boundaries_and_refuses_invalid_integrands test_numeric_signal_measures.NumericSignalMeasures.test_local_time_preserves_short_spans_at_large_exact_origins
python -B -X utf8 -m coverage run --branch --data-file=.coverage.bandn1 --include=signallab_pc/fourier_bands.py -m unittest test_fourier_gain_bands.FourierGainBands.test_frequency_definition_distinguishes_a_partial_view_from_a_periodic_system test_fourier_gain_bands.FourierGainBands.test_modular_bands_reject_unsupported_coordinates_without_inventing_energy
python -B -X utf8 -m coverage run --branch --data-file=.coverage.search1 --include=signallab_pc/theory_panel.py,signallab_pc/command_palette.py -m unittest test_workbench_navigation.WorkbenchNavigationContracts.test_command_palette_dispatches_actions_and_preserves_open_drafts test_workbench_navigation.WorkbenchNavigationContracts.test_section_catalog_updates_across_compact_and_wide_layouts
```

## Intercambio de muestras y relojes

En Windows pasaron 12 pruebas sobre `ad32a5c`. Se ejercitaron 59 ramas pendientes de RC1 en los lectores y escritores de señales. El lote cubre 24 en almacenamiento, 16 en la selección de canales MATLAB, 15 en archivos de muestras y 4 en tablas.

La prueba MATLAB contrasta las muestras y el inicio temporal de un canal recortado. Rechaza la selección de un reloj incompatible y comprueba que volver a inspeccionar un archivo reemplazado recupera su nueva frecuencia. En WAV se valida la cabecera extensible y se rechazan bloques duplicados o incompletos. En CSV se verifica que una cabecera contradictoria impida la importación y que un desborde del eje durante la exportación conserve los bytes anteriores.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.file4 --include=signallab_pc/matlab_channels.py,signallab_pc/sample_file.py,signallab_pc/storage.py,signallab_pc/table_channels.py -m unittest test_matlab_channels.MatlabChannels.test_discrete_clock_proposal_rejects_ambiguous_axes_and_inconsistent_rates test_matlab_channels.MatlabChannels.test_mat_import_rejects_invalid_selection_and_stale_clock_then_reopens test_sample_file.SampleFiles.test_extensible_wav_respects_valid_bits_and_rejects_ambiguous_chunks test_sample_file.SampleFiles.test_numpy_selection_validates_time_units_and_channels_before_import test_csv_definitions test_math_numpy_exchange.NumpyExchangeTests.test_incompatible_shapes_and_numeric_precision_are_reported
```

## Fourier periódico, escalas verticales y escritorio de compatibilidad

En Windows, sobre la base `8d3478f1` con las correcciones de este lote, pasaron 65 pruebas con CTracer. Se observaron **167 de las 211 ramas** que el inventario de `74e32da9` marcaba como pendientes en estos tres archivos. Se cotejaron los dos extremos de cada arco con las líneas conservadas al comparar las fuentes. Los destinos negativos se compararon por la línea de definición de la función. La cifra incluye recorridos de pruebas preexistentes y sirve para priorizar la siguiente medición. La cobertura global requiere la matriz completa.

| Archivo | Pendientes del inventario recorridas | Ramas del archivo actual recorridas |
| --- | ---: | ---: |
| `periodic_fourier.py` | 36 de 57 | 125 de 150 |
| `vertical_ranges.py` | 42 de 43 | 43 de 44 |
| `ui.py` | 89 de 111 | 157 de 196 |

El polinomio `(t-1)*(t-2)*(t-3)` repetido cada cuatro unidades se anula en los tres puntos de sondeo. La comprobación de coeficientes permite reconocer la cola no nula cuando el método de Abel no resuelve la señal completa. Las pruebas también verifican el valor medio en los saltos, la resonancia y la integral de una rampa en frecuencia cero.

En gráficos se comprobaron cambios de referencia en dB, escalas de potencia, reconstrucción de paneles y conservación del zoom. En el escritorio se usaron elementos reales del árbol de compatibilidad de Qt, operaciones en segundo plano y archivos temporales JSON y CSV.

Con las variables de entorno de [diagnóstico local](#diagnóstico-local-para-rc2), ejecutá desde la raíz:

```powershell
python -B -X utf8 -m coverage run --branch --data-file=work/.coverage.rc2local --include=signallab_pc/vertical_ranges.py,signallab_pc/periodic_fourier.py,signallab_pc/ui.py -m unittest test_vertical_ranges test_periodic_support_edges test_figure_representations test_ui test_symbolic_fourier
python -m coverage json --data-file=work/.coverage.rc2local -o work/rc2-local.json
```

## Generación de señales y ejecución desde consola

Sobre `d985e14`, las 11 pruebas dirigidas de Windows ejercitaron 21 ramas pendientes de RC1 en el evaluador de señales y otras 20 en la consola de proyectos. Se verificaron los límites de índices, el soporte de las señales con escalones y la repetición de muestras complejas. Una división externa por cero sigue siendo indefinida aunque su numerador sea cero.

La consola debe conservar los archivos de entrada y los resultados anteriores ante una solicitud inválida. La DFT de un flujo con origen −1 se contrastó con la suma directa para k = −1, 0 y 1. El sistema matricial procedente del CAS conserva ambos operandos como dependencias y devuelve la solución [2, 1]ᵀ.

El inventario local en esta revisión tiene 37.644 ramas. El 90 % requiere 33.880. Al combinar los recorridos de los lotes locales con los de RC1 que conservan sus extremos, la estimación de Windows es de 32.733 ramas cubiertas. El informe definitivo usa la medición completa del candidato por plataforma.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.apis3 --include=signallab_pc/engine.py,signallab_pc/project_cli.py -m unittest test_first_flow test_project_catalog.ProjectCatalogTests.test_cli_invalid_requests_preserve_sources_and_previous_exports test_project_catalog.ProjectCatalogTests.test_cli_workflow_requires_bindings_and_preserves_the_discrete_origin test_cas_numerical_handoff.CasNumericalHandoffTests.test_cli_matrix_request_checks_schema_and_reuses_both_saved_operands
```

En Windows, las cuatro pruebas de transformadas y CAS sumaron 31 ramas de RC1. El cálculo de la inversa conserva cada valor y su coordenada cuando el intervalo es irregular. Solo se genera una señal con reloj uniforme cuando corresponde. El intercambio con el CAS conserva los límites abiertos y rechaza dominios que no puede representar. Se comprobó el paso por JSON de matrices grandes y la independencia de los resultados respecto de la caché.

El inventario de 37.644 ramas deja 1.116 adicionales para RC2 según la proyección local.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.tform1 --include=signallab_pc/transform_numeric_application.py,signallab_pc/transform_numeric.py,signallab_pc/cas_numerical.py,signallab_pc/transfer_plane.py,signallab_pc/cas_import.py -m unittest test_transform_numeric.NumericalTransformTests.test_requests_validate_plane_coordinates_and_inverse_limits test_transform_numeric.NumericalTransformTests.test_irregular_coordinates_keep_verified_values_without_inventing_a_clock test_cas_numerical_handoff.CasNumericalHandoffTests.test_cas_domain_rejects_unrepresentable_constraints_and_retains_real_intervals test_cas_numerical_handoff.CasNumericalHandoffTests.test_large_cas_operands_and_notes_bypass_the_small_conversion_cache
```

Los ensayos de Flujos y SoapySDR añadieron 38 ramas netas de RC1. Las 19 pruebas del primer lote y las 59 del segundo pasaron en Windows. Se probaron el reencuentro de dos ramas después de un hueco, la coincidencia física de los relojes, el filtrado de referencia, la normalización de silencio y la detención de ráfagas mediante un dispositivo simulado.

Un registro podía indicar voltios y conservar una unidad adimensional en su contrato experimental. Al leer las muestras, el contexto interno prevalecía y permitía una transmisión con unidades contradictorias. Ahora la creación del bloque exige coherencia antes de iniciar la transmisión. El inventario pasó a 37.646 ramas. La proyección local deja 1.078 para el 90 %.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.sdrn2 --include=signallab_pc/sdr_soapy.py,signallab_pc/sdr_device.py,signallab_pc/experimental_signal.py,signallab_pc/sdr_virtual.py,signallab_pc/experimental_generation.py,signallab_pc/live_processors.py,signallab_pc/live_workflow.py,signallab_pc/sdr_transmission.py -m unittest test_sdr_adapters.SoapySdrTests.test_soapy_input_discovery_and_failed_setup_leave_no_active_stream test_sdr_adapters.SoapySdrTests.test_tx_bounds_and_cancelled_preparation_do_not_start_transmission test_sdr_adapters.SoapySdrTests.test_tx_invalid_driver_acknowledgements_and_deadlines_close_the_stream test_sdr_adapters.SoapySdrTests.test_tx_burst_requires_explicit_request_and_closes_on_all_outcomes test_sdr_transmission test_live_compiler_boundaries
```

Las cuatro pruebas de escritorio sumaron 26 ramas sobre los lotes anteriores. El catálogo abre resultados de señales, sistemas, CAS e informes sin duplicar registros. Cerrar pestañas conserva los borradores. Cancelar un guardado mantiene la sesión abierta y, al confirmar, se recupera la función de transferencia original del archivo. Las tres pruebas de navegación y guardado reejecutadas tras ajustar la verificación del identificador de sesión también pasaron.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.tt1 --include=signallab_pc/toolbox.py,signallab_pc/results_browser.py,signallab_pc/theory_panel.py,signallab_pc/signal_editor_panel.py,signallab_pc/interconnection_panel.py,signallab_pc/result_summary.py,signallab_pc/project.py,signallab_pc/session.py,signallab_pc/ui.py,signallab_pc/library_result_view.py,signallab_pc/report_view.py,signallab_pc/transfer_input.py,signallab_pc/signal_figure.py,signallab_pc/result_reuse.py -m unittest test_toolbox.ToolboxTests.test_empty_search_and_tab_closure_preserve_inactive_drafts test_toolbox.ToolboxTests.test_result_catalog_opens_each_saved_type_and_preserves_original_data test_toolbox.ToolboxTests.test_dialog_cancellation_and_session_save_do_not_discard_unsaved_data test_toolbox.ToolboxTests.test_system_handoff_preserves_other_input_when_connection_is_cancelled
```

Se cubrieron 23 ramas adicionales en cuatro pruebas de escritorio. La distribución uniforme se contrastó con la probabilidad de medio intervalo y el segundo momento de 1/3. También se verificaron las densidades y masas conjuntas, la alternancia de una cadena de Markov y el rechazo de probabilidades complejas. En comunicaciones, se comprobó que una interferencia de banda con potencia 1/4 conserva el reloj al sumarse a la señal. Las entradas incompletas de Doppler y calibración dejan intacto el proyecto.

La medición usó el trazador de los trabajadores Qt de `tools/check_engineering_baseline.py` para contar los recorridos de cálculo. El saldo estimado tras estos dos lotes es de 1.029 ramas.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.pr2 --include=signallab_pc/random_panel.py,signallab_pc/multivariate_probability.py,signallab_pc/probability.py,signallab_pc/stochastic_processes.py,signallab_pc/random_signals.py,signallab_pc/report_view.py,signallab_pc/session_fields.py,signallab_pc/signal_notation.py,signallab_pc/toolbox.py,signallab_pc/results_browser.py,signallab_pc/responsive_tools.py,signallab_pc/workbench.py,signallab_pc/communications_panel.py,signallab_pc/communications_interference.py,signallab_pc/communications_figures.py,signallab_pc/communications_fading.py,signallab_pc/matrix_editor.py,signallab_pc/state_space_panel.py,signallab_pc/systems_panel.py,signallab_pc/signal_editor_panel.py,signallab_pc/report_panel.py,signallab_pc/workspaces.py,signallab_pc/desktop_navigation.py,signallab_pc/workflow_desktop.py,signallab_pc/results_browser.py,signallab_pc/result_journal.py,signallab_pc/validation.py -m unittest test_probability_desktop.ProbabilityWorkbenchTests.test_markov_initial_vector_and_invalid_complex_probabilities test_communications_desktop.CommunicationsDesktopTests.test_fading_rejects_incomplete_doppler_and_unavailable_diagnostics test_communications_desktop.CommunicationsDesktopTests.test_band_interference_validates_level_and_preserves_power_and_clock
```

El lote de Z y Laplace ejercitó 20 ramas adicionales. El selector conserva la ROC explícita, exige una elección si falta y descarta una exploración que terminó después de modificar la fórmula. También se comprobó la separación de la expresión y sus muestras en los menús y en el proyecto.

Otras 26 ramas se cubrieron al contrastar la respuesta FIR mediante la suma directa, las cuatro familias IIR mediante las secciones de segundo orden y los diseños analógicos mediante evaluación polinómica. Las pruebas incluyen la ventana de un retardo, la respuesta instantánea, la conservación del reloj y el agotamiento del presupuesto de búsqueda. Pasaron las siete pruebas dirigidas en Windows. La proyección actual suma 32.899 de 37.646 ramas. El mínimo de 33.882 deja 983 pendientes por plataforma.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.am1 --include=signallab_pc/amplitude_design.py,signallab_pc/temporal_analysis.py,signallab_pc/transfer_plane.py,signallab_pc/filters.py,signallab_pc/system_clock.py,signallab_pc/analog_design.py,signallab_pc/band_extrema.py,signallab_pc/course_tools.py,signallab_pc/filter_profiles.py,signallab_pc/system_conditions.py,signallab_pc/polynomial_roots.py,signallab_pc/control.py -m unittest test_analog_scaling.AnalogScaling.test_temporal_inputs_require_compatible_support_and_respect_physical_clock test_analog_scaling.AnalogScaling.test_pole_memory_and_step_time_of_an_instantaneous_gain test_interactive_analysis.InteractiveMath.test_filter_design_uses_the_correct_bands_and_meets_independent_response_bounds test_interactive_analysis.InteractiveMath.test_fir_search_reports_its_limit_and_rejects_ambiguous_lengths
```

Se verificaron nueve casos de energía, inversa de Fourier, medidas por bandas y STFT. Los ensayos distinguen los polos sobre la grilla de los que caen entre muestras, comprueban la energía de una densidad oscilatoria mediante su integral exacta y rechazan discontinuidades sobre líneas espectrales. La energía de una ventana se contrastó con la suma de los cuadrados de sus muestras. También se verificaron los relojes relativos, los límites de las bandas y la localización de resonancias digitales.

Las mediciones locales agregaron 50 ramas sobre el lote anterior. El inventario conserva 37.646 ramas y la proyección alcanza 32.949. Faltan 933 para RC2.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.sm1 --include=signallab_pc/spectral_measurements.py,signallab_pc/frequency_measurements.py,signallab_pc/stft_tools.py,signallab_pc/course_tools.py,signallab_pc/analytic_frequency.py,signallab_pc/frequency_analysis.py,signallab_pc/signal_semantics.py,signallab_pc/model.py,signallab_pc/band_extrema.py,signallab_pc/filters.py,signallab_pc/inverse_frequency_domain.py,signallab_pc/system_clock.py,signallab_pc/transfer_plane.py,signallab_pc/fourier_phase.py -m unittest test_spectral_measurements.Measures.test_spectral_inputs_require_an_appropriate_grid_and_normalization test_spectral_measurements.Measures.test_window_energy_tracks_the_spectrum_clock_and_rejects_missing_gain test_frequency_measurements.Numerical.test_frequency_queries_reject_invalid_bounds_and_undefined_references test_frequency_measurements.Numerical.test_digital_resonance_sampling_includes_each_wrapped_pole_angle
```

Se cubrieron 34 ramas en los ensayos de cuantización y canales. Las pruebas comprueban los bits exactos y la posición del punto binario, el cambio de radio al cuantizar un polo y la pérdida de una ROC cuando el polo desaparece. En canales se verificaron las unidades y grillas de las DFT, la correspondencia de los coeficientes STFT entre dos entradas continuas y la ausencia de publicaciones ante una operación inválida.

Las tres pruebas adicionales de señales continuas y cuadratura aportaron 17 ramas. Se comprobó el área compleja de los impulsos tras correlación y dilatación, la integral de una señal periódica por tramos y la precisión de un intervalo desplazado a un origen grande. La proyección en Windows y Linux es de 33.000 ramas sobre 37.646. Quedan 882 por plataforma.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.ctn1 --include=signallab_pc/continuous.py,signallab_pc/numeric_integration.py,signallab_pc/distributions.py,signallab_pc/trig_breakpoints.py,signallab_pc/periodic_signals.py,signallab_pc/signal_semantics.py,signallab_pc/model.py,signallab_pc/operations.py,signallab_pc/spectral_scaling.py,signallab_pc/fourier_bands.py -m unittest test_continuous.ContinuousTests.test_distribution_correlation_and_dilation_keep_the_impulse_areas test_continuous.ContinuousTests.test_continuous_operators_reject_unrepresentable_clocks_and_invalid_normalizations test_continuous.ContinuousTests.test_quadrature_resolves_wrapped_edges_and_rejects_unknown_parameters_and_singularities
```

Cuatro ensayos de Flujos y Resultados cubrieron 22 ramas adicionales. Renombrar la entrada en vivo conserva el dispositivo, el cable y la posición del nodo. Quitarla restablece el modo finito. Los vínculos de procedencia permiten volver al informe original y descartan enlaces inexistentes. La navegación limpia la figura anterior al cambiar a un informe y conserva las dependencias del proyecto.

Se usó la instrumentación de `trace_qt_workers` al ejecutar las pruebas. La estimación acumulada es de 33.022 ramas de 37.646, con 860 pendientes para el 90 % por plataforma.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.wb04 --include=signallab_pc/workflow_builder.py,signallab_pc/workflow_desktop.py,signallab_pc/workflow_application.py,signallab_pc/workflow_editor.py,signallab_pc/workflow_canvas.py,signallab_pc/workflow_fields.py,signallab_pc/workflow_live_source.py,signallab_pc/results_browser.py,signallab_pc/project_catalog_desktop.py,signallab_pc/workbench.py,signallab_pc/saved_signal_plot.py,signallab_pc/result_summary.py,signallab_pc/report_view.py,signallab_pc/toolbox.py,signallab_pc/project.py,signallab_pc/signal_figure.py,signallab_pc/responsive_tools.py,signallab_pc/result_reuse.py,signallab_pc/signal_notation.py,signallab_pc/session_fields.py -m unittest test_workflow_builder.WorkflowBuilderTests.test_renaming_live_input_preserves_source_binding_and_connections_until_removal test_workflow_builder.WorkflowBuilderTests.test_invalid_output_or_removed_binding_cannot_leave_a_stale_live_source test_workbench_results.WorkbenchResultContracts.test_catalog_links_restore_the_previous_report_and_discard_invalid_navigation test_workbench_results.WorkbenchResultContracts.test_empty_catalog_actions_do_not_create_records_or_change_the_active_tool
```

Los ensayos de modelos de estado y sus acciones de escritorio agregaron 36 ramas. Se verificó la selección de modelos continuos y discretos en un mismo archivo, la conservación del borrador al cancelar, la validación de la matriz D en el caso estático y la exportación de canales complejos con celdas vacías para valores indefinidos. El saldo proyectado para RC2 es de 824 ramas por plataforma.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.ss1 --include=signallab_pc/state_space_panel.py,signallab_pc/state_result_actions.py,signallab_pc/state_space.py,signallab_pc/project.py,signallab_pc/project_catalog.py,signallab_pc/workflow_desktop.py,signallab_pc/workbench.py,signallab_pc/toolbox.py,signallab_pc/session_fields.py,signallab_pc/matrix_editor.py,signallab_pc/result_toolbar.py,signallab_pc/responsive_tools.py,signallab_pc/results_browser.py,signallab_pc/result_summary.py,signallab_pc/report_view.py,signallab_pc/signal_notation.py -m unittest test_workbench_variant_inputs.VariantInputContracts.test_saved_state_models_offer_only_compatible_destinations_and_round_trip_json test_workbench_variant_inputs.VariantInputContracts.test_static_model_validation_and_channel_export_keep_complex_values_and_missing_cells
```

Dos pruebas del editor de sistemas cubrieron 20 ramas adicionales. El CSV contiene las nueve evaluaciones complejas de la respuesta de referencia y la reapertura del sistema invalida la curva anterior. Cambiar la ganancia conserva las secciones y la ROC. Al cambiar el polo, el editor descarta la ROC previa y conserva el reloj. Se contrastó la fase de 2/(z−0,75), que incluye un retardo de una muestra. Quedan 804 ramas estimadas para RC2.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.sym1 --include=signallab_pc/systems_panel.py,signallab_pc/course_tools_panel.py,signallab_pc/frequency_analysis.py,signallab_pc/amplitude_design.py,signallab_pc/filters.py,signallab_pc/transfer_input.py,signallab_pc/transfer_plane.py,signallab_pc/result_summary.py,signallab_pc/report_view.py,signallab_pc/signal_notation.py,signallab_pc/phase_summary.py,signallab_pc/system_clock.py,signallab_pc/frequency_figure.py,signallab_pc/signal_figure.py,signallab_pc/system_analysis_panel.py -m unittest test_interactive_analysis.InteractiveUi.test_filter_editor_rejects_bad_cutoffs_and_exports_the_evaluated_response test_interactive_analysis.InteractiveUi.test_pole_editor_preserves_sections_on_gain_change_and_drops_stale_roc_on_pole_change
```

Las siete pruebas dirigidas de Windows sumaron 78 ramas. Se comprobaron la inversa Z por contorno, la rama de frecuencia del muestreo, las transiciones de los filtros y los intervalos admisibles de muestreo pasabanda. En ecuaciones en diferencias se verificó la sustitución de los resultados algebraicos por las muestras numéricas y la coherencia de los destinos de reutilización. En multitasa se revisaron los límites del editor y la relación entre relojes. Los informes conservaron las notas de continuidad y las matrices al exportar. El cambio de ancho de la ventana apiló las columnas y restauró sus políticas de desplazamiento al volver al ancho inicial.

La proyección es de 33.156 ramas cubiertas sobre 37.646. Quedan 726 para el 90 %.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.rv1 --include=signallab_pc/report_view.py,signallab_pc/responsive_tools.py,signallab_pc/calculation_notes.py,signallab_pc/signal_notation.py,signallab_pc/vector_math.py,signallab_pc/result_summary.py,signallab_pc/report_panel.py,signallab_pc/result_toolbar.py,signallab_pc/formula_render.py,signallab_pc/workspace.py,signallab_pc/tool_workspace.py,signallab_pc/active_stack.py,signallab_pc/wrapping_row.py -m unittest test_frontend_workspace.Frontend.test_formula_and_matrix_exports_restore_their_own_assets_and_notes test_frontend_workspace.Frontend.test_narrow_scroll_area_stacks_nested_actions_and_restores_previous_policies
```

Se añadieron 27 ramas de CAS y notación. Los seis ensayos comprobaron la separación de raíces cercanas y el aviso cuando la precisión de presentación no alcanza, la resolución numérica con restricciones, la conservación de los extremos abiertos de secuencias y la referencia al resultado original en la descomposición en fracciones parciales. Un envío incompatible conserva el proyecto y la herramienta activa. Quedan 699 ramas estimadas por plataforma.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.cs3 --include=signallab_pc/cas_panel.py,signallab_pc/cas_transfer.py,signallab_pc/cas_system_context.py,signallab_pc/cas_commands.py,signallab_pc/cas_worksheet.py,signallab_pc/cas_result_status.py,signallab_pc/cas_import.py,signallab_pc/result_expressions.py,signallab_pc/report_view.py,signallab_pc/result_summary.py,signallab_pc/signal_notation.py,signallab_pc/cas_numerical.py,signallab_pc/cas_domains.py,signallab_pc/cas_engine.py,signallab_pc/workbench.py,signallab_pc/result_journal.py,signallab_pc/toolbox.py,signallab_pc/responsive_tools.py,signallab_pc/result_reuse.py,signallab_pc/results_browser.py,signallab_pc/session_fields.py -m unittest test_workbench_cas_controls.WorksheetControlContracts.test_cas_history_and_partial_fractions_retain_their_own_references test_workbench_cas_controls.WorksheetControlContracts.test_cas_rejects_an_unresolved_handoff_before_replacing_the_destination
```

Se comprobó el trazado de Chirp-Z en el plano complejo. La selección de puntos por abscisa creciente fallaba al invertir el sentido del contorno. La curva paramétrica ahora conserva el orden de k, incluidas las coordenadas reales repetidas. Las pruebas contrastan los puntos con el círculo de radio 2 y los valores complejos con la suma directa. En precisión finita se verificaron la comparación con coma flotante, la exportación de los coeficientes cuantizados y el descarte de una respuesta de un proyecto cerrado.

El lote agrega nueve ramas netas. El recuento local consolidado proyecta 33.192 de 37.646 ramas por plataforma (88,17 %). El 90 % exige 33.882, por lo que faltan 690. La verificación definitiva requiere la matriz del candidato.

```powershell
python -B -X utf8 -m coverage run --branch --data-file=.coverage.rf5 --include=signallab_pc/rf_panel.py,signallab_pc/rf_application.py,signallab_pc/advanced_fourier.py,signallab_pc/rf_storage.py,signallab_pc/visible_curve.py,signallab_pc/precision_panel.py,signallab_pc/fixed_quantization.py,signallab_pc/precision.py,signallab_pc/fixed_filter_controls.py,signallab_pc/result_summary.py,signallab_pc/report_view.py,signallab_pc/signal_figure.py,signallab_pc/toolbox.py,signallab_pc/workbench.py,signallab_pc/session_fields.py,signallab_pc/system_clock.py,signallab_pc/signal_notation.py,signallab_pc/signal_plot.py,signallab_pc/responsive_tools.py,signallab_pc/results_browser.py,signallab_pc/operation_provenance.py,signallab_pc/signal_semantics.py,signallab_pc/result_reuse.py,signallab_pc/validation.py -m unittest test_fixed_application.FixedApplicationTests.test_precision_output_exports_reference_and_ignores_results_from_a_closed_project test_rf_workbench.RFWorkbenchTests.test_chirp_contour_and_complex_components_match_the_same_stored_transform
```
