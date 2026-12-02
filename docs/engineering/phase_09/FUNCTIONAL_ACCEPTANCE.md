# Aceptación funcional de 2.7.0 Preview

Elegí el instalador o el portable de tu sistema. Podés trabajar con un proyecto nuevo o con una copia de una sesión previa. Guardá los cambios de prueba en un archivo SLPROJ aparte. [Descargas de 2.7.0 Preview](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.7.0)

## RF, comunicaciones y Fourier

1. Abrí **Resultados → Guía y ejemplos de flujos**. Entrá en **De una red RF a BPSK** y elegí el atenuador Touchstone incluido.
2. En **Recorrido**, abrí el presupuesto sin adaptación, el presupuesto adaptado y el experimento digital. El adaptador reduce la reflexión en la portadora y la tasa de símbolos es de 2000 símbolos/s.
3. Desde la misma guía, ejecutá **Espectro de un enlace I/Q**. Elegí el experimento anterior. La comparación debe cubrir 1097 muestras a 16 000 muestras/s. Las diferencias de la reconstrucción deben quedar cerca de la precisión numérica.
4. Guardá el proyecto como SLPROJ y volvé a abrirlo. Confirmá que los informes y resultados siguen enlazados. Repetí el flujo desde **Resultados** y compará la reconstrucción con la anterior. [Oráculos de RF y Fourier](DEMONSTRATORS.md#h--reapertura-de-un-proyecto-multidisciplinario)

## Filtrado e incertidumbre

1. Ejecutá **Filtrado e incertidumbre** desde la guía. En **Recorrido** deben aparecer el ajuste, el FIR, la salida de 510 muestras, la PSD y los informes de Monte Carlo y bootstrap.
2. Abrí el gráfico del espectro y revisá que el eje esté en Hz. Exportá el informe en HTML desde **Exportar resultado**. Abrilo y cotejá los parámetros y resultados con el proyecto.
3. Archivá un resultado y recuperalo desde el catálogo. Si otro registro depende de él, el catálogo conserva ese vínculo. [Oráculo de filtrado e incertidumbre](DEMONSTRATORS.md#g--proceso-aleatorio-filtrado-y-dos-medidas-de-incertidumbre)

## CAS y métodos numéricos

1. En CAS, simplificá `sqrt(x^2)` bajo el supuesto `x > 0`.
2. Pasá el resultado a integración numérica y usá el intervalo `[1, 2]`. El informe debe dar 1,5. Al reutilizar el resultado en CAS, debe quedar identificada su procedencia numérica.
3. Probá un intervalo que incluya valores negativos. La herramienta debe pedir un intervalo compatible con la condición de origen. [Expresiones y matrices](CAS_NUMERICAL.md)

## Actualizador

En una instalación de prueba de 2.6.3, habilitá las versiones Preview y buscá actualizaciones. Debe ofrecer 2.7.0 y conservar la sesión al completar la actualización. Una instalación 2.0.0 con el canal estable seleccionado sigue el canal Stable/LTS. [Canales e instaladores](../../development/releases.md)

Si encontrás un problema, incluí el sistema, el recorrido y el último paso que funcionó. Una captura del informe o una copia del proyecto de prueba permiten comprobar qué datos y operaciones estaban activos.
