# Calificación de 2.9.6 Preview

Candidato `ba909082df9136fdbacc1d01515ca8299a3331d8`. [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.6) · [Matriz de Windows y Linux](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48895881793) · [Guía de revisión](OWNER_ACCEPTANCE_2.9.6.md).

| Plataforma | Pruebas aprobadas | Líneas | Ramas | Distribución |
| --- | ---: | ---: | ---: | --- |
| Windows | 2.454 | 92,02 % | 81,54 % | Aprobada |
| Linux | 2.454 | 92,00 % | 81,52 % | Aprobada |

La matriz validó la actualización desde 2.9.5 Preview, los instaladores y los portables en ambas plataformas. El manifiesto firmado coincidió con las descargas públicas. El actualizador seleccionó 2.9.6 en Preview y 2.0.0 en Stable/LTS.

El mismo candidato también aprobó las 2.454 pruebas integrales y los 150 casos preventivos en el equipo de desarrollo con Windows, Qt 6.12.1 y un directorio temporal con alias 8.3 real. [Evidencia local](evidence/2.9.6/windows-short-path-validation.json).

## Arranque y navegación

Cada perfil de la matriz usa el arranque real del escritorio con Qt offscreen. La apertura de las 125 herramientas reutilizó la misma instancia preparada durante la carga. Los tiempos son mediciones de los ejecutores y pueden variar con la PC y el escalado. Se incluye inicio, primera apertura y reapertura, lectura de guías y búsqueda.

| Plataforma | Arranque (s) | Primera apertura típica (ms) | Reapertura típica (ms) | Pico al arrancar (MiB) | Biblioteca (ms) | Guía LTI (ms) | Referencia CAS (ms) | Búsqueda (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Windows | 41,19 | 54,10 | 35,91 | 1355,96 | 35,69 | 61,80 | 38,66 | 20,38 |
| Linux | 38,40 | 43,92 | 36,75 | 1342,63 | 32,77 | 71,11 | 33,48 | 21,01 |

En el perfil diagnóstico del equipo de desarrollo con Qt Windows, el candidato anterior a la corrección de búsqueda pasó de 458 ms a 122 ms de mediana para la primera apertura de las 125 herramientas. La carga pasó de 1,1 s a 48,7 s y el pico pasó de 313 MiB a 1.386 MiB. Las dos modalidades se midieron con los mismos formularios del candidato de diagnóstico. Los perfiles de la tabla se ejecutaron sobre el candidato publicado.

La confirmación de sensibilidad y caudal del Pluto físico requiere la comparación de la guía de aceptación. Las pruebas sintéticas verificaron análisis conjunto, estabilidad de límites e historial ante un hueco o una resintonización.

[Controles del candidato](evidence/2.9.6/quality-gate-11.md) · [Procedencia](evidence/2.9.6/verified-build.json) · [SHA-256](evidence/2.9.6/SHA256SUMS-2.9.6.txt) · [Informe de Biblioteca](library_redesign/VALIDATION_2.9.6.md).
