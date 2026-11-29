# Simulación de diagramas lineales

El editor histórico sigue siendo la entrada de diagramas SISO. Después de analizar un diagrama, abrí **Usar sistema en… → Simular los estados internos del diagrama**. La acción prepara un modelo de estados y lo carga en la simulación. En un diagrama discreto se conserva su período cuando ya está definido. Si el diagrama no tiene reloj, se pide el período de actualización en segundos.

La compilación utiliza una realización por bloque de transferencia propia y causal. Conserva también los estados de memoria definidos con integradores o retardos, aunque un modo desaparezca al reducir la transferencia global. La transferencia simbólica entre entrada y salida supone estado inicial nulo. Para simular un estado inicial no nulo se asignan valores al modelo generado. El registro muestra el tramo de coordenadas asignado a cada bloque. Una transferencia ingresada en un bloque se reduce a su expresión racional, de modo que el diagrama conserva los estados de esa realización concreta.

## Orden directo y lazos

La asignación de un bloque instantáneo se calcula después de sus dependencias. Un retardo o integrador puede romper la dependencia instantánea sin eliminar la realimentación dinámica. Para los lazos algebraicos lineales, las conexiones definen `w = P v + Q u` y los bloques satisfacen `v = C x + D w`. Se resuelve `(I − DP)v = Cx + DQ u` con los estados presentes. Se informa y rechaza un sistema singular o demasiado mal condicionado. El umbral inicial del recíproco de la condición en norma 2 es `1e-10`. El perfil admite hasta 128 bloques, 512 conexiones y 128 estados con dominio y reloj comunes.

## Reproducción sin Qt

```python
from signallab_pc.realization_state import compile_realization, store_realization_model

compiled = compile_realization(graph)
initial = compiled.initial({4: [2]})
time, output, states = compiled.model.simulate([0, 0, 0], step=0.25, initial=initial)
receipt = store_realization_model(project, compiled)
```

La CLI usa el JSON editable del diagrama y guarda una sesión SignalLab.

```text
python -m signallab_pc realization --diagram circuito.json --output estado.json
```

## Evidencia inicial

En Windows aprobaron 17 casos de realización y regresión del editor. Los oráculos incluyen una ganancia realimentada de 2/3, un lazo algebraico singular, un lazo mal condicionado, la respuesta natural de un integrador con realimentación y un modo interno oculto detrás de una ganancia cero. La CLI compiló `2/(s+3)` sin importar Qt y validó la sesión cotejando tres frecuencias. El alcance multitasa, los puertos adicionales y los perfiles de ejecución quedan pendientes.
