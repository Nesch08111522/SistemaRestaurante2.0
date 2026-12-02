(() => {
  'use strict';
  const root = document.documentElement;
  const dialog = document.getElementById('sr-visual-dialog');
  const open = document.querySelector('.sr-visual-open');
  if (!dialog || !open || typeof dialog.showModal !== 'function') return;
  const theme = document.getElementById('sr-visual-theme');
  const colors = document.getElementById('sr-visual-colors');
  const motion = document.getElementById('sr-visual-motion');
  const feedback = dialog.querySelector('[role="status"]');
  function sync() {
    theme.value = root.dataset.theme;
    colors.checked = root.dataset.vision === 'accessible';
    motion.checked = root.dataset.motion === 'reduce';
  }
  function save(key, value) {
    try { localStorage.setItem(key, value); feedback.textContent = 'Preferencias guardadas.'; }
    catch (_) { feedback.textContent = 'Aplicado. Este navegador no permite guardar las preferencias.'; }
  }
  // Give the workspace control its own row instead of covering sidebar actions.
  const navigation = document.querySelector('.ws-nav');
  let dock, handle, expanded = false;
  function reveal(value) {
    expanded = value;
    dock.classList.toggle('is-expanded', value);
    dock.style.removeProperty('--visual-drag');
    handle.setAttribute('aria-expanded', String(value));
    handle.setAttribute('aria-label', value ? 'Ocultar accesibilidad' : 'Mostrar accesibilidad: jala hacia la derecha o pulsa');
    handle.textContent = value ? '‹' : '›';
    open.tabIndex = value ? 0 : -1;
    if (!value && document.activeElement === open) handle.focus({preventScroll: true});
  }
  if (navigation) navigation.append(open);
  else {
    dock = document.createElement('div');
    dock.className = 'sr-visual-dock';
    open.id = 'sr-visual-launch';
    handle = document.createElement('button');
    handle.type = 'button';
    handle.className = 'sr-visual-handle';
    handle.setAttribute('aria-controls', open.id);
    handle.title = 'Jala o pulsa para mostrar Accesibilidad';
    open.before(dock);
    dock.append(open, handle);
    reveal(false);
    let drag = null, ignoreClickUntil = 0;
    handle.addEventListener('click', () => { if (Date.now() >= ignoreClickUntil) reveal(!expanded); });
    handle.addEventListener('pointerdown', event => {
      if (!event.isPrimary || event.button !== 0) return;
      drag = {id: event.pointerId, x: event.clientX, start: expanded ? 0 : -180};
      handle.setPointerCapture(event.pointerId);
    });
    handle.addEventListener('pointermove', event => {
      if (!drag || event.pointerId !== drag.id) return;
      dock.classList.add('is-dragging');
      const offset = Math.max(-180, Math.min(0, drag.start + event.clientX - drag.x));
      dock.style.setProperty('--visual-drag', `${offset}px`);
    });
    handle.addEventListener('pointerup', event => {
      if (!drag || event.pointerId !== drag.id) return;
      const distance = event.clientX - drag.x;
      drag = null;
      dock.classList.remove('is-dragging');
      if (Math.abs(distance) > 8) {
        ignoreClickUntil = Date.now() + 400;
        reveal(Math.abs(distance) >= 30 ? distance > 0 : expanded);
      } else reveal(expanded);
    });
    const cancelDrag = () => { drag = null; dock.classList.remove('is-dragging'); dock.style.removeProperty('--visual-drag'); };
    handle.addEventListener('pointercancel', cancelDrag);
    handle.addEventListener('lostpointercapture', cancelDrag);
    document.addEventListener('pointerdown', event => {
      if (expanded && !dialog.open && !dock.contains(event.target)) reveal(false);
    });
    dock.addEventListener('keydown', event => {
      if (event.key === 'Escape') { reveal(false); handle.focus({preventScroll: true}); }
      if (event.target === handle && event.key === 'ArrowRight') { event.preventDefault(); reveal(true); }
      if (event.target === handle && event.key === 'ArrowLeft') { event.preventDefault(); reveal(false); }
    });
  }
  open.hidden = false;
  open.addEventListener('click', () => { sync(); feedback.textContent = ''; dialog.showModal(); });
  dialog.addEventListener('close', () => {
    if (dock) { reveal(false); handle.focus({preventScroll: true}); }
    else open.focus();
  });
  theme.addEventListener('change', () => {
    save('theme', theme.value);
    window.SRTheme.set(theme.value);
  });
  colors.addEventListener('change', () => {
    root.dataset.vision = colors.checked ? 'accessible' : 'standard';
    save('sr-vision', root.dataset.vision);
    document.dispatchEvent(new CustomEvent('themechange', {detail: {theme: root.dataset.theme}}));
  });
  motion.addEventListener('change', () => {
    root.dataset.motion = motion.checked ? 'reduce' : 'system';
    save('sr-motion', root.dataset.motion);
  });
  document.addEventListener('themechange', sync);
  window.addEventListener('storage', event => {
    if (event.key === 'sr-vision' || event.key === null) {
      try { root.dataset.vision = localStorage.getItem('sr-vision') === 'accessible' ? 'accessible' : 'standard'; } catch (_) {}
      document.dispatchEvent(new CustomEvent('themechange', {detail: {theme: root.dataset.theme}}));
    }
    if (event.key === 'sr-motion' || event.key === null) {
      try { root.dataset.motion = localStorage.getItem('sr-motion') === 'reduce' ? 'reduce' : 'system'; } catch (_) {}
    }
    sync();
  });
})();
