/* Copilot interactivo (base funcional). */
(() => {
  const form = document.getElementById('copilot-question');
  if (!form) return;
  const status = document.getElementById('copilot-status');
  const conversation = document.getElementById('copilot-conversation');
  const input = document.getElementById('copilot-message');
  const voice = document.getElementById('copilot-voice');
  const read = document.getElementById('copilot-read');
  const stopAudio = document.getElementById('copilot-audio-stop');
  const show = text => { if (status) status.textContent = text; };
  let busy = false;
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null, listening = false;
  if (Recognition) {
    recognition = new Recognition();
    recognition.lang = 'es-PE';
    recognition.interimResults = false;
    recognition.continuous = false;
    recognition.onstart = () => { listening = true; voice.setAttribute('aria-pressed', 'true'); voice.textContent = 'Detener dictado'; show('Escuchando…'); };
    recognition.onresult = event => {
      const transcript = Array.from(event.results).map(result => result[0].transcript).join(' ');
      input.value = [input.value.trim(), transcript.trim()].filter(Boolean).join(' ').slice(0, 1000);
      show('Revisa el texto antes de enviarlo.');
    };
    recognition.onerror = () => show('No se pudo usar el micrófono. Revisa los permisos o escribe tu consulta.');
    recognition.onend = () => { listening = false; voice.setAttribute('aria-pressed', 'false'); voice.textContent = 'Dictar consulta'; };
    voice.addEventListener('click', () => {
      if (listening) recognition.stop();
      else { try { window.speechSynthesis?.cancel(); recognition.start(); } catch (_) { show('No se pudo iniciar el dictado.'); } }
    });
  } else { voice.disabled = true; voice.title = 'Dictado no disponible en este navegador'; }
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) {
    read.disabled = true;
  } else {
    stopAudio.addEventListener('click', () => { window.speechSynthesis.cancel(); stopAudio.disabled = true; });
    read.addEventListener('change', () => { if (!read.checked) { window.speechSynthesis.cancel(); stopAudio.disabled = true; } });
  }
  window.addEventListener('pagehide', () => { if (recognition && listening) recognition.abort(); window.speechSynthesis?.cancel(); });
  function turn(role, text) {
    if (!conversation) return;
    const article = document.createElement('article');
    article.className = 'copilot-turn ' + role;
    const label = document.createElement('strong'); label.textContent = role === 'user' ? 'Tú' : 'SmartResto Copilot';
    const p = document.createElement('p'); p.textContent = text;
    article.append(label, p);
    conversation.hidden = false;
    conversation.append(article);
    conversation.scrollTop = conversation.scrollHeight;
  }
  form.addEventListener('submit', async e => {
    e.preventDefault(); if (busy) return;
    const message = input.value.trim(); if (!message) return;
    if (recognition && listening) recognition.stop();
    busy = true; show('Consultando…');
    turn('user', message);
    try {
      const response = await fetch('/api/copilot/chat', {
        method: 'POST',
        headers: {'Content-Type':'application/json', 'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.content || ''},
        body: JSON.stringify({message})
      });
      const result = await response.json();
      if (!response.ok || result.success === false) throw new Error(result.error || 'Error al consultar.');
      const reply = result.reply || 'Sin respuesta.';
      turn('assistant', reply);
      if (read.checked && !read.disabled) {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(reply);
        utterance.lang = 'es-PE';
        stopAudio.disabled = false;
        utterance.onend = utterance.onerror = () => { stopAudio.disabled = true; };
        window.speechSynthesis.speak(utterance);
      }
      input.value = '';
      show('Listo.');
    } catch (err) {
      show(err.message || 'Error al consultar.');
    } finally {
      busy = false;
    }
  });
})();
