# Instrumentación y trazas SCPI

El primer perfil lee una traza analógica detenida de un Tektronix MDO3000. SignalLab consulta la identificación, el canal y los parámetros del registro. Después lee un bloque binario IEEE 488.2 y verifica que el canal y las escalas se mantuvieron durante la transferencia. El perfil usa la convención de la familia MDO3000 `t[n] = XZERO + n·XINCR` y `x[n] = YZERO + code[n]·YMULT` para la traza Y(t). [Manual de programación, transferencia de formas de onda](https://download.tek.com/manual/MDO4000-B-C-MSO-DPO4000B-and-MDO3000-Oscilloscope-Programmer-Manual-Revision-A-077051009.pdf#page=132)

Cada señal conserva la tasa, el tiempo inicial respecto del disparo, las unidades verticales, el preámbulo, el canal, la identificación y el SHA-256 de las muestras codificadas. La marca UTC de recepción describe la transferencia al equipo anfitrión. El reloj relativo al disparo se conserva por separado. Los registros virtuales llevan un indicador explícito de simulación.

## Conexión

| Transporte | Activación | Validación actual |
| --- | --- | --- |
| Simulador integrado | Predeterminado en CLI | Valores, tiempo, escala y huella contrastados. Pruebas con fragmentación, desconexión, plazo, cancelación y respuesta incompleta |
| VISA USB | Selección explícita de un recurso `USB…::INSTR` | Interfaz comprobada con un adaptador de prueba. Compatibilidad física pendiente |
| VISA serie | Recurso `ASRL…::INSTR` con los parámetros del puerto preparados para el instrumento | Manejo binario y del fin de línea comprobado con un adaptador de prueba |
| VISA TCP/IP | Recurso `TCPIP…::INSTR` o `TCPIP…::SOCKET` | Validación de la dirección y tratamiento de errores con un adaptador de prueba |

La conexión física requiere un intérprete Python que tenga PyVISA y un backend configurado, IVI o PyVISA-py. PyVISA-py utiliza dependencias opcionales distintas para serie y USB. En el escritorio, **Elegir Python de controladores…** selecciona el ejecutable de ese entorno. La ruta queda en las preferencias locales. En CLI se puede indicar `--driver-python RUTA` o utilizar la variable de entorno `SIGNALLAB_DRIVER_PYTHON`. Una instalación desde las fuentes usa su propio intérprete cuando no se selecciona otro. Las versiones portables e instalables conservan el motor científico integrado y usan el intérprete externo para los controladores físicos. El usuario instala los componentes opcionales que correspondan a su equipo. [Recursos de PyVISA](https://pyvisa.readthedocs.io/en/1.16.1/introduction/communication.html) · [Transportes de PyVISA-py](https://github.com/pyvisa/pyvisa-py/blob/main/docs/source/installation.rst)

El perfil solicita un canal analógico CH1–CH4, la adquisición detenida desde el instrumento, encabezados desactivados y datos binarios enteros de uno o dos bytes. La lista de consultas está fijada en el perfil. La apertura de un proyecto se limita a cargar los datos existentes. Las operaciones que cambian ajustes y las salidas activas quedan fuera del perfil.

La recepción admite hasta 1.048.576 puntos por traza. El lector general admite respuestas de texto de 4 KiB y bloques binarios de hasta 8 MiB. Revisa el tamaño declarado antes de recibir el bloque y comprueba plazos y cancelación entre fragmentos. Ante un fallo en la comunicación, cierra el canal para impedir que una respuesta incompleta se reutilice.

La aplicación y CLI usan un proceso de controladores separado. El protocolo privado entre procesos admite encabezados JSON de hasta 256 KiB y cargas binarias de hasta 8 MiB. La misma lista explícita de consultas SCPI se aplica en el proceso del controlador. El proceso se termina si la llamada nativa queda bloqueada o se cancela. El protocolo limita los datos intercambiados y el plazo de cada llamada, mientras que la memoria interna de un controlador de terceros depende de ese controlador. El perfil guarda el backend, las versiones de Python y PyVISA y el indicador de aislamiento en la procedencia del registro. La API `open_visa` permanece disponible para adaptadores directos y pruebas con inyección explícita.

## Recorrido reproducible

```text
python -m signallab_pc experiment instrument-devices
python -m signallab_pc experiment instrument-capture --output instrumento-virtual.slproj
python -m signallab_pc experiment instrument-devices --visa --backend py --driver-python RUTA_ABSOLUTA
python -m unittest discover -s tests -p "test_instrument_*.py" -v
```

El simulador devuelve seis valores en voltios, comienza en −1,25 ms y utiliza 4 kHz de tasa de muestreo. El comando conserva la huella del bloque y el identificador del registro dentro del proyecto. Para listar recursos físicos de manera explícita, usá `instrument-devices --visa` con el backend correspondiente.

En el escritorio, abrí **Ingeniería experimental → Leer traza de osciloscopio**. Con el simulador seleccionado, pulsá **Leer traza** y abrí el gráfico desde el informe. Los marcadores y la tabla muestran el tiempo físico. **Usar señal en…** entrega a la herramienta de destino la secuencia discreta original con Fs, unidades y origen temporal.

En Windows pasaron 16 pruebas dirigidas. La comprobación de consola reabrió el proyecto y corroboró sus unidades y su reloj. Al repetir la captura con un límite inferior a seis puntos, el comando rechazó la traza y conservó el proyecto anterior byte por byte.

Las pruebas de escritorio comprobaron la igualdad con la API Python, la transferencia a la DFT y la conservación de la traza anterior cuando falla una lectura. La adquisición física se inicia desde la herramienta por pedido explícito. Los flujos pueden reutilizar un registro adquirido. Los perfiles para analizadores de espectro y fuentes de señal requieren validación independiente por modelo.

La integración aislada pasó 22 pruebas dirigidas en Windows. Un proceso Python externo con un adaptador VISA de prueba completó el descubrimiento y reprodujo la captura de seis valores con escala y reloj conocidos. Se comprobó el rechazo de una consulta de salida fuera del perfil, el transporte binario y la terminación del proceso ante una llamada bloqueada y ante cancelación. La calificación de los paquetes y las combinaciones físicas de controlador, backend y modelo permanece pendiente.

Se amplió la validación de respuestas y cierre: inventarios y versiones inválidos, bloque excesivo, comando fuera de perfil, rechazo antes de apertura, plazo restante y fallo de cierre sin ocultar el error original. La descripción de estos controles y la cobertura dirigida de los adaptadores está en [Seguridad operacional](SECURITY_AND_ROBUSTNESS.md).
