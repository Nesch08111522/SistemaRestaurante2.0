/* Loaded directly after the navigation markup, independently of page scripts. */
(() => {
    const root = document.documentElement;
    const menu = document.querySelector('.sr-public-menu');
    const trigger = document.querySelector('.sr-menu-button');
    const backdrop = document.querySelector('.sr-backdrop');
    if (!menu || !trigger || !backdrop || menu.dataset.initialized) return;
    menu.dataset.initialized = 'true';
    const close = menu.querySelector('.sr-collapse');
    const wide = matchMedia('(min-width: 1100px)');
    const previous = new Map();
    let open = false;

    function syncBackground() {
        if (open) {
            document.querySelectorAll('.sr-header, #main-content, .sr-footer, .sr-mobile-nav').forEach(area => {
                if (!previous.has(area)) previous.set(area, area.inert);
                area.inert = true;
            });
        } else {
            previous.forEach((value, area) => { area.inert = value; });
            previous.clear();
        }
    }

    function drawer(value, restore = true) {
        open = value && !wide.matches;
        root.classList.toggle('sr-drawer-open', open);
        backdrop.hidden = !open;
        menu.inert = !open;
        trigger.setAttribute('aria-expanded', String(open));
        trigger.setAttribute('aria-label', open ? 'Cerrar navegación' : 'Abrir navegación');
        if (open) {
            menu.setAttribute('role', 'dialog');
            menu.setAttribute('aria-modal', 'true');
            close?.focus({preventScroll: true});
        } else {
            menu.removeAttribute('role');
            menu.removeAttribute('aria-modal');
        }
        syncBackground();
        if (!open && restore) trigger.focus({preventScroll: true});
    }

    trigger.addEventListener('click', () => drawer(!open));
    close?.addEventListener('click', () => drawer(false));
    backdrop.addEventListener('click', () => drawer(false));
    menu.addEventListener('click', event => {
        if (event.target.closest('a[href]:not([aria-disabled="true"])')) drawer(false, false);
    });
    document.addEventListener('keydown', event => {
        if (!open) return;
        if (event.key === 'Escape') { event.preventDefault(); drawer(false); return; }
        if (event.key !== 'Tab') return;
        const items = [...menu.querySelectorAll('button, a[href], summary')].filter(item => !item.disabled && item.getClientRects().length);
        if (!items.length) return;
        const first = items[0], last = items.at(-1);
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    });
    wide.addEventListener('change', () => drawer(false, false));
    window.addEventListener('pagehide', () => drawer(false, false));
    window.addEventListener('pageshow', () => drawer(false, false));
    document.addEventListener('DOMContentLoaded', syncBackground, {once: true});
    drawer(false, false);
})();
