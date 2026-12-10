# SignalLab Engineering 2.9.0 Preview · guía de aceptación funcional

Esta guía acompaña la revisión del propietario posterior a la publicación. No sustituye las comprobaciones automáticas ni supone que la Fase 11 esté cerrada. La distribución LTS 2.0.x se conserva separada. Para verificar la actualización y trabajar con proyectos existentes, utilizá una copia de un proyecto y conservá tu instalación anterior hasta confirmar el resultado.

## 1. Recorridos, formularios e informes

- Abrí el programa desde el portable y el instalador de cada sistema que utilices. Comprobá que la pantalla de inicio desaparezca cuando el escritorio esté listo, no antes.
- Abrí la Biblioteca y distintas herramientas desde Inicio. Alterná las variantes de Fourier, filtrado, análisis de sistemas, muestreo y métodos numéricos. Las opciones algebraicas disponibles son el punto de partida; elegí explícitamente un método numérico cuando sea necesario. La selección no debe provocar recortes o pérdida de controles activos.
- Utilizá los menús a tu resolución y escala habituales, incluyendo 1366×768 si está disponible. Cambiá de tema, abrí los selectores, la ayuda con F1, los informes y las figuras. La apertura de un gráfico no debe bloquear la acción principal ni ocultar los controles del inspector.
- Ingresá un dato inválido de un campo avanzado (por ejemplo, longitud de DFT negativa). El formulario debe identificar el dato y su restricción, conservar los restantes y aceptar la corrección. No debe publicar un resultado parcial.

## 2. Fourier y fórmulas exactas

| Herramienta | Datos | Resultado de referencia |
| --- | --- | --- |
| Serie discreta, método algebraico | `Cos(pi*n/4)`, N=8, origen 0 | Dos coeficientes de valor 1/2, en clases de k=1 y k=7 módulo 8; los demás son cero. El informe contiene a[k] en función de k y permite reutilizarlo en CAS. |
| DTFT algebraica, directa | `Cos(pi*n/4)` entre `-oo` y `oo` | En un período [-π,π) hay impulsos de área π en ±π/4. La fórmula se repite cada 2π. No es una suma infinita pendiente de resolver. |
| DTFT algebraica, directa | `sin(0.5*pi*(n-4))/(pi*(n-4))` entre `-oo` y `oo` | Banda ideal de módulo 1 cuando \|ω\|<π/2, fase −4ω, valor medio en los cortes y cero fuera. Se conserva el valor del seno cardinal en n=4. |
| Correlación algebraica | Autocorrelación bilateral de `Step(t)-Step(t-1)` | Triángulo max(0,1−\|τ\|), con soporte [-1,1], expresable por tramos, máximo 1 en τ=0. El gráfico y el CAS conservan el mismo resultado. |

Comprobá que las fórmulas se puedan enviar al CAS desde Resultados, que los gráficos correspondan a la versión exacta y que las operaciones numéricas no se confundan con una fórmula cerrada. En los espectros de líneas, los tallos representan áreas de impulsos, no una función ordinaria de altura finita.

## 3. CAS

1. Escribí `solve(x^4+444.3*x^3+2467000*x^2+526200000*x+1.403e12,x)`. El conjunto de cuatro raíces debe aparecer legible. Los pares aproximados son −122.403006651 ±1198.64342858i y −99.7469933488 ±978.000329673i.
2. Abrí **Ver forma exacta** y ejecutá `approx(r1,16)` usando la referencia real de la celda. La aproximación no debe reemplazar el resultado exacto guardado.
3. Probá `solve_real(x^2-2,x)`, `poly_roots((x-1)^2*(x+2),x)` y un sistema por `linsolve([x+y=3,x-y=1],[x,y])`. Los conjuntos distinguen dominio y multiplicidades. La solución matricial lineal corresponde a x=2, y=1.
4. Usá `assume(q>0)` y después `sqrt(q^2)`. Devuelve q bajo el supuesto. Una asignación incompatible se rechaza sin alterar los resultados anteriores.
5. Buscá comandos por su nombre o alias. Revisá la ayuda de argumentos, incluidos operadores lógicos, matrices, funciones hiperbólicas y transformadas. Guardá una sesión con resultados exactos y reabrila para comprobar referencias y supuestos.

## 4. Flujos y visualización SDR

Primero probá sin equipo físico. Generá en Señales la secuencia `exp(i*pi*n/8)+exp(i*pi*n/2)` de 16 muestras desde n=0. En Filtros, definí una respuesta digital `where(abs(w)<=pi/4,1,0)` sobre un ciclo completo. Guardá H(w) en Resultados.

En Flujos, conectá la señal al primer puerto del bloque **Filtrar en frecuencia por ventanas**, H guardada al segundo y elegí una longitud FFT N=16. El resultado debe ser `exp(i*pi*n/8)`, salvo error numérico despreciable. Conectalo a una DFT o a una gráfica temporal. El bloque trabaja mediante FFT, producto por H compleja e IFFT en ventanas independientes; es convolución circular por ventana, no un FIR causal con memoria entre ventanas. Para este último caso se conserva el bloque FIR/IIR por registros o en vivo.

Con recepción virtual o un SDR compatible:

- Iniciá una vista en vivo, fijá los cursores A/B en el espectro y observá varios refrescos. Deben permanecer en las frecuencias elegidas hasta que los muevas, mientras se actualiza su lectura.
- En el waterfall, una lectura fijada conserva la frecuencia y la posición vertical de la ventana; su valor de celda puede actualizarse con los nuevos datos.
- En **Constelación I/Q**, verificá escalas simétricas y que el zoom manual no sea reemplazado inmediatamente por el autoajuste.
- Cancelá la recepción y comprobá que el dispositivo se libere y quede disponible para iniciar otra sesión. Las pruebas físicas dependen del equipo, firmware, biblioteca y puerto; esta guía no exige transmitir RF.

## 5. Distribución y compatibilidad

- Desde 2.8.8 Preview, habilitá el canal Preview y comprobá la notificación de 2.9.0. El canal Stable/LTS debe permanecer en la familia 2.0.x.
- Verificá los instaladores y portables de Windows y Linux. Si actualizás una instalación, conservá una copia de tu proyecto; comprobá que la aplicación se cierre correctamente cuando autorizás instalar la actualización y que el proyecto vuelva a abrir.
- No se requiere aprobar escalados de interfaz específicos para la publicación automática. Informá recortes, fuentes, fallos de hardware o incidencias de sesión observadas en tu escritorio para tratarlos en una 2.9.x.

## Cómo informar un resultado distinto

Incluí sistema operativo, versión, herramienta y variante, fórmula o datos de entrada, unidades, resultado esperado y el resultado observado. Para SDR, agregá dispositivo, transporte, tasa de muestreo y formato I/Q. Si existe, adjuntá un diagnóstico o captura de pantalla sin datos personales. La aceptación de esta Preview, la autorización de merge a main y el inicio de la Fase 12 son decisiones separadas.
