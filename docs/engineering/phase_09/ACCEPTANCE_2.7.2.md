# Guía de prueba · Recorridos de 2.7.2 Preview

Abrí los cálculos desde Inicio o desde su área en el catálogo. Revisá los accesos que aparecen arriba de cada formulario. Al pulsarlos, SignalLab debe llevarte al control existente, incluso si está en otra pestaña o dentro de una sección plegada. En una ventana baja, el menú **Ir a una sección…** ofrece los mismos destinos. También comprobá si la entrada se conserva al cambiar de operación y desde dónde podés continuar con el resultado.

| Área | Recorrido | Resultado esperado |
| --- | --- | --- |
| Fourier | Abrí DFT directa. Cargá seis muestras. Elegí Hann, L=4 y N=8. Activá **Superponer DTFT** y calculá. Fijá la DFT como referencia. Pulsá **Ajustar resolución**, poné N=16 y recalculá. | La señal y el tramo observado se conservan. Los bins pasan de π/4 a π/8 rad/muestra. La referencia de 8 puntos sigue visible y la duración observada es la misma. |
| Señales | Cargá dos señales en **Sumar o multiplicar señales**. Cambiá de Suma a Producto desde **Operación**. | La primera vez recibe las dos señales. Si ya habías editado el Producto, recuperás ese borrador y podés elegir **Usar entrada anterior**. |
| Editar muestras | Desde una señal calculada, elegí **Usar señal en… → Editar muestras**. Cambiá una celda y abrí **Nombre y eje de la salida**. Pulsá **Aplicar edición**. | La tabla abre directamente. La edición queda guardada como una señal nueva con el eje que elegiste. |
| Sistemas | Analizá un sistema causal con período declarado. Cambiá de respuesta en frecuencia a temporal. Desde el resultado del diseño abrí el menú **Usar filtro en…**. | El destino muestra su operación y permite conservar el reloj. Una representación incompatible conserva el borrador y explica el motivo. |
| Filtros | En **Diseñar filtro → Bandas y tolerancias**, definí un FIR digital. Escribí tolerancias en dB y cambiá su amplitud nominal. Elegí IIR digital desde **Estructura**. | El nuevo cálculo conserva bordes, unidad, amplitud y valores. El dominio analógico usa su propio borrador en rad/s. |
| Muestreo | Muestreá una expresión. En el resultado elegí **Usar señal en…** y abrí una transformación discreta. | El menú ofrece operaciones que aceptan la señal. El destino abre sus entradas con las muestras y el eje del registro. |
| Laplace y Z | Abrí la transformada Z. Elegí el método **Inversa numérica**. Revisá el intervalo de índices con F1. | La ayuda precisa que admite hasta 4096 índices enteros y que cada extremo está entre −4096 y 4096. |
| Aleatorias | Cambiá de Generar realización a Estadísticas. Calculá sobre un registro guardado y volvé a sus datos con **Editar entradas**. | Se conserva el último resultado hasta que recalcules. Los datos siguen disponibles cuando regresás al formulario. |
| Comunicaciones y RF | Calculá un enlace o una respuesta de red. Abrí sus gráficos y probá sus destinos disponibles. | Los destinos respetan el tipo de resultado. Los controles de carga de una red y el análisis de un enlace conservan sus propias decisiones. |
| Métodos numéricos | Creá una interpolación, revisá su fórmula en el informe y usá **Editar entradas** para ajustar un punto. | El informe conserva el cálculo anterior hasta que hagas uno nuevo. El gráfico y la exportación siguen la vista del cálculo activo. |
| Resultados | Guardá un espectro DFT y probá **Usar resultado en…**. | **DFT inversa** se ofrece directamente. Dentro de las demás familias, las operaciones compatibles tienen su propio destino. |
| CAS | Abrí **Variables y supuestos…** desde la entrada. Volvé a la expresión y evaluá un comando. | Los supuestos quedan accesibles antes de evaluar y el resultado aparece en la misma hoja. |
| Flujos | Desde una herramienta abierta, pulsá **Flujos** en la barra lateral. Escribí un nombre, pulsá **Volver al escritorio** y abrí el constructor desde **Inicio**. | Se conserva el borrador del flujo y el cálculo que estaba abierto mantiene sus entradas. |

Probá al menos una herramienta en una ventana angosta. Los controles de decisión deben pasar a la fila siguiente y los paneles de entrada y resultado tienen que seguir accesibles. Registrá la plataforma, el tamaño de ventana y el nombre del control si hay un recorte.

El [inventario de recorridos](../../../signallab_pc/tool_flows.py) identifica las entradas y los ajustes de cada vista, incluidas las variantes que comparten un documento. La [auditoría de escritorio](../../../tools/audit_workbench_ux.py) comprueba que cada destino apunte a un control real y que los accesos activos lo abran.
