/* ALIBI shared bag code.
   Storage key and line format are the ones the product page already used,
   so bags saved before this file existed still work:
   localStorage "alibi_cart" =
     [ { id, slug, name, image, size, color, unit_price_cents, quantity } ]
   A line is identified by slug + size + color. */
(() => {
  const KEY = 'alibi_cart';

  /* Empty string and null mean the same "no size / no color". */
  const norm = (v) => (v == null || v === '' ? null : v);
  const sameLine = (a, b) =>
    a.slug === b.slug && norm(a.size) === norm(b.size) && norm(a.color) === norm(b.color);

  function read() {
    try {
      const parsed = JSON.parse(localStorage.getItem(KEY) || '[]');
      return Array.isArray(parsed) ? parsed : [];
    } catch (e) {
      return [];
    }
  }

  function count(lines) {
    return (lines || read()).reduce((sum, line) => sum + (Number(line.quantity) || 0), 0);
  }

  /* Find the bag icon by [data-bag], never by its aria-label: the label
     carries the count, so looking it up by label only works once. */
  function updateBadge() {
    const n = count();
    document.querySelectorAll('[data-bag]').forEach((el) => {
      el.setAttribute('aria-label', n ? `Shopping bag, ${n} item${n === 1 ? '' : 's'}` : 'Shopping bag');
      let badge = el.querySelector('.bag-badge');
      if (!badge) {
        badge = document.createElement('span');
        badge.className = 'bag-badge';
        badge.setAttribute('aria-hidden', 'true');
        el.appendChild(badge);
      }
      badge.textContent = n ? String(n) : '';
      badge.hidden = n === 0;
    });
  }

  function save(lines) {
    try {
      localStorage.setItem(KEY, JSON.stringify(lines));
    } catch (e) { /* storage unavailable: the page still works */ }
    updateBadge();
    return lines;
  }

  function add(line) {
    const lines = read();
    const existing = lines.find((i) => sameLine(i, line));
    if (existing) {
      existing.quantity = (Number(existing.quantity) || 0) + (Number(line.quantity) || 1);
    } else {
      lines.push({
        id: line.id,
        slug: line.slug,
        name: line.name,
        image: line.image || null,
        size: norm(line.size),
        color: norm(line.color),
        unit_price_cents: line.unit_price_cents,
        quantity: Number(line.quantity) || 1,
      });
    }
    return save(lines);
  }

  function setQuantity(target, quantity) {
    const lines = read();
    const line = lines.find((i) => sameLine(i, target));
    if (line) line.quantity = Math.max(1, Number(quantity) || 1);
    return save(lines);
  }

  function remove(target) {
    return save(read().filter((i) => !sameLine(i, target)));
  }

  window.AlibiBag = { KEY, read, save, add, setQuantity, remove, count, updateBadge };

  /* Draw the badge on page load, and keep it current when another tab
     changes the bag. */
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', updateBadge);
  }
  updateBadge();
  window.addEventListener('storage', (e) => {
    if (e.key === KEY || e.key === null) updateBadge();
  });
})();
