# Cierre e integración de Fase 09

El 2 de diciembre de 2026 el propietario dio por cerrada la Fase 09, incluida 09B, y autorizó integrar `develop` en `main`. La entrega acumulativa aceptada es 2.7.4 Preview. [Aceptación](ACCEPTANCE_DECISION.md) · [Calificación de 2.7.4](QUALIFICATION_2.7.4.md)

| Revisión | Commit |
| --- | --- |
| Candidato publicado como 2.7.4 Preview | `588c7ca9035fc0a2c5debbd82a243fe9e2015bdb` |
| `develop` con la aceptación | `4fff3b37d382846decefc21ee90ad8492cf76d3e` |
| Merge en `main` | `0ef7300a93487c9dde1d90873979d7b1602c7dcd` |

El candidato aprobó 1.876 pruebas por plataforma en Windows y Linux. El árbol del merge coincide exactamente con el árbol aprobado de `develop`; entre el candidato publicado y el merge solo hay cambios de documentación. Se verificaron los cinco controles posteriores: análisis estático, controles matemáticos e integración en Windows y Linux. [Matriz del candidato](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46964888825) · [Merge](https://github.com/Tincho1286/SignalLab-PC/commit/0ef7300a93487c9dde1d90873979d7b1602c7dcd) · [Controles posteriores](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46979800126) · [Comprobante](integration-2.7.4.json)

La verificación posterior confirmó las etiquetas y los adjuntos de las dos publicaciones sin modificaciones (14 de Stable/LTS y 19 de Preview). El actualizador verificó los manifiestos y seleccionó 2.0.0 Stable/LTS y 2.7.4 Preview en ambas plataformas. No se creó una publicación ni una etiqueta nueva. Las únicas ramas del repositorio remoto continúan siendo `main` y `develop`.

**Fase 09 y subfase 09B cerradas.** La Fase 10 requiere autorización de inicio independiente. [Política de entregas](../RELEASE_POLICY.md)
