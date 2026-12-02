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
  if (navigation) navigation.append(open);
  open.hidden = false;
  open.addEventListener('click', () => { sync(); feedback.textContent = ''; dialog.showModal(); });
  dialog.addEventListener('close', () => open.focus());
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
