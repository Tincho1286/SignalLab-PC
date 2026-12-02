# Grabación experimental e interoperabilidad SigMF

La interfaz acepta un par `.sigmf-meta` / `.sigmf-data` y archivos TAR `.sigmf` sin compresión. El lector trabaja con un canal en datasets conformes. Conserva el documento, sus capturas y anotaciones. Los campos de extensiones opcionales se preservan al copiar el archivo. Las extensiones obligatorias desconocidas, los datasets con cabeceras intercaladas, los enlaces, los archivos comprimidos y los contenedores con múltiples pares requieren otra ruta de importación. [Especificación SigMF](https://sigmf.org/)

## Tipos de muestras y reloj

`IQEncoding` admite muestras reales o complejas, con enteros firmados o sin signo de 8, 16 y 32 bits y flotantes de 32 y 64 bits. En los tipos complejos, I va primero y Q después. Para más de 8 bits, el tipo declara el orden de bytes `_le` o `_be`. Por ejemplo, `ci16_le` contiene dos enteros de 16 bits por muestra I/Q. La conversión explícita es `amplitud = (código − code_offset)·scale`. La codificación inversa redondea los enteros al más cercano con empates al par. Los valores que excedan el rango del tipo se rechazan. Cuando SigMF solo especifica un formato entero, los valores se interpretan como cuentas.

El reloj de un SigMF se toma de `core:sample_rate` o de una tasa explícita pedida al usuario. Un archivo I/Q sin metadatos requiere formato, escala y reloj ingresados. La frecuencia central permanece desconocida cuando falta. Cada captura registra el índice de archivo, el índice original cuando se conoce, frecuencia y marca UTC. El lector separa los cambios de configuración y discontinuidades. Los análisis que exigen un solo registro continuo pueden seleccionar un intervalo contenido en un segmento.

## Extensión opcional `signallab` 1.0.0

Los archivos nuevos declaran esta extensión como opcional en `core:extensions`. Los campos globales `signallab:amplitude_units`, `signallab:scale` y `signallab:code_offset` describen unidades y escala. Cada captura usa `signallab:first_index`, `signallab:context`, `signallab:discontinuity` y `signallab:lost_before` según el contrato experimental. Esto conserva índices científicos negativos, ganancia, calibración, relojes y pérdidas de cantidad desconocida. Las herramientas que leen solo SigMF Core acceden a los mismos códigos y a `core:frequency`, `core:sample_rate`, `core:datetime` y `core:global_index` cuando se representan con Core. [Contrato experimental](EXPERIMENTAL_CONTRACTS.md)

## Integridad y límites

- El lector abre archivos regulares. El par se deriva por nombre de base junto a la metadata. La lectura de TAR inspecciona solo miembros regulares del par validado y sus directorios. Verifica antes de admitir muestras el tamaño, las versiones, el reloj, los índices, la geometría y el SHA-512 declarado. Cuando falta el hash de origen se calcula una huella y se informa `hash_declared = false`.
- La verificación inicial registra SHA-256 por tramos de 1 MiB. Las lecturas parciales vuelven a validar los tramos que alimentan las muestras, incluso si se modificó el archivo sin cambiar la marca de tiempo. Se usa lectura por posición con un bloque reciente en memoria. El límite de tamaño admite hasta 64 GiB de dataset, sujeto a una reserva de trabajo y al espacio disponible. El intervalo para un `Signal` admite hasta 16.777.216 muestras. La metadata admite hasta 4 MiB y 4.096 capturas y anotaciones.
- La escritura acumula bloques en un archivo temporal. Al finalizar, se empaqueta la metadata y se copian los códigos comprobando su SHA-512. Tras sincronizar el archivo, se sustituye la grabación de destino de forma atómica. La operación puede requerir espacio para dos copias del dataset hasta terminar. Cancelar la edición, agotar el disco o recibir un error de I/O conserva el archivo previo. El temporal de una sesión que termina sin finalizar se descarta. La recuperación del registro validado anterior usa la misma ruta de apertura.
- La opción de copiar a `.sigmf` empaqueta los códigos sin recodificarlos y conserva el documento completo. La copia puede cambiar su serialización JSON y su hash de metadata. Los datos mantienen el SHA-512. Las referencias de proyecto conservan tamaño, Fs y huellas de datos y metadata. Para resolver una referencia movida se elige el archivo explícitamente y se verifica con `verify_sigmf_reference`.

## Uso por consola

```text
python -m signallab_pc experiment sigmf-import --input grabacion.sigmf --start 0 --stop 4096 --output intervalo.slproj
python -m signallab_pc experiment sigmf-export --session intervalo.slproj --record ID --datatype cf32_le --output intervalo.sigmf
python -m signallab_pc experiment sigmf-copy --input entrada.sigmf-meta --output copia.sigmf
```

`--stop` es el desplazamiento final excluido. `--rate` aporta Fs al importar una metadata sin tasa. El archivo `.slproj` guarda el intervalo como `Signal` junto con la referencia verificada.

## Evidencia de interoperabilidad

`tools/verify_sigmf_interop.py` generó un par con SigMF-Python 1.14.0, comprobó en SignalLab las cuatro muestras I/Q a 4.096 Hz y 433 MHz, y validó con SigMF-Python la copia y un archivo exportado por SignalLab. La comprobación abarcó muestras exactas, marca UTC, frecuencia central, anotaciones e integridad. El SHA-512 del dataset de referencia comienza con `951ea070bdc8a549c`. La biblioteca se usó en el entorno de calificación como referencia independiente. [SigMF-Python 1.14.0](https://pypi.org/project/SigMF/1.14.0/) · [Formato y API](https://sigmf.readthedocs.io/en/latest/quickstart.html)

En Windows también aprobaron 16 pruebas dirigidas con códigos binarios conocidos, segmentación, archivos inconsistentes, límite de recursos, cancelación y conservación de la grabación previa. Cobertura local de líneas y ramas: `iq_encoding` 76/77 y 31/32, `sigmf_metadata` 153/165 y 73/84, `sigmf_storage` 341/358 y 108/126.
