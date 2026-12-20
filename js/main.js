(() => {
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* Slideshows: any element with [data-slideshow] */
  document.querySelectorAll('[data-slideshow]').forEach((root) => {
    const slides = [...root.querySelectorAll('.slide')];
    const dotsEl = root.querySelector('.dots');
    const captionOut = root.querySelector('[data-caption-out]');
    const delay = Number(root.dataset.interval) || 7000;
    let index = 0, timer = null;

    const dots = slides.map((_, k) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'dot';
      b.setAttribute('aria-label', `Show slide ${k + 1} of ${slides.length}`);
      b.addEventListener('click', () => { go(k); restart(); });
      dotsEl.appendChild(b);
      return b;
    });

    function go(k) {
      index = (k + slides.length) % slides.length;
      slides.forEach((s, j) => {
        s.classList.toggle('is-active', j === index);
        s.setAttribute('aria-hidden', String(j !== index));
      });
      dots.forEach((d, j) => {
        d.classList.toggle('is-active', j === index);
        if (j === index) d.setAttribute('aria-current', 'true'); else d.removeAttribute('aria-current');
      });
      if (captionOut && slides[index].dataset.caption) captionOut.textContent = slides[index].dataset.caption;
    }
    const stop = () => { clearInterval(timer); timer = null; };
    const start = () => { if (reduceMotion || timer) return; timer = setInterval(() => go(index + 1), delay); };
    const restart = () => { stop(); start(); };

    root.querySelector('[data-prev]').addEventListener('click', () => { go(index - 1); restart(); });
    root.querySelector('[data-next]').addEventListener('click', () => { go(index + 1); restart(); });
    root.addEventListener('pointerenter', stop);
    root.addEventListener('pointerleave', start);
    root.addEventListener('focusin', stop);
    root.addEventListener('focusout', start);
    document.addEventListener('visibilitychange', () => (document.hidden ? stop() : start()));

    let x0 = null;
    root.addEventListener('pointerdown', (e) => { x0 = e.clientX; });
    root.addEventListener('pointerup', (e) => {
      if (x0 === null) return;
      const dx = e.clientX - x0; x0 = null;
      if (Math.abs(dx) > 34) { go(index + (dx < 0 ? 1 : -1)); restart(); }
    });
    go(0); start();
  });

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
