# Calificación de 2.9.0 Preview

Fecha: **10 de diciembre de 2026**. SHA de código y empaquetado: `be83dc4790f083453cae4934b9757ea2279a38e9`.

[Preview publicada](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.0) · [Matriz oficial, intento 1](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48536625180) · [Guía de aceptación](OWNER_ACCEPTANCE.md).

## Resultados de la matriz única

| Plataforma | Pruebas integrales | Líneas | Ramas | Distribución y actualización |
| --- | ---: | ---: | ---: | --- |
| Windows | 2351 aprobadas | 82482/90327 (91,31 %) | 25882/32196 (80,39 %) | Aprobadas |
| Linux | 2351 aprobadas | 82452/90327 (91,28 %) | 25877/32196 (80,37 %) | Aprobadas |

Ambos sistemas ejecutaron el mismo conjunto de pruebas sobre el SHA limpio y aprobaron los controles acumulativos, los casos preventivos y la comprobación de Fourier del ejecutable. Cada nuevo componente crítico supera 90 % de líneas y 85 % de ramas.

| Componente crítico nuevo | Líneas (ambos SO) | Ramas (ambos SO) |
| --- | ---: | ---: |
| `series_algebra.py` | 247/265 (93,21 %) | 108/114 (94,74 %) |
| `spectral_filter_workflow.py` | 83/84 (98,81 %) | 21/22 (95,45 %) |

## Perfiles oficiales reproducibles

Mediana de tres repeticiones por plataforma, Qt offscreen y entorno fijado. Estos perfiles ratifican la identidad y funcionamiento del candidato; la comparación de aceleración antes y después se encuentra en los perfiles locales controlados de [navegación y entrega](NAVIGATION_PERFORMANCE.md). No se comparan tiempos de máquinas distintas como si fueran una aceleración.

| Escenario | Windows · abrir / calcular / gráfica (ms) | Linux · abrir / calcular / gráfica (ms) |
| --- | ---: | ---: |
| Generar señal | 462,0 / 85,0 / 331,9 | 322,1 / 74,5 / 266,9 |
| Respuesta temporal | 871,5 / 844,0 / 220,9 | 568,2 / 571,4 / 179,5 |
| Enlace digital | 333,7 / 84,0 / 181,7 | 234,9 / 67,8 / 148,8 |

La correlación algebraica de referencia tuvo mediana de cálculo 1.903 s en Windows y 1.338 s en Linux, con separaciones máximas medianas del bucle de eventos de 77.0 y 75.9 ms, respectivamente.

## Integridad y distribución

Portables e instaladores de Windows y Linux, código fuente, comprobantes nativos, checksums y manifiesto de actualización firmado fueron publicados y verificados contra los artefactos aprobados. Se verificaron el manifiesto público, los SHA-256 y tamaños de ambos instaladores, los canales del actualizador (Preview 2.9.0 y Stable/LTS 2.0.0) y las referencias protegidas de Git. Se conservan las pruebas de transición desde 2.8.8 Preview y 2.0.0 LTS de la matriz; no se cambia el canal estable.

[Quality Gate JSON](evidence/quality-gate-11.json) · [Informe por control](evidence/quality-gate-11.md) · [Procedencia](evidence/verified-build.json) · [Checksums](evidence/SHA256SUMS-2.9.0.txt).

## Dictámenes y riesgos residuales

- **Calificación técnica automatizada:** aprobada para el candidato publicado.
- **Distribución Preview:** aprobada y verificada. Stable/LTS 2.0.0 y main permanecen intactos.
- **Cierre y merge:** pendientes de la aceptación funcional del propietario y su autorización expresa. No se inicia Fase 12.
- Los dispositivos SDR e instrumentos físicos no se declaran calificados por estas pruebas virtuales. La respuesta en escritorios y escalas reales depende de la validación funcional, y las formas simbólicas no resolubles se deben presentar como tales. Se conserva la limitación explícita de la convolución circular por ventanas; el filtrado LTI con memoria permanece separado. Las fichas de operación documentan la ejecución de guías y observación de selectores, no una certificación combinatoria de todas las entradas posibles.
