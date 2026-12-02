# Fase 09B · Experiencia de uso y consolidación funcional

## Línea base y estado operativo

La subfase trabaja en `develop` para preparar 2.7.1 Preview. La etiqueta `v2.7.0` resuelve al candidato `f7e0780` y su expediente acredita 1842 pruebas y 150 casos preventivos por plataforma. La base de documentación es `9b80e50`. Las referencias remotas iniciales son `main` en `519acb6` y `v2.0.0` en `adfad5c`. [Calificación de 2.7.0](QUALIFICATION.md) · [Política de entrega](../RELEASE_POLICY.md) · [Arquitectura incremental](../ADR-004-INCREMENTAL-ENGINEERING.md)

| Perfil acreditado de 2.7.0 | Windows | Linux |
| --- | ---: | ---: |
| Arranque de escritorio offscreen | 545 ms | 585 ms |
| Mediana de navegación | 16,50 ms | 7,00 ms |
| Renderizado del perfil de escritorio | 77,60 ms | 69,12 ms |
| Proyecto integrado, perfil de 4096 bits | 2,038 s | 1,920 s |

El arranque es una observación prioritaria para 2.7.1. La medición histórica cubre navegación, herramientas y representación. Biblioteca, temas, editor y mediciones gráficas necesitan perfiles comparables propios. MAT conserva su alcance de archivos confiables, la ejecución mantiene reservas estimadas y cancelación cooperativa, y la firma del actualizador acredita el manifiesto. [Perfiles](RESOURCE_PROFILES.md) · [Riesgos](QUALIFICATION.md#riesgos-y-deuda-técnica)

| Paquete | Evidencia inicial y observación | Estado |
| --- | --- | --- |
| WP-00 · Inventario | 64 herramientas agrupadas, 121 entradas de detalle, 147 rutas y 10 áreas. El catálogo y las rutas son las fuentes de inventario. [Herramientas](../../../signallab_pc/tool_catalog.py) · [Rutas](../../../signallab_pc/workspaces.py) · [Inventario histórico](../TOOL_INVENTORY.md) | Base registrada. Sigue la revisión por herramienta. |
| WP-01 · Descubribilidad | «Transformada» no permitía elegir `N` aunque `DFTRequest` ya admite recorte y relleno. El campo está ahora antes de la señal y distingue `N` de las muestras de entrada `L`. [Contrato DFT](../DFT_PILOT_API.md) | Caso DFT verificado. Sigue el inventario de casos equivalentes. |
| WP-02 · Constructor | Resultados incorpora un editor secuencial para las 28 operaciones y sus parámetros anidados. Usa el esquema 1, el planificador existente y publicación transaccional. [Definiciones](PROJECT_WORKFLOWS.md) · [Motor](../../../signallab_pc/workflow_application.py) | Implementado y verificado en Windows offscreen. Sigue la aceptación por tareas y plataformas. |
| WP-03 · Biblioteca | Las 193 entradas cargan en el escritorio. La auditoría de recursos y enlaces identificó 308 esquemas, regenerados en los diez temas. Se puede ampliar cada dibujo y el constructor enlaza la ayuda de sus 28 operaciones. [Inventario](evidence/ux_09b/library-inventory.csv) · [Renderizado](../../../signallab_pc/theory_panel.py) | Verificación estructural y temática local completada. Continúa el contraste científico y editorial por artículo. |
| WP-04 · Cursores | El controlador común cubre lugar de raíces, polos y ceros, Smith, constelaciones, histogramas, diagramas de ojo y mapas escalares. [Controlador](../../../signallab_pc/plot_probe.py) · [Lugar de raíces](../../../signallab_pc/loop_study_panel.py) · [Cursores actuales](../../cursors.md) | 85 pruebas dirigidas aprobadas en Windows offscreen. Continúa la comparación de rendimiento y la revisión de las otras representaciones. |
| WP-05 a WP-08 | Integración, escenarios, calificación y publicación con manifiesto firmado. | Pendientes. |

La estructura editorial de referencia separa el problema, los argumentos, los resultados, los ejemplos y el algoritmo. Cada artículo de SignalLab debe comprobarse contra su formulario y motor. [Documentación oficial de FFT de MATLAB](https://www.mathworks.com/help/matlab/ref/fft.html)

## Evidencia dirigida

En `Fourier → Transformada de Fourier → DFT / FFT · Transformada directa`, `N` se ajusta sin cambiar de estudio. El caso de escritorio contrasta recorte y relleno con suma directa, verifica la separación `2π/N`, comprueba la invalidación del resultado y reabre el valor de `N` desde SLPROJ. La búsqueda de la Biblioteca devuelve la guía pertinente por los cinco términos probados. La comparación visual se tomó a 1366×768 con Qt offscreen en Windows. [Vista de 2.7.0](evidence/ux_09b/dft-2.7.0.png) · [Vista de 09B](evidence/ux_09b/dft-09b.png)

El cursor del lugar de raíces conserva puntos libres, entra al ajuste dentro de 9 píxeles y lo libera fuera de 14. `K` proviene del índice del polo en la rejilla de cálculo. En continuo se muestran ζ y ωₙ para polos distintos del origen. En discreto se muestra el módulo de `z`. La verificación cubre guías, polos asociados, liberación al alejarse, fijación y selección en ambos dominios.

La proximidad en planos complejos e I/Q se mide en píxeles lógicos. Smith reutiliza A/B y consulta la frecuencia y la impedancia con la referencia del puerto. El diagrama de ojo comparte la trayectoria de lectura entre I y Q y permite identificar el índice de decisión y el de la muestra. El histograma lee el intervalo real, incluyendo su borde derecho en el último bin, y obtiene el recuento de las observaciones guardadas. Las pruebas verificaron la liberación del ajuste, la conservación de una lectura durante zoom, los límites de los bins y el índice original de la muestra. [Pruebas](../../../tests/test_measurement_views.py)

El constructor abre una definición JSON, un ejemplo de la Biblioteca o el informe de una corrida. Sus controles distinguen parámetros escalares, opciones, vectores, matrices complejas y cadenas de canal. La validación deja el proyecto intacto, incluso al usar el atenuador incluido. El recorrido DFT, inversa y comparación se construyó desde el formulario en Windows offscreen y comparó los bins con la suma matemática directa. La señal restaurada conservó origen, reloj y unidades. [Constructor de flujos](evidence/ux_09b/workflow-builder.png) · [Pruebas del editor](../../../tests/test_workflow_builder.py)

Se renderizaron en el visor Qt las 122 guías, los 34 ejemplos, las 19 referencias y los 18 conceptos. Los vínculos relacionados resolvieron dentro del catálogo y los 308 recursos de imagen se pudieron abrir. La hoja CAS usa una guía de escritura y una referencia aparte para argumentos. Se conservaron los colores semánticos de las bandas y se comprobó que el cambio de tema mantiene la posición de lectura y el enlace para volver a la herramienta abierta por F1. En DFT y ventanas, el primer esquema distingue recorte, longitud observada y relleno. La guía FIR pone primero el esquema de amplitudes y tolerancias. [Inventario Qt](evidence/ux_09b/library-inventory.csv) · [Azul noche](evidence/ux_09b/library-navy.png) · [Blanco](evidence/ux_09b/library-white.png)

La matriz remota se reservará para un candidato completo verificado localmente. El registro indicará el SHA y la ejecución para reanudar después de la pausa experimental de 09B.
