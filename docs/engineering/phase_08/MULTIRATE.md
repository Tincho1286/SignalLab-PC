# Cascadas con relojes racionales

**Sistemas LTI → Espacio de estados → Simular cascada multitasa** conecta de 2 a 8 modelos discretos en serie. El contrato de cada puerto identifica la cantidad de canales y sus unidades de amplitud. Se verifica el reloj del modelo y de cada señal de entrada antes de propagar estados. Los diagramas de realización históricos siguen disponibles para grafos de reloj común, incluyendo sus lazos algebraicos lineales acreditados.

El plan expresa cada relación de tasas como L/M, la razón `Fs siguiente / Fs anterior`. Las relaciones generan un tick exacto con aritmética racional. Los relojes comienzan en el primer instante del registro. En retención, una muestra que coincide con la actualización de la etapa receptora se entrega en ese mismo instante. La ecuación de estado usa primero la muestra de entrada para calcular la salida con el estado actual y después actualiza el estado. El puente no agrega un retardo artificial. Un bloque `z⁻¹` conserva su retardo en los ticks de su propio reloj.

Para cada puente se toma el intervalo hasta el último instante que produjo la etapa anterior. Se ofrecen retención, interpolación lineal sobre el registro y reducción de aliasing con el FIR polifásico de muestreo existente. Los últimos dos modos se calculan fuera de línea. Reducción de tasa por retención no filtra. Los cambios de reloj reindexan desde cero y conservan el instante inicial si estaba registrado. Si falta el instante absoluto en todas las entradas, el plan conserva el tiempo relativo al primer punto. Los modelos continuos se discretizan explícitamente antes de entrar en la cascada.

El perfil admite ocho canales por entrada o salida, 32 estados, 65.536 muestras por etapa, un millón de valores registrados en conjunto y un ciclo común de hasta un millón de ticks. L y M reducidos admiten valores hasta 128. La ejecución reserva memoria estimada, comprueba cancelación por bloques y guarda todos los productos en una transacción. Se guardan relaciones, orden, referencias de modelos, señales de entrada, estados iniciales y trayectorias. Un informe guardado se puede cargar para repetir la simulación.

## Recorrido reproducible

En Python, construí una solicitud con `CascadeRequest((StageContract(("V",), ("V",), (1,)), StageContract(("V",), ("V",), (-1,))), (ClockBridge(2, 3),))`. Llamá a `run_cascade(models, sources, request)` y persistí con `store_cascade`. Para la CLI, guardá `request.document()` e indicá los registros de los modelos en orden. Repetí `--input` si hay más de un canal.

```text
python -m signallab_pc state --session entrada.slproj --record MODELO1 --stage MODELO2 --input ENTRADA --request cascada.json --output simulacion.slproj
```

Para `T₁=0,1 s` y `T₂=0,15 s`, el tick es 0,05 s y los pasos son 2 y 3 ticks. Con `x₁[n+1]=0,5x₁[n]+1`, `x₁[0]=1` y `y₁=x₁`, la entrada de la segunda etapa por retención es `[1, 1.5, 1.875]` en los tiempos relativos `[0, 0.15, 0.30] s`. Un retardo de una muestra con estado inicial −1 da `[-1, 1, 1.5]`. El oráculo de FIR construye un núcleo Kaiser-sinc analíticamente y ejecuta la convolución después de insertar ceros. Se comprueban dimensiones y unidades incompatibles, reloj inconsistente, cancelación, modificación de resultados antes de guardar, reapertura y la equivalencia entre escritorio, Python y CLI sin Qt.

Las dependencias multitasa acreditadas son acíclicas y siguen el orden de la cascada. Los lazos algebraicos y ramas paralelas en un reloj se resuelven mediante el compilador de realizaciones. Un grafo general híbrido o con realimentación multitasa exige otra semántica de actualización.
