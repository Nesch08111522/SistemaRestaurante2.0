# Comprobación de IA y trazabilidad

Las recomendaciones utilizan platos publicados y disponibles con stock. Las declaraciones alimentarias deben revisarse con el negocio: la ausencia de un ingrediente en la carta no demuestra que sea seguro ni descarta contaminación cruzada. El filtro orientativo de lactosa no constituye una certificación.

Para ejecutar el trabajador de anclas de reseñas y moderaciones de manera independiente del tráfico web, configurar `ANCHOR_MODE=onchain` y las variables de red y contrato del proyecto y ejecutar en un proceso supervisado:

```powershell
.\venv\Scripts\python.exe -m flask --app app:create_app anchor-worker --interval 20
```

El supervisor del entorno debe reiniciar el proceso ante fallos. Es posible desactivar el trabajador embebido con `ANCHOR_AUTO_ENABLED=false` cuando se use el proceso independiente. La cola y el estado registrado en la aplicación no garantizan por sí solos que el proceso esté vivo o que la red esté disponible. Confirma la transacción en el explorador de la red configurada; no compartas claves privadas ni credenciales.

## Recorrido manual con cuentas de prueba

1. Empresario: crea un plato con precio, ingredientes y alérgenos, publícalo en Menú 3D y asigna stock positivo; solicita publicación del restaurante si corresponde.
2. Admin: revisa y publica el negocio. Comprueba el estado antes de abrirlo al público.
3. Visitante o comensal: busca el plato y prueba «tengo 30 soles», delivery y «abierto ahora». Verifica que el precio y modalidad sean los registrados; confirma alérgenos con el negocio.
4. Comensal: realiza un pedido de prueba y, tras completar el flujo permitido, escribe una reseña. En admin revisa su huella y estado; una huella pendiente no es confirmación en cadena.
5. Admin: modera con un motivo válido y comprueba que la decisión tenga su propio registro y huella. Verifica en el explorador la transacción confirmada de la reseña y la de moderación por separado.
6. SmartScan: sube una foto válida, después un archivo inválido. Si el proveedor de visión no está disponible debe mostrarse un error, no una identificación simulada.

Las pruebas automáticas se ejecutan con `.\venv\Scripts\python.exe -m pytest tests -q`. La integración real requiere una base de prueba independiente, un proveedor de IA y una red blockchain de pruebas configurados; no se deben usar datos o claves reales para un recorrido destructivo.
