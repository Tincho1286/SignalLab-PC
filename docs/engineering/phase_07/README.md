# Fase 07 · Punto fijo y DSP embebido

La fase parte del cierre aprobado de RF y microondas, commit `09938daa998b28b47ea51a1ab2f610ca66b53354`. La referencia de no regresión es 2.4.1 Preview, calificada sobre `05ae5e238908b9bfba948a27f8123835b4d01104`. Se integra el trabajo científico en `develop`. [Cierre de Fase 06](../phase_06/PHASE_06_INTEGRATION.md) · [Calificación de 2.4.1](../phase_06/ux_2_4_1/QUALIFICATION.md) · [Política de entregas](../RELEASE_POLICY.md)

[Auditoría inicial](AUDIT_AND_SCOPE.md) · [Contrato de aritmética](FIXED_POINT_CONTRACT.md) · [Plan y protocolo científico](PLAN_AND_VALIDATION.md)

La 2.5.0 Preview reúne aritmética exacta, realización de filtros, cadenas por bloques y modelos de convertidores. Los ejercicios de la Biblioteca conectan el diseño, la medición y la reutilización de los resultados. La distribución de la Preview requiere aprobar la matriz acumulativa sobre el mismo SHA en ambos sistemas. La revisión del propietario se realiza sobre esos paquetes.

- [API de punto fijo](EXACT_ARITHMETIC_API.md) y [barridos de cuantización](QUANTIZATION_STUDIES.md).
- [Diseño FIR](FIR_BAND_DESIGN.md), [realizaciones](FIXED_FILTER_REALIZATIONS.md) y [cambio de tasa](MULTIRATE_BLOCKS.md).
- [Convertidores y noise shaping](CONVERTER_LAB.md) e [intercambio con sistemas embebidos](EMBEDDED_EXCHANGE.md).
- [Trazabilidad, calificación y riesgos](QUALIFICATION.md) y [guía de aceptación](ACCEPTANCE.md).

[Entrega verificada de 2.5.0 Preview](DELIVERY.md)

[Revisión 2.5.1 Preview](PREVIEW_2_5_1.md)

[Aceptación funcional y autorización de integración](ACCEPTANCE_DECISION.md) · [Cierre e integración](PHASE_07_INTEGRATION.md)
