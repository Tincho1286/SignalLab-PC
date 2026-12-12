# Diagnóstico integral en Windows

Revisión `0549ed74526fb45fd031dc479c04a3836285b246`. Corrida local del 12 de diciembre de 2026, con Python 3.14.10 y Qt offscreen. Windows ejecutó 2.484 pruebas integrales y 150 casos preventivos. Las pruebas integrales registraron un fallo y los casos preventivos aprobaron completos. La corrida sirve para priorizar correcciones. La calificación exige una suite aprobada en ambos sistemas sobre el mismo candidato.

## Cobertura y brechas

| Alcance | Métrica | Cubiertas / total | Cobertura | Unidades adicionales para 99 % |
| --- | --- | ---: | ---: | ---: |
| Global | Líneas | 87.692 / 95.311 | 92,01 % | 6.666 |
| Global | Ramas | 27.590 / 33.872 | 81,45 % | 5.944 |
| Global | Funciones | 8.629 / 9.716 | 88,81 % | 990 |
| Crítico | Líneas | 28.253 / 29.466 | 95,88 % | 919 |
| Crítico | Ramas | 9.922 / 11.176 | 88,78 % | 1.143 |
| Crítico | Funciones | 2.699 / 2.931 | 92,08 % | 203 |

Los denominadores provienen de esa revisión. El informe de líneas y ramas y el inventario de funciones se reconciliaron para los mismos 671 archivos. Coverage.py combinó 523 archivos de datos, incluidos 398 que ejecutaron el proceso simbólico. La medición de funciones encontró observaciones de 431 procesos. El agregado crítico utiliza los 160 archivos del control de Fase 12. También se debe alcanzar el umbral exigido para cada componente crítico que tenga elementos medibles.

Las brechas de ramas se concentran en el despacho de herramientas, el escritorio, Flujos, los instaladores y adquisición SDR. Entre los motores destacan el despacho simbólico y CAS. Conviene priorizar resultados observables, como una transferencia con parámetros inválidos, una solicitud cancelada o el rechazo de una descarga incompatible, y usar las ramas pendientes para elegir escenarios. El porcentaje global por plataforma se evaluará de nuevo en un candidato limpio.

## Hallazgo y verificación

`test_measurement_views.MeasurementUi.test_comparison_controls_export_the_last_result_without_duplicating_inputs` esperaba que el selector **Parte** fuera un control visible independiente. El nuevo encabezado conserva sus opciones en **Representación**, con **Pesos de Dirac** disponible sólo cuando hay impulsos. En `7a3ace9` la prueba usa las acciones reales de la figura para cambiar las trazas, exportar la diferencia y mostrar el peso de los impulsos. La prueba focalizada aprobó en Windows.

## Procedencia

La evidencia local se conserva en `work/phase12-baseline-0549ed7/`. El informe de funciones se reconstruyó a partir de los eventos observados durante esa misma ejecución. El registro original identifica el SHA al inicio y al final y conserva el fallo de la suite.

| Archivo | SHA-256 |
| --- | --- |
| `baseline.json` | `e3c9fd79aff2647dad3f0e4d862b86dd7f474aefc54691830c23eff7d8164b89` |
| `integral-checks.json` | `da6d90ac1e03e43ef6376bd892eceae46a65f23f6ac4b776439475bb317e8341` |
| `integral-checks-preventive.json` | `1b3aa7918405681ea4d54e9f1027b5ad9949dd787973031103cea792d0160049` |
| `coverage.json` | `d009a930b16d436645feb51bf14ec52fcc837de2d0ad2a0b76ea488d2b86c030` |
| `function-coverage-diagnostic.json` | `4d42d3b82eae104c7fff91e5b112788c35af6d941fa26dc3f80e2f867db1a04b` |
