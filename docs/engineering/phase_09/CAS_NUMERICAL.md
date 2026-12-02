# Pasar resultados entre el CAS y métodos numéricos

Elegí una expresión o matriz en la hoja CAS y abrí **Usar expresión en…** o **Usar resultado en…**. Las mismas acciones aparecen al abrir el registro desde Resultados. [Demostrador con oráculos analíticos](DEMONSTRATORS.md#f--cas-cálculo-numérico-y-retorno-al-cas)

- **Derivación e integración.** La expresión puede tener una sola coordenada real continua. El destino la muestra como `x`. Por ejemplo, `t` se conserva como tiempo en segundos y `w` conserva sus unidades de frecuencia si el registro las declara.
- **Búsqueda de raíces.** Una ecuación se pasa como el residuo del lado izquierdo menos el lado derecho. Elegí un intervalo válido para buscar la raíz.
- **Álgebra lineal.** Una matriz de constantes definidas se carga como A o B. Si cargás B desde otra operación, el formulario selecciona Resolver A·X = B. Los coeficientes se representan con números complejos de doble precisión.

Los límites o puntos iniciales deben quedar en un mismo intervalo admitido por el CAS. El motor comprueba además cada evaluación, incluidos los puntos auxiliares de la derivada y las iteraciones de la búsqueda. Si el CAS conserva términos sin evaluar, parámetros libres o restricciones que el método no puede comprobar, SignalLab pide resolverlos primero. Las coordenadas discretas y las transferencias complejas conservan sus herramientas específicas.

Las condiciones pueden describir varias bandas separadas. Por ejemplo, una fórmula con `w < 1/10 o w > 1` se puede integrar entre −1 y 0, o entre 2 y 3. Para cruzar el hueco hace falta definir también la fórmula en esa región. En los extremos abiertos, la conversión usa el número representable que queda dentro del intervalo. Esto preserva condiciones exactas como `w < 1/10` al pasar a doble precisión.

Al editar una fórmula o una matriz importada se desvincula el campo de ese resultado CAS. Si se guarda la sesión antes de editar, la referencia sigue disponible al reabrirla. Al enviar el cálculo numérico de vuelta al CAS, se conserva su origen aproximado aunque se simplifique la presentación.

## Ejecución sin escritorio

```json
{"schema":1,"kind":"scalar","operation":"integrate","method":"gauss","settings":{"bounds":[[1,2]],"size":8}}
```

```shell
python -m signallab_pc project from-cas --session entrada.slproj --record ID --request operacion.json --output salida.slproj
```

Para matrices usá `{"schema":1,"kind":"matrix","operation":"solve"}` y agregá `--rhs-record ID_B`. El proyecto de salida conserva la solicitud que se calculó, los diagnósticos y los identificadores de origen.

En Python, `scalar_input` y `matrix_input` validan los resultados en el proceso simbólico aislado. `run_cas_scalar` y `run_cas_matrix` verifican la correspondencia con la entrada del proyecto y delegan la evaluación en los motores numéricos. Los adaptadores de guardado registran las dependencias con sus huellas.
