# SDR e instrumentación

[Manuales](README.md) · [Herramientas](tools.md) · [Descargas](../README.md#descargas)

## Capturar muestras I/Q y examinar una banda

Una muestra I/Q es un valor complejo $I+jQ$. La componente en fase y la de cuadratura permiten distinguir frecuencias a ambos lados de la sintonía. Podés practicar la recepción con el generador virtual sin conectar hardware.

## Primera captura sin receptor

1. Buscá **Recepción SDR y grabación** con **Ctrl+K**. Elegí **SDR virtual · ruido I/Q** y **Reloj nominal**.
2. Fijá el centro en **0 Hz** y la tasa en **48000 muestras/s**.
3. Elegí **Por número de muestras**, escribí **65536** y seleccioná **Proyecto** como destino. Pulsá **Iniciar recepción**.
4. En **Informe** compará las muestras solicitadas, recibidas y guardadas. Para esta práctica, las tres cantidades deberían ser 65536.

![Captura de ruido complejo en el proyecto desde la fuente virtual](assets/lab-sdr.png)

La duración del registro es $65536/48000\approx1.3653$ s. El espectro complejo abarca 48 kHz, desde −24 kHz hasta justo antes de +24 kHz en la rejilla centrada. La fuente virtual genera ruido. Cambiar el centro desplaza las coordenadas de radiofrecuencia y no crea emisoras.

## Leer el espectro

En **Espectro y waterfall**, la curva superior muestra amplitud en función de la frecuencia. Cada fila del diagrama de cascada corresponde a otra ventana de análisis. Una portadora estable se mantiene en la misma frecuencia, mientras que un pulso breve ocupa pocas filas.

Usá **Densidad promedio** para reducir las fluctuaciones del ruido entre ventanas. Una línea que aparece un instante puede verse mejor en la vista instantánea. Al comparar dos capturas, igualá la ventana, el número de puntos, la tasa y la referencia de amplitud. Una lectura en dB relativos al pico cambia cuando cambia el máximo de la captura.

## Pasar a un receptor físico

| Control | Cómo elegirlo |
| --- | --- |
| Fuente y dispositivo | Para USB, buscá el equipo conectado. Para un dispositivo de red, seleccioná su familia e ingresá la dirección del equipo. |
| Canal y antena | El canal identifica la cadena de recepción. La antena elige una entrada física o ruta de RF cuando el controlador la ofrece. Confirmá a qué conector llega la señal. |
| Frecuencia central | Ubicá la banda de interés alrededor de la sintonía y comprobá el centro efectivo en el informe. |
| Tasa de muestreo | Fija el ancho nominal que representan las muestras complejas. Una tasa mayor también exige más capacidad de transporte y procesamiento. |
| Ancho de banda RF | Configura el filtro del receptor. Aumentarlo por encima de la tasa de muestreo no ensancha el eje del gráfico. |
| Ganancia y AGC | Con ganancia automática, el receptor puede cambiar el nivel durante la observación. Para comparar amplitudes, mantené los mismos ajustes y evitá saturar. |
| Formato I/Q | Elegí un formato que ofrezca el controlador. El nombre del formato de entrega por sí solo no determina la codificación del enlace físico. |

Si hay desbordamientos o pérdidas, repetí la medición a una tasa inferior y revisá los contadores del informe. Si querés observar continuamente sin conservar toda la adquisición, usá los visores de [Flujos](flujos.md). La recepción virtual permite aprender el recorrido, pero no mide la capacidad del enlace USB o de red.

[Compatibilidad de equipos](engineering/phase_10/DEVICE_QUALIFICATION.md) · [Espectrogramas](time-frequency.md) · [Archivos y registros](file-formats.md)
