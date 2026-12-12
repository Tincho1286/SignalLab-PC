# Calificación de 2.9.1 Preview

Fecha: **10 de diciembre de 2026**. SHA limpio `a2b3fdd6cada069e80196266bd8b5b830db76e72`.

[Preview pública](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.1) · [Matriz única (intento 1)](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48582221718) · [Guía de revisión](OWNER_ACCEPTANCE_2.9.1.md).

## Resultados de la matriz

| Plataforma | Pruebas integrales | Líneas | Ramas | Distribución |
| --- | ---: | ---: | ---: | --- |
| Windows | 2357 aprobadas | 82552/90401 (91,32 %) | 25911/32226 (80,40 %) | Aprobada |
| Linux | 2357 aprobadas | 82523/90401 (91,29 %) | 25907/32226 (80,39 %) | Aprobada |

Los dos sistemas aprobaron la misma suite integral, los controles preventivos y el Quality Gate acumulativo.

| Componentes críticos de Fase 11 | Líneas (ambas plataformas) | Ramas (ambas plataformas) |
| --- | ---: | ---: |
| `series_algebra.py` | 255/273 (93,41 %) | 112/118 (94,92 %) |
| `spectral_filter_workflow.py` | 83/84 (98,81 %) | 21/22 (95,45 %) |

## Compatibilidad, gráficos y distribución

Los recorridos de las series continuas y discretas comprueban el período automático, los campos vacíos, la referencia global y el cambio manual. Los contrastes de transformadas y productos incluyen impulsos de índice o tiempo negativo y las opciones especializadas explícitas. La correlación periódica comprueba armonicidad y conjugación con resultados independientes. La regresión de repintado a 85 %, 125 % y 100 % aprobó en ambos sistemas, conservando los marcadores sin dibujar otra figura; el diagnóstico local a 75, 85, 90, 100, 110, 125, 150 y 200 % dio cero diferencias de píxeles frente a un repintado completo. Estas son pruebas Qt offscreen, no calificación física de todos los escritorios.

Se verificaron los cuatro paquetes, SHA-256, manifiesto firmado, procedencia, prueba de transición desde 2.9.0 Preview y conservación del canal Stable/LTS 2.0.0. El catálogo público del actualizador selecciona 2.9.1 y 2.0.0 respectivamente. Se preservan main y la etiqueta LTS; no se realiza merge ni se inicia Fase 12.

[Quality Gate JSON](evidence/2.9.1/quality-gate-11.json) · [Informe](evidence/2.9.1/quality-gate-11.md) · [Procedencia](evidence/2.9.1/verified-build.json) · [Checksums](evidence/2.9.1/SHA256SUMS-2.9.1.txt).

**Dictamen técnico:** aprobado. **Distribución Preview:** publicada y verificada. **Cierre de Fase 11:** pendiente de aceptación funcional y autorización expresa de integración. Los equipos físicos conservan su expediente separado.
