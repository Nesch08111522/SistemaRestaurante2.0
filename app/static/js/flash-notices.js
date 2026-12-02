/* Only brief confirmations expire; validation errors remain until dismissed. */
(() => {
  document.querySelectorAll('.sr-notice').forEach(notice => {
    let timer;
    const delay = Number(notice.dataset.dismissAfter);
    const dismiss = (manual = false) => {
      clearTimeout(timer);
      const container = notice.parentElement;
      notice.remove();
      if (container && !container.children.length) container.remove();
      if (manual) document.getElementById('main-content')?.focus({preventScroll: true});
    };
    const pause = () => clearTimeout(timer);
    const schedule = () => {
      pause();
      if (delay > 0 && !notice.matches(':hover, :focus-within')) timer = setTimeout(dismiss, delay);
    };
    notice.querySelector('.sr-notice-close')?.addEventListener('click', () => dismiss(true));
    if (delay > 0) {
      notice.addEventListener('mouseenter', pause);
      notice.addEventListener('mouseleave', schedule);
      notice.addEventListener('focusin', pause);
      notice.addEventListener('focusout', () => setTimeout(schedule, 0));
      schedule();
    }
  });
})();
