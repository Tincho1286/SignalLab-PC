# Instrumentos RF por USB o serie

En las compilaciones con el controlador integrado, abrí **Herramientas → Instrumentos RF por USB o serie** y elegí el modelo. SignalLab incluye pySerial. El equipo debe aparecer como puerto serie del sistema.

1. Conectá el instrumento con un cable de datos. Para USB seleccioná el modo de consola del equipo y dejá la velocidad en 115200. Si usás un adaptador UART, elegí la velocidad que tenga configurada el instrumento.
2. Pulsá **Buscar puertos** y elegí el puerto correspondiente. En Windows suele tener un nombre como COM3. En Linux puede aparecer como /dev/ttyACM0 o /dev/ttyUSB0. La búsqueda solo enumera los puertos. Si hay varios, compará la lista antes y después de conectar el equipo.
3. Indicá el intervalo en Hz y la cantidad de puntos. **Medir y guardar en Resultados** abre el puerto, comprueba el protocolo y realiza el barrido. Los VNA emiten una señal de prueba durante la medición.

| Equipo | Conexión para medir | Datos |
| --- | --- | --- |
| [tinySA y tinySA Ultra](https://tinysa.org/wiki/pmwiki.php?n=Main.USBInterface_) | Consola serie por USB | Nivel en dBm por la entrada LOW |
| [NanoVNA-H/H4](https://github.com/DiSlord/NanoVNA-D) | Consola serie por USB. UART si el modelo y el firmware exponen la misma consola | S11 y S21 |
| [NanoVNA V2](https://nanorfe.com/nanovna-v2-user-manual.html) y LiteVNA compatible | Puerto serie virtual por USB con protocolo binario V2, variante 2, versión 1 | S11 y S21 sin calibrar |

En el tinySA Ultra el modo de disco sirve para transferir archivos. Para medir elegí la consola. Para usar un enlace inalámbrico que exponga un puerto serie, el puente debe transportar la misma consola del equipo y aparecer en la lista de puertos. Una conexión Bluetooth sin puerto serie requiere otro adaptador.

Si el puerto está ocupado, cerrá el programa que lo esté usando. Si el equipo aparece en el sistema pero el puerto no se abre, revisá los permisos de acceso. Para reutilizar una medición guardada en Touchstone, usá la importación de redes RF.

Los SDR usan su propio controlador. Los USRP requieren UHD y SoapyUHD. Los osciloscopios compatibles con VISA se conectan desde su herramienta de instrumentación.
