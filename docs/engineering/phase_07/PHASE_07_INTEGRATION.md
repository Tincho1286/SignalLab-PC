# Cierre e integración de Fase 07

El propietario probó 2.5.1 Preview y confirmó que el formato IQ se lee bien y que el movimiento de los cursores mejoró. El 29 de noviembre de 2026 aprobó el cierre y autorizó integrar `develop` en `main`. [Aceptación funcional](ACCEPTANCE_DECISION.md) · [Validación de 2.5.1](PREVIEW_2_5_1.md)

| Revisión | Commit |
| --- | --- |
| Candidato publicado como 2.5.1 Preview | `1a8d8bebf62bd6a7f43edc416053dd44c492d751` |
| `develop` con la aceptación | `23cff4a8ae289d060f60363a99e1ed04a4f331c1` |
| Merge en `main` | `ee64d97cea717ffbf3d0b49285c61535679219f4` |

El árbol del merge coincide con el `develop` aprobado. Los cambios respecto del candidato publicado se limitan a documentación. GitHub Actions aprobó los controles matemáticos y de integración del escritorio en Windows Server 2022 y Ubuntu 22.04, además del control estático. [Merge](https://github.com/Tincho1286/SignalLab-PC/commit/ee64d97cea717ffbf3d0b49285c61535679219f4) · [Controles posteriores](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46280721289) · [Comprobante](integration-2.5.1.json)

**Fase 07 cerrada.** El canal Preview ofrece 2.5.1 y Stable/LTS ofrece 2.0.0. La Fase 08 requiere una autorización de inicio independiente. [Política de entregas](../RELEASE_POLICY.md)
