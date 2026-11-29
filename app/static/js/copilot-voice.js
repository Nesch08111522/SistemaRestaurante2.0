/* Voice lifecycle adapted from RecomenRestaurant; no backend/audio credentials. */
window.createSmartRestoVoice = function ({form, input, conversation, reset, show, turn, isBusy, open}) {
  const voice = document.getElementById('copilot-voice');
  const voiceStop = document.getElementById('copilot-voice-stop');
  const read = document.getElementById('copilot-read');
  const audioStop = document.getElementById('copilot-audio-stop');
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synth = window.speechSynthesis;
  let recognition = null, listening = false, running = false, disposed = false;
  const readingKey = 'smartresto:copilot-auto-voice';
  let reading = true;
  try { reading = localStorage.getItem(readingKey) !== 'false'; } catch (_) {}
  let base = '', segments = [], timer = null, speaking = false, audioDone = null;
  let silenceTimer = null, lastActivity = 0, hasSpeech = false, conversational = false;
  let blocked = false, voiceGeneration = 0, restartFailures = 0, pendingWake = null;
  let greeting = false, greetingTimer = null;
  function clearSilence() { clearTimeout(silenceTimer); silenceTimer = null; }
  function activity() {
    if (!listening || speaking || isBusy() || disposed) return;
    hasSpeech = true; lastActivity = performance.now(); clearSilence();
    silenceTimer = setTimeout(finishSilence, 2000);
  }
  function finishSilence() {
    silenceTimer = null;
    if (!listening || speaking || isBusy() || disposed || !hasSpeech) return;
    const remaining = 2000 - (performance.now() - lastActivity);
    if (remaining > 0) { silenceTimer = setTimeout(finishSilence, remaining); return; }
    if (!input.value.trim()) return;
    stopListening(true, true);
  }
  function resumeConversation() {
    clearTimeout(timer);
    if (!conversational || blocked || disposed || speaking || isBusy() || listening || document.hidden) return;
    timer = setTimeout(() => {
      if (!conversational || blocked || disposed || speaking || isBusy() || document.hidden) return;
      if (running) { resumeConversation(); return; }
      base = ''; segments = []; hasSpeech = false; listening = true;
      voiceUI(); startRecognition(); meter();
    }, 300);
  }
  let stream = null, context = null, analyser = null, frame = null, micGeneration = 0, activeAvatar = null;
  const wave = document.getElementById('copilot-wave');
  const partial = document.getElementById('copilot-partial');
  function releaseMic() {
    micGeneration++;
    if (frame !== null) window.cancelAnimationFrame(frame);
    frame = null;
    stream?.getTracks().forEach(track => track.stop()); stream = null;
    if (context) context.close().catch(() => {});
    context = null; analyser = null;
    if (wave) wave.getContext('2d')?.clearRect(0, 0, wave.width, wave.height);
  }
  async function meter() {
    if (!window.navigator?.mediaDevices?.getUserMedia) return;
    const generation = ++micGeneration;
    try {
      const acquired = await window.navigator.mediaDevices.getUserMedia({ audio: true });
      if (!listening || disposed || generation !== micGeneration) { acquired.getTracks().forEach(track => track.stop()); return; }
      stream = acquired;
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (!AudioContext) return;
      context = new AudioContext(); await context.resume();
      if (!listening || disposed || generation !== micGeneration || !context) return;
      analyser = context.createAnalyser(); analyser.fftSize = 256;
      context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Uint8Array(analyser.fftSize);
      const draw = () => {
        if (!listening || disposed || !analyser) return;
        analyser.getByteTimeDomainData(samples);
        const rms = Math.sqrt(samples.reduce((sum, value) => sum + ((value - 128) / 128) ** 2, 0) / samples.length);
        if (rms >= 0.025) activity();
        const paint = wave?.getContext('2d');
        if (paint) {
          paint.clearRect(0, 0, wave.width, wave.height);
          paint.strokeStyle = getComputedStyle(voice).color; paint.lineWidth = 2; paint.beginPath();
          const pulse = 2 + Math.sin(performance.now() / 400) * 1.5;
          samples.forEach((value, index) => {
            const x = index * wave.width / samples.length;
            const y = wave.height / 2 + (value - 128) / 128 * wave.height / 2 + Math.sin(index / 5) * pulse;
            if (!index) paint.moveTo(x, y); else paint.lineTo(x, y);
          }); paint.stroke();
        }
        frame = window.requestAnimationFrame(draw);
      }; draw();
    } catch (_) { if (generation === micGeneration) { stopListening(false); show('Autoriza el micrófono en un contexto seguro para dictar.'); } }
  }
  // Results are indexed within each recognition session, not appended per event.
  const transcript = () => [base, ...segments.map(s => s.text)].filter(Boolean).join(' ').trim();
  const command = /\b(?:terminar|finalizar|acabar)\s+(?:la\s+)?conversaci[oó]n\b/ig;
  function voiceUI() {
    voice.setAttribute('aria-pressed', String(listening));
    voice.textContent = listening ? 'Escuchando' : 'Voz';
    voiceStop.disabled = !listening;
  }
    async function preferLocalSpanishRecognition() {
      // Modern Chromium can use an installed language pack and avoid the
      // remote Web Speech service entirely.
      if (typeof SpeechRecognition.available !== 'function') return false;
      try {
        let state = await SpeechRecognition.available({langs: ['es-PE'], processLocally: true});
        if (state === 'downloadable' && typeof SpeechRecognition.install === 'function') {
          show('Preparando reconocimiento de español en este dispositivo…');
          if (await SpeechRecognition.install({langs: ['es-PE']})) {
            state = await SpeechRecognition.available({langs: ['es-PE'], processLocally: true});
          }
        }
        if (state === 'available') { recognition.processLocally = true; return true; }
      } catch (_) { /* Browser exposed an incomplete experimental implementation. */ }
      return false;
    }

  let localPreparation = null;
  function startRecognition() {
    clearTimeout(timer);
    if (!listening || disposed || isBusy() || speaking || running) return;
    segments = [];
    const generation = voiceGeneration;
    const begin = async () => {
      if (window.isSecureContext === false) { stopListening(false); show('El dictado requiere HTTPS o localhost seguro.'); return; }
      if (typeof SpeechRecognition.available === 'function') {
        localPreparation ||= preferLocalSpanishRecognition();
        await localPreparation;
      }
      if (generation !== voiceGeneration || !listening || disposed || isBusy() || speaking || running || blocked) return;
      try { running = true; recognition.start(); }
      catch (_) { running = false; blocked = true; stopListening(false); show('No se pudo iniciar el micrófono. Puedes volver a activarlo.'); }
    };
    if (window.smartrestoVoice) window.smartrestoVoice.acquire('copilot-dictation', begin);
    else begin();
  }
  function stopListening(send, preserveConversation = false) {
    if (!preserveConversation) conversational = false;
    listening = false; voiceGeneration++; clearTimeout(timer); clearSilence(); releaseMic(); voiceUI();
    base = ''; segments = []; hasSpeech = false;
    if (partial) partial.textContent = '';
    if (recognition && running) { try { recognition.abort(); } catch (_) {} }
    else window.smartrestoVoice?.release('copilot-dictation');
    if (send && input.value.trim() && !isBusy() && !disposed) form.requestSubmit();
  }
  function stopAudio() {
    const done = audioDone; audioDone = null;
    clearTimeout(greetingTimer); greetingTimer = null;
    if (greeting) { greeting = false; conversational = false; }
    speaking = false;
    window.smartrestoVoice?.release('copilot-audio');
    activeAvatar?.classList.remove('speaking'); activeAvatar = null;
    if (synth) synth.cancel();
    audioStop.disabled = true;
    // Cancelling audio must not execute a pending navigation.
    void done;
    resumeConversation();
  }
  function readReply(text, done, force = false, avatar = null) {
    if ((!reading && !force) || !synth || disposed) { done(); return; }
    stopAudio(); stopListening(false, conversational);
    speaking = true; clearTimeout(timer);
    const generation = voiceGeneration;
    activeAvatar = avatar || conversation.lastElementChild?.querySelector('.copilot-avatar');
    if (recognition && running) recognition.abort();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'es-PE';
    const voices = synth.getVoices().filter(v => /^es(?:-|$)/i.test(v.lang));
    utterance.voice = voices.find(v => v.lang === 'es-PE') || voices.find(v => v.lang === 'es-ES') || voices.find(v => v.default) || voices[0] || null;
    utterance.lang = utterance.voice?.lang || 'es-ES';
    utterance.onstart = () => { if (audioDone === done) activeAvatar?.classList.add('speaking'); };
    utterance.onboundary = () => { if (audioDone === done) activeAvatar?.classList.toggle('boundary'); };
    audioDone = done; audioStop.disabled = false;
    utterance.onend = () => { if (audioDone === done) { stopAudio(); if (!disposed) done(); } };
    utterance.onerror = () => { if (audioDone === done) { stopAudio(); show('Audio no disponible. La respuesta sigue visible.'); } };
    const speak = () => {
      if (!speaking || disposed || generation !== voiceGeneration) return;
      try { synth.speak(utterance); }
      catch (_) { utterance.onerror(); }
    };
    if (window.smartrestoVoice) window.smartrestoVoice.acquire('copilot-audio', speak);
    else speak();
  }
  read.disabled = !synth;
  read.checked = reading;

  read.addEventListener('click', () => {
    reading = !reading;
    try { localStorage.setItem(readingKey, String(reading)); } catch (_) {}
    read.checked = reading;
  
    if (!reading) stopAudio();
  });
  audioStop.addEventListener('click', stopAudio);
  voiceStop.addEventListener('click', () => stopListening(true));
  reset.addEventListener('click', () => { stopListening(false); stopAudio(); base = ''; segments = []; input.value = ''; });
  if (!SpeechRecognition) {
    voice.hidden = true; voiceStop.hidden = true;
    voice.insertAdjacentText('afterend', 'Voz no disponible en este navegador.');
  } else {
    recognition = new SpeechRecognition();
    recognition.lang = 'es-PE'; recognition.continuous = true; recognition.interimResults = true;
    recognition.addEventListener('result', e => {
      if (!listening || speaking || disposed) return;
      for (let i = e.resultIndex; i < e.results.length; i++) {
        segments[i] = { text: e.results[i][0].transcript.trim(), final: e.results[i].isFinal };
      }
      const text = transcript();
      command.lastIndex = 0;
      const match = command.exec(text);
      input.value = (match ? text.slice(0, match.index) : text).trim().slice(0, input.maxLength > 0 ? input.maxLength : 300);
      if (partial) partial.textContent = match ? '' : segments.filter(s => !s.final).map(s => s.text).join(' ');
      restartFailures = 0;
      if (match) stopListening(true);
      else {
        if (segments.some(s => s.text)) activity();
        show('Escuchando. Se enviará tras 2 segundos de silencio.');
      }
    });
    recognition.addEventListener('end', () => {
      running = false;
      if (!listening) window.smartrestoVoice?.release('copilot-dictation');
      // Keep the displayed turn across browser recognition restarts, never across sends.
      if (listening) base = transcript();
      segments = [];
      if (listening && !disposed && !speaking) {
        if (++restartFailures >= 6) { blocked = true; stopListening(false); }
        else timer = setTimeout(startRecognition, 300);
      }
    });
    recognition.addEventListener('error', e => {
      if (e.error === 'no-speech' || (e.error === 'aborted' && (!listening || speaking))) return;
      blocked = true; stopListening(false);
      show(['not-allowed', 'service-not-allowed'].includes(e.error)
        ? 'Autoriza el micrófono para volver a activar la voz.'
        : 'La voz se detuvo por un error. Puedes activarla de nuevo o escribir.');
    });
    voice.addEventListener('click', () => {
      if (isBusy()) return;
      if (listening) { stopListening(true); return; }
      stopAudio(); blocked = false; restartFailures = 0; conversational = true;
      base = input.value.trim(); segments = []; hasSpeech = false; listening = true;
      voiceUI(); startRecognition(); meter();
      if (base) activity();
    });
  }
  function wakeConversation(text = '') {
    if (disposed || greeting) return;
    if (isBusy()) { pendingWake = text; return; }
    stopListening(false); stopAudio();
    if (typeof text === 'string' && text.trim()) input.value = text.trim().slice(0, input.maxLength > 0 ? input.maxLength : 300);
    open();
    const username = form.dataset?.username?.trim();
    const hour = new Date().getHours();
    const salutation = hour >= 5 && hour < 12 ? 'Buenos días' : hour >= 12 && hour < 19 ? 'Buenas tardes' : 'Buenas noches';
    const message = `${salutation}${username ? ", " + username : ""}. ¿Qué desea hacer hoy?`;
    turn('assistant', message); show(message);
    if (!reading) { if (recognition) voice.click(); return; }
    if (!synth) { show('Audio no disponible en este navegador. El saludo sigue visible.'); return; }
    const done = () => { if (recognition && !disposed) voice.click(); };
    readReply(message, done);
    greeting = speaking;
    const utteranceDone = audioDone;
    // A browser may reject speech without delivering an error event.
    if (greeting) greetingTimer = setTimeout(() => {
      if (greeting && audioDone === utteranceDone) {
        stopAudio(); show('El navegador no completó el saludo. Pulsa Escuchar para reintentar; el micrófono permanece detenido.');
      }
    }, 15000);
  }
  document.addEventListener?.('smartresto:copilot-wake', e => wakeConversation(e.detail?.transcript || ''));
  const wakeParams = new URLSearchParams(window.location?.search || '');
  if (wakeParams.get('voice') === '1') {
    const text = wakeParams.get('voice_intent') || '';
    const consumed = new URL(window.location.href);
    consumed.searchParams.delete('voice'); consumed.searchParams.delete('voice_intent');
    window.history.replaceState(window.history.state, '', consumed.pathname + consumed.search + consumed.hash);
    wakeConversation(text);
  }
  window.addEventListener('pagehide', () => {
    disposed = true; pendingWake = null;
    window.smartrestoVoice?.release('copilot-request');
    stopListening(false); audioDone = null; stopAudio();
    if (recognition) recognition.abort();
  });

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { stopListening(false); stopAudio(); }
  });
  return {
    readReply,
    beforeSend() { stopListening(false, conversational); stopAudio(); window.smartrestoVoice?.acquire('copilot-request'); },
    afterSend() {
      window.smartrestoVoice?.release('copilot-request');
      if (pendingWake !== null) { const text = pendingWake; pendingWake = null; wakeConversation(text); }
      resumeConversation();
    },
    stop() { pendingWake = null; stopListening(false); stopAudio(); },
    pause() { if (synth && speaking) { if (synth.paused) synth.resume(); else synth.pause(); } }
  };
};
