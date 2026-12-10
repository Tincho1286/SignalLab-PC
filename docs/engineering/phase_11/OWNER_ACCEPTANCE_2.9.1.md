# Revisión funcional de 2.9.1 Preview

Esta guía complementa la [revisión de 2.9.0](OWNER_ACCEPTANCE.md), no la sustituye. Los cuatro cambios se entregan juntos.

1. **Series de Fourier.** En continua, ingresá `cos(4*pi*t)`; sin completar período ni inicio debe usar T=1/2 s y t₀=0. En discreta, `cos(pi*n/4)` debe usar N=8 y n₀=0. Probá modos algebraico y numérico, un período manual y volver a dejarlo vacío. Para `cos(n)` discreta no debe inventarse un período entero.
2. **Bilateral.** En Z, `Impulse(n+2)` debe dar z² con límites −oo y oo. En Laplace, `Dirac(t+2)` debe dar exp(2s) en bilateral. Con soporte unilateral explícito, ese impulso no aporta. En energía/potencia, la opción inicial analiza todo el eje. En DTFT inversa y series se conserva un ciclo.
3. **Gráficos.** Con escala 85 % en el escritorio HD+, mové y fijá los cursores sobre módulo y fase; las curvas y el fondo no deben presentar rayas residuales. Repetí con las demás escalas disponibles, redimensioná y probá zoom y tabla A/B. No se requiere bajar la escala para evitar el defecto.
4. **Correlación.** Seleccioná Periódica explícitamente y cargá `cos(2*pi*t)` en ambas entradas. La expresión es cos(2πτ)/2 para T=1 s. En Bilateral, usá señales de soporte finito o decaimiento con integral convergente.

El canal Preview permite actualizar desde 2.9.0; Stable/LTS sigue en 2.0.0. Informá el resultado de estas pruebas antes de aprobar el cierre de la fase.
