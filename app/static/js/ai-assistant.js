/* AI Assistant widget. Simplified functional version. */
(function () {
    'use strict';
    const API_CHAT = '/descubrir/api/recommend';
    const getApp = () => window.app;
    const authorizedLocation = () => new Promise(resolve => {
        if (!navigator.geolocation) return resolve(null);
        navigator.geolocation.getCurrentPosition(
            position => resolve({latitud: position.coords.latitude, longitud: position.coords.longitude}),
            () => resolve(null), {enableHighAccuracy: false, maximumAge: 300000, timeout: 6000}
        );
    });
    const el = (tag, className, text) => {
        const n = document.createElement(tag);
        if (className) n.className = className;
        if (text != null) n.textContent = text;
        return n;
    };
    function injectStyles() {
        if (document.getElementById('ai-assistant-styles')) return;
        const s = document.createElement('style');
        s.id = 'ai-assistant-styles';
        s.textContent = `
            .ai-fab { position:fixed; right:20px; bottom:20px; z-index:1200; width:58px; height:58px; border:none; border-radius:50%; cursor:pointer; color:var(--theme-text); font-size:var(--text-xl); background:linear-gradient(135deg,var(--theme-accent-bg),var(--theme-danger-bg)); box-shadow:0 8px 22px var(--theme-shadow); transition:transform .2s ease; }
            .ai-fab:hover { transform:scale(1.08); }
            .ai-chat { position:fixed; right:20px; bottom:92px; z-index:1200; width:360px; max-width:calc(100vw - 40px); height:520px; max-height:calc(100vh - 120px); display:flex; flex-direction:column; overflow:hidden; background:var(--theme-surface); border-radius:18px; box-shadow:0 18px 50px var(--theme-shadow); }
            .ai-chat-head { display:flex; align-items:center; justify-content:space-between; padding:var(--space-md); color:var(--theme-text); font-weight:700; background:linear-gradient(135deg,var(--theme-accent-bg),var(--theme-danger-bg)); }
            .ai-chat-close { border:none; background:none; color:var(--theme-text); font-size:var(--text-xl); cursor:pointer; }
            .ai-chat-body { flex:1; overflow-y:auto; padding:var(--space-md); display:flex; flex-direction:column; gap:var(--space-sm); background:var(--theme-surface); }
            .ai-bubble { max-width:85%; padding:var(--space-sm) var(--space-md); border-radius:14px; font-size:var(--text-sm); line-height:1.45; }
            .ai-bubble.bot { align-self:flex-start; background:var(--theme-surface); color:var(--theme-text); border:1px solid var(--theme-border); }
            .ai-bubble.user { align-self:flex-end; background:var(--theme-accent-bg); color:var(--theme-text); }
            .ai-chat-form { display:flex; gap:var(--space-sm); padding:var(--space-sm); border-top:1px solid var(--theme-border); background:var(--theme-surface); }
            .ai-chat-input { flex:1; min-width:0; padding:var(--space-sm) var(--space-md); border:1px solid var(--theme-border); border-radius:999px; outline:none; font-size:var(--text-sm); }
            .ai-chat-send { width:40px; height:40px; border:none; border-radius:50%; cursor:pointer; color:var(--theme-text); background:var(--theme-accent-bg); }
            @media(max-width:600px) {
                .ai-fab {right:16px;bottom:calc(82px + env(safe-area-inset-bottom));width:52px;height:52px;}
                .ai-chat {right:16px;bottom:calc(146px + env(safe-area-inset-bottom));max-height:calc(100dvh - 170px);}
            }
        `;
        document.head.appendChild(s);
    }
    function buildChat() {
        const fab = el('button', 'ai-fab');
        fab.type = 'button';
        fab.title = 'Asistente IA';
        fab.textContent = 'IA';
        fab.setAttribute('aria-label', 'Abrir asistente IA');
        fab.setAttribute('aria-expanded', 'false');
        document.body.classList.add('has-ai-assistant');
        const panel = el('div', 'ai-chat');
        panel.style.display = 'none';
        panel.innerHTML = `<div class="ai-chat-head"><span>Asistente SmartResto</span><button type="button" class="ai-chat-close" aria-label="Cerrar">×</button></div><div class="ai-chat-body"></div><div class="ai-chat-form"><input type="text" class="ai-chat-input" maxlength="300" placeholder="¿Qué se te antoja?"><button type="button" class="ai-chat-send" aria-label="Enviar">↑</button></div>`;
        document.body.append(fab, panel);
        const body = panel.querySelector('.ai-chat-body');
        const input = panel.querySelector('.ai-chat-input');
        const sendBtn = panel.querySelector('.ai-chat-send');
        function addBubble(role, text) {
            const b = el('div', 'ai-bubble ' + role, text);
            body.appendChild(b);
            body.scrollTop = body.scrollHeight;
            return b;
        }
        async function send() {
            const text = input.value.trim();
            if (!text) return;
            input.value = '';
            addBubble('user', text);
            const typing = addBubble('bot', 'Pensando…');
            try {
                const interpreted = await fetch('/descubrir/api/ai/interpret', {
                    method: 'POST', headers: {'Content-Type':'application/json', 'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.content || ''},
                    body: JSON.stringify({query: text})
                });
                const interpretation = interpreted.headers.get('Content-Type')?.includes('application/json') ? await interpreted.json() : null;
                if (!interpreted.ok || !interpretation?.success) throw new Error(interpretation?.error || 'No pude interpretar tu búsqueda.');
                const filters = interpretation.interpretacion || {};
                const location = filters.cerca ? await authorizedLocation() : null;
                const response = await fetch(API_CHAT, {
                    method: 'POST',
                    headers: {'Content-Type':'application/json', 'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.content || ''},
                    body: JSON.stringify({contexto: text, restricciones: filters.restricciones || [], alergenos: filters.alergenos || [], preferencias: filters.preferencias || [], max_price: filters.max_price, delivery: filters.delivery === true, abierto_ahora: filters.abierto_ahora === true, ubicacion: location || undefined})
                });
                const contentType = response.headers.get('Content-Type') || '';
                const data = contentType.includes('application/json') ? await response.json().catch(() => null) : null;
                if (!data) {
                    if (response.redirected || response.status === 401) throw new Error('Tu sesión expiró. Inicia sesión nuevamente.');
                    throw new Error(`El servidor devolvió una respuesta no válida (${response.status}). Revisa el registro del servidor.`);
                }
                if (!response.ok || data.success === false) throw new Error(data.error || 'No pude consultar la IA en este momento.');
                typing.remove();
                const razon = data?.recomendacion?.razon || 'Sin recomendaciones disponibles.';
                addBubble('bot', razon);
                (data?.recomendacion?.items || []).slice(0, 3).forEach(item => {
                    if (item?.nombre && item?.restaurante) addBubble('bot', `${item.nombre} · ${item.restaurante}. ${item.razon || ''}`);
                });
            } catch (e) {
                typing.remove();
                addBubble('bot', e.message || 'No pude consultar la IA en este momento.');
            }
        }
        fab.addEventListener('click', () => {
            const open = panel.style.display === 'flex';
            panel.style.display = open ? 'none' : 'flex';
            fab.setAttribute('aria-expanded', String(!open));
            if (!open) { const wake = document.getElementById('sr-wake'); if (wake) wake.open = false; input.focus(); }
        });
        panel.querySelector('.ai-chat-close').addEventListener('click', () => { panel.style.display = 'none'; fab.setAttribute('aria-expanded', 'false'); fab.focus(); });
        document.getElementById('sr-wake')?.addEventListener('toggle', event => { if (event.currentTarget.open) { panel.style.display = 'none'; fab.setAttribute('aria-expanded', 'false'); } });
        sendBtn.addEventListener('click', send);
        input.addEventListener('keydown', e => { if (e.key === 'Enter') send(); });
        addBubble('bot', '¡Hola! Soy tu asistente de SmartResto. Cuéntame qué se te antoja.');
    }
    function init() {
        if (document.querySelector('.ai-fab')) return;
        injectStyles();
        buildChat();
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, {once: true});
    else init();
})();
