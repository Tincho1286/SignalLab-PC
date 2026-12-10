# Guía de revisión funcional · 2.9.4 Preview

Esta revisión complementa la matriz automatizada de Windows y Linux con comprobaciones visuales en un escritorio real.

1. Al iniciar, observá la pantalla de carga. Hasta que aparezca el catálogo no deberían mostrarse ventanas blancas de herramientas. Abrí por primera vez Filtros ideales, Análisis LTI, Serie de Fourier, Transformada Z, CAS y Biblioteca; repetí con otro tema y después de recuperar una sesión anterior.
2. En Filtros ideales, comprobá que la leyenda H(ω) esté encima del editor y utilizá **Fórmula** y **Por tramos**. El ancho útil de la fórmula, la tabla y la vista previa debe ser el del formulario, sin desplazamiento horizontal para los controles habituales.
3. Recorré las entradas de DFT, Transformadas racionales, Muestreo, Sistemas LTI, Redes multipuerto y Variantes de SDR. Comprobá los mismos controles después de cambiar la operación o desplegar opciones avanzadas.
4. Repetí la revisión a 1366 × 768 y con la escala de interfaz de 85 %, 100 % y 125 %. En pantallas angostas el espacio de entradas y resultados puede presentarse mediante pestañas. Los campos deben seguir siendo legibles y accesibles usando el desplazamiento vertical.
5. Calculá una DFT de [1, 2, 1] y una operación en CAS. Confirmá que el tiempo de cada una aparece abajo a la derecha junto al contador de resultados; al cambiar de documento debe recuperarse la medición correspondiente, y al abrir una herramienta sin cálculo no debe aparecer la duración de otra.
6. Ejecutá un flujo finito y luego un flujo en vivo. El primero debe mostrar tiempo y cantidad de resultados en el pie del constructor; el segundo no debe mostrar tiempo de cálculo. En el monitor SDR tampoco debe aparecer una medición de una recepción anterior.
7. Cambiá entre Vanta Black, claro y un tema personalizado. Verificá el enfoque, colores, contrastes y apertura de documentos. En un entorno con compositor o escala fraccionaria, prestá especial atención a la primera apertura.

No se requieren cambios en la LTS. La confirmación de la ausencia de destellos en el compositor nativo corresponde a esta prueba de escritorio.
