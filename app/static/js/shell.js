(() => {
    const root = document.documentElement;
    try {
        if (localStorage.getItem('sr-sidebar-state') === 'expanded') root.classList.remove('sr-compact');
        else root.classList.add('sr-compact');
    } catch {
        root.classList.add('sr-compact');
    }

    document.addEventListener('DOMContentLoaded', () => {
        document.querySelectorAll('.filter-chip').forEach(chip => {
            chip.setAttribute('aria-pressed', String(chip.classList.contains('active')));
        });
        document.querySelectorAll('.sr-filter-form').forEach(form => {
            const fields = [...form.querySelectorAll('.sr-filter-fields input, .sr-filter-fields select')];
            const count = form.querySelector('[data-filter-count]');
            if (!count) return;
            function updateFilterCount() {
                const active = fields.filter(field => field.type === 'checkbox' ? field.checked : field.value.trim() !== '').length;
                count.textContent = active ? ` (${active})` : '';
            }
            form.addEventListener('input', updateFilterCount);
            form.addEventListener('change', updateFilterCount);
            updateFilterCount();
        });

        let drag;
        let suppressClick = false;
        document.addEventListener('pointerdown', event => {
            suppressClick = false;
            if (!(event.target instanceof Element) || event.pointerType !== 'mouse' || event.button !== 0 || event.shiftKey ||
                event.target.closest('a[href],input,textarea,select,button,summary,[role=button],[role=link],[contenteditable=true],.private-account,.map-container,.leaflet-container,.maplibregl-map')) return;
            const candidates = [];
            for (let el = event.target; el && el !== document.documentElement; el = el.parentElement) {
                const css = getComputedStyle(el);
                if (/auto|scroll/.test(css.overflowY) && el.scrollHeight > el.clientHeight ||
                    /auto|scroll/.test(css.overflowX) && el.scrollWidth > el.clientWidth) candidates.push(el);
            }
            candidates.push(document.scrollingElement);
            drag = {id:event.pointerId, x:event.clientX, y:event.clientY, candidates};
        });
        document.addEventListener('pointermove', event => {
            if (!drag || drag.id !== event.pointerId || !event.buttons) return;
            const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
            if (!drag.target) {
                if (Math.max(Math.abs(dx), Math.abs(dy)) < 7) return;
                const horizontal = Math.abs(dx) > Math.abs(dy);
                drag.target = drag.candidates.find(el => horizontal ? el.scrollWidth > el.clientWidth : el.scrollHeight > el.clientHeight);
                if (!drag.target) return;
                drag.left = drag.target.scrollLeft;
                drag.top = drag.target.scrollTop;
                root.classList.add('sr-dragging');
                window.getSelection()?.removeAllRanges();
                drag.target.setPointerCapture(event.pointerId);
            }
            event.preventDefault();
            drag.target.scrollTo(drag.left - dx, drag.top - dy);
        });
        function endDrag() {
            suppressClick = Boolean(drag?.target);
            root.classList.remove('sr-dragging');
            drag = null;
        }
        document.addEventListener('pointerup', endDrag);
        document.addEventListener('pointercancel', endDrag);
        window.addEventListener('blur', endDrag);
        document.addEventListener('click', event => {
            if (suppressClick && event.detail && event.target instanceof Element &&
                !event.target.closest('a[href],button,input,select,textarea,summary,[role=button],[role=link]')) {
                event.preventDefault(); event.stopImmediatePropagation();
            }
            suppressClick = false;
        }, true);

        const counters = document.querySelector('[data-counts-url]');
        if (counters) {
            async function refresh() {
                if (document.hidden) return;
                try {
                    const response = await fetch(counters.dataset.countsUrl, {cache:'no-store'});
                    if (!response.ok) return;
                    const counts = await response.json();
                    counters.querySelectorAll('[data-count]').forEach(node => {
                        if (node.dataset.count === 'notificaciones' && window.srNotificationFeed) return;
                        const count = counts[node.dataset.count] || 0;
                        node.textContent = String(count);
                        node.hidden = count === 0;
                    });
                } catch { /* silencioso */ }
            }
            refresh();
            const timer = setInterval(refresh, 30000);
            document.addEventListener('visibilitychange', refresh);
            window.addEventListener('pagehide', () => clearInterval(timer), {once:true});
        }

        const account = document.querySelector('[data-account-toggle]');
        const options = document.getElementById('private-account-menu');
        function accountOpen(value, restore = false) {
            if (!options || !account) return;
            options.hidden = !value;
            account.setAttribute('aria-expanded', String(value));
            if (value) options.querySelector('a')?.focus();
            else if (restore) account.focus();
        }
        account?.addEventListener('click', () => accountOpen(options.hidden));
        document.addEventListener('click', event => {
            if (!event.target.closest('.private-account')) accountOpen(false);
        });
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && options && !options.hidden) {
                event.preventDefault(); event.stopImmediatePropagation(); accountOpen(false, true);
            }
        }, true);
        options?.addEventListener('focusout', event => {
            if (event.relatedTarget instanceof Element && !event.relatedTarget.closest('.private-account')) accountOpen(false);
        });
        document.querySelector('.sr-menu-button')?.addEventListener('click', () => accountOpen(false), true);
        window.addEventListener('pagehide', () => accountOpen(false));

        if (document.body.classList.contains('sr-private')) return;

        const toggle = document.querySelector('#recommendationBtn');
        const modal = document.querySelector('#recommendationModal');
        if (toggle && modal && !document.body.classList.contains('sr-discover')) {
            toggle.addEventListener('click', () => requestAnimationFrame(() => modal.querySelector('textarea')?.focus()));
            document.addEventListener('keydown', event => {
                if (event.key === 'Escape' && modal.style.display === 'flex') {
                    modal.querySelector('.close-modal')?.click();
                    toggle.focus();
                }
            });
        }
    });
})();
