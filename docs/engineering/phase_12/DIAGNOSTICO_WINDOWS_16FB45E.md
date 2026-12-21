# Medición intermedia de Windows · 16fb45e

La ejecución sobre `16fb45e5c1cb04c7c2572156205221382070991e` terminó con el árbol limpio y el mismo SHA inicial y final. Pasaron el análisis estático, las 2.993 pruebas integrales sin omisiones y los 150 casos preventivos con semillas 20261103 y 3601690980. La ejecución de unittest duró 2.646,631 s. El informe integral, incluidos los controles adicionales, registró 2.693,429 s.

Se utilizó Windows 11 AMD64 con CPython 3.14.10, Qt 6.12.1 fuera de pantalla, coverage 7.17.5 y un hilo de BLAS y OMP. El comando fue `python -B -X utf8 tools/check_engineering_baseline.py --output ../phase12-baseline-16fb45e --measure-functions --keep-going`. La combinación recibió 541 archivos válidos, 391 de ellos con ejecución del proceso simbólico. No se detectaron fragmentos dañados.

## Cobertura

Se cotejaron las huellas, los identificadores de prueba y los totales con el inventario de 702 archivos del mismo checkout mediante `read_artifacts`, `measure_rows` y `summarize` de `check_phase12_coverage.py`.

| Alcance | Métrica | Cubiertas / total | Cobertura | Faltantes para el 99 % agregado |
| --- | --- | ---: | ---: | ---: |
| Global | Líneas | 95.523 / 102.622 | 93,08 % | 6.073 |
| Global | Ramas | 30.682 / 36.986 | 82,96 % | 5.935 |
| Global | Funciones | 9.278 / 10.319 | 89,91 % | 938 |
| Crítico | Líneas | 30.302 / 31.230 | 97,03 % | 616 |
| Crítico | Ramas | 10.883 / 11.996 | 90,72 % | 994 |
| Crítico | Funciones | 2.872 / 3.081 | 93,22 % | 179 |

Con este inventario, el 90 % global exige 33.288 ramas cubiertas. Faltan 2.606 en Windows. Solo 15 de 164 archivos críticos cumplen individualmente todos los umbrales aplicables del 99 %. Las mayores brechas críticas de ramas son las de `symbolic.py` (62), `cas_engine.py` (61), `matlab_import.py` (32) y `project.py` (28). En escritorio destacan `toolbox.py` (126), `ui.py` (111), `workflow_builder.py` (86) y `sdr_panel.py` (85).

Esta medición antecede a las correcciones posteriores de transformadas y CAS. Queda pendiente la comparación Windows/Linux sobre un mismo candidato. La RC1 y la versión estable siguen sin calificar.

## Huellas SHA-256 de los informes locales

| Informe | SHA-256 |
| --- | --- |
| integral-checks.json | `f929628b1f52ad2096f15dcc1268050503f149126c2e63b8194a5469e1b25549` |
| coverage.json | `07e58db6132d7eb45843880daebe6b0904e1868f5a10f9e073c6ea7ee1236130` |
| function-coverage.json | `cb099374cb2545ff8683cf020d963e8bdd834a72cff14159456e319a2b92962c` |
