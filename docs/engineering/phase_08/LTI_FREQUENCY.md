# Análisis de lazo en frecuencia

El análisis de sistemas ofrece **Nyquist** y **Nichols** junto a las vistas de módulo y fase. Nyquist usa las partes real e imaginaria, con una referencia en −1. Nichols grafica la fase en grados y la magnitud en decibelios. Ambas vistas usan el intervalo evaluado y conservan las discontinuidades de los datos. Una trayectoria parcial ilustra el comportamiento del lazo. Para aplicar un criterio global de Nyquist se requiere un contorno completo y el recuento de polos correspondiente.

Al activar los márgenes de lazo abierto, cada cruce de ganancia indica la fase y el primer retardo adicional no negativo que rota ese punto hasta −1. El cálculo usa `mod(MF, 2π)/ωg`, en segundos para continuo y muestras para discreto. El informe conserva cada candidato por separado. Un retardo asociado a un cruce individual no establece la estabilidad inicial del lazo ni un margen global en todo el intervalo.

Los cruces con varios puntos muy próximos a la referencia se revisan usando los extremos exteriores. Un cambio de signo alrededor de ese grupo todavía permite acotar un cruce aislado. Los tramos que quedan en la referencia sin un cruce identificable mantienen su diagnóstico de cruce no aislado. Toda raíz refinada debe satisfacer el residuo antes de ingresar en el informe.

En Windows se aprobaron 39 pruebas de frecuencia, contratos LTI y controles de gráficos. Los oráculos incluyen un integrador con hueco en DC, un retardo al cruce obtenido de una fase analítica y un grupo de frecuencias que anteriormente podía ocultar un cruce.
