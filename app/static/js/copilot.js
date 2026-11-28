/* Copilot interactivo (base funcional). */
(() => {
  const form = document.getElementById('copilot-question');
  if (!form) return;
  const status = document.getElementById('copilot-status');
  const empty = document.getElementById('copilot-empty');
  const conversation = document.getElementById('copilot-conversation');
  const input = document.getElementById('copilot-message');
  const voice = document.getElementById('copilot-voice');
  const read = document.getElementById('copilot-read');
  const stopAudio = document.getElementById('copilot-audio-stop');
  const show = text => { if (status) status.textContent = text; };
  const proposalBox = document.getElementById('copilot-proposal');
  const proposalText = document.getElementById('copilot-proposal-text');
  const confirmProposal = document.getElementById('copilot-confirm');
  const cancelProposal = document.getElementById('copilot-cancel');
  let pendingProposal = null;
  const csrf = () => document.querySelector('meta[name="csrf-token"]')?.content || '';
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
    recognition.onerror = event => {
      const messages = { 'not-allowed': 'El micrófono está bloqueado. Permítelo en los controles del navegador y vuelve a intentar.',
        'service-not-allowed': 'El navegador bloqueó el servicio de reconocimiento de voz.',
        'audio-capture': 'No se encontró un micrófono disponible.', 'network': 'El servicio remoto de dictado no está disponible. Comprueba tu conexión o usa Chrome actualizado para instalar el reconocimiento local de español.',
        'no-speech': 'No se detectó voz. Inténtalo de nuevo y habla después de que aparezca “Escuchando”.' };
      show(messages[event.error] || 'No se pudo iniciar el micrófono. Revisa permisos y vuelve a intentar.');
    };
    recognition.onend = () => { listening = false; voice.setAttribute('aria-pressed', 'false'); voice.textContent = 'Dictar consulta'; };
    async function preferLocalSpanishRecognition() {
      // Modern Chromium can use an installed language pack and avoid the
      // remote Web Speech service entirely.
      if (typeof Recognition.available !== 'function') return false;
      try {
        let state = await Recognition.available({langs: ['es-PE'], processLocally: true});
        if (state === 'downloadable' && typeof Recognition.install === 'function') {
          show('Preparando reconocimiento de español en este dispositivo…');
          if (await Recognition.install({langs: ['es-PE']})) {
            state = await Recognition.available({langs: ['es-PE'], processLocally: true});
          }
        }
        if (state === 'available') { recognition.processLocally = true; return true; }
      } catch (_) { /* Browser exposed an incomplete experimental implementation. */ }
      return false;
    }
    voice.addEventListener('click', async () => {
      if (listening) recognition.stop();
      else {
        if (!window.isSecureContext) { show('El dictado requiere HTTPS o localhost seguro.'); return; }
        if (!navigator.mediaDevices?.getUserMedia) { show('Este navegador no permite acceder al micrófono. Usa Chrome o Edge actualizado.'); return; }
        try {
          // Request audio within the user gesture. This makes the browser's
          // permission state explicit before SpeechRecognition starts.
          const stream = await navigator.mediaDevices.getUserMedia({audio: true});
          stream.getTracks().forEach(track => track.stop());
          await preferLocalSpanishRecognition();
          window.speechSynthesis?.cancel(); recognition.start();
        } catch (error) {
          show(error?.name === 'NotAllowedError' ? 'El micrófono está bloqueado. Autorízalo en el navegador y vuelve a intentar.' : 'No se pudo acceder al micrófono. Comprueba que esté conectado y libre.');
        }
      }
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
    if (empty) empty.hidden = true;
    conversation.append(article);
    conversation.scrollTop = conversation.scrollHeight;
  }
  document.querySelectorAll('[data-copilot-prompt]').forEach(button => button.addEventListener('click', () => {
    input.value = button.dataset.copilotPrompt || '';
    input.focus();
    show('Puedes editar la consulta antes de enviarla.');
  }));
  function clearProposal() {
    pendingProposal = null;
    if (proposalBox) proposalBox.hidden = true;
  }
  async function jsonPost(url, payload) {
    const response = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf()}, body: JSON.stringify(payload)});
    const result = await response.json();
    if (!response.ok || result.success === false) throw new Error(result.error || 'No se pudo completar la acción.');
    return result;
  }
  cancelProposal?.addEventListener('click', () => { clearProposal(); show('Propuesta descartada.'); });
  confirmProposal?.addEventListener('click', async () => {
    if (!pendingProposal) return;
    confirmProposal.disabled = true;
    try {
      const result = await jsonPost('/api/copilot/actions/confirm', {confirm: true, token: pendingProposal.token});
      turn('assistant', result.message); clearProposal(); show('Cambio confirmado.');
    } catch (err) { show(err.message || 'No se pudo confirmar.'); }
    finally { confirmProposal.disabled = false; }
  });
  form.addEventListener('submit', async e => {
    e.preventDefault(); if (busy) return;
    const message = input.value.trim(); if (!message) return;
    if (recognition && listening) recognition.stop();
    busy = true; show('Consultando…');
    turn('user', message);
    try {
      const result = await jsonPost('/api/copilot/chat', {message});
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
      if (result.proposal) {
        const prepared = await jsonPost('/api/copilot/actions/prepare', result.proposal);
        pendingProposal = {token: prepared.token};
        proposalText.textContent = `${prepared.preview.action} en ${prepared.preview.business}: ${prepared.preview.text}`;
        proposalBox.hidden = false;
        show('Revisa la propuesta y confírmala solo si estás de acuerdo.');
      } else show('Listo.');
    } catch (err) {
      show(err.message || 'Error al consultar.');
    } finally {
      busy = false;
    }
  });
})();
