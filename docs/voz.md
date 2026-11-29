# Comandos de voz de Copilot

En una sesión iniciada, abre **Activación por voz**, pulsa **Habilitar micro**, concede permiso y di **hola smart copilot** seguido de tu consulta. Se abre `/copilot` y se inicia la conversación. La activación nunca solicita el micrófono al cargar la página; usa **Detener micro** para deshabilitarla.

En Copilot también puedes pulsar **Dictar**. El dictado muestra texto parcial, envía tras 2 segundos de silencio, lee la respuesta y vuelve a escuchar. **Terminar conversación**, **finalizar conversación** y **acabar conversación** envían el texto anterior al comando y terminan el dictado. También puedes usar **Detener y enviar**. Desmarca **Leer la respuesta** para desactivar la lectura; la preferencia se guarda. **Nueva conversación** detiene dictado y audio y limpia el chat.

Se conservan el endpoint `/api/copilot/chat`, los límites de 1000 caracteres, la sesión, CSRF y las propuestas con confirmación manual. Cuando aparece una propuesta se detiene la conversación automática para revisarla. La voz nunca confirma cambios por sí misma.

Usa HTTPS o localhost y un navegador compatible con SpeechRecognition. Se mantiene la preparación de español local cuando el navegador la ofrece; si no, el navegador puede usar su servicio externo. Sin soporte o permiso se puede escribir. Al ocultar o abandonar la página se detiene el dictado y se libera el micrófono.

Prueba automatizada: `node tests/copilot_voice_lifecycle.cjs`. Simula transcripción parcial, comandos, permisos, silencio, actividad real de audio, prevención de eco, lectura, activación y liberación de recursos. Comprueba también con tu micrófono real.
