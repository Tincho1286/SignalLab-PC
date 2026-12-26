# Guardado de sesiones y exportación de resultados

Lote posterior a `b1b8959`. Se usaron archivos temporales y formularios Qt fuera de pantalla en Windows.

## Riesgos comprobados en el código

El diálogo de guardado comprueba el nombre escrito. Si la aplicación añade o sustituye una extensión, el archivo resultante puede ser otro. La comprobación compartida pide confirmación cuando el nuevo destino existe. Cancelar conserva el archivo previo y los cambios pendientes. Los lotes de señales mantienen su propio diálogo para resolver conflictos entre varios nombres.

La exportación individual de canales consultaba la selección después de cerrar el diálogo. Ahora conserva el canal, su nombre y la versión del catálogo que estaban activos al iniciar la exportación. Los resultados y sus dependencias se leen de la misma instantánea. El guardado completo verifica que nadie haya sustituido la sesión durante la elección del archivo.

Si se elimina una señal después de llenar la lista de recientes, el selector actualiza las opciones y mantiene la entrada anterior. Los menús de exportación y reutilización también detectan resultados eliminados.

## Comprobación

Pasaron 44 pruebas dirigidas, incluidas 13 nuevas. El control estático aprobó 703 archivos Python. Para repetir el lote desde la raíz, con tests, tools y la raíz en PYTHONPATH, QT_QPA_PLATFORM=offscreen y COVERAGE_CORE=ctrace:

```text
python -m coverage run --branch --source=signallab_pc --data-file=../phase12-export-b1b8 -m unittest test_desktop_export_paths test_result_export_contracts test_channel_exchange test_desktop_session.DesktopSessionTests.test_failed_manual_save_preserves_active_project_and_previous_file test_desktop_session.DesktopSessionTests.test_manual_save_keeps_catalog_edits_after_snapshot_pending test_desktop_session.DesktopSessionTests.test_result_export_can_include_dependencies_of_a_signal test_workbench_results.WorkbenchResultContracts.test_embedded_workflow_exports_from_the_saved_result_actions test_workbench_results.WorkbenchResultContracts.test_saved_result_uses_existing_export_action_for_scientific_report test_desktop_session.DesktopSessionTests.test_scientific_session_chooser_roundtrips_tabs_and_result test_desktop_handoff_paths test_workbench_signal_import test_workbench_results.WorkbenchResultContracts.test_finite_z_fir_window_and_sample_editor_read_the_same_source test_workbench_results.WorkbenchResultContracts.test_two_system_handoff_retains_provenance_and_returns_the_cascade
python tools/check_static.py
```

En diez módulos se cruzaron los bloques de texto idénticos con el diagnóstico Windows de `4316496`, exigiendo coincidencia de ambos extremos de cada rama. Se alcanzaron 31 líneas y 18 ramas de aquel listado. El conteo excluye líneas modificadas y no equivale a la mejora neta de cobertura global. La protección del destino cubre los archivos existentes al comprobar el nombre. No garantiza exclusión entre procesos que escriben simultáneamente.
