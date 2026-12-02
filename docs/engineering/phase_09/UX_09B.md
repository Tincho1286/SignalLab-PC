# Fase 09B · Experiencia de uso y consolidación funcional

## Línea base y estado operativo

La subfase 09B publicó 2.7.1 Preview desde `develop`. Su base es `v2.7.0`, que resuelve al candidato `f7e0780` y acredita 1842 pruebas y 150 casos preventivos por plataforma. La base de documentación es `9b80e50`. Las referencias remotas iniciales son `main` en `519acb6` y `v2.0.0` en `adfad5c`. [Calificación de 2.7.1](QUALIFICATION_2.7.1.md) · [Calificación de 2.7.0](QUALIFICATION.md) · [Política de entrega](../RELEASE_POLICY.md) · [Arquitectura incremental](../ADR-004-INCREMENTAL-ENGINEERING.md)

| Perfil acreditado de 2.7.0 | Windows | Linux |
| --- | ---: | ---: |
| Arranque de escritorio offscreen | 545 ms | 585 ms |
| Mediana de navegación | 16,50 ms | 7,00 ms |
| Renderizado del perfil de escritorio | 77,60 ms | 69,12 ms |
| Proyecto integrado, perfil de 4096 bits | 2,038 s | 1,920 s |

El arranque es una observación prioritaria para 2.7.1. La medición histórica cubre navegación, herramientas y representación. Biblioteca, temas, editor y mediciones gráficas necesitan perfiles comparables propios. MAT conserva su alcance de archivos confiables, la ejecución mantiene reservas estimadas y cancelación cooperativa, y la firma del actualizador acredita el manifiesto. [Perfiles](RESOURCE_PROFILES.md) · [Riesgos](QUALIFICATION.md#riesgos-y-deuda-técnica)

| Paquete | Evidencia inicial y observación | Estado |
| --- | --- | --- |
| WP-00 · Inventario | 64 herramientas agrupadas, 121 entradas de detalle, 147 rutas y 10 áreas. Se abrieron 132 rutas de cálculo en dos tamaños y se inventariaron 15 accesos de agrupación o despacho. [Formularios en Windows](evidence/ux_09b/form-audit-windows.csv) · [Inventario histórico](../TOOL_INVENTORY.md) | Geometría inicial y 539 selecciones de variantes verificadas en Windows offscreen. |
| WP-01 · Descubribilidad | «Transformada» ahora muestra `N` antes de la señal y lo distingue de las muestras de entrada `L`. La búsqueda consulta los nombres de los campos y enfoca una coincidencia visible al abrir la herramienta. [Contrato DFT](../DFT_PILOT_API.md) | Caso DFT y acceso por búsqueda verificados. Sigue el repaso de formularios. |
| WP-02 · Constructor | Resultados incorpora un editor secuencial para las 28 operaciones y sus parámetros anidados. Usa el esquema 1, el planificador existente y publicación transaccional. [Definiciones](PROJECT_WORKFLOWS.md) · [Motor](../../../signallab_pc/workflow_application.py) | Implementado y verificado en Windows offscreen. Sigue la aceptación por tareas y plataformas. |
| WP-03 · Biblioteca | Las 193 entradas cargan en el escritorio. La auditoría de recursos y enlaces identificó 308 esquemas, regenerados en los diez temas. Se puede ampliar cada dibujo y el constructor enlaza la ayuda de sus 28 operaciones. [Inventario](evidence/ux_09b/library-inventory.csv) · [Renderizado](../../../signallab_pc/theory_panel.py) | Catálogo, temas y ejemplos verificados. El dictamen detalla el alcance de la revisión editorial y las precisiones registradas. |
| WP-04 · Cursores | El controlador común cubre lugar de raíces, polos y ceros, Smith, constelaciones, histogramas, diagramas de ojo y mapas escalares. [Controlador](../../../signallab_pc/plot_probe.py) · [Lugar de raíces](../../../signallab_pc/loop_study_panel.py) · [Cursores actuales](../../cursors.md) | 85 pruebas dirigidas aprobadas en Windows offscreen y comparación de rendimiento registrada. |
| WP-05 a WP-08 | Integración, escenarios, calificación y publicación con manifiesto firmado. [Recorridos para la aceptación](ACCEPTANCE_09B.md) | Windows y Linux calificados. Publicación verificada. Aceptación funcional pendiente. |

La estructura editorial de referencia separa el problema, los argumentos, los resultados, los ejemplos y el algoritmo. Cada artículo de SignalLab debe comprobarse contra su formulario y motor. [Documentación oficial de FFT de MATLAB](https://www.mathworks.com/help/matlab/ref/fft.html)

## Evidencia dirigida

En `Fourier → Transformada de Fourier → DFT / FFT · Transformada directa`, `N` se ajusta sin cambiar de estudio. El caso de escritorio contrasta recorte y relleno con suma directa, verifica la separación `2π/N`, comprueba la invalidación del resultado y reabre el valor de `N` desde SLPROJ. La búsqueda de la Biblioteca devuelve la guía pertinente por los cinco términos probados. La comparación visual se tomó a 1366×768 con Qt offscreen en Windows. [Vista de 2.7.0](evidence/ux_09b/dft-2.7.0.png) · [Vista de 09B](evidence/ux_09b/dft-09b.png)

Buscar «Longitud DFT», «Cantidad de muestras DFT» o «NFFT» desde el escritorio abre el cálculo directo y enfoca **Longitud de la DFT N (puntos)**. La prueba abre el mismo formulario en una ventana angosta y confirma que la búsqueda conserva el valor escrito. El acceso rápido también encuentra el constructor por su nombre.

El recorrido geométrico abrió los formularios a 1366×768 y 920×580 en Windows offscreen. Los editores y botones visibles en el modo inicial quedaron dentro de su área de entrada. El inventario distingue las rutas de despacho, que reutilizan otros formularios. En `0b86f0c`, `tools/audit_workbench_ux.py` recorrió 121 vistas, 49 contextos iniciales, 539 opciones y 149 guías de operación, con las tres ayudas del lazo de control accesibles. En `a263113`, la búsqueda también desplegó un campo avanzado de la herramienta adaptativa y conservó su valor. El escalado real permanece en los recorridos de aceptación.

El cursor del lugar de raíces conserva puntos libres, entra al ajuste dentro de 9 píxeles y lo libera fuera de 14. Su anillo hueco rodea los marcadores de inicio y fin para que sigan siendo legibles al coincidir con un polo. `K` proviene del índice del polo en la rejilla de cálculo. En continuo se muestran ζ y ωₙ para polos distintos del origen. En discreto se muestra el módulo de `z`. La verificación cubre guías, polos asociados, liberación al alejarse, fijación y selección en ambos dominios.

La proximidad en planos complejos e I/Q se mide en píxeles lógicos. Smith reutiliza A/B y consulta la frecuencia y la impedancia con la referencia del puerto. El diagrama de ojo comparte la trayectoria de lectura entre I y Q y permite identificar el índice de decisión y el de la muestra. El histograma lee el intervalo real, incluyendo su borde derecho en el último bin, y obtiene el recuento de las observaciones guardadas. Las pruebas verificaron la liberación del ajuste, la conservación de una lectura durante zoom, los límites de los bins y el índice original de la muestra. [Pruebas](../../../tests/test_measurement_views.py)

El constructor abre una definición JSON, un ejemplo de la Biblioteca o el informe de una corrida. Sus controles distinguen parámetros escalares, opciones, vectores, matrices complejas y cadenas de canal. La validación deja el proyecto intacto, incluso al usar el atenuador incluido. El recorrido DFT, inversa y comparación se construyó desde el formulario en Windows offscreen y comparó los bins con la suma matemática directa. La señal restaurada conservó origen, reloj y unidades. [Constructor de flujos](evidence/ux_09b/workflow-builder.png) · [Pruebas del editor](../../../tests/test_workflow_builder.py)

La verificación de la realización embebida detectó que la validación previa aceptaba una comparación en segundos aunque faltaba el instante de la primera muestra. El planificador ahora propaga los datos de reloj conocidos a través de DFT, inversa, filtrado y realización en punto fijo. Reutiliza las validaciones de tiempo de la comparación y del filtro. La falta de reloj y la discrepancia entre Fs y T se informan antes de ejecutar, con la etapa que requiere la corrección. Los datos que se obtienen durante el cálculo se siguen verificando en ejecución.

## Convenciones compartidas

- En entradas, el nombre del campo y sus unidades acompañan al editor. La búsqueda usa la terminología del formulario y la ayuda se abre en el contexto que está activo.
- En resultados, **Abrir gráfico**, reutilización, CAS y exportación conservan su orden. Un cambio en los datos requiere recalcular para actualizar el resultado.
- Un flujo visual guarda la misma definición que aceptan Python y CLI. La navegación y los formularios viven en Qt. Los motores, la validación y la publicación siguen compartidos en la frontera de aplicación.
- Cada figura conserva las coordenadas de sus datos almacenados. Los cursores muestran el tipo de lectura y las unidades que admite la representación. El movimiento usa datos ya calculados.

Se renderizaron en el visor Qt las 122 guías, los 34 ejemplos, las 19 referencias y los 18 conceptos. Los vínculos relacionados resolvieron dentro del catálogo y los 308 recursos de imagen se pudieron abrir. La hoja CAS usa una guía de escritura y una referencia aparte para argumentos. Se conservaron los colores semánticos de las bandas y se comprobó que el cambio de tema mantiene la posición de lectura y el enlace para volver a la herramienta abierta por F1. En DFT y ventanas, el primer esquema distingue recorte, longitud observada y relleno. La guía FIR pone primero el esquema de amplitudes y tolerancias. [Inventario Qt](evidence/ux_09b/library-inventory.csv) · [Azul noche](evidence/ux_09b/library-navy.png) · [Blanco](evidence/ux_09b/library-white.png)

La matriz remota calificó `cfa0b03` en una sola ejecución. El punto de control permitió reanudar después de la pausa y verificar la publicación con los paquetes de esa corrida. [Quality Gate y distribución](QUALIFICATION_2.7.1.md)

## Medición local de cursores

Se ejecutaron 240 movimientos por figura en Windows con las dos revisiones sobre el mismo equipo, Python 3.14.10, Qt 6.12.0 y Matplotlib 3.11.2. El perfil usa figuras de 1100×680 y omite 28 movimientos de calentamiento. Mide el manejo de cada movimiento con renderizado Qt offscreen. [Programa](../../../tools/benchmark_cursor_motion.py) · [Mediciones](evidence/ux_09b/cursor-profile-windows.json)

| Figura | P95 en `f7e0780` | P95 en `ebb86ed` |
| --- | ---: | ---: |
| Dos espectros en eje logarítmico, 250 001 valores por curva | 3,00 ms | 2,17 ms |
| Constelación con 4096 observaciones | 2,65 ms | 2,25 ms |
| Ojo con 96 trayectorias en cada componente | 69,63 ms | 2,63 ms |
| Lugar de raíces con 98 304 posiciones calculadas | 0,45 ms | 2,87 ms |
| Mapa escalar de 1024×512 | 0,88 ms | 4,12 ms |

La agrupación de trayectorias reduce de 192 a 4 las trazas examinadas por el controlador en el perfil del ojo. El lugar de raíces incorpora búsqueda magnética y guías. El mapa incorpora la segunda guía y mantiene la lectura del valor almacenado. La copia del fondo ocupa aproximadamente 2,4 MB por figura. En una segunda medición de `0b86f0c`, el primer movimiento tardó entre 1,44 y 30,13 ms según la figura. El lugar de raíces pagó el mayor costo inicial al calcular sus posiciones en pantalla. El P95 de movimientos posteriores osciló entre 1,28 y 3,47 ms en las cinco figuras.

## Medición local de escritorio

Se compararon `f7e0780` y `a263113` en el mismo equipo Windows con Qt offscreen, una configuración temporal y ventana de 1280×800. El perfil de temas mantuvo cinco herramientas y una guía de la Biblioteca abiertas y tomó la mediana de cinco cambios. El proyecto recorrió DFT, IDFT y comparación de 4096 muestras con reloj físico. El guardado y la reapertura usaron SLPROJ.

| Operación | 2.7.0 | `a263113` |
| --- | ---: | ---: |
| Arranque del escritorio | 873 ms | 397 ms |
| Navegación con herramientas ya abiertas, mediana | 35,57 ms | 32,14 ms |
| Abrir Biblioteca | 238 ms | 115 ms |
| Abrir un artículo, mediana | 23,09 ms | 26,76 ms |
| Cambio de tema, mediana | 8,33 s | 5,75 s |
| Validar el flujo | 0,22 ms | 0,43 ms |
| Ejecutar el flujo | 11,10 ms | 8,01 ms |
| Guardar y reabrir el proyecto | 5,86 y 14,60 ms | 9,48 y 14,68 ms |
| Cancelar el flujo | 0,99 ms | 1,06 ms |
| Tamaño del SLPROJ | 202 875 bytes | 202 875 bytes |
| Pico de memoria residente del proceso | 390,1 MB | 393,2 MB |

La hoja global de estilo ahora se aplica una sola vez y se conserva la posición de lectura capturada antes de cambiar la paleta. El cambio de tema sigue siendo perceptible con varias herramientas abiertas. El renderizado de artículos agrega esquemas que se adaptan al tema y la validación previa agrega comprobaciones del reloj físico. Los tiempos de una sola ejecución, incluido guardado, sirven para comparar este perfil local. La calificación por plataforma mide la variabilidad de sus propios perfiles.
