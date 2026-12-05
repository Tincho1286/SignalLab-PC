# Quality Gate · Fase 10

La calificación de **2.8.0 Preview** se evaluó sobre el mismo SHA limpio de `develop` en Windows Server 2022 y Ubuntu 22.04. El procedimiento documentado aquí conserva la evidencia previa a la matriz. [Informe final del candidato](QUALIFICATION_2.8.0.md)

## Evidencia dirigida

En Windows se ejecutaron lotes de pruebas mientras se implementaban los motores. Los datos son cobertura **dirigida**, no global. La matriz integral vuelve a medir los módulos sobre el candidato.

| Lote | Resultado observado |
| --- | --- |
| Contratos científicos, STFT, wavelets, comparación, flujos y compatibilidad histórica de proyectos | 72 pruebas aprobadas; comparación y edición experimentales 100 % de líneas y ramas, STFT 97,26/92,31 %, wavelets 96,46/88,71 %, estudio wavelet 100/100 %, adaptador experimental de flujos 99,27/98,55 % |
| Adquisición, SigMF, CLI y adaptadores simulados | 104 pruebas aprobadas; adquisición 92,46 % de líneas y 89,66 % de ramas, SigMF 97,47/90,91 %, importación binaria 100/100 % |
| Autodiagnóstico experimental y evaluador de evidencia | 13 pruebas aprobadas; el evaluador rechaza pérdida de muestras, versiones y SHA incompatibles, ausencia de casos críticos y adulteración de oráculos; la comprobación científica se ejecutó desde fuentes sin drivers |
| Demostradores y perfiles prolongados | A–I, L y perfiles J medidos con referencia matemática independiente. [Evidencia local](DEMONSTRATORS.md) · [Rendimiento](PERFORMANCE.md) |
| Dispositivos físicos | K pendiente, explícitamente separado. No hay cualificación por modelo, firmware, plataforma o tasa real sin banco. |

## Controles del candidato

- Se conservan los evaluadores acumulativos de las fases 02C a 09: compatibilidad histórica, oráculos, persistencia, recursos, interfaces, inventario y actualización.
- El [inventario crítico experimental](../../../tools/check_quality_gate_10.py) añade 34 componentes, incluidos los controladores nativos y el protocolo IPC. En cada plataforma se exige un mínimo de 90 % de líneas y 85 % de ramas por archivo, más los umbrales globales de 85/75 %. La diferencia se registra frente a 2.7.4.
- El informe de calificación vincula los resultados A–I y L y los perfiles J al SHA limpio y al SHA-256 del informe integral. El cálculo se realiza sin Qt salvo las pruebas de escritorio y la medición separada del dibujo. SigMF-Python 1.14.0 se usa exclusivamente en el entorno de referencia. Los paquetes se construyen sin esa dependencia de prueba ni drivers físicos.
- Los perfiles virtuales miden 1, 2, 5, 10, 20 y 40 MS/s nominales por separado para transporte, grabación y monitor; también diez segundos nominales a 1 MS/s. Se registra throughput efectivo, memoria, disco, tasa de dibujo, pérdidas y cancelación. Se verifica el motivo de una reducción exigida por espacio transaccional. La tasa nominal no se presenta como rendimiento real de un equipo.
- Se verifica el portable real de cada plataforma con STFT, wavelets nativas, DDC, RX virtual, SigMF y SCPI simulado. La indisponibilidad del intérprete externo debe resultar en un error controlado, no impedir el uso analítico. Las extensiones de PyWavelets se atribuyen a las ruedas oficiales bloqueadas y se incluyen en el inventario nativo.
- El actualizador comprueba la migración aislada desde 2.7.4 Preview y el comportamiento de 2.0.0 Stable/LTS. Los artefactos, comprobantes, huellas y manifiesto deben corresponder a los mismos bytes de distribución; la clave de producción se utiliza solo para la publicación autorizada mediante el procedimiento oficial.

## Ejecución

El workflow **Mathematical reliability**, con entrada `phase_10=true`, ejecuta los controles en ambas plataformas. Con el candidato limpio, la cualificación experimental se puede regenerar después de la suite integral:

```text
python -m pip install --only-binary=:all: -r requirements-lock.txt -r requirements-experimental-reference.txt
python -B -X utf8 tools/check_engineering_baseline.py --output work/engineering-baseline
python -B -X utf8 tools/qualify_experimental.py --output work/engineering-baseline
```

La evaluación final consume los artefactos de ambas plataformas y emite `quality-gate-10.json` y `quality-gate-10.md`. El publicador exige este Gate de Fase 10 para 2.8.x. No se reutiliza el Gate de la versión anterior para publicar nuevos bytes.

La calificación automática y la distribución Preview están verificadas. El cierre de la fase requiere la aceptación funcional del propietario y la revisión de la compatibilidad física. [Informe final](QUALIFICATION_2.8.0.md) · [Guía de aceptación](OWNER_ACCEPTANCE.md)
