# Análisis de lazo en frecuencia

El análisis de sistemas ofrece **Nyquist** y **Nichols** junto a las vistas de módulo y fase. Nyquist usa las partes real e imaginaria, con una referencia en −1. Nichols grafica la fase en grados y la magnitud en decibelios. Ambas vistas usan el intervalo evaluado y conservan las discontinuidades de los datos. Una trayectoria parcial ilustra el comportamiento del lazo. Para aplicar un criterio global de Nyquist se requiere un contorno completo y el recuento de polos correspondiente.

Al activar los márgenes de lazo abierto, cada cruce de ganancia indica la fase y el primer retardo adicional no negativo que rota ese punto hasta −1. El cálculo usa `mod(MF, 2π)/ωg`, en segundos para continuo y muestras para discreto. El informe conserva cada candidato por separado. Un retardo asociado a un cruce individual no establece la estabilidad inicial del lazo ni un margen global en todo el intervalo.

Los cruces con varios puntos muy próximos a la referencia se revisan usando los extremos exteriores. Un cambio de signo alrededor de ese grupo todavía permite acotar un cruce aislado. Los tramos que quedan en la referencia sin un cruce identificable mantienen su diagnóstico de cruce no aislado. Toda raíz refinada debe satisfacer el residuo antes de ingresar en el informe.

En Windows se aprobaron 39 pruebas de frecuencia, contratos LTI y controles de gráficos. Los oráculos incluyen un integrador con hueco en DC, un retardo al cruce obtenido de una fase analítica y un grupo de frecuencias que anteriormente podía ocultar un cruce.

## Lazo de control

Analizá una transferencia racional y abrí **Lazo de control**. El lugar de raíces usa el polinomio `D + K·N` para realimentación negativa. Entre polos simples, usa la derivada implícita `−N/(D′ + K·N′)` para predecir la posición y asignar las ramas. Corta la conexión gráfica cuando la derivada se vuelve mal condicionada, los candidatos se confunden o cambia el grado. La figura conserva los puntos calculados en esos intervalos. El informe estima los puntos de separación a partir de `D′N − DN′`, señala ganancias de pérdida de grado y muestra las asíntotas cuando corresponde para coeficientes reales. Una malla fina mejora la resolución. La identidad de ramas en una raíz múltiple puede quedar indeterminada.

En **Sensibilidad del lazo**, la transferencia analizada actúa como planta P y K es la ganancia del controlador. La herramienta calcula `S = 1/(1+KP)`, `T = KP/(1+KP)`, `PS = P/(1+KP)` y `∂T/∂K = PS·S`. Los tres primeros canales quedan disponibles como transferencias reutilizables. Se evalúan sus formas racionales cerradas, por lo que conservan los límites removibles en polos de lazo abierto. El informe muestra la mayor magnitud por canal y `1/max|S|` en los puntos de la malla. También separa el margen de polos de la estabilidad interna de una realización. El análisis es nominal. El barrido de ganancias permite observar la variación del espectro y las incertidumbres multiparamétricas quedan fuera de este estudio.

## Respuesta temporal

El informe del escalón separa el valor final calculado desde la ganancia DC de la última muestra medida. También muestra el subimpulso en dirección opuesta al valor final, el tiempo de pico y el error estacionario de seguimiento respecto de la referencia unitaria. Para una dinámica con polos, estima la entrada en banda si se observan al menos dos muestras consecutivas al final del registro. Muestra cuánto tiempo se observó la permanencia. Las métricas dependen del paso y del intervalo y se identifican como observadas en ese registro.

Los oráculos de este incremento usan las raíces analíticas de un lazo cuadrático, un caso que pierde grado, un integrador con límites removibles en S y T, una planta discreta retardada con reloj físico y un escalón inverso con permanencia observada insuficiente en la ventana corta.
