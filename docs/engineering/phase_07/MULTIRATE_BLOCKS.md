# Cambio causal de tasa y procesamiento por bloques

La variante FIR centrada existente conserva su reloj y el tratamiento de bordes. Las variantes por bloques usan sistemas causales y mantienen el retardo. El primer instante del resultado polifásico es el de la entrada más la fase en muestras de la rejilla intermedia. Cada salida comienza con índice local 0 y conserva el índice original de entrada y las tasas e instantes de cada etapa.

## Polifásico

Los factores L y M son enteros positivos. En el índice de salida k, se evalúa la suma de x[j]·h[kM+p−jL] para los coeficientes que existen. p es la fase de decimación y cumple 0 ≤ p < M. El estado guarda las últimas muestras útiles, las consumidas y la próxima fase. La opción de cola elige si se completa la convolución finita al terminar la entrada. La API permite un historial inicial y devolver el estado como documento.

## CIC

El decimador aplica N integradores a tasa alta y N peines de retardo D a tasa baja. El interpolador aplica primero los peines e inserta el valor a la fase seleccionada en la rejilla alta. Se admite aritmética entera exacta o complemento a dos modular. Con estado y entrada iguales, el resultado tiene la misma palabra cualquiera sea el corte de los bloques.

La ganancia continua del decimador es (R·D) elevado a N y la del interpolador es ese valor dividido por R. El crecimiento se expresa como el techo del logaritmo en base dos de esa ganancia. Los desbordes de integradores y peines se informan por separado. Si se activa el compensador, se agrega un FIR a la tasa baja. Su objetivo aproxima la inversa de la magnitud hasta el fin de paso seleccionado. El intervalo debe quedar antes del primer nulo.

## Ejemplo D. Verificar una partición distinta

```python
from signallab_pc.cic import CICPlan, cic_block

plan = CICPlan('decimate', 4, 3)
x = [1] * 64
complete = cic_block(plan, x)
first = cic_block(plan, x[:7])
second = cic_block(plan, x[7:], first.state)
assert first.codes + second.codes == complete.codes
assert second.state == complete.state
assert complete.codes[-1] == 64
```

Para la cadena, construí un `RatePipelineRequest` con uno o más planes `PolyphasePlan` o `CICStage`. La entrada debe ser un `Signal` discreto con Fs. El resultado entrega la señal, los FIR auxiliares y los estados finales y códigos enteros de las etapas CIC.

```shell
python -m signallab_pc dsp rate-stream --request cadena.json --signal entrada.slbin --output resultado.slproj
```

El plan guarda la forma de cada etapa y el tamaño de bloque. Admite hasta ocho etapas y 262.144 muestras acumuladas de entrada y salidas intermedias. Reporta conteos de productos, sumas, restas y memoria de estado; no aproxima ciclos de CPU de un microcontrolador. Cuando se cancela, la función de bloque deja su estado de entrada intacto.
