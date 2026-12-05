# Inventario de motores científicos y componentes críticos

Línea base `10fe3f218de2cdf183a4cc282ebd54aed403a981`. El producto de 2.3.1 se construyó desde `1311df1`. Entre ese candidato y el cierre solo hay documentación. El inventario agrupa cálculo y contratos por responsabilidad, con los archivos de implementación en `signallab_pc`. Un panel o un adaptador CLI puede conectar varios motores. [Inventario por herramienta](TOOL_INVENTORY.md) · [Arquitectura observada](ARCHITECTURE_AS_IS.md) · [Evidencia del candidato](phase_05/CORRECTIVE_PREVIEW_2_3_1.md)

## Plataforma integrada de 2.7.0 Preview

| Frontera | Módulos | Recorridos calificados |
| --- | --- | --- |
| Definición, ejecución y comparación | `workflow_application`, `embedded_workflow`, `link_workflow`, `state_workflow`, `statistics_workflow`, `comparison_application`, `comparison_core` | Etapas con entradas, parámetros, reloj y oráculos independientes para filtrado, enlaces, control, DSP y estadística. |
| Intercambio CAS y métodos numéricos | `cas_numerical` y sus servicios de cálculo | Funciones reales bajo hipótesis y matrices de constantes, con regreso al CAS y procedencia de la aproximación. |
| Proyecto, informes y recuperación | `project`, `project_catalog`, `project_campaign`, `project_reporting`, `project_archive`, `campaign_files` | Organización, informes HTML y JSON, reapertura SLPROJ y reanudación desde corridas verificadas. |

El expediente vincula las fronteras con las herramientas, contratos, demostradores y resultados de cobertura. [Contratos](phase_09/SCIENTIFIC_CONTRACTS.md) · [Calificación](phase_09/QUALIFICATION.md)

## Ampliación de 2.6.0 Preview

El candidato `16a92bd` reutiliza `Signal`, `Transfer`, `StateModel`, `Project` y `ExecutionContext`. Las fronteras de aplicación entregan resultados reutilizables al Workbench y a la CLI en las operaciones compartidas. La suite verifica esas fronteras con el motor importado sin Qt. [Trazabilidad](phase_08/TRACEABILITY.md) · [Calificación](phase_08/QUALIFICATION.md)

En Fase 09, `workflow_application` orquesta las fronteras existentes y `project_reporting` regenera informes desde el catálogo. Los adaptadores `link_workflow`, `embedded_workflow`, `state_workflow` y `statistics_workflow` conectan sus respectivos dominios. `cas_numerical` aplica condiciones al pasar de CAS a métodos numéricos. `project_campaign` vincula definiciones y puntos de control con el proyecto. [Inventario de contratos en desarrollo](phase_09/SCIENTIFIC_CONTRACTS.md)

| Dominio nuevo o modernizado | Motor | Frontera compartida |
| --- | --- | --- |
| Simulación y relojes | `state_simulation`, `realization_state`, `multirate_simulation` | CLI `state` y `realization`, modelos y cascadas persistidos. |
| Control y frecuencia | `state_control`, `state_reduction`, `root_locus`, `loop_sensitivity`, `loop_parameter_study` | `state_application`, `state_frequency_application` y `loop_application`. |
| Álgebra lineal | `numerical_linear` | `matrix_application` y CLI `matrix`. |
| Cálculo y ecuaciones | `numerical_calculus`, `numerical_roots`, `numerical_interpolation`, `numerical_optimization` | `numerical_application` y CLI `numerical`. |
| EDO y EDP | `ode_numerical`, `numerical_pde` | `ode_application` y `numerical_application`, con CLI `ode` y `numerical`. |
| Transformadas y CAS | `transform_numeric`, `cas_engine`, `cas_worksheet` | `transform_numeric_application`, CLI `transform-numeric` y hojas CAS guardadas. |

El registro específico de componentes se conserva en el informe de calificación. Los métodos de referencia y los riesgos residuales figuran en el expediente de Fase 08. [Referencias y decisiones](phase_08/REFERENCE_ASSESSMENT.md)

## Motores y fronteras implementadas

| Dominio | Motores y contratos vigentes | Interfaz y reutilización comprobable |
| --- | --- | --- |
| Muestras, fórmulas y soporte | `model`, `engine`, `continuous`, `continuous_expression`, `expression_definition`, `expression_dialects`, `expression_structure`, `scalar_expression`, `distributions`, `singularities`, `signal_semantics`, `uniform_axis`. | `Signal` y sus definiciones son la base para muestreo, DSP, cálculo simbólico, registros estadísticos y E/S. Las fórmulas y las muestras siguen siendo representaciones con garantías distintas. |
| Señales, ejes y medidas | `operations`, `vector_math`, `signal_transformations`, `signal_combinations`, `signal_alignment`, `signal_segment`, `signal_period`, `periodic_signals`, `periodic_support`, `continuous_algebra`, `record_measurements`, `measures_symbolic`, `oscillatory_measures`, `window_signals`, `windowing`. | Cálculo de secuencias y registros, operaciones, correlación y convolución, energía, potencia y RMS. Los recorridos UI de muestras y expresiones aún usan fronteras diferentes. |
| Fourier discreta y continua | `fourier`, `dft_application`, `fourier_workflow`, `fourier_ordinary_pairs`, `dtft_pairs`, `inverse_dtft`, `inverse_dtft_algebra`, `inverse_frequency_domain`, `periodic_fourier`, `periodic_generalized`, `periodic_comb_inverse`, `gated_impulse_trains`, `harmonic_measures`. | DFT/IDFT comparten contratos por Workbench, Python y CLI. DTFT, CTFT y series usan sus rutas numéricas o simbólicas según el caso. Hay pruebas de origen, reloj, inversión y rechazo de densidades incompatibles. |
| Ventanas, espectros y bloques | `fourier_bands`, `spectral_measurements`, `spectral_scaling`, `window_spectrum`, `frequency_phase`, `fourier_phase`, `dsp_extensions`, `stft_tools`, `statistical_spectra`. | `dsp_application` conecta PSD y conserva unidades de densidad. El espectro cruzado, coherencia, PSD AR, Lomb–Scargle, multitaper y ventana DPSS reutilizan contratos donde su semántica coincide. Hilbert, STFT y convolución por bloques operan sobre registros finitos. |
| Muestreo, reconstrucción y cambio de tasa | `sampling`, `bandpass_sampling`, `resampling_tools`, `reconstruction_studies`, `input_clock`, `system_clock`. | La interfaz de aplicación comparte el resample racional y el reloj. Los estudios de aliasing y reconstrucción tienen sus propios modelos de soporte y retención. |
| Síntesis y análisis de filtros | `filters`, `course_tools`, `analog_design`, `amplitude_design`, `band_extrema`, `frequency_filter`, `analytic_frequency`, `fir_formula`, `fir_comparison`, `windowing`, `ideal_conversion`, `bilinear_mapping`, `phase_adjustment`, `phase_compensation`, `phase_reconstruction`. | `Transfer` conserva las convenciones s/z y SOS. La frontera FIR usa `dsp_application`. Bessel comparte la transferencia escalar del diseñador. Las redes S y la adaptación tienen contratos de puertos propios. |
| Precisión numérica | `precision`, `filter_arithmetic`, `coefficient_sensitivity`, `cycle_measures`. | Punto fijo, IEEE, cuantización de coeficientes y simulación de filtros con redondeo y desborde explícitos. El resultado acredita el modelo simulado. |
| Sistemas dinámicos | `control`, `frequency_analysis`, `frequency_measurements`, `rational_frequency`, `transfer_plane`, `realization`, `realization_graph`, `realization_diagram`, `realization_equations`, `temporal_analysis`, `temporal_formula`, `state_space`, `state_frequency`, `state_studies`, `state_response_studies`, `difference_equations`, `ode_equations`. | Sistemas LTI, realización, respuesta, conversiones y estados MIMO. El editor traduce su subconjunto de diagramas LTI. La simulación general con puertos tipados y varios relojes requiere otro contrato. |
| Álgebra, transformadas y CAS | `symbolic`, `laplace_algebra`, `laplace_impulse_inverse`, `impulse_pairs`, `partial_fractions`, `z_algebra`, `z_direct_pairs`, `z_inverse`, `z_series_inverse`, `z_properties`, `roc_regions`, `radial_conditions`, `cas_engine`, `cas_integrals`, `cas_domains`, `cas_assumptions`, `cas_context`, `cas_worksheet`. | El proceso simbólico usa solicitudes y resultados acotados. Las representaciones conservan condiciones, región de convergencia, casos no resueltos y singularidades. La hoja conserva su esquema de sesión. |
| Comunicaciones y recepción | `communications_data`, `communications_modulation`, `communications_pulses`, `communications_channel`, `communications_receiver`, `communications_metrics`, `communications_experiment`, `communications_sweep`, `communications_storage`. | Reloj I/Q, etiquetas y métricas tipadas para enlace PSK/QAM, expedientes y barridos. `communications_cli` y Workbench consumen servicios comunes. BER y SER acumulados comparten el conteo del informe. |
| Canales y propagación | `communications_fading`, `communications_fading_distributions`, `communications_doppler`, `communications_impairments`, `communications_interference`, `communications_pipeline`, `communications_propagation`. | Multitrayecto, fading, Doppler, fase, reloj, I/Q, interferencia y propagación analítica. La cadena de canal admite etapas y evidencias de potencia y procedencia. La cuadrícula `ZoomFFT` interna de Doppler resuelve ese diagnóstico. |
| Probabilidad y procesos | `probability`, `multivariate_probability`, `stochastic_processes`, `stochastic_noise`, `stochastic_covariance`, `random_signals`, `random_cross_correlation`, `realization_batch`. | Conserva el generador histórico y añade leyes, procesos, PSD de ruido y realización reproducible. `probability` y `stochastic` exponen operaciones sin Qt. |
| Estadística e identificación | `descriptive_statistics`, `statistical_inference`, `ar_estimation`, `random_models`, `time_series_identification`, `statistics_results`. | Descriptivos, distribuciones de referencia, ajustes y contrastes, Burg y PACF, simulación de ARMA, identificación y pronósticos ARIMA según el modelo. CLI de estadística y análisis estocástico comparte porciones explícitas. |
| Estimación, filtrado y experimentos | `optimal_estimation`, `wiener_filter`, `kalman_filter`, `adaptive_filter`, `monte_carlo`, `monte_carlo_bootstrap`, `campaign_files`. | Estimación lineal gaussiana, Wiener causal, Kalman discreto y LMS/NLMS/RLS. La campaña guarda bloques verificados y su reanudación. Bootstrap remuestrea por observación o bloque. |

## Core, ejecución y persistencia

- `dft_application`, `dsp_application` y `dsp_pipeline` contienen solicitudes/resultados DSP y sus operaciones de aplicación. `dft_cli`, `dsp_cli` y `dsp_pipeline_cli` reutilizan las mismas fronteras. Los laboratorios especializados conservan sus contratos y adaptadores. El catálogo de operaciones actuales distingue API directa, CLI y trayectorias de GUI. [Arquitectura](ARCHITECTURE_AS_IS.md#línea-base-posterior-a-fase-05)
- `execution`, `resources`, `jobs`, `native_job_limit`, `symbolic_process`, `matlab_process` y `input_files` gestionan estimación de trabajo, checkpoints, cancelación y entrada. La cuota del SO y el plazo del lector MAT corresponden a su perfil. [Riesgos vigentes](RISK_REGISTER.md#situación-posterior-a-fase-05)
- `project`, `session`, `project_archive`, `scientific_storage`, `atomic_file`, `operation_provenance`, `cli_session` y los registradores por dominio conservan identidad, huellas, metadatos, consistencia y recuperación. `session_desktop` adapta la sesión a Qt. [Almacenamiento](phase_02c/persistence/PROJECT_STORAGE_ARCHITECTURE.md)

## Altas y modernizaciones de Fase 05

La comparación con `0c9e3bc`, cierre de Fase 04, registró 25 archivos Python nuevos de aplicación. El grupo de cálculo incorpora `probability`, `multivariate_probability`, `descriptive_statistics`, `statistical_inference`, `stochastic_processes`, `stochastic_noise`, `stochastic_covariance`, `time_series_identification`, `statistical_spectra`, `optimal_estimation`, `wiener_filter`, `kalman_filter`, `adaptive_filter`, `monte_carlo` y `monte_carlo_bootstrap`. Sus contratos de entrega y ejecución agregan `statistics_results`, `realization_batch` y `campaign_files`. Las interfaces agregan `probability_cli`, `statistics_cli`, `stochastic_cli`, `estimation_panel`, `kalman_panel`, `adaptive_panel` y `monte_carlo_panel`.

Las principales modernizaciones de motores preexistentes son Burg y PACF en `ar_estimation`, análisis y simulación en `random_models`, estimadores y compatibilidad en `fourier`, `dsp_application`, `spectral_scaling` y `spectral_measurements`, evolución de generación y correlación históricas en `random_signals` y `random_cross_correlation`, y coherencia de BER/SER en `communications_metrics`. `operation_provenance`, `dsp_pipeline` y los adaptadores comparten las garantías de entrega. Los demás dominios de la tabla conservan su base reutilizable. [Registro por commit](phase_05/IMPLEMENTATION_LOG.md) · [Trazabilidad de los cambios](phase_05/TRACEABILITY_MATRIX.md)

## Registro de componentes que mide el Quality Gate de 2.3.1

La unión de los bloques de Fase 05 y de la cobertura heredada del informe contiene **53 componentes**. Cada nombre es un archivo `.py`. Incluye motores, contratos y adaptadores críticos. Los criterios de expansión exigen 90 % de líneas y 85 % de ramas de cada componente. El control nativo de `campaign_files` combina la ejecución real de ambas plataformas sobre el mismo denominador y acredita bloqueo entre procesos en cada sistema. [Datos de cobertura](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.3.1/quality-gate-05.json) · [Criterios](VALIDATION_MATRIX.md#criterios-vigentes)

| Procedencia | Componentes designados |
| --- | --- |
| Core y persistencia · 13 | `sampling`, `fourier`, `execution`, `dft_application`, `dsp_application`, `dsp_pipeline`, `scientific_storage`, `project_archive`, `cas_worksheet`, `session_desktop`, `cli_session`, `operation_provenance`, `project`. |
| Comunicaciones · 10 | `communications_data`, `communications_modulation`, `communications_pulses`, `communications_channel`, `communications_receiver`, `communications_metrics`, `communications_experiment`, `communications_storage`, `communications_sweep`, `communications_cli`. |
| Canales · 7 | `communications_fading`, `communications_fading_distributions`, `communications_doppler`, `communications_impairments`, `communications_interference`, `communications_pipeline`, `communications_propagation`. |
| Probabilidad y estadística · 7 | `probability`, `multivariate_probability`, `probability_cli`, `descriptive_statistics`, `statistics_cli`, `statistical_inference`, `statistics_results`. |
| Procesos, identificación y espectros · 9 | `stochastic_processes`, `stochastic_cli`, `realization_batch`, `stochastic_noise`, `stochastic_covariance`, `ar_estimation`, `random_models`, `time_series_identification`, `statistical_spectra`. |
| Estimación y experimentos · 7 | `optimal_estimation`, `wiener_filter`, `kalman_filter`, `adaptive_filter`, `monte_carlo`, `monte_carlo_bootstrap`, `campaign_files`. |

## Altas y modernizaciones de Fase 06

| Dominio | Módulos y contratos | Reutilización |
| --- | --- | --- |
| Redes, líneas y adaptación | `rf_network`, `rf_analysis`, `rf_line`, `rf_matching` | Matrices multipuerto y ondas de potencia. Modelos uniformes y RLGC, Smith y evaluación de adaptadores. |
| Enlace, ruido y experimentos | `rf_link`, `rf_experiments` | Propagación común, cascadas de ruido, dispositivos cúbicos y campañas de Monte Carlo recuperables. |
| Análisis espectral y filtros | `advanced_fourier`, `window_signals`, `window_spectrum`, `analog_design` | Zoom FFT y Chirp-Z preservan reloj y origen. Diseño Bessel devuelve `Transfer`. |
| Aplicación e intercambio | `rf_application`, `rf_cli`, `touchstone`, `rf_storage`, `project_archive` | Solicitudes, Python/CLI/Qt y persistencia de resultados RF con procedencia. |

El Quality Gate agrega 15 comprobaciones de componentes RF y modernizados, entre ellas una nueva medición de `project_archive`. Conserva las comprobaciones acumuladas de fases anteriores. [Cobertura por plataforma](phase_06/QUALITY_GATE_REPORT.md) · [Verificador](../../tools/check_quality_gate_06.py)

## Altas de Fase 10

Se incorporan 34 comprobaciones críticas adicionales, sin retirar los universos de Fases 02C–09. Los componentes nativos también se miden; el hardware no disponible se diferencia de la lógica verificable mediante simulación y dobles.

| Dominio | Módulos designados |
| --- | --- |
| Contratos, generación, edición y medida | `experimental_signal`, `experimental_stream`, `experimental_generation`, `experimental_measurements`, `experimental_editing`, `experimental_comparison` |
| DSP y tiempo–frecuencia | `experimental_dsp`, `experimental_stream_analysis`, `experimental_time_frequency`, `experimental_wavelets`, `wavelet_study` |
| Adquisición y almacenamiento | `sdr_device`, `sdr_virtual`, `sdr_soapy`, `sdr_isolation`, `sdr_acquisition`, `sdr_transmission`, `iq_encoding`, `sigmf_metadata`, `sigmf_storage`, `raw_iq_application` |
| Instrumentación | `instrument_application`, `instrument_scope`, `instrument_scpi`, `instrument_virtual`, `instrument_visa`, `instrument_isolation` |
| Ejecución y aplicación | `experimental_workflow`, `experimental_cli`, `driver_runtime`, `assets/driver_wire`, `assets/driver_host`, `assets/native_soapy`, `assets/native_visa` |

El inventario exige ≥90 % de líneas y ≥85 % de ramas por componente, independiente de la medición global. Los criterios de origen de dependencias y evidencia de hardware se verifican por separado. [Expediente de Fase 10](phase_10/QUALITY_GATE.md) · [Verificador](../../tools/check_quality_gate_10.py)
