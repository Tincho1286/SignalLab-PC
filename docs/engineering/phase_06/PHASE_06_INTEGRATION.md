# Cierre e integración de Fase 06

El propietario probó **2.4.1 Preview**, confirmó que la carga de matrices se entiende y que los gráficos de RF se ven bien. El 28 de noviembre de 2026 aprobó el cierre de la fase y autorizó integrar `develop` en `main`. [Decisiones](DECISION_LOG.md) · [Calificación de 2.4.1](ux_2_4_1/QUALIFICATION.md)

| Revisión | Commit |
| --- | --- |
| Fuente de 2.4.1 Preview | `05ae5e238908b9bfba948a27f8123835b4d01104` |
| `develop` con la aceptación | `a957cc945aa60122f09a8eb6dc34c2d646e702c6` |
| Merge en `main` | `d8ab22bad1c7f777ac2646dc28b555b1b84536d7` |

El árbol del merge coincide con el de `develop` aprobado. Respecto del candidato calificado, el merge sólo añade documentación. Las pruebas matemáticas y de integración del escritorio aprobaron en Windows Server 2022 y Ubuntu 22.04. También aprobó el control estático de GitHub Actions. [Merge](https://github.com/Tincho1286/SignalLab-PC/commit/d8ab22bad1c7f777ac2646dc28b555b1b84536d7) · [Controles posteriores](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46212844857) · [Comprobante](ux_2_4_1/evidence/integration.json)

**Fase 06 cerrada.** Los canales firmados entregan 2.0.0 en Stable/LTS y 2.4.1 en Preview. Se preservan los límites técnicos de RF y el seguimiento de distribución. La Fase 07 requiere una autorización de inicio independiente. [Límites y seguimiento](TECHNICAL_DEBT_REGISTER.md) · [Política de entregas](../RELEASE_POLICY.md)
