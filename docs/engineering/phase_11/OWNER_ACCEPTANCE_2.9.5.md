# Guía de revisión funcional · 2.9.5 Preview

## Pluto por Ethernet gigabit

1. En el mismo equipo y enlace de la medición anterior, abrí **SDR → Recepción** con el Pluto por IP. Usá el mismo canal, frecuencia central, ancho de banda RF y modo de ganancia en todas las repeticiones. Cerrá otros receptores que usen el dispositivo y dejá desactivado el guardado de muestras.
2. Ejecutá el monitoreo durante al menos un minuto en CS8 a 25, 30 y 45 MS/s, y en CS16 a 14, 20 y 28 MS/s, sujeto a las tasas que negocie el dispositivo. Registrá la tasa efectiva, el formato y los contadores del dashboard de Tezuka. El enlace gigabit transporta hasta 125 MB/s brutos. CS8 a 45 MS/s requiere 90 MB/s de datos IQ y CS16 a esa misma tasa requeriría 180 MB/s. [Documentación de Tezuka](https://github.com/F5OEO/tezuka_fw/blob/main/README.md).
3. Detené cada recepción y guardá el informe. Compará muestras recibidas y procesadas, pérdidas del controlador y de la cola, caudal de libiio y espera por espacio en el anillo. Las actualizaciones gráficas omitidas indican que un cuadro más nuevo reemplazó al anterior antes de dibujarlo.

## Lectura del espectro y escritorio

1. Compará con SDR-- en la misma frecuencia central, tasa efectiva, canal, antena, ancho de banda y ganancia. Para comparar niveles, usá dBFS en ambas aplicaciones y anotá el tamaño y la ventana de FFT. Probá **Instantánea** y **Promedio reciente** con la misma configuración de recepción.
2. En una notebook a 85 % de escala, abrí por primera vez Fourier, Análisis LTI y Filtros ideales después de arrancar. Comprobá la transición al formulario y el movimiento del cursor sobre las curvas. Repetí con varios resultados guardados y con el tema que uses habitualmente.
3. Desde SDR, abrí la ayuda y comprobá las descripciones de **Antena**, **Canal**, **AGC**, **Formato IQ**, **Ancho de banda RF** y las opciones de la vista.
