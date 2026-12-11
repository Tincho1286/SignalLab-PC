# Decisiones de Biblioteca y escritorio

## Preparación de vistas recientes

Durante el arranque se preparan hasta dos herramientas recientes de documentos distintos. Se construye cada página con el mismo método que usa la navegación. Qt dispone sus controles con el tamaño del área de trabajo y realiza un primer pintado fuera de la vista. Al abrirla se seleccionan el mismo formulario y su misma vista. El redibujado normal de Qt sigue respondiendo a cambios de tamaño, escala o tema.

Las páginas preparadas todavía no son borradores del usuario. Se incorporan al estado de la sesión al abrirlas. Una variante que sólo se preparó sigue admitiendo la copia automática de una entrada compatible. Si hay una recuperación pendiente, el inicio conserva ese recorrido y valida primero el proyecto.

| Perfil de Windows offscreen | 2.9.5 | Dos vistas preparadas |
| --- | ---: | ---: |
| Construcción y presentación del escritorio | 879 ms | 2.553 ms |
| Primera apertura de la DFT reciente | 783 ms | 61 ms |
| Apertura de la Biblioteca | 189 ms | 180 ms |
| Pico de memoria tras construir el escritorio, mediana | 290 MiB | 322 MiB |

Las tres repeticiones observaron la reutilización del mismo widget preparado. El perfil mide desde la construcción, con los módulos de escritorio ya importados. La revisión en escritorio real debe volver a observar la primera presentación y la geometría bajo escala fraccionaria. [Medición anterior](evidence/windows-performance-before.json) · [Medición con precarga](evidence/windows-performance-preloaded.json).

## Precarga de todas las herramientas

La indicación posterior del propietario amplió la precarga de dos vistas recientes a las 125 herramientas, el CAS, Flujos, Resultados y la Biblioteca. El indicador de inicio anuncia cada herramienta. La aplicación conserva los objetos y la navegación utiliza esas vistas preparadas. Abrir una sesión conserva las vistas intactas y restaura los datos del proyecto en los formularios correspondientes.

El costo de esta decisión es un arranque más largo y mayor consumo inicial. En el perfil de Windows offscreen sobre `bb59a34`, el arranque completo tomó 50,16 s con un pico de 1304,42 MiB y la mediana para abrir una herramienta por primera vez fue de 108,81 ms. Las guías y sus figuras se generan cuando se abren. La comprobación del comportamiento en escritorios reales y el perfil acumulativo corresponden al candidato final. [Medición de las 125 rutas](evidence/windows-desktop-preloaded-bb59a34.json).
