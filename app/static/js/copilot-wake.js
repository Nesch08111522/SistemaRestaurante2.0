(() => {
  if (window.smartrestoVoice) return;
  const panel = document.getElementById('sr-wake');
  if (!panel) return;
  const toggle = document.getElementById('sr-wake-toggle');
  const enable = document.getElementById('sr-wake-enable');
  const status = document.getElementById('sr-wake-status');
  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  const key = 'smartresto:copilot-wake-enabled';
  let preferred = true;
  try { preferred = localStorage.getItem(key) !== 'false'; } catch (_) {}
  let authorized = false, blocked = false, running = false, disposed = false;
  let timer = null, failures = 0;
  const pending = new Map();
  function ready() {
    const callbacks = [...pending.values()]; pending.clear();
    callbacks.forEach(next => next());
  }
  const owners = new Set();
  const recognition = Speech ? new Speech() : null;
  const say = text => { if (status) status.textContent = text; if (panel.dataset) panel.dataset.state = running && eligible() ? 'listening' : 'idle'; };
  const eligible = () => preferred && authorized && !blocked && !disposed && !document.hidden && !owners.size;
  function stop() {
    clearTimeout(timer); timer = null;
    if (running) { try { recognition.abort(); } catch (_) {} }
  }
  function start() {
    clearTimeout(timer); timer = null;
    if (!recognition || !eligible() || running) return;
    try { running = true; say('Iniciando micrófono…'); recognition.start(); }
    catch (_) { running = false; blocked = true; say('Pulsa Habilitar micro para reintentar.'); }
  }
  function resume() {
    if (eligible() && !running) timer = setTimeout(start, 600);
  }
  window.smartrestoVoice = {
    acquire(owner, ready) {
      owners.add(owner); if (ready) pending.set(owner, ready);
      stop(); say('Activación pausada por dictado o audio.');
      if (!running) { const next = pending.get(owner); pending.delete(owner); next?.(); }
    },
    release(owner) { pending.delete(owner); owners.delete(owner); resume(); }
  };
  if (toggle) {
    toggle.checked = preferred;
    toggle.addEventListener('change', () => {
      preferred = toggle.checked;
      try { localStorage.setItem(key, String(preferred)); } catch (_) { say('Preferencia no persistida.'); }
      if (!preferred) { stop(); say('Activación por voz desactivada.'); }
      else if (authorized && !blocked) start();
      else say('Preferencia activa. Pulsa Habilitar micro.');
    });
  }
  if (enable) {
    enable.addEventListener('click', () => {
      if (!preferred) { say('Activa primero el interruptor.'); return; }
      authorized = true; blocked = false; failures = 0; start();
    });
  }
  document.getElementById('sr-wake-disable')?.addEventListener('click', () => {
    authorized = false; stop(); say('Micrófono detenido.');
  });
  if (!recognition) {
    if (enable) enable.disabled = true;
    say('Voz no disponible en este navegador.');
  } else {
    recognition.lang = 'es-PE'; recognition.continuous = true; recognition.interimResults = false;
    recognition.addEventListener('start', () => {
      if (!eligible()) { stop(); return; }
      say('Escuchando: hola smart copilot.');
    });
    recognition.addEventListener('result', event => {
      if (!eligible()) return;
      failures = 0;
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (!event.results[i].isFinal) continue;
        const text = event.results[i][0].transcript.trim();
        const normalized = text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
        const match = /(?:^|\s)hola[\s,]+(?:smart\s*resto\s*copilot|smart\s*copilot|copilot)(?=$|[\s,.!?])/i.exec(normalized);
        if (!match) continue;
        const transcript = text.slice(match.index + match[0].length).replace(/^[\s,.!?]+/, '').trim();
        window.smartrestoVoice.acquire('handoff', () => {
          if (disposed) return;
          if (document.getElementById('copilot-question')) {
            document.dispatchEvent(new CustomEvent('smartresto:copilot-wake', { detail: { transcript } }));
            window.smartrestoVoice.release('handoff');
          } else {
            const target = new URL(panel.dataset.copilotUrl || '/', window.location.origin);
            target.searchParams.set('voice', '1');
            if (transcript) target.searchParams.set('voice_intent', transcript.slice(0, 2000));
            window.location.assign(target.href);
          }
        });
        break;
      }
    });
    recognition.addEventListener('error', event => {
      if (event.error === 'aborted' && !eligible()) return;
      if (['not-allowed', 'service-not-allowed', 'audio-capture'].includes(event.error) || ++failures >= 3) {
        blocked = true; authorized = false; stop(); say('Micrófono detenido. Revisa permisos.');
      }
    });
    recognition.addEventListener('end', () => {
      running = false;
      if (pending.size) ready();
      else {
        if (eligible() && ++failures >= 6) { blocked = true; say('Reconexiones detenidas.'); }
        else { if (eligible()) say('Reconectando micrófono…'); resume(); }
      }
    });
    say(preferred ? 'Preferencia activa. Pulsa Habilitar micro.' : 'Activación por voz desactivada.');
  }
  document.addEventListener('visibilitychange', () => { if (document.hidden) { stop(); say('Escucha pausada.'); } else resume(); });
  window.addEventListener('pagehide', () => { disposed = true; pending.clear(); owners.clear(); stop(); });
})();

document.getElementById('sr-wake')?.addEventListener('keydown', event => { if (event.key === 'Escape') { event.currentTarget.open = false; event.currentTarget.querySelector('summary')?.focus(); } });

document.getElementById('sr-wake-close')?.addEventListener('click', () => { const panel = document.getElementById('sr-wake'); panel.open = false; panel.querySelector('summary')?.focus(); });
