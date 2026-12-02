# Incorporar y reanudar campañas

En **Resultados → Incorporar campaña…**, elegí el `monte-carlo.json` o `campaign.json` que creó la herramienta. SignalLab verifica la definición, las semillas, las réplicas o corridas disponibles y sus huellas. El proyecto guarda un registro con el estado de la campaña, las métricas y un punto de control que identifica el tramo comprobado. [Informes científicos](SCIENTIFIC_REPORTS.md)

Seleccioná ese registro y abrí **Usar resultado en… → Reanudar campaña…**. Elegí el manifiesto de la carpeta original o de una copia íntegra. La app comprueba que coincidan la configuración y el tramo guardado. En Monte Carlo conserva los bloques completos. En comunicaciones también recupera un archivo de corrida cerrado antes de que quedara anotado en el catálogo. El resultado ampliado queda vinculado con su estado anterior.

La carpeta nativa conserva las réplicas y los archivos completos. Podés moverla junto al proyecto y seleccionarla en su nueva ubicación. El proyecto guarda huellas y parámetros para reconocerla. Si se interrumpe otra vez, los bloques verificados quedan disponibles para el próximo intento. Una campaña completa se verifica sin volver a ejecutar sus corridas.

## Desde la terminal

```shell
python -m signallab_pc project campaign --manifest estudio/monte-carlo.json --output parcial.slproj
python -m signallab_pc project campaign --manifest estudio/monte-carlo.json --session parcial.slproj --resume-record ID --output completo.slproj --csv replicas.csv
```

La salida JSON informa `completed` para las corridas verificadas y `executed` para las que se calcularon en esta invocación. Una corrida adoptada de un archivo íntegro suma a `completed`. `complete` también puede indicar que Monte Carlo alcanzó el objetivo de precisión antes de la cantidad máxima de réplicas.

## Desde Python

```python
from signallab_pc.project_campaign import prepare_campaign

captured = prepare_campaign(project, "estudio/monte-carlo.json")
partial_id = captured.publish(project)
resumed = prepare_campaign(project, "estudio/monte-carlo.json", prior=partial_id)
result_id = resumed.publish(project)
resumed.export_csv("replicas.csv")
```

Las comprobaciones usan el candado y los formatos transaccionales de los motores existentes. Guardá el proyecto y el CSV fuera de la carpeta reservada para los archivos de campaña. [Criterios del demostrador J](DEMONSTRATORS.md#j--recuperar-una-campaña-y-continuar)
