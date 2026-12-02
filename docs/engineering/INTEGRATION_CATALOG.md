# Catálogo de integración científica

Las fases priorizan contratos y motores vigentes. Una dependencia externa se considera cuando el motor actual, un adaptador pequeño o una referencia independiente resultan insuficientes para un requisito ya aprobado. Los componentes de la última entrega y sus plataformas figuran en los inventarios de construcción. [Dependencias del proyecto](../development/dependencies.md) · [Fuentes de evaluación histórica](DEPENDENCY_AUDIT.md)

| Fase | Reutilización prevista | Dependencia o referencia por evaluar | Riesgo y evidencia pedida |
| --- | --- | --- | --- |
| 05 · Probabilidad y estadística | NumPy/SciPy, PCG64, motores AR/PSD, diagnósticos Rayleigh/Rician y campañas con semillas. | Librerías fijadas y oráculos independientes incluidos en el expediente de cierre. | Colas, condicionamiento, error estadístico, sesgo por dependencia, versiones de RNG y semilla reproducible. [Calificación](phase_05/CORRECTIVE_PREVIEW_2_3_1.md) |
| 06 · RF y microondas | Filtros analógicos, respuesta, FFT, análisis de ventanas, pérdidas de propagación, potencias y estimación de incertidumbre. | IBIS Touchstone, scikit-rf, SciPy ya disponible y ngspice en un proceso de referencia. | Impedancias por puerto, convenciones de ondas y matrices casi singulares. Intercambio en ambas plataformas y análisis sin hardware. |
| 07 · Punto fijo y DSP | `Encoding`, aritmética/SOS, muestreo, convolución y cambio racional. | Referencia entera y vectores de DSP, y modelos FPGA aislados cuando se justifiquen. | Exactitud de redondeo, signo, saturación, wrap, orden de operaciones y estados. Comparación bit a bit y costes por estructura. |
| 08 · Simulación y métodos numéricos | Editor LTI, estados, motores simbólicos, NumPy/SciPy y SymPy. | Solvers y modelos de referencia. Evaluar EDP y optimización avanzada mediante problemas y tolerancias previamente definidos. | Rigidez, ciclos algebraicos, cambios de reloj y errores de convergencia. Oráculos analíticos, error observado y límites reproducibles. |
| 09 · Plataforma integrada | Project, SLPROJ/SLBIN, API/CLI y biblioteca. | Notebooks mediante API y adaptadores de intercambio opcionales. | Pérdida de metadatos, incompatibilidad de esquemas y coste de proyectos grandes. Ensayos de ida y vuelta y recuperación. |
| 10 · SDR e instrumentación | I/Q con reloj, DSP por bloques, campañas, FFT/STFT/PSD, redes RF y modelos de canal. | SigMF y adaptadores de SoapySDR, RTL-SDR, PlutoSDR, USRP, SCPI/PyVISA según dispositivo y plataforma. | ABI y drivers, frecuencia/ganancia reales, límites de flujo y recursos. Pruebas con hardware representativo y arranque sin drivers. |
| 11 · Calificación | Instrumentación, métricas, oráculos, almacenamiento e infraestructura acumulada. | Mejoras de verificación justificadas por un defecto o brecha de evidencia. | Compatibilidad, contaminación de métricas y dependencias nativas. Reconciliar medición y evidencia reproducible de calidad. |

Los dispositivos y bibliotecas de evaluación son prospectivos. Su adopción requiere revisar licencia, avisos, mantenimiento, seguridad, precisión, compatibilidad con el CPython objetivo, distribución en Windows/Linux, memoria y coste de soporte. Los oráculos deben usar supuestos y convenciones verificables. Compartir biblioteca con la implementación puede servir como contraste, y requiere una referencia adicional para el comportamiento que se pretende calificar.

Los controles vigentes para E-04, importación MAT de confianza, integridad de archivos y límites por perfil conservan el alcance documentado. Toda ampliación de hardware, escritura, importación o presupuesto debe identificar sus riesgos y su evaluación antes de calificarse.

## Integración acreditada en Fase 08

La Preview 2.6.0 conecta resultados de sistemas y métodos numéricos con los contratos de Core. Los proyectos de demostración guardan estados, relojes, resultados y procedencia. El caso J convierte un sistema continuo, usa su filtro en punto fijo y verifica las trazas de tiempo y frecuencia tras reabrir el proyecto. El estudio de un parámetro reutiliza el muestreo reproducible de Fase 05. [Demostradores](phase_08/DEMONSTRATORS.md) · [Evaluación de referencias](phase_08/REFERENCE_ASSESSMENT.md)

## Integración acreditada en Fase 09

Los flujos de proyecto de 2.7.0 Preview reutilizan las fronteras de cálculo, ejecución y procedencia. El catálogo de contratos vincula cada tipo de registro con su consumidor, sus unidades y las condiciones de la conversión. La matriz acumulativa verificó los recorridos reproducibles en Windows y Linux. [Contratos de intercambio](phase_09/SCIENTIFIC_CONTRACTS.md) · [Demostradores](phase_09/DEMONSTRATORS.md) · [Calificación](phase_09/QUALIFICATION.md)

## Referencias y modalidades de integración

La modalidad se decide por el requisito y la evidencia. Las categorías son dependencia directa, adaptador opcional, interoperabilidad por archivos, proceso externo, referencia matemática, referencia arquitectónica y opción no recomendada. Toda adopción requiere una versión identificada y evaluación de licencia, mantenimiento, seguridad, ruedas para CPython y ambos sistemas, coste de empaquetado, precisión, latencia, memoria y soporte a largo plazo. Los comparadores de auditoría se ejecutan en un entorno separado del producto.

| Referencia | Modalidad propuesta | Uso que se evaluará y evidencia requerida |
| --- | --- | --- |
| SciPy | Dependencia directa existente y reutilización para 06–08. | Bessel con normalización explícita, `CZT`, `ZoomFFT`, ventanas, solvers o integración. Un cálculo que use SciPy deberá tener además un oráculo con fórmula, suma directa, solución manufacturada o referencia de implementación independiente. [Procesamiento de señales](https://docs.scipy.org/doc/scipy/reference/signal.html) · [Ventanas](https://docs.scipy.org/doc/scipy/reference/signal.windows.html) · [Integración y EDO](https://docs.scipy.org/doc/scipy/reference/integrate.html) |
| Touchstone de IBIS | Interoperabilidad por archivos para 06. | Fijar versiones y subconjunto acreditado. Probar orden de datos y puertos, referencias por puerto, escalas RI/MA/DB, archivos truncados y recursos. Las conversiones S/Z/Y/ABCD en memoria siguen el contrato de red de SignalLab. [Especificación IBIS](https://www.ibis.org/touchstone_ver2.1/) |
| scikit-rf | Referencia matemática externa para 06. Adaptador opcional sujeto a necesidad comprobada. | Comparar conversión, renormalización y Touchstone con definición de ondas, unidades y orden acordados. Revisar la versión elegida, resultados divergentes, licencia y árbol transitivo antes de evaluar un adaptador. [Network](https://scikit-rf.readthedocs.io/en/latest/api/generated/skrf.network.Network.html) · [Licencia](https://github.com/scikit-rf/scikit-rf/blob/master/LICENSE.txt) |
| ngspice | Proceso externo de referencia para 06. | Comparar respuestas AC de circuitos lineales de prueba y derivar los parámetros de red mediante excitaciones y cargas explícitas. Registrar versión, netlist, condiciones y tolerancias. Medir límites y aislar el proceso si se propone automatizarlo. [Manual](https://ngspice.sourceforge.io/docs/ngspice-manual.pdf) |
| CMSIS-DSP y modelo entero de prueba | Referencias arquitectónica y matemática para 07. | Alinear Q, anchos, desplazamientos, saturación, memoria y estructura antes de comparar. Los vectores bit a bit y el banco por dispositivo tienen evidencia separada. [Filtros de CMSIS-DSP](https://arm-software.github.io/CMSIS-DSP/main/group__groupFilters.html) |
| Python Control | Referencia matemática para 08. | Comparar ecuaciones y condiciones de estabilidad, formas de estados y LQR con convenciones explícitas. Verificar dependencias nativas opcionales y usar soluciones independientes en casos límite. [Espacio de estados](https://python-control.readthedocs.io/en/latest/generated/control.StateSpace.html) · [LQR](https://python-control.readthedocs.io/en/stable/generated/control.lqr.html) |
| SigMF | Interoperabilidad por archivos para 10. | Comparar metadatos y muestras I/Q en ida y vuelta. Registrar tipo, endianidad, reloj, frecuencia central, discontinuidades y comportamiento de entradas grandes. [Especificación](https://sigmf.org/) |
| SoapySDR, drivers y PyVISA | Candidatos a adaptadores opcionales para 10. | Calificar cada combinación de dispositivo, backend, ABI, permisos y plataforma. Verificar arranque del núcleo sin instalaciones de dispositivos. [SoapySDR](https://github.com/pothosware/SoapySDR/wiki) · [PyVISA](https://pyvisa.readthedocs.io/en/latest/) |
| PyWavelets | Referencia matemática para 10. | Comparar análisis y síntesis por familia, extensión en bordes, escalas y precisión. Una eventual adopción requiere una evaluación de distribución separada. [Documentación](https://pywavelets.readthedocs.io/en/latest/) |
| Runtimes completos de simulación de terceros dentro del portable | Opción no recomendada para la arquitectura actual. | Reconsiderar con un caso autorizado, coste de distribución medido y una necesidad que los motores y procesos de contraste existentes no puedan cubrir. |

- [Comparadores de Comunicaciones](phase_03/INTEGRATION_CATALOG.md)
- [Referencias de Canales](phase_04/INTEGRATION_CATALOG.md)
- [Matriz de modernización](TOOL_MODERNIZATION_PLAN.md)
- [Arquitectura objetivo](ARCHITECTURE_TO_BE.md)
