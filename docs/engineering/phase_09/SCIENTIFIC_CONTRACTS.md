# Contratos de intercambio comprobados en Fase 09

Las operaciones usan los objetos y formatos que ya guarda `Project`. Una transferencia entre herramientas conserva el registro original o crea uno derivado con sus antecedentes. La huella detecta cambios de contenido y de vínculos. La firma de distribución verifica otra propiedad, que corresponde al origen del archivo publicado.

| Origen | Destino en el recorrido | Datos que se conservan | Criterio de compatibilidad |
| --- | --- | --- | --- |
| Señal discreta o I/Q | DFT, inversa y comparación | Índice inicial, fase, amplitud, Fs, instante inicial y reloj I/Q declarado | El espectro centrado usa los bins completos en rad/muestra. La IDFT exige una convención válida. La comparación física usa instantes coincidentes. [A y H](DEMONSTRATORS.md) |
| Transferencia digital y señal | Aplicación FIR, estadística y PSD | Coeficientes, período, dominio, origen y unidad de amplitud | El FIR debe ser causal y el reloj debe ser compatible. El tramo válido descarta las muestras que requerirían extender el registro. La PSD se calcula por Hz. [A y G](DEMONSTRATORS.md) |
| Transferencia y modelo de estados | Diseño, simulación, sensibilidad | Matrices, período, modelo de entrada, ganancia, estados y trayectorias | La realización parte de un modelo causal. El punto de apertura de la sensibilidad se fija en un actuador. Los canales de simulación tienen el mismo dominio y rejilla. [E](STATE_FEEDBACK_WORKFLOW.md) |
| Red RF | Adaptación, presupuesto y canal de comunicaciones | Orden de puertos, referencias, Hz, ondas de potencia, carga, plano de potencia y densidad de ruido | Se comprueban pasividad y planitud sobre la rejilla disponible. La conversión a banda base usa la tasa bruta de bits. [C](RF_COMMUNICATIONS.md) |
| Experimento digital | Comparación de calidad y Fourier | Semillas, bits, pulsos, sincronismo, reloj y registros I/Q | La comparación usa los mismos bits y la misma base de medición. Las etapas no disponibles se detectan antes de reutilizarlas. [B y H](DEMONSTRATORS.md) |
| Transferencia analógica o digital | Bilineal, realización IQ, comparación, vectores | Período, formato por frontera, desbordes, estados, reloj y palabras con signo | La realización usa coeficientes reales, causalidad y límites de recursos. Se publican como señales las referencias completas y finitas. [D](EMBEDDED_WORKFLOW.md) |
| Resultado CAS | Métodos numéricos y retorno a CAS | Identidad, dominio, hipótesis aplicables, variable y carácter aproximado | Se admite una coordenada real continua en los métodos escalares integrados y matrices constantes en el solver. Los casos simbólicos conservan sus hipótesis en CAS. [F](CAS_NUMERICAL.md) |
| Proceso, ajuste y espectro | Simulación y remuestreo | Ley de entrada, semillas, reloj, potencia en la banda medida, métrica e intervalo | La marginal de Monte Carlo exige entrada gaussiana IID y FIR real verificados. El intervalo es condicional. La incertidumbre de trayectoria usa bloques. [G](STATISTICAL_WORKFLOW.md) |
| Campaña nativa | Proyecto, informe y reanudación | Configuración, huella del prefijo y avance confirmado | Se verifica que el manifiesto y las réplicas disponibles coincidan con el punto de control. [J](PROJECT_CAMPAIGNS.md) |

## Frontera por interfaz

Workbench ejecuta archivos de definición desde **Resultados** y publica el catálogo preparado al terminar. Los siguientes puntos de entrada permiten automatizar los mismos recorridos desde Python y la terminal. Las publicaciones se realizan de una vez y los ejemplos de terminal se verifican sin importar Qt.

| Tarea | Python | Terminal |
| --- | --- | --- |
| Abrir e inspeccionar | `session.load`, `Project.headers`, `Project.describe`, `Project.dependencies` | `project inspect --session` |
| Validar, ejecutar o repetir | `workflow_application.WorkflowDefinition`, `validate_workflow`, `prepare_workflow`, `run_workflow` y `workflow_definition` | `project workflow --definition` o `--record`, con `--validate-only` o `--output` |
| Comparar señales o funciones de transferencia | `comparison_application.ComparisonRequest`, `run_comparison` y `store_comparison` | `project compare --request` o `--record` |
| Reusar expresiones y matrices CAS | `cas_numerical.run_cas_scalar` y `run_cas_matrix`, con los servicios de cálculo y publicación numéricos | `project from-cas` |
| Reanudar una campaña | `project_campaign.prepare_campaign`, con sus métodos de publicación y recibo | `project campaign --manifest` y, para continuar desde un registro, `--resume-record` |
| Organizar y guardar | `Project.organize`, `Project.remove_unreferenced` y `session.save` | `project organize` y `project remove` con una sesión de salida |
| Exportar resultados | `project_reporting.build_report` y `export_report`, o los servicios del formato de señal | `project report` y `project export-signal` |

Las funciones de la tabla pertenecen al paquete `signallab_pc`. Sus ejemplos, solicitudes y recibos se documentan por recorrido. Para limitar memoria o tiempo en Python, pasá un `ExecutionContext` donde la firma lo admite. [Flujos](PROJECT_WORKFLOWS.md) · [Comparación](PROJECT_COMPARISON.md) · [Campañas](PROJECT_CAMPAIGNS.md) · [CAS](CAS_NUMERICAL.md) · [Formatos](../../file-formats.md)

El flujo acepta un conjunto declarado de etapas y referencias a registros. Los editores de diagramas, la hoja CAS interactiva y los controles de los gráficos corresponden al escritorio. Los motores reutilizables tienen sus propias fronteras. Su inclusión como etapa adicional requiere una solicitud reproducible y un resultado que conserve su contrato científico. [Etapas y parámetros](PROJECT_WORKFLOWS.md)

## Comparar y retomar un resultado

Las comparaciones temporales usan unidades, coordenadas y, cuando se pide alineación física, relojes compatibles. Las comparaciones de transferencias declaran el intervalo y mantienen las condiciones de cada sistema. Una medida de error temporal se interpreta sobre las muestras comunes. El ajuste, la incertidumbre, la simulación de RF y las métricas de calidad conservan sus propios significados.

Una sesión SLPROJ preserva las entradas y los comprobantes, lo que permite exportar un informe o repetir un cálculo después de reabrirla. Las campañas nativas extensas mantienen sus archivos de réplicas asociados al manifiesto. Los flujos en memoria guardan las réplicas elegidas en el proyecto. [Proyecto reproducible](MULTIDISCIPLINARY_PROJECT.md) · [Informes y notebook](SCIENTIFIC_REPORTS.md)
