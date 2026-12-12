# Calificación de 2.9.10 Preview

Candidato `fc82e6404cb778bd4eaca04dea4cb3571b52d995`. [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.10) · [Matriz Windows/Linux](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48996138054).

| Plataforma | Pruebas | Líneas | Ramas | Arranque (s) | Pico al arrancar (MiB) | Primera apertura (ms) | Reapertura (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Windows | 2481 | 91,99 % | 81,45 % | 0,67 | 290,04 | 368,56 | 27,69 |
| Linux | 2481 | 91,97 % | 81,44 % | 0,71 | 317,86 | 242,02 | 17,73 |

La matriz comprobó los instaladores, los portables y la actualización desde 2.9.9 Preview y 2.0.0 LTS. El manifiesto firmado coincide con las descargas públicas de Preview.

Cada perfil de escritorio verificó la creación bajo demanda y la reutilización del formulario en las 125 herramientas. Los tiempos de apertura y reapertura son medianas. Los perfiles de la matriz usan Qt offscreen.

El recorrido de escritorio nativo en Windows al 85 % y al 100 % comprobó diez herramientas de primera apertura, cuatro temas y la recuperación de un flujo maximizado después de minimizarlo. El muestreo de la ventana durante la navegación no detectó superficies blancas ni ventanas auxiliares en ese recorrido. En ambas escalas también se verificó el cambio de modos en figuras de DFT, DTFT, filtros, espectrograma, SDR y estadística. [Evidencia nativa](evidence/2.9.10/windows-native-navigation.json).

[Controles del candidato](evidence/2.9.10/quality-gate-11.md) · [Procedencia](evidence/2.9.10/verified-build.json) · [SHA-256](evidence/2.9.10/SHA256SUMS-2.9.10.txt).
