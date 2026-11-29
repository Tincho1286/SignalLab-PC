# Referencias externas y decisiones numéricas

Las versiones de NumPy, SciPy, SymPy y mpmath proceden de `requirements-lock.txt`. El candidato conserva las mismas dependencias de ejecución. Los oráculos básicos usan fórmulas cerradas, residuos normalizados, identidades de factorización y soluciones fabricadas.

| Referencia | Función y decisión |
| --- | --- |
| NumPy | Dependencia directa para arreglos, álgebra lineal densa y FFT. La fase y los índices de la inversión Z se verifican con recurrencias o pares bilaterales conocidos. |
| SciPy | Dependencia directa para ecuaciones matriciales, interpolación, optimización, integradores y DST. Se verifica cada ruta con oráculos analíticos o estructurales fuera de la función de producción. |
| SymPy | Dependencia directa para expresiones exactas y condiciones de dominio. Las pruebas contrastan equivalencias con racionales, sustituciones concretas y restricciones conservadas en proyectos. |
| mpmath | Dependencia ya incluida y motor de de Hoog. La inversión compara dos órdenes y se acredita con pares analíticos y controles de resolución. La concordancia entre órdenes estima convergencia local. [Métodos de inversión](https://mpmath.org/doc/current/calculus/inverselaplace.html) |
| python-control | Comparador adicional ejecutado fuera del entorno de distribución. Un lazo escalado entre K=0 y K=3 dio 61 pares de polos con diferencia máxima de `1,35 × 10⁻¹⁵` respecto de python-control 0.10.2. Ambos programas pueden compartir rutinas polinómicas. El oráculo de las raíces cuadráticas sigue siendo independiente. [Reducción balanceada](https://python-control.readthedocs.io/en/latest/generated/control.balanced_reduction.html) |
| Slycot y GNU Octave | Comparadores potenciales para reducción y síntesis. Las rutinas de reducción de python-control dependen de Slycot, y el paquete control de Octave usa SLICOT. Su documentación justifica la evaluación de un contraste adicional y ayuda a distinguir resultados entre las variantes de raíz cuadrada. Esta entrega conserva el cálculo acreditado con SciPy y las pruebas con gramianos diagonales y cotas teóricas. [SLICOT AB09AD](https://www.slicot.org/objects/software/shared/doc/AB09AD.html) · [GNU Octave control](https://packages.octave.org/control/) |
| OpenModelica y FMPy | Referencias de intercambio y arquitectura. FMI distingue entre intercambio de modelos y cosimulación con integrador incorporado. Adoptarlo exigiría contratos de eventos y relojes y una política de carga de código nativo. El alcance de esta entrega se limita a modelos y proyectos propios. [Guía FMI de OpenModelica](https://openmodelica.org/doc/OpenModelicaUsersGuide/v1.21.0/fmitlm.html) · [FMPy](https://github.com/CATIA-Systems/FMPy) |

## Límites y seguimiento

- La reducción balanceada aplica a realizaciones internamente estables y numéricamente mínimas. Cortar un grupo de valores de Hankel indistinguibles exige elegir otro orden o revisar la escala. La cota corresponde al error entrada–salida desde reposo.
- La sensibilidad y los márgenes describen un lazo nominal. El máximo medido y la menor separación al punto −1 dependen de la malla. El barrido de un parámetro ofrece escenarios reproducibles y su conclusión se limita a esos escenarios.
- El compilador de diagramas trabaja con grafos lineales SISO de reloj común. La cascada multitasa admite puertos tipados y conversiones racionales en orden topológico. Los bucles híbridos multitasa y grafo general con eventos requerirían otro contrato.
- Los métodos explícitos de campo verifican la estabilidad de su paso. Poisson y Laplace usan una malla rectangular regular con borde Dirichlet. La inversión numérica de transformadas se restringe a las familias racionales y regiones de convergencia del expediente.
- Las reservas de trabajo son estimaciones compartidas. Cada llamada nativa individual se completa antes de poder comprobar algunos puntos de cancelación. Los informes y canales del perfil se publican juntos. El intervalo observado de cancelación corresponde al perfil ensayado.
- La evaluación de dependencias y el inventario de cada portable forman parte de la matriz acumulativa. Los archivos MAT conservan la política de entradas confiables. La revisión de confianza del ejecutable por el sistema operativo conserva el seguimiento de distribución de Fase 02C.
