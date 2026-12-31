(() => {
  /* Fit the catchphrase to the full container width */
  const fit = () => {
    document.querySelectorAll('[data-fit]').forEach((el) => {
      const box = el.parentElement.parentElement;
      el.style.fontSize = '100px';
      el.style.fontSize = Math.floor(100 * box.clientWidth / el.getBoundingClientRect().width) + 'px';
    });
  };
  fit();
  window.addEventListener('resize', fit);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
})();
