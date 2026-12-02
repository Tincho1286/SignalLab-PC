# Calificación de SignalLab Engineering 2.7.1 Preview

La matriz acumulativa aprobó el candidato `cfa0b030369a727a156ae9bf6ea9d927c89165bc` de `develop` en Windows Server 2022 y Ubuntu 22.04. Los dos entornos ejecutaron la misma suite sobre las mismas fuentes. Esta entrega corresponde a la subfase 09B. La aceptación funcional en escritorio real queda a cargo del propietario. [Matriz del candidato](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46875755018) · [Guía de aceptación](ACCEPTANCE_09B.md)

## Alcance y trazabilidad

| Área | Evidencia |
| --- | --- |
| Navegación y formularios | Se recorrieron 121 vistas, 539 selecciones y 149 guías, y se verificó la geometría inicial a 1366×768 y 920×580 en Windows offscreen. La DFT directa expone N y conserva la convención de fase. La búsqueda abre el campo solicitado, incluso dentro de opciones avanzadas. |
| Constructor de flujos | Las 28 operaciones conservan el mismo esquema y la misma frontera científica que Python y CLI. Los recorridos integran relojes, unidades, validación de dependencias, cancelación con publicación atómica y reapertura desde JSON o SLPROJ. Los recibos verificados ofrecen edición y repetición. |
| Biblioteca | Se constató la carga de las 193 entradas y los recursos de los 308 esquemas en todos los temas. La comparación por identificador conservó los 193 artículos. Cambiaron el texto de Flujos de proyecto y las fichas de DFT, ventanas de Fourier, filtrado adaptativo e inversa numérica Z. La matriz ejecutó 11 ejemplos algebraicos y 19 guiados contra sus expresiones o resultados esperados y cubrió los flujos integrados con referencias independientes. El contraste de redacción científica se concentró en los recorridos y campos modificados. |
| Cursores | El controlador compartido conserva el seguimiento libre, guías, ajuste en coordenadas de pantalla y selección A/B. Los casos de regresión comprueban valores almacenados en las figuras de RF, el intervalo exacto del histograma, la trayectoria del ojo y los polos al mismo K. |
| Contratos y distribución | Se conservaron los controles acumulados de proyectos históricos, actualidad de inventarios nativos, escenarios de recursos, portables y actualización. |

Las causas y pruebas de los cambios de navegación, reloj, fórmulas de ayuda y figuras se detallan en el [expediente de experiencia de uso](UX_09B.md). La [frontera de aplicación](../ADR-004-INCREMENTAL-ENGINEERING.md) conserva los cálculos y el registro de procedencia fuera de Qt.

La revisión de la ayuda dejó dos precisiones editoriales. La DTFT utiliza una frecuencia angular de variación continua y se repite cada 2π rad/muestra. La continuidad de la función queda garantizada cuando la secuencia es absolutamente sumable, incluido cualquier registro finito. Una sinc bilateral puede tener un espectro con saltos. En la inversa numérica de Z, además del máximo de 4096 muestras, cada índice debe estar entre −4096 y 4096. El motor ya aplica esa restricción.

## Pruebas y cobertura

| Plataforma | Pruebas | Casos preventivos | Líneas | Ramas |
| --- | ---: | ---: | ---: | ---: |
| Windows | 1864 | 150 | 90,58 % | 79,09 % |
| Linux | 1864 | 150 | 90,54 % | 79,08 % |

Los mínimos observados en los once componentes críticos de Fase 09 fueron 93,22 % de líneas y 85,37 % de ramas. La recuperación nativa conservó 51/51 líneas y 12/12 ramas. Se mantuvieron los componentes y umbrales acumulados. La caída respecto de 2.7.0 fue de 0,108 puntos de líneas y 0,003 de ramas en Windows, y de 0,107 y 0,003 en Linux. Ambos sistemas cubrieron 1506 líneas nuevas o reescritas. [Quality Gate](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.1/quality-gate-09.json)

El cotejo de líneas y arcos históricos identifica dos líneas y una rama que dejaron de observarse en ambos sistemas. En `probe_data.py`, el único eje que usaba `_signallab_custom_cursor` era Smith, que pasó al controlador compartido. En `theme_presets.py`, la hoja de estilo principal se reconstruye desde sus tokens. El reemplazo de colores literales permanece para hojas locales. [Desglose por línea y rama](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.1/coverage-attribution.json)

## Rendimiento y límites

| Medición del escritorio offscreen | Windows 2.7.0 → 2.7.1 | Linux 2.7.0 → 2.7.1 |
| --- | ---: | ---: |
| Arranque | 545 → 567 ms | 585 → 647 ms |
| Navegación con herramientas ya abiertas, mediana | 16,50 → 21,31 ms | 7,00 → 6,41 ms |
| Renderizado del perfil | 77,60 → 78,24 ms | 69,12 → 78,44 ms |
| Pico residente del perfil | 317,9 → 319,4 MB | 345,4 → 345,4 MB |

El arranque aumentó en ambos entornos de CI. En el perfil local de temas, el cambio bajó de 8,33 a 5,75 s con cinco herramientas abiertas. La variación de las dos mediciones se registra con sus condiciones. Los cursores del diagrama de ojo recorrieron 240 posiciones, con un P95 de 2,63 ms frente a 69,63 ms en la comparación local. El lugar de raíces y el mapa escalar incorporan ajuste y guías con mayor costo de seguimiento en ese perfil. [Mediciones locales](UX_09B.md#medición-local-de-cursores)

El proyecto integrado de 4096 bits tardó 2,09 s en Windows y 2,14 s en Linux, con picos residentes de 211 y 219 MiB. La recuperación de 128 réplicas tardó 0,169 y 0,079 s. Desde la solicitud de cancelación hasta el descarte del flujo transcurrieron 0,140 y 0,116 ms, respectivamente. Los perfiles conservaron el archivo previo y permitieron repetir el cálculo. El presupuesto de memoria sigue expresándose como reserva estimada y la cancelación es cooperativa. [Perfil y límites](RESOURCE_PROFILES.md)

## Seguridad, actualizador y distribución

Los inventarios verificaron CPython 3.14.10, Qt 6.12.1 y OpenSSL 4.0.3 en `cryptography`. El control nativo cotejó las ruedas oficiales de Qt y Shiboken. MAT conserva el alcance aprobado para archivos confiables. La firma Ed25519 autentica el manifiesto del actualizador. La confianza de Windows en el ejecutable mantiene el seguimiento E-04. [Seguridad](SECURITY_REVIEW.md) · [Firma](../../development/signing.md)

Las pruebas de actualización en sitio desde 2.7.0 Preview y desde 2.0.0 Stable/LTS conservaron la sesión y rechazaron un instalador alterado en ambos sistemas. Los hashes de los instaladores probados coinciden con los candidatos verificados. El caso desde la LTS usó un canal de ensayo aislado. La preparación de los paquetes se completó en la matriz acumulativa. [Comprobantes](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.1/verified-build.json)

## Método experimental

Se lanzó una matriz oficial de calificación y hubo una reanudación manual. La sesión terminó al registrar la ejecución y el SHA en el punto de control. En la reanudación se reutilizaron sus paquetes, el expediente de calificación y las dos versiones de partida para el ensayo de actualización. Los binarios publicados proceden de esa matriz. La verificación local se concentró en las zonas modificadas y la suite integral se ejecutó en CI.

Los controles locales detectaron la confusión entre un nombre de operación y el de un campo en la búsqueda, el cambio de posición de lectura al actualizar el tema y la pérdida del marcador hueco del lugar de raíces. Las pruebas de flujos se adaptaron para usar el ejecutor real. Los identificadores y comprobantes del punto de control permitieron retomar la corrida exacta. La obtención de paquetes grandes necesitó descargar por rangos debido a la latencia de la transferencia completa. La pausa reduce la actividad durante la espera de CI y requiere que el propietario reactive el trabajo. Este ensayo no cambia la política permanente de desarrollo.

El contador acumulado del objetivo registró 1 694 189 tokens al verificar la publicación. El ensayo carece de una línea de base comparable para atribuir un ahorro al método de pausa y reanudación.

## Evidencia pública

La publicación `v2.7.1`, identificada por GitHub con el número `466357537`, apunta al SHA calificado. Se cotejaron tamaños y SHA-256 de los 19 adjuntos, incluidos los instaladores, portables y fuentes. El cliente del actualizador verificó el manifiesto firmado para Windows y Linux. Stable/LTS seleccionó 2.0.0 y conservó sus 14 adjuntos comprobados. Las referencias remotas se verificaron con `main` en `519acb64666ee699d93d60e285737c76bd0d60bc` y dos ramas activas. [Publicación](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.7.1) · [Sumas SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.1/SHA256SUMS-2.7.1.txt) · [Manifiesto](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.1/SignalLab-updates.json)

La aceptación funcional y el cierre de Fase 09 requieren revisión del propietario. [Guía de aceptación](ACCEPTANCE_09B.md)
