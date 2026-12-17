# Vendored front-end libraries

Copied unchanged from the official npm packages, so the pages need no CDN at runtime and the versions are pinned. To update them, download the new files from the same paths and bump `ASSET_VERSION` in `app/web/templating.py`.

| File | Package | Version | License | Source | SHA-256 |
| --- | --- | --- | --- | --- | --- |
| `pico.min.css` | `@picocss/pico` | 2.1.1 | MIT | `https://cdn.jsdelivr.net/npm/@picocss/pico@2.1.1/css/pico.min.css` | `fbc9a63fc9fc9f72d12fd7fc9806e11fa9f77ae4f9cad146b27003a1119ba3db` |
| `htmx.min.js` | `htmx.org` | 2.0.11 | 0BSD | `https://cdn.jsdelivr.net/npm/htmx.org@2.0.11/dist/htmx.min.js` | `d6fdc75f204e6bdefa99b69bf1e6d4ac69b8a364f77929f45c13476b4000f717` |

The icons in `app/web/templates/_icons.html` are drawn after [Lucide](https://lucide.dev) (ISC license) and written inline, not vendored as a package.
