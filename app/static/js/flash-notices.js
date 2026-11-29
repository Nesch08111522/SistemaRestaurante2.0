/* Notices stay readable until dismissed, including validation errors. */
(() => {
  document.querySelectorAll('.sr-notice-close').forEach(button => {
    button.addEventListener('click', () => {
      const notice = button.closest('.sr-notice');
      const container = notice?.parentElement;
      notice?.remove();
      if (container && !container.children.length) container.remove();
      document.getElementById('main-content')?.focus({preventScroll: true});
    });
  });
})();
