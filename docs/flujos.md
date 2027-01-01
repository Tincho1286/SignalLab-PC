# Constructor de Flujos

[Documentación](README.md) · [Proyectos y procedencia](file-formats.md) · [Contratos de ejecución](engineering/phase_09/PROJECT_WORKFLOWS.md)

Usá **Flujos** para repetir un conjunto de operaciones y conservar la relación entre sus datos y resultados. Un bloque representa una operación. Sus puertos indican entradas y salidas, como una secuencia temporal, un filtro digital o un espectro. Los cables indican qué resultado consume cada operación.

![Flujo «Tono filtrado en vivo» con un generador, un filtro FIR, visores y el panel de propiedades](assets/engineering-workflow.png)

## Construir y revisar el diagrama

En 3.1, **Organizar** coloca las etapas según sus dependencias y encuadra el diagrama. En **Disposición** podés mostrar el minimapa, ocultar la grilla y alinear una selección. Seleccioná varios bloques y usá **Ctrl+C** y **Ctrl+V** sobre el diagrama para copiar la rama con sus conexiones internas. Revisá las entradas externas de la copia.

Si quitaste un cable o un bloque por error, enfocá el diagrama y pulsá **Ctrl+Z**. **Ctrl+Y** rehace la edición. Al abrir otra definición empieza un historial nuevo. Para comprobar los cambios en las señales, volvé a validar y ejecutar el flujo.

1. Abrí **Flujos** en la barra lateral o **Constructor de flujos…** en Inicio. Elegí un nombre y añadí un bloque desde el catálogo. **Abrir JSON…** permite cargar una definición existente.
2. Seleccioná cada bloque y completá **Propiedades**. Usá **Ayuda de la etapa (F1)** para consultar parámetros y unidades. Si el flujo toma una señal, un sistema o una medición de tu proyecto, asignala en **Entradas** y conectá esa entrada al bloque.
3. Arrastrá desde un puerto de salida hacia uno de entrada compatible. Una fuente puede alimentar más de una rama. Por ejemplo, podés conectar la señal original y la filtrada a dos visores para compararlas.
4. En **Salidas**, elegí cuáles querés identificar como resultados principales. Usá **Validar** para localizar conexiones pendientes, tipos incompatibles o valores inválidos.
5. Ejecutá el flujo. Consultá **Resultados** y abrí **Recorrido** para seguir la relación entre la entrada, sus cálculos y las salidas.

La posición de un bloque en pantalla ayuda a leer el diagrama. Las conexiones definen las dependencias y determinan qué datos necesita cada etapa antes de ejecutarse. Si la validación informa que un registro carece de tasa de muestreo, cargá un registro con reloj o definí la tasa mediante la herramienta que corresponda. Los filtros que ya tienen un reloj declarado deben recibir muestras con un reloj compatible.

### Comparar dos configuraciones sin rehacer el diagrama

Seleccioná un filtro y pulsá **Duplicar**. La copia usa las mismas entradas y conserva los parámetros iniciales del original. Renombrá las dos etapas, por ejemplo `paso_1` y `paso_2`, y cambiá la frecuencia de corte de la segunda. Conectá cada salida a su propio visor para comparar ambas respuestas con la misma señal.

Para destacar un resultado en el informe, marcá **Incluir entre las salidas principales** en las propiedades del bloque. Podés revisar y cambiar esa misma selección en **Salidas**. Si un campo contiene un valor inválido, corregilo antes de cambiar de etapa. El editor conserva lo que escribiste.

## Flujo finito o en vivo

| Modalidad | Entradas | Ejecución y salida |
| --- | --- | --- |
| **Finita** | Registros y resultados guardados, o una generación con tamaño definido. | **Ejecutar flujo** recorre las etapas. El proyecto conserva los resultados declarados y sus relaciones de procedencia. |
| **En vivo** | Una fuente como generador, reproducción a ritmo de su reloj o SDR RX compatible. | **Iniciar flujo en vivo** procesa bloques de muestras. Los visores seleccionados muestran tiempo, espectro u otras vistas admitidas. El botón de detener termina el monitor. |

Un visor en vivo muestra lo que procesa su rama. Para conservar las muestras de una captura, elegí un modo de grabación que las produzca como registro. La disponibilidad de un cálculo en vivo depende de que el bloque pueda procesar ventanas o conservar el estado entre bloques. Consultá su ayuda cuando el resultado se calcula sobre un registro completo. [Flujos experimentales](engineering/phase_10/EXPERIMENTAL_WORKFLOWS.md) · [Compatibilidad de equipos](engineering/phase_10/DEVICE_QUALIFICATION.md)

### Si falta una conexión

El editor comprueba el recorrido desde la fuente hasta cada visor. Si falta un cable o un resultado del proyecto, pulsá **Ir al bloque con el aviso**. Conectá el puerto indicado o asigná el registro pendiente. Al corregir la entrada, el editor vuelve a comprobar las ramas que dependen de ella.

En el ejemplo de SDR virtual, al quitar el cable que llega a `mezcla` se detiene la preparación del flujo. Para volver a ver la salida procesada, conectá `sdr` a `mezcla`. Si querés comparar la recepción original y la mezcla, agregá un visor a cada una. Podés dejar bloques en preparación fuera de los recorridos de esos visores.

## Reproducir un flujo finito

El [ejemplo de conversión digital a banda base](engineering/phase_10/examples/experimental-ddc.json) genera 128 muestras de un tono complejo de 1.024 Hz con una tasa de 8.192 muestras/s. Selecciona 112 muestras, traslada el tono a cero y divide la tasa por dos. La salida **banda_base** contiene 56 muestras a 4.096 muestras/s. El bloque siguiente ajusta la potencia media a 1 antes de generar las medidas. Otra rama calcula la densidad espectral de la señal de banda base.

Abrí el JSON en **Flujos** y ejecutalo, o reproducilo desde una instalación de desarrollo con Python.

```text
python -m signallab_pc project workflow --definition docs/engineering/phase_10/examples/experimental-ddc.json --validate-only
python -m signallab_pc project workflow --definition docs/engineering/phase_10/examples/experimental-ddc.json --output corrida.slproj
```

El primer comando devuelve `preflight_validated` con la huella de la solicitud. El segundo escribe el proyecto y devuelve identificadores para abrir el informe y cada salida. Abrí `corrida.slproj` para comprobar en **Valores** la longitud de la banda base y consultar su reloj y su PSD. [Preparación del entorno](development/README.md)

## Observar un cálculo en vivo con una fuente virtual

En los flujos con varios visores, **Comparar visores** abre las dos primeras salidas lado a lado. En el ejemplo del tono filtrado, la izquierda muestra el espectro de entrada y la derecha el de salida. Cada visor conserva su escala y sus controles. **Pausar visor** congela las dos vistas mientras la recepción continúa. **Detener flujo** termina la adquisición.

En **Ejemplos**, abrí **Tono filtrado en vivo**. El generador entrega I/Q con un tono de 6 kHz y una tasa de 48.000 muestras/s. El diagrama alimenta un visor con la fuente y otros dos con la salida del filtro. Validá, iniciá el monitor y compará la amplitud de ese tono antes y después del filtro. Podés detener el monitor y cambiar el diseño para repetir el ensayo en las mismas condiciones.

Para conectar una fuente física en un estudio diferente, agregá **SDR RX** y configurá dispositivo, canal y tasa desde el bloque. Comprobá primero la recepción y el reloj reconocido. [Recepción SDR](engineering/phase_10/SDR_ACQUISITION.md)

## Guardar y compartir

**Guardar JSON…** conserva los nombres de las entradas, los bloques, sus parámetros, las conexiones y las salidas principales. Al abrir ese archivo se vuelve a distribuir el diagrama. Asigná los registros del proyecto y, si usás un receptor, configurá el equipo local. La dirección de red del receptor y la ruta local de reproducción quedan fuera de la definición.

Para trasladar un estudio ya ejecutado con sus registros y resultados, guardá también el proyecto completo. Al cambiar una fuente, verificá el tipo, las unidades y el reloj de las nuevas muestras. [Sesiones e intercambio](file-formats.md)
