/* Copilot interactivo (base funcional). */
(() => {
  const form = document.getElementById('copilot-question');
  if (!form) return;
  const status = document.getElementById('copilot-status');
  const empty = document.getElementById('copilot-empty');
  const conversation = document.getElementById('copilot-conversation');
  const input = document.getElementById('copilot-message');
  const show = text => { if (status) status.textContent = text; };
  const proposalBox = document.getElementById('copilot-proposal');
  const proposalText = document.getElementById('copilot-proposal-text');
  const confirmProposal = document.getElementById('copilot-confirm');
  const cancelProposal = document.getElementById('copilot-cancel');
  let pendingProposal = null;
  const csrf = () => document.querySelector('meta[name="csrf-token"]')?.content || '';
  let busy = false, history = [];
  const reset = document.getElementById('copilot-new');
  const voiceController = typeof window.createSmartRestoVoice === 'function' && document.getElementById('copilot-voice') ? window.createSmartRestoVoice({form, input, conversation, reset, show, turn,
    isBusy: () => busy, open: () => input.focus()}) : {beforeSend() {}, afterSend() {}, stop() {}, readReply() {}, pause() {}};
  reset.addEventListener('click', () => {
    if (busy) return;
    history = []; input.value = ''; clearProposal(); conversation.replaceChildren(); conversation.hidden = true;
    if (empty) empty.hidden = false;
    show('Nueva conversación.');
  });
  document.getElementById('copilot-audio-pause')?.addEventListener('click', () => voiceController.pause());
  function turn(role, text, restaurants = []) {
    if (!conversation) return;
    const article = document.createElement('article');
    article.className = 'copilot-turn ' + role;
    const label = document.createElement('strong'); label.textContent = role === 'user' ? 'Tú' : 'SmartResto Copilot';
    const p = document.createElement('p'); p.textContent = text;
    article.append(label, p);
    if (restaurants.length) {
      const cards = document.createElement('div'); cards.className = 'copilot-restaurants';
      restaurants.forEach(item => {
        if (!/^\/negocio\/\d+$/.test(item.url || '')) return;
        const card = document.createElement('a'); card.className = 'copilot-restaurant'; card.href = item.url;
        const name = document.createElement('strong'); name.textContent = item.name;
        const detail = document.createElement('span'); detail.textContent = [item.district, item.cuisine].filter(Boolean).join(' · ');
        const price = document.createElement('span'); price.textContent = item.dish ? `${item.dish} · S/ ${item.dish_price}` : (item.price !== null ? `S/ ${item.price} promedio` : 'Consulta la carta');
        const link = document.createElement('b'); link.textContent = 'Ver restaurante ↗';
        card.append(name, detail, price, link); cards.append(card);
      });
      article.append(cards);
    }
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
    const contentType = response.headers.get('Content-Type') || '';
    const result = contentType.includes('application/json') ? await response.json().catch(() => null) : null;
    if (!result) {
      if (response.redirected || response.status === 401) throw new Error('Tu sesión expiró. Inicia sesión nuevamente.');
      throw new Error(`El servidor devolvió una respuesta no válida (${response.status}). Revisa el registro del servidor.`);
    }
    if (!response.ok || result.success === false) throw new Error(result.error || 'No se pudo completar la acción.');
    return result;
  }
  cancelProposal?.addEventListener('click', () => { clearProposal(); show('Propuesta descartada.'); });
  confirmProposal?.addEventListener('click', async () => {
    if (!pendingProposal || busy) return;
    voiceController.stop();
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
    voiceController.beforeSend();
    clearProposal();
    input.readOnly = true; reset.disabled = true;
    busy = true; show('Consultando…');
    turn('user', message);
    try {
      const result = await jsonPost('/api/copilot/chat', {message, history});
      const reply = result.reply || 'Sin respuesta.';
      turn('assistant', reply, result.restaurants || []);
      history = [...history, {role: 'user', content: message}, {role: 'assistant', content: reply.slice(0, 1500)}].slice(-8);
      input.value = '';
      if (result.proposal) {
        const prepared = await jsonPost('/api/copilot/actions/prepare', result.proposal);
        pendingProposal = {token: prepared.token};
        proposalText.textContent = `${prepared.preview.action} en ${prepared.preview.business}: ${prepared.preview.text}`;
        proposalBox.hidden = false;
        show('Revisa la propuesta y confírmala solo si estás de acuerdo.');
      } else show('Listo.');
      if (result.proposal) voiceController.stop();
      voiceController.readReply(reply, () => {});
    } catch (err) {
      voiceController.stop();
      show(err.message || 'Error al consultar.');
    } finally {
      busy = false; input.readOnly = false; reset.disabled = false;
      voiceController.afterSend();
    }
  });
})();
