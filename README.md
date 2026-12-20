# ALIBI

Homepage v1. Plain HTML, CSS and a little JS. No build step: open `index.html`.

## Layout
Cloned 1:1 from the Urban Streetwear Hub reference: header (logo left, menu centred, search icon + bag right), full-width catchphrase, then a bento grid.

- The two largest cards are slideshows (tall `#NEW_ARRIVALS`, wide `#COLLECTIONS`). Each `.slide` holds a labelled placeholder (`.ph`). Replace the `.ph` div with `<img src="..." alt="...">` when content is specified. Add or remove `.slide` elements freely; dots and captions build themselves.
- The three small cards are static (`#FAQ`, `#QUALITY`, `001`).
- The catchphrase is the `[data-fit]` span in `index.html` and auto-fits the width.

## Brand
- Logo: supplied artwork, embedded in `css/logo.css`. It sits on an ink tile because the wordmark is cream. Original artwork held outside the repo (too large for the GitHub tool); embedded version is canonical here.
- Accent colour is one variable, `--accent` in `css/styles.css`.

## Fibonacci
Scale 3 5 8 13 21 34 55 89 144 233 377 610 987 as `--fib-*` variables, used for spacing, type, radii, control sizes and max width (987 + 233).
Documented exceptions: 1px hairline borders; `vw` values inside `clamp()` (min/max are Fibonacci); the 1.7fr : 1fr grid ratio from the reference; catchphrase size computed by JS to fill the width.

## Not built yet
Product data, search behaviour, cart, About / Shop / Contact pages, slideshow content.
