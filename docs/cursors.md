# Leer y medir los gráficos

**Abrir gráfico** aparece junto a las pestañas del resultado y del informe, con fondo y borde visibles. Al tener varias figuras, la flecha ocupa una zona propia a la derecha: pulsá el texto para abrir la figura actual o la flecha para elegir otra. Con una sola figura se muestra un botón sin menú.

La ventana muestra el nombre de la figura y la herramienta de origen. Cuando hay otras figuras disponibles, **Cambiar figura** permite pasar de una a otra desde la misma cabecera. Cada figura conserva su zoom. Con **Solo figura** o **F11** podés ganar espacio y recuperar después los controles y las lecturas. Las referencias se ubican fuera de los ejes y se acomodan debajo cuando el ancho y la altura lo permiten.

En la compilación de la Fase 12, **Representación** aparece en la cabecera de las figuras que admiten varias vistas. Reúne opciones como módulo y fase, parte real e imaginaria, escala de amplitud o unidades de los ejes, según los datos que muestra la figura.

También podés cambiar el resultado que estás mirando desde esa misma cabecera. Por ejemplo, en un ADC elegí **Representación → Salida del convertidor → Error** para ver la diferencia de cuantización. Volvé a **Muestras cuantizadas** para comparar las dos curvas. El selector del informe y la tabla de valores siguen la elección de la figura.

En reconstrucción podés alternar entre la comparación conjunta y cada método. En mediciones de registros podés aislar la componente continua o la alterna. Si ejecutaste un barrido de filtrado adaptativo, la configuración elegida también determina qué filtro vas a reutilizar. En los registros SDR, **Segmento de recepción** permite recorrer capturas ya guardadas cuando hay más de una.

En análisis LTI, después de calcular, podés abrir la respuesta en frecuencia, el plano de polos y ceros o la transferencia desde el mismo menú de gráficos. En el plano de polos y ceros, **Representación** permite cambiar entre coordenadas binómicas y polares. El informe conserva el selector **Coordenadas del plano** junto al resultado del análisis. La figura de transferencia incluye su intervalo de evaluación.

En los gráficos 2D, **Cursores** muestra la lectura debajo de la figura. **Tabla A/B** muestra los valores y sus diferencias. Cuando **Curvas y medidas** está abierto, la tabla pasa a su propia pestaña para dejar espacio al gráfico.

Usá la barra de iconos para ampliar, desplazar o guardar la figura. **Vista** reúne el historial del zoom y los ajustes de los paneles. En **Escala vertical**, **Detalle vertical** muestra variaciones pequeñas y **Ajustar rango** permite elegir los límites de un panel.

Los límites manuales siguen a la magnitud al cambiar su escala. Por ejemplo, 0,01 a 1 en amplitud corresponde a −40 a 0 dB con referencia unitaria. Para potencia, el mismo intervalo corresponde a −20 a 0 dB. En dBFS se usa la escala completa del receptor y en dB relativos se usa el pico al cambiar de vista. Si el límite inferior es cero, la vista en dB usa un piso finito y recupera el cero al volver a la escala lineal.

1. Mové el mouse sobre una traza. En los ejes horizontales se usan puntos calculados, con muestras enteras en n y distancias medidas en la escala visible. En polos y ceros, Smith, lugar de raíces y nubes I/Q, el cursor se engancha sólo al acercarse a un punto visible y vuelve a la posición libre al alejarse. En el modo de inserción del editor, el clic conserva la posición del puntero.
2. Hacé clic para fijar A. Al mover el mouse, B sigue la nueva posición.
3. Otro clic fija B. La tabla muestra x e y de cada cursor y las diferencias **B−A**.
4. **Seguir** o **Esc** libera ambos. Un clic después de fijar los dos empieza otro intervalo. También podés usar los botones Fijar A/B.
5. **Copiar** lleva la tabla al portapapeles con la precisión almacenada. La vista usa hasta doce cifras significativas y las descripciones de las celdas muestran hasta diecisiete.

Los paneles con un eje compartido o explícitamente compatible se consultan juntos. En módulo, fase y retardo se ve el valor de cada traza. No se enlazan índices n con frecuencias ω ni rad/s con rad/muestra.

Si un panel superpone varias curvas, **Curva · Automática** toma como referencia el punto más cercano al puntero. El menú permite fijar una curva, por ejemplo DFT, para recorrer sus bins aunque también esté dibujada la DTFT. La guía vertical pasa por la coordenada de referencia y se muestra un marcador por panel para cada cursor. En la tabla se conservan las lecturas de las otras curvas y la coordenada real de cada una. Fuera del soporte de la curva elegida, la lectura indica que no hay un punto disponible.

Podés **arrastrar A o B** sin mover el otro cursor. En secuencias se siguen eligiendo índices enteros. Con el foco en la figura, las flechas izquierda y derecha recorren puntos de la traza activa. En el editor de polos y ceros, usá los botones o cargá una coordenada para medir sin editar raíces.

En el espectrograma, el clic elige una ventana y **Mayús+clic** o **Fijar A/B** guardan una medición. En la malla 3D de H(s) o H(z), acercá el cursor a un vértice para leer las dos coordenadas complejas y la altura. Usá **Fijar A/B** para conservar el vértice al rotar la vista.

En las herramientas con tabla **Valores**, seleccioná una celda y elegí **Ver en gráfico**. El rombo marca la muestra de esa serie, incluso si el dibujo se redujo para mostrar un registro largo. La marca se puede quitar por separado de los cursores A/B. En la figura, **Ver en Valores** te lleva a la fila de la lectura. Si hay varias series o varios cursores, elegí la lectura en el menú.

## Curvas, fórmulas y posición exacta

**Curvas y medidas** muestra un inspector dentro de la ventana. Aparece al lado del gráfico cuando hay ancho y debajo en ventanas angostas. Podés arrastrar el separador. Si la barra se pliega para dar más espacio al gráfico, **Controles** vuelve a mostrarla. Elegí la traza y consultá **Definición** para ver su expresión e intervalo cuando estén guardados.

Las fórmulas temporales almacenadas sólo se utilizan si todavía corresponden a las muestras y al eje. Modificar valores o coordenadas invalida una definición anterior que no fue reemplazada explícitamente. Las ventanas nuevas conservan su fórmula con esa comprobación. En señales muestreadas se distingue la función continua del mapeo de índices a tiempo. Una curva de datos sin expresión algebraica lo informa; el inspector no inventa una fórmula por interpolación.

En **Leer punto**, ingresá una coordenada como `pi/2`, `1e-3` o un índice entero, según el eje. **Ir a x** lee el punto disponible más cercano. **Anterior** y **Siguiente** recorren los puntos de la traza. **Lectura libre** libera los cursores. **Mover A** o **Mover B** conserva el otro cursor. B requiere colocar A primero. Si el punto queda fuera de la vista, el eje se desplaza conservando el alcance cuando la escala lo permite.

## Máximos y mínimos

La pestaña **Extremos** mide la curva al abrirse. Elegí el tramo visible, toda la curva o el intervalo entre A y B. La cabecera indica los límites usados, la cantidad de puntos y los dos extremos. **Medir extremos** actualiza la tabla tras cambiar el zoom o mover los cursores.

Por defecto se muestran todas las apariciones del máximo y del mínimo del intervalo. Si varios puntos consecutivos tienen exactamente el mismo valor, una fila los agrupa como meseta. **Desde x**, **Hasta x** y **Puntos** indican su extensión. Los picos separados siguen teniendo filas distintas. **Incluir extremos locales** agrega picos y valles respetando los huecos y saltos de fase.

La búsqueda utiliza los datos completos asociados a la traza cuando están disponibles. Si la figura sólo conserva su selección dibujada, se indica ese alcance. Las coordenadas y valores corresponden a puntos evaluados: no certifican extremos de una función entre muestras ni permiten interpretar un polo como una altura finita.

Los símbolos ▼ y ▲ marcan el máximo y el mínimo. Elegir una fila destaca su primera posición con un círculo. **Ir al punto** lleva la lectura allí y **Fijar A** o **Fijar B** lo convierte en cursor. **Marcar en el gráfico** cambia la visibilidad de esas marcas, que se incluyen en la imagen mientras están activadas.

**CSV…** guarda coordenadas, valores, mesetas y alcance. Al cambiar de curva o resultado se prepara una búsqueda nueva. Si el zoom o los cursores cambian el intervalo, el inspector avisa y espera a que pulses **Medir extremos**. Los planos de raíces, mapas y superficies tienen su propia interpretación.

## Módulo y fase desarrollados

La definición de una curva utiliza su expresión almacenada, en lugar de dejar indicaciones como aplicar `arg()` o calcular la parte real de una función sin sustituir. En H(s), los polinomios se evalúan en s=jΩ; en H(z), en z=exp(jω). El módulo se obtiene de las componentes desarrolladas y la fase usa arctangente con las condiciones de cada cuadrante. El retardo emplea sus derivadas algebraicas. Las secciones SOS se conservan factorizadas y las cancelaciones se realizan de forma exacta.

En señales con fórmula, el desarrollo distingue componentes, módulo y fase, manteniendo los tramos, el reloj y las condiciones registrados. Una expresión con parámetros cuyo carácter real o complejo es desconocido puede conservar su definición sin tener un desarrollo de componente disponible; el informe lo explica. Una lista de muestras no recibe una fórmula inventada.

La expresión de fase corresponde al ángulo principal. Si la figura muestra fase continua, el informe explica el desenrollado por múltiplos de 2π dentro de cada tramo. En ceros de la señal la fase no está definida. El desarrollo de una fórmula no convierte la búsqueda de extremos de puntos en una optimización algebraica entre muestras.

## Qué se está midiendo

- Se leen puntos de los datos, sin interpolar ni suponer una fórmula entre ellos. En una superposición con rejillas distintas, cada fila indica su propia frecuencia: no se presenta una igualdad de coordenadas que no exista.
- Las vistas principales de señales mantienen acceso a sus muestras originales aunque reduzcan puntos al dibujar. Una marca puede mostrar una muestra original que no pertenecía a la selección reducida.

- En polos y ceros, lugar de raíces, Smith y constelaciones, las dos guías siguen el puntero. Al acercarlo a un punto calculado, muestran sus coordenadas exactas. Al alejarlo, vuelve la lectura libre. Smith muestra la frecuencia del punto reflejado y la impedancia referida al puerto elegido.

- En un diagrama de ojo, la lectura identifica la trayectoria, el índice de decisión y la muestra. Los paneles I y Q consultan la misma trayectoria cuando se fija un punto.

- En un histograma, la lectura indica los bordes del intervalo y la densidad dibujada. Los resultados generados con este cálculo conservan también el recuento de cada intervalo.

- En una distribución acumulada empírica, la lectura mantiene el valor del escalón entre observaciones. En curvas RF, los límites infinitos se muestran como ±∞ aunque su marca se dibuje en el borde de la escala.
- Fase y retardo no definidos se indican como tales. Δy usa la representación dibujada: una fase principal puede saltar 2π; esa diferencia no es una derivada ni un retardo de grupo.
- Desde la 1.8.2, los mapas rectangulares 2D permiten fijar celdas A/B. La tabla usa filas para x, y y el valor, con columnas A, B y B−A. Se leen los datos originales y el centro de la celda seleccionada, respetando ejes invertidos y celdas de distinto tamaño. Los datos enmascarados se indican como no definidos. No se adivinan valores de imágenes RGB ni de mallas curvas; las vistas 3D mantienen su navegación habitual. Los mapas se consultan sólo sobre su propio eje vertical.
- Mientras están activos desplazamiento o zoom, se conserva esa herramienta. Los clics de edición de polos y ceros siguen destinados al diseño; allí pueden fijarse lecturas con los botones. Al agregar raíces, una cruz representa un polo y un círculo representa un cero, con su centro sobre el punto de inserción.

Los cursores no modifican los datos ni se incluyen en las imágenes exportadas. La carga de una posición fuera de la vista puede desplazar el eje horizontal. Cambiar el resultado libera las lecturas anteriores para evitar medir trazas que ya no existen.

## Comparar resultados

Abrí **Resultados → Comparar resultados** o el botón de la biblioteca. Elegí dos señales con igual dominio y unidades o dos sistemas del mismo dominio. Las opciones de B se filtran por compatibilidad.

Las señales conservan su origen y fase. Las métricas usan sólo coordenadas almacenadas exactamente coincidentes, sin relleno ni interpolación. No tener puntos comunes significa que no hay comparación numérica, no que sean iguales. El RMS es un promedio sobre los puntos comparados.

En la cabecera de la figura, abrí **Representación → Trazas** para elegir **Superponer A y B** o **Diferencia B−A**. **Representación → Componentes** cambia entre real e imaginaria y módulo y fase. **Exportar comparación CSV…**, junto a los resultados, guarda las coordenadas comunes y las componentes de A, B y B−A. El CSV identifica las entradas no definidas y las diferencias fuera de rango. Para exportar una diferencia hacen falta puntos comunes.

Si existen impulsos de Dirac, **Representación → Parte** permite elegir muestras ordinarias o pesos. El CSV exporta ambas partes con una columna que las identifica. Los pesos se comparan en la unión de sus posiciones. La ausencia de un impulso equivale a peso cero en esa posición.

Las métricas distinguen una diferencia nula de un valor positivo que queda fuera del rango de float64. Los datos se capturan al calcular: editar después las fuentes no modifica el informe ni su exportación. La biblioteca registra el informe y sus dos entradas; la comparación no vuelve a publicar esas señales como resultados nuevos.

Para dos H(s) o dos H(z), elegí el intervalo angular común. Ambas se evalúan en las mismas frecuencias y el informe conserva las condiciones de cada sistema. La interpretación como Fourier requiere una ROC compatible. La comparación se registra con sus dos orígenes en la biblioteca de Resultados.

Los colores de ventanas, informes y figuras pueden elegirse desde **Vista → Tema**. La [guía de apariencia](appearance.md) describe los temas disponibles.

## Editar polos y ceros y cambiar el alcance

La ventana del plano de diseño incluye el selector **Agregar polo × / Agregar cero ○ / Mover punto / Quitar punto**. Está sincronizado con el documento de diseño. Al elegir una acción de edición se desactiva la herramienta de desplazamiento o zoom de la barra, para que el siguiente clic edite el punto elegido.

La **rueda** cambia el zoom alrededor del mouse en el plano binómico. **Acercar +** y **Alejar −** cambian la escala visible; **Ajustar a raíces** encuadra el diseño completo. En polar se modifica el alcance radial. La nueva vista se conserva al colocar raíces y actualizar el sistema. Para insertar una raíz en 2, alejá primero el plano hasta que esa posición quede visible. La carga exacta desde la lista sigue disponible y encuadra las raíces introducidas.


## Zoom del espectro de ventanas

En **Generar ventanas → Espectro de la ventana**, el dibujo se adapta al intervalo visible. Al ampliar se recuperan las muestras originales de esa región; en una vista amplia se conservan extremos locales. Los cursores consultan el espectro completo y mantienen las posiciones fijadas durante el zoom. La selección dibujada no modifica las medidas ni las muestras exportables. La escala lineal/dB se elige dentro de la figura.
