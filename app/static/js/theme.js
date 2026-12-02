/* Theme toggle: persiste en localStorage; oscuro por defecto. */
(function () {
  'use strict';
  const root = document.documentElement;
  const KEY = 'theme';
  const buttons = () => document.querySelectorAll('[data-theme-toggle]');
  function read() {
    try { return localStorage.getItem(KEY) === 'light' ? 'light' : 'dark'; }
    catch (_) { return 'dark'; }
  }
  function apply(theme) {
    root.dataset.theme = theme;
    root.style.colorScheme = theme;
    const favicon = document.getElementById('sr-favicon');
    if (favicon) favicon.href = favicon.dataset[theme];
    document.dispatchEvent(new CustomEvent('themechange', {detail: {theme}}));
    buttons().forEach(btn => {
      const isDark = theme === 'dark';
      btn.setAttribute('aria-pressed', String(isDark));
      const action = isDark ? 'Activar tema claro' : 'Activar tema oscuro';
      btn.setAttribute('aria-label', action);
      btn.setAttribute('title', action);
      const label = btn.querySelector('[data-theme-label]');
      if (label) label.textContent = isDark ? 'Usar tema claro' : 'Usar tema oscuro';
      const icon = btn.querySelector('[data-theme-icon]');
      if (icon && !icon.querySelector('.theme-sun')) {
        icon.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><g class="theme-sun"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/></g><path class="theme-moon" d="M20.9 13.2A9 9 0 0 1 10.8 3.1a9 9 0 1 0 10.1 10.1Z"/></svg>';
      }
    });
  }
  let changingTheme = false;
  function toggle(event) {
    if (changingTheme) return;
    const next = root.dataset.theme === 'dark' ? 'light' : 'dark';
    const commit = () => {
      try { localStorage.setItem(KEY, next); } catch (_) {}
      apply(next);
    };
    const reduceMotion = root.dataset.motion === 'reduce' ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduceMotion || !document.startViewTransition) {
      commit();
      return;
    }
    const bounds = event.currentTarget.getBoundingClientRect();
    const x = bounds.left + bounds.width / 2;
    const y = bounds.top + bounds.height / 2;
    const radius = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y)
    );
    root.style.setProperty('--theme-reveal-x', x + 'px');
    root.style.setProperty('--theme-reveal-y', y + 'px');
    root.style.setProperty('--theme-reveal-radius', radius + 'px');
    changingTheme = true;
    root.classList.add('theme-revealing');
    const cleanup = () => {
      changingTheme = false;
      root.classList.remove('theme-revealing');
    };
    try {
      const transition = document.startViewTransition(commit);
      // A hidden tab or an interrupted capture may skip the visual effect.
      transition.ready.catch(() => {});
      transition.finished.then(cleanup, cleanup);
    } catch (_) {
      cleanup();
      commit();
    }
  }
  function boot() {
    buttons().forEach(btn => {
      if (btn.dataset.themeBound) return;
      btn.dataset.themeBound = '1';
      btn.addEventListener('click', toggle);
    });
    apply(read());
  }
  window.SRTheme = {
    set(theme) { if (theme === 'light' || theme === 'dark') apply(theme); },
    color(name) {
      return getComputedStyle(root).getPropertyValue('--theme-' + name).trim() || 'inherit';
    }
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, {once: true});
  else boot();
  window.addEventListener('storage', e => { if (e.key === KEY) apply(read()); });
})();
