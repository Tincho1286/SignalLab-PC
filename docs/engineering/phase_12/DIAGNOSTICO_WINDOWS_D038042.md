# Medición intermedia de Windows · d038042

En el commit `d038042b027a8b7f2ede36340aa5547a44aff274` aprobaron las 2.836 pruebas integrales sin omisiones y los 150 casos preventivos de matemática. La suite instrumentada tardó 3.290,950 s. El análisis estático y la combinación de cobertura terminaron correctamente. El árbol permaneció limpio durante la medición. Se utilizó Windows 11 AMD64 con CPython 3.14.10, Qt 6.12.1 fuera de pantalla y un hilo de BLAS y OMP. Las semillas fueron 20261103 y 3585193625.

## Brecha para el 99 %

Se comprobaron las huellas de los tres informes, los identificadores de prueba y los denominadores contra el inventario de 701 archivos del candidato. De los 541 archivos de datos combinados, 412 registraron ejecución del proceso simbólico. Solo 14 de los 164 archivos críticos cumplen individualmente todas sus métricas aplicables.

| Alcance | Métrica | Cubiertas / total | Cobertura | Faltantes para el 99 % agregado |
| --- | --- | ---: | ---: | ---: |
| Global | Líneas | 93.819 / 101.614 | 92,33 % | 6.779 |
| Global | Ramas | 29.977 / 36.440 | 82,26 % | 6.099 |
| Global | Funciones | 9.164 / 10.238 | 89,51 % | 972 |
| Crítico | Líneas | 29.653 / 30.825 | 96,20 % | 864 |
| Crítico | Ramas | 10.549 / 11.794 | 89,44 % | 1.128 |
| Crítico | Funciones | 2.828 / 3.051 | 92,69 % | 193 |

Las brechas de ramas críticas más grandes se encuentran en la instalación Linux (96), CAS (61), cálculo simbólico (57), proyecto (38), adaptador Soapy (38), MATLAB (34) y adquisición SDR (27). En escritorio destacan el despacho de herramientas (131), la interfaz (114) y el constructor de Flujos (107). El criterio de cierre exige satisfacer también el umbral por archivo crítico y obtener evidencia comparable en Linux.

## Reproducción

Desde el commit limpio con las dependencias fijadas, usar una carpeta de salida nueva.

```text
python -B -X utf8 tools/check_engineering_baseline.py --output ../phase12-baseline-d038042 --measure-functions --keep-going
```

| Informe | SHA-256 |
| --- | --- |
| integral-checks.json | `afb24229531c46d231d1af31c20cdc5cc433ccd0061e1d2eb58bacb99030aa64` |
| coverage.json | `3f85e12f7d97e22880435efb04c1cbd11f80962c4231acb6fa22a72310497ab7` |
| function-coverage.json | `94b1440e660620d3d6da2192135dd7f93771459a35515ac06045e3868f228655` |

## Alcance temporal

Los cambios posteriores en exportación, reloj de observación, edición de Flujos y recuperación ante fallos de ejecución quedan fuera de esta medición. También quedan fuera el ajuste de los cursores de `66a5888`, el [diagnóstico de paquetes](DIAGNOSTIC_CONTRACT.md) de `07eee8f` y las [restricciones de reproducción de registros irregulares](STREAMING.md) de `7bc8428`. Sus pruebas dirigidas se registran por separado. La calificación final sigue pendiente.
