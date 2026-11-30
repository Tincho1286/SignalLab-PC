# Demostradores científicos de Fase 09

Cada recorrido registra la referencia matemática y sus condiciones antes de comparar el resultado. La equivalencia entre interfaces se comprueba por separado del oráculo.

## A · Diseño, filtrado y reconstrucción

Se usa una muestra impulso en un registro de cuatro muestras con índice inicial −2, reloj de 32 muestras/s y amplitud en voltios. El análisis guarda la DFT compleja referida a los índices originales. El diseño produce un FIR pasa bajos de tres coeficientes con ventana rectangular y corte `ωc = π/3` rad/muestra. La respuesta ideal truncada se calcula en `m = −1, 0, 1` como `sin(ωc m)/(π m)`, con el límite `ωc/π` en cero. Tras centrarla causalmente, los coeficientes esperados son `[√3/(2π), 1/3, √3/(2π)]`. El filtro conserva el reloj de entrada y el resultado de la convolución completa contiene seis muestras.

La secuencia esperada es el vector de coeficientes seguido por tres ceros. La energía de referencia es `1/9 + 3/(2π²)`. La DFT inicial de una muestra unitaria en `n = −2` es `exp(j 4π k / 4)`, en los cuatro bins centrados. La inversa del espectro de salida debe reproducir la convolución en el mismo eje físico. Se exige error absoluto ≤2×10⁻¹⁴ en coeficientes y muestras y en la energía de este caso. Las tolerancias corresponden a un problema de escala unitaria en precisión binaria de 64 bits.

El informe de la corrida debe conservar las etapas, los parámetros en rad/muestra y las dependencias entre la señal, el filtro, las métricas y la reconstrucción.

La verificación dirigida comprobó la DFT compleja, los coeficientes del filtro, las seis muestras, la energía, el reloj y la reapertura del proyecto con sus huellas. También rechazó un registro de 64 muestras/s para el filtro especificado a 32 muestras/s. La corrida guarda sus etapas y la especificación del FIR. Desde esa sesión se regenera el informe con valores, fórmulas, gráficos y procedencia. [Definición reutilizable](examples/filter-analysis.json) · [Notebook del recorrido](examples/proyecto-fir.ipynb)
