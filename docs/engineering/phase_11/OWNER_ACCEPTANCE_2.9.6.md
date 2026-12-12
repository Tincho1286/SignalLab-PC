# Guía de revisión funcional · 2.9.6 Preview

## Inicio y Biblioteca

1. Abrí SignalLab y verificá que la pantalla de carga indique el nombre de cada herramienta mientras avanza. Tomá el tiempo desde la apertura hasta que aparece el escritorio.
2. Abrí por primera vez DFT, Análisis LTI, Filtros ideales, SDR y Flujos. Volvé a cada formulario y comprobá que conserva las entradas. Repetí con la escala de escritorio que uses habitualmente.
3. En DFT, poné el foco en la longitud de la ventana y presioná **F1**. La guía debe explicar ese campo en la variante activa. Repetí desde un editor de matrices y desde los ajustes de recepción SDR.
4. Cargá un ejemplo de FIR, uno de interpolación y uno de comunicaciones desde la Biblioteca. Revisá que se abran los formularios con sus datos y que **Calcular** produzca los resultados documentados. Usá el buscador para localizar una ficha CAS y la ayuda de un bloque de Flujos.

## Recepción SDR

1. Conectá el Pluto por Ethernet gigabit. Registrá frecuencia central, tasa efectiva, canal, antena, ancho de banda, modo de ganancia, formato I/Q, FFT, ventana y escala. Usá esos mismos valores para comparar con SDR--. Si ambos visores tienen dBFS calibrado, anotá el nivel y el ancho de bin de las emisoras débiles.
2. Compará **Última ventana**, **Promedio reciente** y **Máximo reciente** con la misma configuración. Pasá a **Todas** y registrá las pérdidas de recepción y descartes de la cola. El historial debe seguir desplazándose y marcar las interrupciones. Probá cada modo con la misma tasa y el mismo solapamiento.
3. En **Espectro FFT**, elegí amplitud lineal y rango automático. Observá si los picos breves conservan una vista estable. Elegí rango manual, fijá mínimo y máximo y comprobá que ambos se mantienen mientras entran muestras. Cambiá a dB y volvé a lineal. El gráfico debe recuperar los límites lineales y mantener el zoom de frecuencia.
4. Repetí el ajuste vertical en **Densidad promedio**, **Waterfall**, **I/Q en el tiempo** y **Constelación I/Q**. En Waterfall el límite vertical controla el historial visible y **Rango del waterfall (dB)** controla los colores.
