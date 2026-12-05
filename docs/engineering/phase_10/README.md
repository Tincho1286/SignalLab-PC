# Fase 10 · SDR e ingeniería experimental

Objetivo: **SignalLab Engineering 2.8.0 Preview**. La fase conecta los modelos científicos, la simulación, la generación, el procesamiento, la adquisición y la comparación de registros. La aplicación debe iniciar y mantener todas las herramientas analíticas sin hardware ni controladores externos.

- [Auditoría y línea base](AUDIT_AND_BASELINE.md)
- [Arquitectura, contratos y recursos](EXPERIMENTAL_CONTRACTS.md)
- [Generación, edición, mediciones y CLI](GENERATION_AND_MEASUREMENTS.md)
- [STFT, wavelets y reconstrucción](TIME_FREQUENCY.md)
- [NCO, conversión digital y análisis incremental](STREAMING_DSP.md)
- [Adaptadores SDR, configuración y dispositivos](SDR_ADAPTERS.md)
- [Recepción SDR, visor y captura](SDR_ACQUISITION.md)
- [Instrumentación, transportes VISA y captura SCPI](INSTRUMENTATION.md)
- [Generación en el escritorio y constructor de flujos](EXPERIMENTAL_WORKFLOWS.md)
- [Consolidación de Flujos, interfaz y Biblioteca](USABILITY_CONSOLIDATION.md)
- [Comparación modelo–experimento](MODEL_EXPERIMENT.md)
- [Grabación incremental y formatos SigMF e I/Q](SIGMF_STORAGE.md)
- [Requisitos y plan de calificación](PLAN_AND_VALIDATION.md)
- [Demostradores científicos y archivos reproducibles](DEMONSTRATORS.md)
- [Perfiles operativos, medición y límites](PERFORMANCE.md)
- [Seguridad operacional y robustez de transportes](SECURITY_AND_ROBUSTNESS.md)
- [Matriz de compatibilidad y procedimiento PlutoSDR](DEVICE_QUALIFICATION.md)
- [Quality Gate, evidencia requerida y distribución](QUALITY_GATE.md)
- [Guía de aceptación funcional del propietario](OWNER_ACCEPTANCE.md)

La 2.8.0 Preview se publicó desde `develop` tras aprobar la calificación acumulativa. [Informe del candidato](QUALIFICATION_2.8.0.md) `main` y la LTS 2.0.0 se conservan sin cambios. Las pruebas físicas se registrarán separadamente, sin extrapolar las simulaciones a equipos reales. El cierre y la incorporación a `main` requieren la revisión posterior del propietario.
