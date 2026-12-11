# db. brand files

The marks in `mark/` and the icons in `icons/` are the masters (9 December 2026). Everything else in this folder is built from them by `python tools/make_brand.py`; change the script, not the images.

| Mark | Use | Smallest size |
|---|---|---|
| `db-D3-setout-dot-*` | Hero mark: README header, social preview, banner, splash, About | 48 px tall |
| `db-D2-teal-dot-*` | Colour at medium size: thumbnails, slides, plugin header | 24 px |
| `db-D1-round-dot-*` | Small and one-colour use: icons, watermark, print | 12 px |

- `-green` is for light backgrounds, `-white` for dark ones. The D2 dot follows the background: deep teal `#1D7A6E` on light, teal `#2FA898` on dark, light teal `#3CC0AE` on the brand green.
- Brand green `#1F3D34`. Dark background `#17201D`.
- `db.` never changes. The product name follows it in Inter Medium capitals, letter spacing 0.04 em, grey `#6B7280` on light and `#C9CDD3` on dark.
- `icons/`: square icons from 16 to 256 px; the 16 px one is drawn on the pixel grid.

| Built file | Where it is used |
|---|---|
| `lockup-light.png`, `lockup-dark.png` | README header, for GitHub's light and dark themes |
| `social-preview.png` (1280 x 640) | Repository settings > Social preview; link previews |
| `banner.png` (1280 x 320) | Posts and listings |
| `logo.png` (256 x 256) | Square logo: white mark on the brand green |

db.Addin Builder is an independent project; these marks are its own and contain no Autodesk logo.
