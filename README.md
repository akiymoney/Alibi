# ALIBI

Streetwear publication-shop. A FastAPI app (`main.py`) serving plain HTML, CSS and a little JS from `static/`. No build step. The Dockerfile copies `main.py`, `requirements.txt` and `static/` only, and runs uvicorn.

Products live in Neon (Postgres); product pictures live in Cloudflare R2. The Product Desk at `/admin` edits the catalog; the storefront reads it through `/api/products` and `/api/media`.

## Pages

- `/` — homepage: header (logo left, menu centred, search + bag right), full-width catchphrase, bento grid with the `#NEW_ARRIVALS` and `#COLLECTIONS` slideshows, then the SHOP grid of published products. Each product card links to its product page.
- `/shop` — catalog: the six categories (Hats, T-Shirts, Socks, Hoodies, Art, Accessories), each card cycling its products' pictures.
- `/shop/<category>` — products in one category; an empty category shows placeholder cards.
- `/product/<slug>` — one product: pictures, color and size options from its variants, price, heart, Add to cart.
- `/bag` — the bag: change quantities, remove lines, subtotal. Prices are re-checked against `/api/products` on load; a line whose product or variant is gone stays, marked "No longer available", and is left out of the subtotal.
- `/search` — search the shop by name, product type, category and color. The words stay in the address (`/search?q=skeleton`).
- `/admin` — Product Desk (password-protected).

The bag is kept on the shopper's device in `localStorage` under `alibi_cart`, one line per slug + size + color, shared by every page through `static/js/bag.js`. The heart is kept the same way, as a list of product slugs under `alibi_favorites`. The header bag icon links to `/bag` and carries a count badge; the search icon links to `/search`.

The catchphrase is the `[data-fit]` span and auto-fits the width (`static/js/main.js`); the homepage slideshows run from the homepage's own script.

## Brand
- Logo: supplied artwork, embedded in `static/css/logo.css`. It sits on an ink tile because the wordmark is cream. Original artwork held outside the repo (too large for the GitHub tool); embedded version is canonical here.
- Accent colour is one variable, `--accent` in `static/css/styles.css`.

## Fibonacci
Scale 3 5 8 13 21 34 55 89 144 233 377 610 987 as `--fib-*` variables, used for spacing, type, radii, control sizes and max width (987 + 233).
Documented exceptions: 1px hairline borders; `vw` values inside `clamp()` (min/max are Fibonacci); the 1.7fr : 1fr grid ratio from the reference; catchphrase size computed by JS to fill the width.

## Not built yet
Checkout and payment (the bag's CHECKOUT button is disabled), Printful fulfillment, About / Contact / FAQ and policy pages, per-slide SHOP links.
