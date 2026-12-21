# Cierre de controladores y evidencia de cobertura

En Windows, tres cierres consecutivos del controlador local sin hardware terminaron con código 1. El cliente enviaba la orden de cierre y terminaba el proceso apenas recibía la respuesta. El proceso todavía tenía que salir del bucle de lectura, ejecutar la limpieza final y cerrar Python. Un controlador de prueba que necesitaba 50 ms para guardar su confirmación de cierre nunca llegaba a escribirla.

El cliente ahora permite hasta un segundo de salida natural tras una confirmación de cierre o una respuesta de protocolo inválida. Si el proceso sigue activo, conserva la terminación forzada. La cancelación de una lectura y el vencimiento del plazo de recepción siguen interrumpiendo el proceso sin esa espera adicional.

En [la medición anterior](DIAGNOSTICO_WINDOWS_86B2F2B.md) se encontraron dos fragmentos incompletos. La interrupción del cierre es compatible con esa pérdida de evidencia. Los fragmentos afectados carecen de trazas para atribuirlos con certeza a un controlador concreto.

Antes de combinar los resultados, el verificador comprueba la integridad de cada base SQLite en modo de solo lectura y exige los metadatos de ramas. Un proceso sin arcos ejecutados puede haber finalizado correctamente. Si falta la medición o hay fragmentos inválidos, el informe identifica la etapa fallida y conserva los originales sin combinarlos.

## Reproducción local en Windows

Desde la raíz del proyecto, con las dependencias de ingeniería instaladas y una carpeta nueva para cada medición, ejecutar en PowerShell

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
$env:QT_QPA_PLATFORM="offscreen"
$env:COVERAGE_RCFILE="$PWD/tools/engineering.coveragerc"
$folder=(New-Item -ItemType Directory ../driver-check -ErrorAction Stop).FullName
$env:COVERAGE_FILE="$folder/.coverage"
python -B -m coverage run -m unittest test_driver_runtime test_instrument_isolation_contracts test_native_pluto
python -B -c "from pathlib import Path; from check_engineering_baseline import coverage_parts; print(coverage_parts(Path('../driver-check')))"
python -B -m unittest test_baseline_integrity test_function_coverage test_phase12_coverage_gate
```

Pasaron las 44 pruebas de controladores y aislamiento. Los 21 fragmentos resultaron legibles. Pasaron también las cinco pruebas de integridad, inventario y criterios de cobertura. Al revisar los 526 fragmentos históricos, el verificador identificó los dos incompletos. La medición global sigue pendiente.
