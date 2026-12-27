# Calificación matemática de transformadas

## Fase cuadrática y convergencia de series · RC2

La DTFT inversa de `cos(w^2)` tardó 44,663 s y dejó una integral pendiente en una ejecución local de Windows sobre `3e3c086`. Tras el cambio de `868b089`, una ejecución equivalente tardó 0,674 s y devolvió una expresión exacta. Son tiempos individuales del motor con las dependencias cargadas. La prueba de `test_algebraic_carriers` compara 27 muestras con cuadratura independiente, incluyendo un impulso espectral, fases de ambos signos y tres orígenes de período. También reabre el resultado en el CAS.

En Z bilateral, las condiciones de las dos colas de `a^n` son incompatibles. Para un radio positivo, el producto de los dos cocientes es 1 y ambos tendrían que ser estrictamente menores que 1. El cambio `e998023` reconoce esa contradicción sin asignar un valor al parámetro. En cambio, `a^n*Step(n)+(2*a)^n*Step(-n-1)` admite |a| < |z| < 2|a| cuando a ≠ 0. La prueba contrasta el resultado con dos sumas geométricas en z = 3i para a = −2.

El cambio `e4990fe` permite invertir las series de Lerch con desplazamiento real negativo no entero. Para j ≥ 0 entero, j + desplazamiento nunca es cero en esos casos. Se verificaron las muestras a ambos lados del origen, el soporte y el rechazo de desplazamientos que producen un polo en un índice entero.

## Z numérica · Fase del registro y ponderación radial

Para un registro con primera muestra en n₀, la evaluación sobre z = r exp(iω) separa la ponderación r⁻ⁿ, la fase debida al origen y la suma sobre índices locales. El motor utiliza la misma reducción angular que la DTFT. En una muestra unitaria en n = 2⁵³−1, evaluar en ω = π devolvía aproximadamente 0,381 − 0,925i. El resultado correcto es −1.

La ponderación se calcula con la potencia directa cuando el factor es normal y finito. En los extremos se separan mantisa y exponente binario antes de redondear el producto. Así se recupera, por ejemplo, 10³⁰⁰·2⁻¹²⁰⁰ ≈ 5,80771 × 10⁻⁶². Se rechazan los productos que desbordan o se anulan por completo al convertirse a doble precisión. Las muestras nulas permanecen en cero.

El escritorio conserva el reloj, las unidades de amplitud, el índice inicial y la longitud de la entrada en los metadatos de la Z numérica de un registro. La frecuencia de salida se mantiene en rad/muestra. La integral numérica comunica el exceso de rango del integrando y la Laplace remite los trenes de impulsos a la vía algebraica.

En Windows pasaron 34 pruebas dirigidas de transformadas, coordenadas y reutilización desde el escritorio. Se verificaron 23 ramas y 24 líneas que figuraban pendientes en el diagnóstico 4316496. El resultado es local y se limita a las rutas medidas.

```powershell
python -B -X utf8 -m coverage run --branch --source=signallab_pc --data-file=../phase12-numeric-f1b2 -m unittest test_numeric_transform_paths test_sample_coordinates test_workbench_fourier_variants.FourierVariantContracts.test_both_directions_expose_the_method_on_z_and_laplace test_workbench_transform_reuse
```

## Convergencia sobre el círculo unitario

Las herramientas Z y DTFT comparten la comprobación de convergencia de las series de potencias recíprocas. La ausencia de un anillo abierto de convergencia de Z no descarta una serie convergente sobre el círculo unitario. El informe, el CAS y la vista de frecuencia conservan las restricciones de la serie. Para las colas en las que el cociente de muestras sucesivas en dirección al infinito tiene límite de módulo mayor que uno, la DTFT ordinaria diverge. El caso de módulo uno requiere otro criterio.

| Secuencia bilateral | Comprobación independiente |
| --- | --- |
| `1/(1+abs(n))` | La serie armónica diverge en múltiplos de 2π. En π, la serie alternada da 2 ln(2) − 1. |
| `1/(1+abs(n))^2` | En cero, la suma de los recíprocos de cuadrados da π²/3 − 1. En π da π²/6 − 1. |

La evaluación vectorial usa el logaritmo y la función de Spence para los polilogaritmos de orden uno y dos. Cerca de cero utiliza nueve términos de la serie para evitar la pérdida de precisión al calcular 1 − z. Los otros órdenes mantienen la evaluación de precisión extendida. Cuando la derivada incluye un término singular en una resonancia, se conserva la respuesta y se deja el retardo sin determinar en ese punto.

En una ejecución local de Windows, analizar la segunda señal en 4097 frecuencias entre −π y π tomó 1,14 s una vez calculada Z. La referencia sumó los índices desde −262144 hasta 262144 agrupándolos por residuo módulo 4096 antes de la FFT. La diferencia máxima de 7,629351 × 10⁻⁶ quedó dentro de la cota de ambas colas, 2/262144. El tiempo corresponde a una medición puntual. La prueba de regresión controla la exactitud sin imponer ese tiempo al equipo.

Para repetir las comprobaciones de transferencia entre herramientas, ejecutar `python -m unittest discover -s tests -p test_z_fourier_boundary.py`.

## Límites laterales y productos con distribuciones

En las ramas de una función por tramos, evaluar la condición en el extremo podía devolver el mismo valor para ambos límites. En la aproximación lateral se usa una distancia positiva $h$ y se selecciona la expresión vigente al acercarse por $a-h$ o $a+h$. Si no se puede determinar el tramo, se informa la limitación. Para completar indeterminaciones continuas se exige un valor común finito. Una oscilación acotada sin límite queda excluida.

En índices enteros, el escalón o el tramo decide primero qué expresión se evalúa. La extensión se aplica al coeficiente seleccionado. La prueba de energía con `sin(pi*n)/sin(pi*n/2)*Step(n)` comprueba que el valor en el origen sea 2 y que las muestras anteriores aporten cero.

La integral de un impulso ponderado requiere continuidad del peso en la posición del impulso. Para su derivada de orden $m$ se comprueban las derivadas hasta ese orden y se aplica la regla del producto al peso y al núcleo de transformación. Por ejemplo, cerca del origen $|t-2|=2-t$. Al multiplicar por la segunda derivada de Dirac de argumento $-2t$, la escala aporta $1/8$ y el núcleo de Laplace da $(s^2+s)/4$.

Las pruebas en `tests/test_local_limits.py` incluyen intervalos semiabiertos, polos activos solo en un lado, recortes de trenes, saltos, derivadas, cruces de cortes de rama y la unión de los extremos de un período de DTFT. La prueba de `tests/test_discrete_singular_support.py` contrasta el cálculo numérico y el algebraico en el caso discreto.

Para una integral ordinaria en un intervalo real finito se separan los tramos que el motor puede identificar. Por ejemplo, integrar `where(t<0,1/t,0)` entre −1 y 1 da una divergencia hacia −∞. El lado positivo no aporta área. El mismo intervalo con `where(t<0,1/sqrt(-t),0)` da 2. Cuando hay divergencias de signos opuestos, la suma no se interpreta como valor principal.

## Inversa continua de trenes filtrados

El reconocimiento de trenes periódicos admitía pesos exponenciales y transformadas de pulsos compactos. Al aplicar una máscara por bandas en frecuencia, la inversa llegaba sin resolver al motor general. Ahora se separa el fondo constante común a ambas colas y se invierten las diferencias en cada intervalo cerrado de soporte. Así se conservan también los armónicos fuera de una banda de rechazo. La suma de líneas usa el área corregida por el valor absoluto de la pendiente del argumento del tren y la normalización angular $1/(2\pi)$.

Se comprueba la continuidad en las líneas de ambos extremos. Los escalones opuestos se evalúan por separado en cada límite lateral, evitando la recursión del cálculo de órdenes simbólicos sobre su diferencia. Los pesos con colas distintas quedan fuera de esta regla.

`tests/test_fourier_line_bands.py` compara las áreas con las exponenciales esperadas, controla el caso de una banda vacía y verifica dos bandas separadas por veinte mil millones de rad/s sin recorrer la zona rechazada.

## Cocientes trigonométricos en índices enteros

La identidad $\sin(\pi n)=0$ para índices enteros puede ocultar una división por cero. Las medidas de energía y la ventana de muestras verifican el soporte antes de simplificar. La preparación compartida con Z y DTFT distingue los polos aislados y las familias de singularidades descritas mediante progresiones afines racionales. Un tramo inactivo no aporta muestras. Si existe una definición explícita en un índice, prevalece sobre el límite.

| Entrada discreta | Referencia independiente |
| --- | --- |
| `sin(pi*n)/n^2` | Cerca de cero se comporta como $\pi/n$. Hay un polo si el soporte contiene cero. En los demás índices enteros vale cero. |
| `sin(pi*n)/sin(pi*n/2)` | Por ángulo doble se obtiene $2\cos(\pi n/2)$. Las muestras de un período son 2, 0, −2, 0. La energía del ciclo es 8 y la potencia media es 2. |
| `sin(pi*n)/sin(pi*n/2)^2` | Los índices pares son polos. La ventana que contiene únicamente el índice 3 tiene energía cero. |
| `1/cos(pi*n/3)` | Los seis valores son 1, 2, −2, −1, −2, 2. El promedio de sus cuadrados es 3. Las singularidades de la función real quedan entre índices enteros. |

Para la segunda entrada, la suma desde cero da $2z^2/(z^2+1)$ para $|z|>1$. La suma hasta −1 da el opuesto para $|z|<1$. La secuencia bilateral carece de anillo abierto de convergencia y tiene una DTFT de líneas en $\pm\pi/2$ y sus réplicas cada $2\pi$.

La extensión a infinitos índices requiere un período demostrado para la función de variable real. Sin esa demostración se pueden verificar las posiciones de una ventana finita. Si una familia afín reconocida queda sin justificar sobre un soporte infinito, se solicita acotar el soporte o definir las muestras por tramos. La detección depende de que el motor simbólico pueda localizar las singularidades. Las pruebas de `tests/test_discrete_singular_support.py` contrastan las ventanas con sumas directas y comprueban las expresiones de Z y la concordancia entre la DTFT y el espectro de frontera.

### Envolventes no periódicas

Un producto puede dejar de ser periódico aunque todas sus indeterminaciones provengan de un cociente periódico. En ese caso se separan los factores continuos y se expresan los senos y cosenos de frecuencias conmensurables mediante $q=\exp(i\omega_0 t)$. Si la cancelación exacta deja un polinomio de Laurent en $q$, ese polinomio define los límites en todas las fases porque $q$ nunca se anula. La sustitución de índices enteros se hace después de recuperar los armónicos. La expansión tiene un presupuesto de complejidad. Si queda un denominador potencialmente singular se conserva la comprobación de soporte.

Para $x[n]=n\sin(\pi n)/\sin(\pi n/2)$ se obtiene $2n\cos(\pi n/2)$. La transformada desde cero es $-4z^2/(z^2+1)^2$ en $|z|>1$, por derivación de la serie geométrica. La cola negativa tiene el signo contrario y converge en $|z|<1$. En la secuencia bilateral, la energía y la potencia media divergen.

Para estudiar la potencia, se reúnen los tonos de cada grado polinómico y se combinan las frecuencias equivalentes antes de decidir si hay crecimiento. Un grado positivo con potencia armónica no nula produce un promedio divergente. Si se cancelan todos los grados positivos, queda el promedio de los tonos de grado cero. Por ejemplo, $n[\cos(\pi n/4)-\cos(9\pi n/4)]+3$ tiene potencia 9.

Con la envolvente $2^{-|n|}$ en lugar de $n$, la energía de la primera secuencia pasa a ser $4+8\sum_{k=1}^{\infty}16^{-k}=68/15$ y su potencia es cero.

### Preparación de ventanas finitas

La comprobación previa de Z y DTFT analizaba todos los índices aunque la entrada fuera un coseno sin singularidades. Ahora examina el árbol original de operaciones. Si puede demostrar la finitud de cada término, evita el recorrido. Si encuentra potencias negativas de un factor afín, comprueba sus posibles raíces enteras dentro del intervalo. Si la demostración no alcanza, conserva el recorrido exhaustivo con puntos de cancelación.

Las indeterminaciones repetidas que se resuelven por identidad se informan por familias de índices. Por ejemplo, para $n\sin(\pi n)/\sin(\pi n/2)$ entre 0 y 31 se completan $n=4k$ con $8k$ y $n=4k+2$ con $-8k-4$, en ambos casos con $0\le k\le 7$. Se evita agregar dieciséis filas al informe. Una definición por tramos debe cubrir todos los índices del soporte. Un intervalo real abierto entre enteros consecutivos puede quedar sin definir porque no contiene muestras.

Se midió `expression_definition.prepare` en Windows 11 con Ryzen 5 4500U y CPython 3.14.10. Se usaron procesos independientes para el código de referencia y el actual. Cada celda muestra la mediana de tres pasadas con la caché de SymPy vaciada al inicio de cada una. El intervalo comienza en cero. La comprobación posterior comparó los índices 0, 1, 2, 5 y 8 y los dos últimos con la referencia analítica. Se excluyeron de la medición la evaluación de la transformada y el gráfico.

| Entrada | Muestras | Antes, `167266d` | Después |
|---|---:|---:|---:|
| `cos(pi*n/8)` | 1024 | 501,49 ms | 3,18 ms |
| `n*sin(pi*n)/sin(pi*n/2)` | 32 | 1799,40 ms | 57,00 ms |
| `1/(n+1)` | 1024 | 238,41 ms | 4,27 ms |

La prueba `test_large_support_keeps_analytic_values_and_compact_limit_notes` cubre un millón de índices. La prueba `test_finite_transforms_match_direct_complex_sum_after_cancellation` compara las dos transformadas contra sumas complejas directas en tres frecuencias.

## Inversión de Laplace con varios desplazamientos

Una suma de cocientes podía fallar durante la inversión si la expansión distribuía un exponencial dentro de su denominador. Ahora el cálculo conserva cada denominador, distribuye el numerador y reúne los términos que comparten desplazamiento. La ROC se obtiene de los polos que permanecen después de comprobar las cancelaciones de la suma.

Para $X(s)=1/s+e^{-s}/(s-2)$, una línea con $\operatorname{Re}(s)=1$ produce $x(t)=u(t)-e^{2(t-1)}u(1-t)$. La ROC es $0<\operatorname{Re}(s)<2$. Se verifican tres formas de escribir la misma expresión, muestras a ambos lados de cada borde y el rechazo de las dos líneas que pasan por polos.

También se comprueban tres señales de soporte finito entre 0 y 1. Sus formas dentro del intervalo son una constante, una rampa y una exponencial. Los tres casos se pueden invertir en una línea que pasa por la singularidad removible. La rampa verifica la cancelación de un denominador con multiplicidad dos. La ROC obtenida es todo el plano finito de $s$.

CAS usa las exclusiones justificadas por los denominadores que analizó la inversa. Una forma equivalente que lleva $e^s$ al denominador conserva el resultado. La prueba también agrega una exclusión independiente en $s=3$ y verifica que el cálculo la identifique como una restricción adicional.

## Polos con coeficientes exactos no racionales

Laplace y Z comparten la resolución de raíces de una descomposición en fracciones parciales. Cuando el dominio de coeficientes no admite el aislamiento de raíces, el motor intenta una solución completa por radicales. Si sólo se pueden determinar algunos polos, se informa que el método exacto quedó incompleto.

La prueba de Laplace invierte $1/(s^3+\pi s+1)$. Usa como oráculo la exponencial de una matriz independiente que resuelve $x'''+\pi x'+x=0$ con $x(0^+)=x'(0^+)=0$ y $x''(0^+)=1$. Se comparan cuatro instantes positivos y se verifica el soporte derecho. La vista puede mostrar los coeficientes decimales y el registro conserva la expresión exacta.

La prueba de Z contrasta la inversa derecha de $1/(z^3+\pi z+1)$ con los primeros nueve coeficientes de la expansión en $z^{-1}$. El método exacto también rechaza un polinomio de grado cinco con $\pi$ para el que no consiguió una descomposición completa.

## Bandas estrechas definidas por condiciones trigonométricas

La DTFT inversa numérica podía devolver ceros para una banda activa estrecha. La cuadratura adaptativa elegía puntos iniciales fuera de la banda y estimaba un error nulo. También se observó que una comparación directa de brazos como $-\arccos(r)<\arccos(r)$ podía desordenar intervalos simbólicos cerca de $r=1$.

Para condiciones que dependen de un seno, coseno o tangente de argumento afín, se resuelve primero la ecuación de frontera sobre el valor real del portador. Luego se recuperan todos sus cruces y polos dentro del intervalo solicitado. Se verifica el orden de los bordes a partir del signo de sus diferencias. La inversa algebraica integra las bandas reconocidas. La cuadratura de DTFT, de serie continua y de energía integra cada tramo sobre su fórmula, con los extremos evaluados antes de convertirlos a float64. Cuando una malla no distingue los extremos de un tramo activo, se informa el límite de precisión.

Los oráculos son la integral explícita de rectángulos desplazados y su fase lineal. Incluyen un lóbulo de seno, cortes de coseno a través de la unión del período, ocho bandas de coseno al cuadrado con argumento decreciente y bandas separadas por polos de tangente. Se verifican los índices negativos, el término central y la normalización. El caso extremo usa un umbral de $1-10^{-18}$, cuyo valor redondea a 1 al compararlo en float64. El área normalizada sigue siendo aproximadamente $4{,}502\times10^{-10}$. Se comprueba ese término en la DTFT inversa, en los coeficientes de serie continua y en la potencia media. El caso de muchos cruces verifica el aviso de subdivisiones insuficientes.

El reconocimiento exacto cubre un portador afín por condición y expresiones racionales de grado hasta cuatro en su valor. También admite condiciones con el valor absoluto del portador. Otras condiciones siguen el recorrido general de integración.

## Ecuaciones en diferencias con cancelación

Para reproducir el problema, usá $y[n]+y[n-1]+y[n-2]=A$ con $A=10^{100}$ desde $n_0=-2$. Cargá el historial en orden decreciente de índice, primero $y[-3]=-1$ y luego $y[-4]=A$. La primera salida vale $A-(-1+A)=1$. Restar dos ecuaciones consecutivas da $y[n]=y[n-3]$ para $n>n_0$. Las primeras seis muestras deben ser $1,A,-1,1,A,-1$.

Al construir el estado inicial del filtro, la suma en doble precisión podía perder el término de magnitud uno. En las recurrencias directas con gran separación de escalas se acumulan productos racionales de los valores binarios normalizados y se redondea al guardar cada muestra. Esta protección no recupera precisión perdida al ingresar un número ya redondeado. Los sistemas con polos repetidos conservan el cálculo en cascada.

La comprobación independiente usa unidades enteras de la mínima fracción representable cuando la escala lo requiere. Así, un error en una muestra de orden $10^{-250}$ sigue siendo detectable aunque otra valga $10^{250}$. El máximo absoluto usa la ecuación dividida por $a_0$ en ambos métodos. El máximo relativo compara el módulo del residuo con la suma de módulos de los términos en ese mismo índice.

En la solución algebraica, una raíz cuadrática podía aparecer con radicales en la respuesta libre y como raíz indexada en la forzada. Se usa la misma representación exacta antes de sumar y sustituir en la ecuación. Las pruebas de `tests/test_math_recurrence_workflows.py` verifican la identidad, las muestras, el orden del historial y los residuos con coeficientes reales y complejos.

## Reproducción

En Windows pasaron 93 pruebas dirigidas del conjunto de Laplace y Z y 110 del conjunto de Fourier, muestreo y medidas. Los conjuntos comparten algunas pruebas. La calificación integral de ambas plataformas corresponde al candidato final.

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
$env:QT_QPA_PLATFORM='offscreen'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python -B -X utf8 -m unittest test_math_laplace_cas_coverage test_symbolic_fourier test_z_inverse test_inverse_numeric_display test_cas_worksheet
python -B -X utf8 -m unittest test_symbolic_fourier test_phase11_fourier_spectral test_math_sampling_fourier test_advanced_fourier test_inverse_numeric_display test_expression_measures
```

## Expansión de Z y verificación de la transferencia

En la expansión racional en infinito, el primer índice se calcula restando el grado del numerador al grado del denominador después de cancelar los factores comunes. Los coeficientes se obtienen en orden descendente de z. Así, en `z/(z-q)`, q sigue siendo el parámetro del polo y las primeras muestras son 1, q, q² y q³. Si la ROC es interior o anular se necesita la inversión algebraica con la región correspondiente.

Cuando una componente exacta supera el rango de precisión doble o se convertiría en cero por redondeo, la expansión conserva sus términos exactos y explica por qué no entrega muestras numéricas. En los sistemas con adelanto, el procedimiento incluye el factor de z que desplaza la secuencia. Por ejemplo, para `z^2+z` se obtiene `z^2*(1+1/z)`.

Las pruebas de `test_z_expansion_contracts` comparan la recurrencia y la inversión por propiedades con la integral de contorno sobre un círculo de radio 1,6, exterior a los polos de los ejemplos. También contrastan el resultado recuperado del CAS y la respuesta numérica con la fórmula evaluada en el círculo unitario.

## Filtros digitales en múltiplos de π/2

Un filtro digital evaluado en 0 y en 2π debe dar la misma respuesta. La evaluación anterior usaba coordenadas exactas en 0 y ±π, pero el seno calculado en 2π introducía una parte imaginaria residual. En H(z) = 1/(1 − r z⁻¹), con r = 1 − 10⁻¹⁵, la respuesta pasaba de aproximadamente 10¹⁵ en 0 a indeterminada en 2π. También quedaba un residuo de magnitud 1,22 × 10⁻¹⁶ en el cero de 1 + z⁻² en π/2.

La respuesta y el retardo de grupo comparten ahora la evaluación de z⁻¹. Si la frecuencia coincide exactamente en doble precisión con kπ/2 y |k| < 2⁵¹, se usa la coordenada correspondiente entre 1, −j, −1 y j. La comparación no admite una tolerancia que incluya frecuencias adyacentes. Para valores mayores se mantiene la exponencial numérica. El factor de adelanto también respeta estos cuatro puntos.

En un cero sin cancelar, la respuesta vale cero y el retardo queda indefinido. En un polo sin cancelar, ambos quedan indefinidos. En un FIR que requiere reevaluación en estos puntos, se suman exactamente los coeficientes almacenados y su primer momento ponderado. El cálculo recorre los coeficientes una sola vez por coordenada excepcional y conserva la cancelación cooperativa. Esto evita reservar el presupuesto cuadrático de la reducción racional para resolver un cero de un FIR largo.

Las pruebas de test_transfer_contracts contrastan 160 transferencias complejas en 17 frecuencias con sumas directas independientes de la evaluación polinómica. También incluyen un polo a un paso de precisión de la frontera, secciones de segundo orden, cancelaciones exactas, los valores representables inmediatamente vecinos de un cero y un FIR de 8193 coeficientes. La prueba preventiva que antes esperaba una respuesta indeterminada en 2π para (1 − z⁻¹)/(1 − r z⁻¹) exige ahora cero en cada réplica de continua y retardo indefinido en todas ellas.

En Windows pasaron las 78 pruebas de test_transfer_contracts, test_math_preventive, test_filters, test_noncausal_design, test_filter_profiles, test_workbench_filter_studies y test_rf_link_bessel con Qt fuera de pantalla.

## Polos y ceros repetidos en modelos racionales

El cálculo anterior obtenía todas las raíces de la matriz compañera de una vez. El redondeo podía separar una raíz múltiple en una nube de puntos y crear intervalos de convergencia inexistentes.

| Denominador almacenado | Observación anterior en Windows | Resultado corregido |
| --- | --- | --- |
| (1 − 0,5 z⁻¹)⁸ | Admitía 0,49612 < ∣z∣ < 0,50393 como ROC para radio 0,5 | Ocho polos en 0,5. Se rechaza el radio y la ROC causal empieza en 0,5. |
| (1 − (1023/1024) z⁻¹)⁵ | El radio máximo calculado era 1,000386 y se declaraba inestable | Los cinco polos están dentro del círculo y la ROC exterior incluye el círculo unitario. |
| (s + 1)¹² | El límite causal era −0,91788 y se aceptaba la línea σ = −1 | La frontera es −1 y la línea sobre el polo se rechaza. |
| (s² + 1)³ | Admitía una franja estrecha alrededor del eje imaginario | Hay tres polos en cada uno de ±j. La línea σ = 0 los atraviesa. |

El motor retira primero las potencias explícitas del origen y las repone al final. Comprueba si el polinomio y su derivada son coprimos mediante reducción modular con conservación del grado. Si esa prueba resulta inconclusa, descompone el polinomio sobre los racionales reales o complejos de los coeficientes almacenados. Calcula las raíces de cada factor sin multiplicidades y repite cada resultado tantas veces como corresponda. Dos polos próximos siguen siendo distintos cuando así lo determinan los coeficientes. La reducción de factores comunes para el análisis entrada–salida sigue separada del análisis de la realización original.

El mismo cálculo se utiliza en las vistas de polos y ceros, ROC, lugar de raíces, ajustes de fase, comparación de precisión, estimación autorregresiva y análisis temporal. La franja de incertidumbre numérica del análisis de ROC también se aplica al diagnóstico causal y la compensación. Para (1 + 0,5 z⁻¹ + z⁻²)³, un radio calculado de 0,9999999999999999 ya no basta para declarar estabilidad estricta. La sugerencia temporal trata la oscilación como persistente y propone 18 muestras.

La multiplicidad corresponde al polinomio efectivamente almacenado. Si una expansión previa ya redondeó los coeficientes y destruyó un factor repetido, el cálculo no intenta reconstruir la intención original. Las raíces simples muy próximas pueden seguir mal condicionadas. La validación de test_transfer_multiplicity incluye multiplicidades por el binomio de Newton, un caso complejo con cancelación parcial, raíces simples cercanas, coincidencias modulares espurias y cancelación de la operación.

Regresión en Windows con Qt fuera de pantalla y la carpeta tests en PYTHONPATH. Pasaron 254 pruebas en 69,626 s.

`python -m unittest test_transfer_multiplicity test_temporal_tools test_filters test_loop_studies test_transform_numeric test_fixed_filter test_precision test_filter_profiles test_phase_compensation test_math_lti_workflows test_transfer_contracts test_time_series_identification test_ar_estimation test_math_reliability test_math_preventive test_noncausal_design`

## Respuesta temporal de polos múltiples

Una recurrencia expandida puede acumular errores importantes aunque cada coeficiente esté representado exactamente. Para estudiar este efecto se usó H(z) = ((1 − r)/(1 − r z⁻¹))ᵐ. Desde reposo, el impulso tiene la forma h[n] = (1 − r)ᵐ C(n + m − 1, m − 1) rⁿ para n ≥ 0. La suma acumulada de esta expresión permite comprobar la respuesta al escalón sin ejecutar una recurrencia sobre salidas anteriores.

| r | m | Muestras observadas | Máxima diferencia absoluta con la suma | Entrada en la banda del 2 % desde n = 0 | Muestras sugeridas |
| --- | --- | ---: | ---: | ---: | ---: |
| 1023/1024 | 5 | 30720 | 7,33 × 10⁻¹⁵ | 10827 | 15148 |
| 63/64 | 8 | 1920 | 1,78 × 10⁻¹⁵ | 937 | 1256 |
| 7/8 | 12 | 240 | 6,66 × 10⁻¹⁶ | 145 | 205 |
| 3/4 | 16 | 120 | 3,33 × 10⁻¹⁶ | 80 | 126 |

Para m = 8, la última muestra pasó de 0,9304661065 a 0,9999995828 y el cálculo pudo identificar el establecimiento. El resultado anterior también se apartaba en 0,00261 de la unidad al iniciar la nueva cascada con el historial global como una sola excitación. Al recuperar la historia de cada etapa en orden inverso, una entrada constante con ocho salidas previas iguales a uno conserva exactamente la unidad durante las 2000 muestras ensayadas.

### Realización y límites

Las transferencias digitales en coeficientes y las ecuaciones en diferencias usan una cascada cuando el denominador tiene factores repetidos que se pueden almacenar sin alterar sus coeficientes. Una realización SOS explícita conserva su propio procesamiento por secciones. El cálculo de aritmética finita mantiene la estructura elegida para el experimento. Los resultados de tiempo conservan los coeficientes de la ecuación para reconstruir los aportes en el inspector.

En Flujos, una cancelación exacta en la transferencia afecta la respuesta a la entrada. La respuesta a una memoria inicial arbitraria puede conservar el modo cancelado. Por eso se separan los estados de ambas componentes cuando hay cancelaciones. La prueba con numerador y denominador idénticos recuperó exactamente las 2500 muestras sintéticas de entrada. El procesamiento de la cascada conserva la posibilidad de inicializar con el vector anterior de forma directa II transpuesta. Al continuar desde una captura nueva se debe respetar la dimensión de estado exportada y la huella del filtro, que incluye la realización.

La sugerencia de ventana tiene en cuenta la multiplicidad mediante la cola de una distribución gamma con probabilidad restante 0,001. Para un polo real estable positivo, el tiempo geométrico discreto equivale a la parte entera de un tiempo exponencial de tasa −log(r). Sumar esos tiempos continuos acota el horizonte de la cascada discreta. En continuo, la tasa es la magnitud de la parte real del polo. Para sistemas con varios modos, ceros o historial arbitrario la ventana sigue siendo orientativa. El establecimiento informado depende de las muestras efectivamente observadas.

### Verificación en Windows

Pasaron 197 pruebas con Qt fuera de pantalla y la carpeta tests en PYTHONPATH. En las entradas por tramos incompletas, el diagnóstico identifica también el primer índice sin valor si hay un límite inferior finito.

`python -m unittest test_repeated_filter test_transfer_multiplicity test_transfer_contracts test_filters test_experimental_dsp test_live_workflow test_sdr_acquisition test_math_recurrence_workflows test_temporal_tools test_math_lti_workflows test_math_contracts test_calculation_methods test_discrete_singular_support`

## Escala física en la respuesta continua

Se ensayó H(s) = (r/(s+r))ᵐ con órdenes 2, 4, 8 y 12. Para cada orden se probaron tasas de 10⁻¹⁰, 10⁻⁶, 1, 10³, 10⁶ y 10¹⁰ rad/s. En todas las pruebas se tomaron 1001 puntos desde t = 0 hasta t = 30/r. La variable auxiliar u = rt permite comparar las curvas a la misma escala.

- La respuesta al escalón es 1 − exp(−u) Σ uᵏ/k!, con k desde 0 hasta m−1.
- La parte regular del impulso es r exp(−u) uᵐ⁻¹/(m−1)!. La comparación usa h(t)/r para conservar la referencia al cambiar las unidades de tiempo.

La forma compañera original combinaba potencias muy distintas de la frecuencia en la matriz que se exponencia. Con m = 8 y r = 10⁶, el error absoluto máximo del escalón alcanzó 9,18 × 10²³⁵. La simulación ahora multiplica cada estado j, numerado desde cero, por F elevado a j+1. F es una potencia de dos elegida con los coeficientes del denominador y acotada por el rango de las componentes reales e imaginarias. La entrada, el tiempo en segundos y la salida mantienen sus unidades. En los 24 ensayos el máximo error absoluto fue inferior a 1,1 × 10⁻¹³ en el escalón y a 2,3 × 10⁻¹⁴ en el impulso dividido por r. Estos valores corresponden a los ensayos registrados. Otros sistemas, especialmente los de constantes de tiempo muy dispares, pueden requerir un análisis específico.

El término directo D se conserva incluso cuando es pequeño. El cálculo de la parte regular resta los coeficientes de D por el denominador con aritmética racional antes del redondeo. En H(s) = ((1−ε)s+1)/(s+1+ε), con ε = 2⁻²⁷, el impulso incluye tanto el peso 1−ε en t = 0 como la cola ε² exp(−(1+ε)t). Si la realización no puede representar simultáneamente las escalas, informa la limitación.

La normalización de H(s) y H(z) admite factores comunes subnormales y complejos de gran amplitud. Un cociente que perdería una componente no nula se rechaza. El constructor de segundo orden también comprueba que la frecuencia natural al cuadrado, el amortiguamiento y el numerador puedan almacenarse.

En Windows pasaron 210 pruebas del lote indicado. Luego se añadieron dos pruebas de cancelación numérica y escalas incompatibles y pasaron las siete pruebas de test_analog_scaling. Para reproducir el lote actualizado, agregar tests a PYTHONPATH y usar QT_QPA_PLATFORM=offscreen.

`python -m unittest test_analog_scaling test_transfer_contracts test_math_lti_workflows test_temporal_tools test_repeated_filter test_transfer_multiplicity test_math_contracts test_math_study_workflows test_filters test_filter_profiles test_fixed_filter test_phase_compensation test_noncausal_design test_transform_numeric test_loop_studies test_precision test_math_preventive`

## Conversión de filtros continuos a discretos

### Invarianza al impulso

Con H(s) = 10⁻²⁵/(s+1)² y T = 0,2 s, la conversión anterior entregaba un numerador nulo. La primera muestra debe ser cero y la segunda debe valer 0,04 exp(−0,2) × 10⁻²⁵ ≈ 3,274923 × 10⁻²⁷. Esa distinción importa al normalizar la ganancia o comparar filtros de distinta escala.

La implementación obtiene los coeficientes de H(z) a partir de la respuesta autónoma muestreada. Para un modelo de orden m con variable escalada x = s/R, elige R como potencia de dos y representa la exponencial de xRT mediante el resto de su serie módulo el denominador mónico. Evalúa la serie con un argumento reducido y recupera el paso completo por cuadrados sucesivos. Las identidades de Newton permiten construir el denominador digital a partir de las sumas de potencias de los polos. Al convolucionarlo con las primeras m muestras se obtiene el numerador en potencias de z⁻¹. El grado del numerador es a lo sumo m−1. Esta vía conserva el primer cero de una respuesta retardada y evita restar dos polinomios característicos de amplitud casi idéntica.

Los cálculos intermedios usan un contexto local de precisión ampliada. El resultado se guarda en doble precisión. Si un coeficiente no nulo quedaría en cero por falta de rango, la aplicación lo informa. La entrada debe ser real y estrictamente propia. Se conserva la convención h[n] = T h_c(nT) con límite por la derecha en el origen, incluida la selección de soporte mediante la ROC. La posibilidad de aliasing sigue vigente.

### Realización en secciones

Para H(s) = 1/(s+1)⁸ y T = 0,01 s, redondear el denominador digital expandido colocaba polos numéricos fuera del círculo. La última muestra de un escalón de 3000 puntos superaba 88000 en la conversión bilineal y 3100 en la conversión por impulso. Tras conservar los polos en secciones, ambas respuestas terminan cerca de 0,999999475. En la bilineal cada polo se sitúa en 1,99/2,01 y en la invarianza en exp(−0,01).

Para polos repetidos o denominadores con cancelación numérica fuerte en continua o Nyquist, el conversor intenta conservar las raíces mapeadas en secciones reales. Verifica el producto de coeficientes antes de entregar el filtro. Esta comprobación detecta discrepancias globales y no certifica cada frecuencia. Las secciones son la realización de referencia después de reabrir el documento. Volver a introducir sólo los polinomios expandidos puede perder la estabilidad numérica. El diagrama calcula la diferencia de grados de toda la cascada una sola vez para evitar pares artificiales de polo y cero en el origen.

El ensayo test_impulse_mapping usa sumas de exponenciales por fracciones simples, oscilaciones amortiguadas, un integrador doble, cascadas de hasta 33 polos iguales, ganancias entre 10⁻¹⁸⁰ y 10¹⁸⁰ y la sustitución bilineal en el eje imaginario. Comprueba también la restauración del filtro, el rechazo de escalas no representables y la recuperación después de cancelar.

En Windows con Qt fuera de pantalla pasaron las 205 pruebas del lote en 54,113 s. Para reproducirlo con tests en PYTHONPATH y QT_QPA_PLATFORM=offscreen se ejecutó el siguiente comando.

`python -m unittest test_impulse_mapping test_transfer_contracts test_transfer_multiplicity test_band_extrema_report test_math_study_workflows test_math_preventive test_math_reliability test_analog_scaling test_filters test_math_lti_workflows test_noncausal_design test_filter_profiles test_desktop_session.DesktopSessionTests.test_analog_bilinear_conversion_preserves_clock_and_dc_gain_in_results`

## Ecuaciones en diferencias con entradas finitas y periódicas

En un acumulador con reposo inicial, la entrada `where(n<4,1/(n+1),0)` desde n = 0 produce 1, 3/2, 11/6 y 25/12. Desde n = 3 la salida conserva 25/12. La transformada unilateral de la entrada es un polinomio en z⁻¹ aunque la expresión 1/(n+1) extendida hasta infinito carezca de transformada racional. Si falla el cálculo por colas geométricas, el motor descompone cada tramo finito de hasta 64 muestras en impulsos desplazados.

Para una recurrencia de primer orden y una entrada periódica explícita con hasta 16 muestras por ciclo, se calcula la respuesta acumulada de un período. Si la ganancia de realimentación es q y el período es P, cada ciclo multiplica el estado anterior por qᴾ. Cuando qᴾ = 1 se suma directamente el aporte de cada ciclo para evitar dividir por cero. El prefijo restante se alinea con el índice inicial y la respuesta debida al historial se incorpora por separado.

Los límites anteriores acotan la expansión simbólica. Si la descomposición no es aplicable, se conserva la convolución exacta. La cantidad de muestras solicitada solo controla la tabla y el gráfico. Las pruebas verifican los valores de la fórmula incluso después del último punto dibujado.

El cálculo numérico en casos de cancelación fuerte reconstruye los términos racionales desde la entrada y conserva dígitos adicionales en el historial. Para acotar el crecimiento de fracciones en registros largos se redondea el historial cuando el denominador supera 8192 bits. El residuo informado mide las muestras y los coeficientes almacenados en doble precisión. La comprobación algebraica es independiente.

En Windows pasaron 44 pruebas con `python -m unittest test_math_recurrence_workflows test_math_transform_workflows test_repeated_filter` en 19,575 s. Los casos incluyen condiciones iniciales, desplazamientos negativos, impulsos, fronteras entre muestras y una comparación con la transformada unilateral de un ciclo repetido.

## Inversa de trenes espectrales desplazados

En Fourier angular, `sin(w-2)/(w-2)*ImpulseTrain(w,2)` tiene una línea en la singularidad removible de la envolvente. La inversa es un pulso de altura 1/4 para |t| < 1, modulado por exp(2it) y repetido cada π. En los bordes del pulso se toma la mitad de la altura. Si se desplaza solo la envolvente hasta w = 1, la línea central deja de existir y la repetición sigue teniendo período π.

Para una envolvente V(ω−c) muestreada en b + kΔ, el cambio de variable u = ω−c sitúa las líneas en b−c + kΔ. Se recupera la señal en ese eje y se multiplica por exp(ict). El cálculo admite factores recíprocos con un centro común identificable y verifica que la envolvente se pueda invertir por tramos. La comprobación de continuidad del peso se aplica en las líneas del tren. Un valor puntual aislado entre dos líneas carece de contribución a la integral.

En los trenes que se extienden hacia un solo lado, la parte de valor principal determina la dirección de las repeticiones. Al escalar el argumento se conserva el signo de la cotangente y se divide el área de cada impulso por el valor absoluto de la pendiente. El desplazamiento del tren determina la fase entre ciclos. El desplazamiento de la envolvente determina la fase dentro de cada pulso.

La prueba `test_shifted_sinc_squared_with_overlapping_images_against_fourier_sum` compara la fórmula con la suma directa de 16.001 masas para cada una de tres configuraciones, incluidas una escala negativa y copias temporales solapadas. La tolerancia absoluta es 2 × 10⁻⁷ para la suma truncada.

## Bandas con ganancia variable

Para `where(abs(w)<=pi/2,cos(w),0)`, la identidad de Euler descompone la ganancia en dos retardos de signo opuesto con peso 1/2. Si g es la inversa de la banda rectangular, la respuesta es [g(t−1) + g(t+1)]/2 en continuo. En discreto se evalúa en los índices enteros y la energía es 1/4. Cada término conserva su límite cuando el argumento de g se anula.

La inversa por bandas, la energía por Parseval y los trenes espectrales comparten la misma descomposición de exponentes. Se agrupan retardos coincidentes antes de integrar. Si la fase es no lineal, el retardo no es real o la expansión supera el presupuesto algebraico, esta regla cede el cálculo a los demás métodos.

En `test_fourier_gain_bands` se verifica la respuesta temporal con cuadratura de Gauss-Legendre de 64 puntos sobre la banda. La misma cuadratura aplicada al módulo al cuadrado permite comprobar la energía sin reutilizar las fórmulas de la inversa.

## Condiciones sobre parámetros y soporte

En `where(a<2,1,0)`, el valor de a selecciona una secuencia completa. Antes, la conversión automática a intervalos tomaba el único símbolo de la condición como coordenada. Eso podía convertir la condición en un corte en n = 2. La descomposición de tramos ahora comprueba la variable de trabajo antes de inferir intervalos temporales o espectrales.

Para y[n] − y[n−1] = f[n] en reposo desde n = 0, esa entrada produce n + 1 si a < 2 y cero en los demás casos. Si el borde depende del índice y de un parámetro, como en `where(n<a,1,0)`, se conserva la convolución exacta cuando el borde queda indeterminado. En Laplace bilateral se indican los parámetros que falta asignar para separar las colas.

En Z desde n = 0, la rama activa tiene transformada z/(z−1) para |z| > 1. La rama de valor cero solo corresponde a a ≥ 2. `test_parameter_support` compara los resultados con acumulación directa desde n = −1 con prehistoria, sumas finitas de Z y DTFT y valores de la serie geométrica sobre los ejes real e imaginario.

### Reutilizar una transformada condicional

El informe conserva la suma formal. La hoja usa las ramas calculadas y registra como dominio la unión de sus condiciones. En una hoja vacía, enviá la transformada anterior a la primera celda y ejecutá `subst(r1,a,1)`. La celda r2 contiene z/(z−1) con |z| > 1. El comando `inverse_z_transform(r2,z,n)` recupera el escalón. Si usás `subst(r1,a,2)`, obtenés cero. Hasta asignar el parámetro, la herramienta evita elegir una rama por posición.

La selección directa conserva el reloj de origen y recupera la ROC cuando las condiciones permiten identificar un solo intervalo de radios. Una fórmula modificada requiere una nueva elección de ROC. Cuando los límites son numéricos y se conoce el conjunto de radios admitidos, se comprueba el anillo abierto completo, incluidos posibles huecos interiores.

## Coordenadas exactas en gráficas

### Escalones e impulsos en tiempo discreto

Cuando la entrada combina escalones o impulsos con argumentos lineales racionales de un mismo índice entero, SignalLab ordena los cambios por muestra. Un escalón descendente puede incluir su extremo derecho y una muestra aislada puede tener un valor diferente al de sus dos vecinas. El motor conserva esas tres situaciones al construir los tramos. Si los desplazamientos dependen de parámetros pendientes o el argumento es no lineal, se conserva el tratamiento simbólico general.

Para reproducir la medición, construir la suma de `(k+1)*step(n-k)` para k de 0 a 6 y llamar a `fold_discrete_gates` sobre la expresión ya interpretada. Se limpió la caché de SymPy antes de cada llamada y se descartó la primera de seis ejecuciones. En Windows, la mediana de preparación pasó de 67,97 ms en `4316496` a 4,16 ms con el recorrido ordenado. Se obtuvieron ocho tramos frente a 128 combinaciones. Los tiempos excluyen la resolución de la recurrencia y el trazado.

En `test_discrete_gate_support` se comprueban una escalera de 32 cambios, los valores frontera, una singularidad inactiva, la cancelación y el reintento. Se contrastan la solución exacta y las muestras contra una recurrencia directa con prehistoria. Las transformadas Z y de Fourier se comparan con una suma compleja independiente. En `difference_equations.py`, al sumar estas nueve pruebas a las 18 de `test_math_recurrence_workflows`, las líneas recorridas por esos conjuntos subieron de 280 a 332 y las ramas de 109 a 152. Los conteos provienen de dos capturas dirigidas con `ctrace` sobre las mismas fuentes.

### Bordes y singularidades

El visor de Fourier transmite los extremos simbólicos junto con sus valores numéricos. Para comprobar una singularidad o un borde de tramo, el motor recupera la coordenada a partir del índice en la rejilla original, incluso después de ocultar posiciones excluidas. Se evalúa primero el valor explícito de la señal. Si falta, solo se admite una extensión con límites laterales finitos e iguales.

En una rejilla de cinco puntos entre −π y π, `1/sin(w)` queda sin definir en −π, 0 y π. En cambio, `cos(w)/(w-pi/2)` vale −1 por continuidad en π/2. Una rejilla de 21 puntos de −1 a 1 contiene exactamente tres muestras en |w| ≤ 1/10 y una en |w| < 1/10. Los casos de `test_symbolic_axis_contracts` incluyen también frecuencias muy cercanas a polos donde el valor es finito, condiciones explícitas y divisiones inválidas en ramas inactivas.

Los motores rechazan una comparación aislada como señal y un divisor global idénticamente nulo. Un divisor que se anula en un punto requiere analizar esa posición, mientras que una condición dentro de `where` conserva el dominio propio de cada rama.

### De una transformada bilateral al análisis de sistemas

La medición de Windows sobre `4316496` detectó que al enviar la sinc bilateral `sin(0.5*pi*(n-4))/(pi*(n-4))` a Análisis de sistemas, la muestra 50 de una grilla de 101 puntos entre 0 y π daba módulo 0. Al formar la grilla con aritmética de doble precisión, el valor almacenado quedaba un paso de máquina por encima de π/2.

El panel identifica las grillas lineales que genera. La respuesta, su derivada y las condiciones de validez usan el índice y los extremos para recuperar el punto matemático en los bordes. En π/2 el módulo es 1/2 y el retardo queda indefinido por el salto. Dentro de la banda, el retardo es de cuatro muestras. Las consultas puntuales y los barridos logarítmicos conservan sus propias coordenadas.

La regresión de `test_workflow_contracts` cubre la transferencia desde Z y la recarga desde Resultados. Los casos de `test_frequency_measurements` distinguen el corte de sus dos vecinos representables y verifican la inclusión o exclusión de 1/10 en una grilla decimal.
