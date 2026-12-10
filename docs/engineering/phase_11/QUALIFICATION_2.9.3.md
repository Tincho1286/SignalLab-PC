# Calificación de 2.9.3 Preview

Candidato `734e0aacafaf00873fdde189d2fe1949a964d67d`. [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.3) · [Matriz de Windows y Linux](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48658309457) · [Guía de revisión](OWNER_ACCEPTANCE_2.9.3.md).

| Plataforma | Pruebas aprobadas | Líneas | Ramas | Distribución |
| --- | ---: | ---: | ---: | --- |
| Windows | 2.372 | 91,47 % | 80,51 % | Aprobada |
| Linux | 2.372 | 91,44 % | 80,50 % | Aprobada |

La matriz validó los portables e instaladores de ambos sistemas, la actualización desde 2.9.2 Preview y la separación del canal LTS. El manifiesto público de la Preview se verificó con la clave pública del actualizador.

Dos candidatos anteriores detectaron una incompatibilidad del catálogo de resultados y una carrera en la finalización de cálculos breves. La actualización del catálogo conserva su funcionamiento independiente del escritorio. Los controles de Flujos, SDR y convolución registran sus avisos antes de iniciar cada cálculo. El candidato publicado incluye ambas correcciones y la prueba determinista de finalización inmediata. [Primera matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48649901915) · [Segunda matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48651711554).

La revisión local incluyó los visores antes y después de un FIR, cancelación de una escritura SigMF, priorización del resumen LTI, la precarga de las 125 rutas y la estructura de las 199 guías de operación. En el caso `PulseTrain(t,2,1)` con K = 20, la ruta algebraica tardó 0,08 s frente a 0,48 s en el mismo entorno con integración general. Un recorrido local por la interfaz, incluido el proceso algebraico y el informe, tardó 1,87 s. Una cuadratura independiente verificó los 41 coeficientes de un tren desplazado.

La precarga desplaza el costo de construir los formularios al arranque. En una medición local de Windows con Qt offscreen tomó 29,6 s e inició con 1,28 GiB de memoria residente. Cuatro primeras aperturas con los formularios preparados tardaron entre 159 y 214 ms. Fueron mediciones de diagnóstico en la máquina de trabajo. La revisión física de SDR, la escala de cada escritorio y la foto del tema personalizado se pueden evaluar en la revisión del propietario.

[Quality Gate](evidence/2.9.3/quality-gate-11.md) · [JSON](evidence/2.9.3/quality-gate-11.json) · [Procedencia](evidence/2.9.3/verified-build.json) · [SHA-256](evidence/2.9.3/SHA256SUMS-2.9.3.txt).
