# Recepción SDR y grabación

En **Ingeniería experimental → Recepción SDR y grabación** se puede usar un tono virtual, reproducir SigMF o seleccionar un equipo físico detectado. La reproducción SigMF conserva la frecuencia central y el reloj del registro. El tono de prueba está a Fs/8 respecto del centro y tiene amplitud 0,5. Ambas fuentes pueden reproducirse al ritmo nominal o tan rápido como permita el procesamiento.

La captura termina al alcanzar las muestras solicitadas, al vencer su plazo, al finalizar la fuente o al pulsar **Detener y guardar**. La duración se convierte a muestras con la tasa efectiva. El proyecto guarda cada tramo continuo como una señal con su reloj y procedencia. Para una captura prolongada, elegí un archivo SigMF. Después de grabarlo, podés recuperar un intervalo mediante su referencia verificada. Ese intervalo queda ligado a la grabación en el proyecto.

Para observar y procesar muestras de forma continua, elegí **Ver en vivo sin guardar**. El espectro, la PSD, el waterfall, las componentes I/Q y la constelación se actualizan durante la recepción. El filtro digital o el traslado a banda base configurado se aplica a cada bloque. El modo conserva los búferes del visor en memoria y no crea registros en el proyecto ni archivos de muestras. Funciona hasta pulsar **Detener recepción**, hasta que la fuente finalice o una interrupción exceda los intentos de recuperación. Los plazos de respuesta del dispositivo y los límites de tamaño del búfer siguen vigentes.

## Usar SDR en el constructor de flujos

En **Flujos → Diagrama**, pulsá **Añadir SDR RX** o **Añadir reproducción**. Seleccioná el bloque y elegí en el inspector un equipo USB, Pluto o SoapyRemote por IP, un tono virtual, una señal del proyecto con Fs o una grabación SigMF. Las grabaciones se reproducen al ritmo nominal del registro. Cuando el cursor cambia sobre un puerto de salida, arrastrá hasta el puerto de entrada de otro bloque. **Iniciar flujo en vivo** abre el monitor de la rama seleccionada.

En **Ejemplos → En vivo · filtrar un tono y observar la DFT** el bloque FIR se calcula al iniciar. El tono virtual tiene Fs de 48 kHz y aparece en la DFT de 1024 muestras en el bin 128. Para probarlo con un registro o equipo, reemplazá la fuente en el mismo bloque. Las acciones **Añadir a Flujos** y **Reproducir en Flujos** también incorporan resultados guardados directamente al diagrama.

Conectá un FIR o IIR causal al puerto de sistema de un filtro en vivo. El H(z) puede venir del proyecto o prepararse mediante diseño FIR, RC y bilineal. El período debe coincidir con la Fs efectiva. Los bloques de filtrado, DDC/DUC, punto fijo y estados conservan su estado entre bloques y lo reinician al comenzar un segmento. El punto fijo procesa I y Q por separado con coeficientes reales. La simulación en vivo de estados admite una entrada y retención constante.

La DFT toma ventanas de N muestras y permite observar módulo, fase y bins sin normalizar. Una IDFT contigua conserva los índices. PSD, STFT y medidas usan ventanas de muestras. Normalización, wavelets y reconstrucción STFT procesan ventanas completas, habitualmente de 4096 muestras. Las últimas muestras incompletas de un segmento quedan fuera de esos cálculos. El filtro de catálogo **En vivo** muestra las operaciones disponibles y el inspector explica sus requisitos. Para estudios que dependen de todo el registro, utilizá la ejecución finita y luego reproducí una salida temporal con Fs.

## Preparar un equipo físico

Los instaladores x86-64 de Windows y Linux incluyen un entorno privado con Python, NumPy y SoapySDR. La 2.8.3 incluye los módulos de PlutoSDR, RTL-SDR, HackRF One y SoapyRemote. SignalLab selecciona ese entorno al abrir el receptor. En el portable se puede elegir un entorno externo. El entorno empaquetado carga los módulos en un proceso separado y conserva su inventario de versiones, huellas SHA-256 y licencias.

El acceso USB depende del sistema operativo. En Windows, PlutoSDR puede requerir el controlador de Analog Devices. RTL-SDR y HackRF pueden requerir que su interfaz USB esté asociada a WinUSB. En Linux, la cuenta necesita permiso sobre el dispositivo USB mediante las reglas de la distribución o del fabricante. La instalación de SignalLab es por usuario y no cambia esos permisos ni reemplaza controladores del sistema. [Analog Devices](https://developer.analog.com/docs/system-level/solutions/platforms/pluto/get-started/drivers.html) · [RTL-SDR Blog](https://www.rtl-sdr.com/rtl-sdr.quick.start.guide/) · [HackRF y permisos USB](https://github.com/greatscottgadgets/hackrf/blob/main/host/README.md)

Para un dataset binario sin metadata, la fuente **Grabación SigMF** ofrece **Importar binario I/Q**. Podés cargar un intervalo directamente o recuperar una referencia de un proyecto anterior, sin iniciar RX ni requerir hardware. La reproducción no retoca el reloj, los centros ni las amplitudes. Ver el [recorrido de interoperabilidad](SIGMF_STORAGE.md).

### PlutoSDR y PlutoSky R2

1. Para acceso USB directo, elegí **Equipo detectado**, pulsá **Buscar dispositivos** y seleccioná el Pluto. Para acceso por red, elegí **Red → PlutoSDR / PlutoSky** e ingresá la IPv4 o el nombre del equipo. El formulario propone `192.168.2.1`. La computadora tiene que poder alcanzar esa dirección.
2. Elegí **Automático** o un formato admitido por el controlador entre **CS8, CS12, CS16, CS32 y CF32**. Si los campos de sintonía están vacíos, el centro inicial es 433,92 MHz y la Fs se lee del Pluto. Escribí Fs solo cuando quieras cambiar la tasa del equipo.
3. Elegí **Ver en vivo sin guardar** e iniciá la recepción. Si el flujo abre pero no entrega muestras en el plazo de arranque, SignalLab informa el problema y libera el equipo. [Manual de PlutoSky R2 con Tezuka](https://blog.opensourcesdrlab.com/archives/plutosky-r2-tezuka-firmware-user-manual)

El informe **CS8 por libiio (Tezuka)** confirma IQ8 en el transporte del Pluto. El equipo entrega dos bytes por muestra compleja, uno por I y otro por Q. SignalLab divide los códigos con signo por 128 antes de procesarlos. Este modo está disponible por USB e IP tanto en recepción directa como en Flujos. [Implementación de referencia de Tezuka](https://github.com/F5OEO/SoapyPlutoPAPR/blob/master/PlutoSDR_Streaming.cpp)

En **Canal RX**, el PlutoSky usa `0` para RX1 y `1` para RX2. Con Tezuka en 1R1T, SignalLab conmuta la entrada física y verifica el selector que consulta el Dashboard. En 2R2T, SignalLab selecciona una pareja I/Q del flujo y confirma su canal en el visor. El campo `rx/rfinput` del Dashboard corresponde al selector 1R1T del firmware. Si activás la ganancia automática, podés elegir Lento, Rápido o Híbrido según los modos que anuncie el AD936x. [Conmutación de entradas de Tezuka](https://github.com/F5OEO/tezuka_fw/blob/main/board/tezuka/common/overlay_tezuka/root/switch_rfinput.sh) · [Variables del Dashboard](https://github.com/F5OEO/tezuka_fw/blob/main/board/tezuka/common/overlay_tezuka/root/api_controller.sh)

Para intentar **45 MS/s**, conectá el puerto Ethernet gigabit, elegí **Red → PlutoSDR / PlutoSky**, ingresá la IP de ese puerto y seleccioná CS8. Esa tasa requiere 90 MB/s de datos I/Q. Tezuka publica hasta 45 MS/s en IQ8 por Ethernet gigabit y hasta 14 MS/s por USB en configuraciones compatibles. La lectura mostrada por SignalLab permite comparar la tasa realmente recibida con Fs. [Firmware Tezuka](https://github.com/F5OEO/tezuka_fw) · [Puertos del PlutoSky R2](https://opensourcesdrlab.com/products/plutosky-r2)

### Otros receptores por red

En **Red → Servidor SoapyRemote**, escribí el host y puerto del servidor. Si el servidor tiene varios módulos, indicá la clave del receptor como `rtlsdr`, `hackrf` o `uhd`. El equipo remoto debe ejecutar SoapySDRServer.

**Automático** solicita CF32 al controlador. Podés elegir CF32 explícitamente o solicitar enteros con signo en CS8, CS12, CS16 y CS32. CS12 empaqueta I y Q en tres bytes por muestra compleja. Cada opción depende de los formatos anunciados por el canal. Fuera del modo IQ8 de Tezuka, esta selección define el formato entregado por el controlador a SignalLab. El enlace USB o IP usa el transporte propio del equipo. [Formatos SoapySDR](https://github.com/pothosware/SoapySDR/blob/soapy-sdr-0.8.1/include/SoapySDR/Formats.h) · [Documentación de SoapyRemote](https://github.com/pothosware/SoapyRemote/wiki)

## Visor y mediciones

**Abrir gráfico** abre el monitor en una ventana separada con las herramientas científicas transversales. Las opciones de la figura cambian entre FFT, PSD, waterfall, componentes I/Q temporales y constelación. El eje de RF suma la frecuencia central efectiva al desplazamiento de banda base. El visor conserva los niveles originales que lee el cursor del waterfall, incluso cuando el rango de colores los comprime.

El **ancho de banda del filtro RF** se aplica al iniciar RX y se confirma con la lectura del receptor. **Fs** determina el ancho del espectro digital. A 2,4 MS/s, la FFT muestra aproximadamente ±1,2 MHz alrededor del centro. El receptor puede admitir otros anchos del filtro RF según el modelo y el firmware. [Especificaciones de Pluto](https://developer.analog.com/docs/system-level/solutions/platforms/pluto/index.html)

- La FFT muestra amplitud lineal, dB relativos al pico o dBFS si la fuente declara una escala completa.
- La PSD se expresa en unidades de amplitud al cuadrado por Hz. Podés promediar todas las ventanas de un segmento continuo o indicar cuántas ventanas recientes incluir.
- La potencia digital se obtiene integrando la PSD por bins. El ancho ocupado al 99 % incluye los bins entre los percentiles 0,5 y 99,5 de esa distribución y su resolución está limitada por Δf.
- La potencia en dBm requiere una referencia de vatios por unidad de amplitud al cuadrado. Las muestras de un equipo sin calibración se mantienen en unidades digitales.
- La vista admite filtrado digital causal o traslado a banda base con diezmado antialias. El archivo o registro del proyecto conserva las muestras sin ese procesamiento.

## Recursos y recuperación

El Pluto usa un hilo dedicado para drenar el DMA a través de libiio por USB o IP. Puede mantener hasta ocho bloques I/Q preparados en la PC y solicita ocho búferes de DMA al equipo. Cada transferencia cubre aproximadamente 25 ms. La recepción, el análisis y el dibujo trabajan a sus propias cadencias. En el visor combinado, las filas del waterfall se cuentan desde la última ventana. El waterfall temporal usa segundos relativos a la última ventana e indica su índice en el visor.

**Detener y guardar** finaliza la adquisición y conserva las muestras recibidas. **Cancelar recepción** descarta la captura en curso y conserva los registros previos.

El visor físico usa ventanas espaciadas por omisión. La FFT conserva la misma resolución y ancho de banda, mientras que el promedio abarca las ventanas elegidas. Si el procesamiento se satura, RX continúa y el informe contabiliza las muestras omitidas por el visor. Los filtros reinician su estado en la próxima discontinuidad. La grabación usa su propia cola para conservar las muestras entregadas por el controlador.

El búfer predeterminado admite ocho bloques de hasta 32 MiB en conjunto. Para el waterfall y el promedio reciente se admiten hasta 2.097.152 celdas retenidas, con un máximo de 1.024 ventanas. El proyecto recibe hasta 4.194.304 muestras en memoria por adquisición. Si una duración supera ese límite con el reloj efectivo, la recepción solicita usar SigMF. La grabación admite hasta 64 GiB de muestras y comprueba el espacio para la etapa temporal y el archivo final. La reserva de memoria de la aplicación es una estimación de admisión compartida.

La detención manual confirma explícitamente el tramo recibido. Un fallo o una cancelación antes de la confirmación conserva cualquier archivo anterior y retira los datos temporales de la sesión. La salida SigMF contiene la causa de finalización y el estado del objetivo de muestras. La previsualización de bandas funciona con la última FFT completa y distingue registros demasiado cortos para la ventana elegida.

La captura disparada con pretrigger queda pendiente de un contrato de origen y latencia que pueda validarse con el transporte real. La calificación física y la comprobación del proceso de controladores en los paquetes se registran en WP-05 y WP-10. Si el controlador vence su plazo y se cierra, el monitor intenta volver a abrirlo. Un cambio de Fs o un reinicio de transporte se informa como segmento nuevo con pérdida de duración desconocida. En automático se vuelve a leer la Fs del equipo. Las grabaciones finitas conservan su comportamiento transaccional ante errores. Se conceden 250 ms adicionales al intercambio entre procesos después del plazo nativo. El controlador estándar de Pluto dispone de al menos 5,5 s por bloque porque la espera interna de libiio puede superar el tiempo solicitado a SoapySDR. La cancelación interrumpe la espera por el proceso de controladores.

## Recorrido reproducible

**Transmitir (TX) / loopback…** permite elegir una señal temporal del proyecto y un destino USB, Pluto por IP, SoapyRemote o loopback digital. **Consultar canales TX disponibles** ofrece los índices que admite el equipo. El adaptador IIO de PlutoSky con Tezuka admite una salida por ráfaga en 1R1T o 2R2T si el dispositivo expone el canal. La ruta 1R1T verifica el selector físico y lo restaura después de detener TX. [Selector TX de Tezuka](https://raw.githubusercontent.com/F5OEO/tezuka_fw/main/board/tezuka/common/overlay_tezuka/root/switch_rfoutput.sh) Para TX físico se exige ganancia manual, centro explícito, Fs coincidente, amplitudes I/Q normalizadas, selección de canal y confirmación individual. La ráfaga tiene hasta 1.000.000 de muestras y un segundo nominal; el control de detención interviene entre llamadas del controlador y el proceso limita las llamadas bloqueadas. El indicador distingue loopback digital de TX físico. La herramienta genera un comprobante; solo en modo virtual genera además un registro RX de loopback. No se califica hardware físico mediante este recorrido.

```text
python -m signallab_pc experiment capture --rate 8192 --center-hz 433e6 --samples 65573 --output recepcion.sigmf
python -m signallab_pc experiment capture --replay recepcion.sigmf --samples 257 --output recuperada.slproj
python -m signallab_pc experiment transmit-burst --session recuperada.slproj --record ID_DEL_REGISTRO --confirm-transmission --output loopback.slproj
python -m unittest discover -s tests -p "test_sdr_*.py" -v
```

En Windows, las 23 pruebas dirigidas cubrieron el adaptador simulado, plazos y discontinuidades, DDC con conservación del registro, PSD e integración respecto de un oráculo tonal, grabación y recuperación. Dos pruebas de escritorio abrieron la figura desde la cabecera estándar, comprobaron las cinco vistas y rechazaron una grabación que cambió después de guardarse. El recorrido CLI confirmó 65.573 muestras en SigMF, contrastó su reproducción con una exponencial compleja independiente y comprobó una copia en formato real.
