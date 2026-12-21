# Cobertura de Windows en 86b2f2b

La medición de `86b2f2bd91f1a9fe10cdf1846e4ae2f02d389cae` sirve para localizar brechas. La referencia válida anterior sigue siendo [d038042](DIAGNOSTICO_WINDOWS_D038042.md).

La suite integral ejecutó 2.964 pruebas con un error y sin omisiones. Pasaron los 150 casos preventivos. De los 526 archivos parciales de cobertura, uno quedó vacío y otro sin un esquema utilizable. La causa de esas escrituras incompletas sigue pendiente. Se conservaron los originales. Los recuentos recuperados no habilitan una publicación.

| Métrica | Alcanzadas | Total | Cobertura orientativa |
| --- | ---: | ---: | ---: |
| Líneas ejecutables | 95.307 | 102.436 | 93,04 % |
| Ramas | 30.582 | 36.886 | 82,91 % |
| Funciones | 9.249 | 10.303 | 89,77 % |

El error de la prueba del firmante se reprodujo al ejecutar en orden las pruebas de instalación, carga de Soapy y firma local. En Windows, restaurar todo el entorno del proceso eliminaba el valor vacío de `GIT_CONFIG_VALUE_0`. Git rechazaba la configuración incompleta. Las dos pruebas ahora trabajan sobre copias en memoria.

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
python -m unittest test_linux_upgrade.UpgradeTransaction.test_xdg_default_and_wrong_platform test_native_soapy.NativeSoapyTests.test_managed_runtime_search_is_local_and_released_on_load_error test_updates.UpdateContracts.test_offline_signer_binds_both_native_installer_proofs
```

Después del cambio pasaron la reproducción mínima y el lote de 193 pruebas. La comprobación estática pasó en 703 archivos. Falta medir de nuevo la suite completa sobre el código corregido.
