# Calificación de 2.9.7 Preview

Candidato `5fdef389d2b7857b34d0337531828247b29949c5`. [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.7) · [Matriz Windows/Linux](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48921642778).

| Plataforma | Pruebas | Líneas | Ramas | Arranque (s) | Pico al arrancar (MiB) | Primera apertura (ms) | Reapertura (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Windows | 2463 | 91,88 % | 81,32 % | 0,52 | 289,77 | 261,05 | 18,81 |
| Linux | 2463 | 91,85 % | 81,32 % | 0,78 | 317,51 | 268,80 | 26,30 |

La matriz comprobó los instaladores, los portables y la actualización desde 2.9.6 Preview y 2.0.0 LTS. El manifiesto firmado coincide con las descargas públicas de Preview.

Cada perfil de escritorio verificó la creación bajo demanda y la reutilización del formulario en las 125 herramientas. Los tiempos de apertura y reapertura son medianas. Los perfiles de la matriz usan Qt offscreen.

El recorrido de escritorio nativo en Windows al 85 % y al 100 % comprobó ocho herramientas de primera apertura, cuatro temas y la recuperación de un flujo maximizado después de minimizarlo. El muestreo de la ventana durante la navegación no detectó superficies blancas ni ventanas auxiliares en ese recorrido. [Evidencia nativa](evidence/2.9.7/windows-native-navigation.json).

[Controles del candidato](evidence/2.9.7/quality-gate-11.md) · [Procedencia](evidence/2.9.7/verified-build.json) · [SHA-256](evidence/2.9.7/SHA256SUMS-2.9.7.txt).
