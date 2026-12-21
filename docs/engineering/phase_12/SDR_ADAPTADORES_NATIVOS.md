# SDR · Conmutación, memoria y cierre de flujos

## Comportamiento observado y correcciones

El adaptador de Pluto guardaba la entrada original al abrir el equipo y la restauraba incondicionalmente al salir. En 1R1T ahora consulta la selección efectiva antes de conmutar y respeta los cambios posteriores realizados por otro controlador. Si cambia el modo de canales, solicita volver a detectar el dispositivo. Una conmutación incompleta se revierte durante el cierre si sigue vigente el modo original.

La validación previa de la memoria compartida estaba en el proceso que recibe los comandos. El adaptador comprueba también la capacidad, continuidad y permiso de escritura de la región antes de arrancar el lector. Rechaza lecturas sin flujo activo, activaciones duplicadas y tasas informadas fuera del intervalo del adaptador. La comprobación de tamaño se realiza al asignar el anillo, fuera del bucle de adquisición.

Si SoapySDR rechazaba la orden de detener el flujo, el proceso conservaba el estado activo. Ahora bloquea la entrada y salida de muestras desde la solicitud de parada y mantiene pendiente el cierre del dispositivo. La salida de Pluto pierde la autorización incluso si falla el apagado. El adaptador conserva la ruta necesaria para reintentar la limpieza y verifica la dirección del búfer antes de copiar.

## Evidencia local de Windows

Se utilizaron controladores simulados y búferes en memoria. Las pruebas incluyen carga del proceso de controladores fuera del paquete, canales físicos simulados, escalas CS8 y CS16, discontinuidades, cambio de reloj, cola llena, cancelación, cierre fallido y reintentos. Se comprobaron los valores complejos y los datos que debían permanecer intactos en el destino. No se conectaron receptores reales ni se emitió radiofrecuencia. El ensayo no acredita una tasa sostenida de adquisición física.

Con la raíz del repositorio, `tools` y `tests` en `PYTHONPATH`, y `COVERAGE_CORE=ctrace`, se ejecutaron los siguientes comandos.

```powershell
python -B -m coverage run --branch --source=signallab_pc/assets --data-file=../phase12-pluto-35fe -m unittest test_native_pluto test_native_soapy test_pluto_stream_contracts test_pluto_output_interlocks
python -B -m coverage report --data-file=../phase12-pluto-35fe -m --include=*native_pluto*,*native_soapy*
python -B -m unittest test_sdr_acquisition test_sdr_adapters test_sdr_isolation_contracts test_sdr_transmission
python -B tools/check_static.py
```

Pasaron 73 pruebas del primer grupo, 75 del segundo y el control estático de 703 archivos. El primer grupo recorrió todas las líneas y ramas de los dos archivos medidos.

| Archivo | Líneas | Ramas |
| --- | ---: | ---: |
| native_pluto.py | 619/619 | 280/280 |
| native_soapy.py | 550/550 | 298/298 |

Al alinear las líneas idénticas y ambos extremos de cada arco con el diagnóstico integral de Windows `4316496`, el grupo de adaptadores recorrió 89 líneas y 70 ramas que entonces figuraban pendientes. Es una comparación local. La calificación global requiere otra medición sobre el mismo candidato limpio en Windows y Linux.
