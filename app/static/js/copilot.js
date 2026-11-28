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
