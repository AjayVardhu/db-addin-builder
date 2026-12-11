# db. brand files

The marks in `mark/` and the icons in `icons/` are the masters (9 December 2026). Everything else in this folder is built from them by `python tools/make_brand.py`; change the script, not the images.

| Mark | Use | Smallest size |
|---|---|---|
| `db-D3-setout-dot-*` | Hero mark: README header, social preview, banner, splash, About | 48 px tall |
| `db-D2-teal-dot-*` | Colour at medium size: thumbnails, slides, plugin header | 24 px |
| `db-D1-round-dot-*` | Small and one-colour use: icons, watermark, print | 12 px |

- `-green` is for light backgrounds, `-white` for dark ones. The D2 dot follows the background: deep teal `#1D7A6E` on light, teal `#2FA898` on dark, light teal `#3CC0AE` on the brand green.
- Brand green `#1F3D34`. Dark background `#17201D`.
- `db.` never changes. The product name is set in Inter and takes one of three layouts, chosen so that it fits the composition of the space it sits in (table below).
- Name colours: the first word and the word form in the brand green on light, white on dark; the second word, small capitals and supporting text in green-grey `#4F665D` on light, `#9FB3AB` on dark. (The first drawing of the brand used grey `#6B7280` / `#C9CDD3` for the name; the green-grey replaced it on 11 December 2026 because it sits with the green of the mark.)
- `icons/`: square icons from 16 to 256 px; the 16 px one is drawn on the pixel grid.

| Name layout | Looks like | Use it in |
|---|---|---|
| Two lines | `ADDIN` over `BUILDER` beside the mark, inside the height of the round letters; SemiBold and Regular capitals | Wide, low spaces: README header, banners, toolbars, document headers |
| Stacked | Small spaced capitals under the mark, as wide as the mark | Square spaces: profile pictures, splash screens, covers, stickers |
| Word beside | `Addin Builder` as a SemiBold word on the mark's baseline | Headlines, where the name must read at a glance: social preview, title slides, video titles |

One layout per composition. When the space is too small for the name to be read (under about 120 px wide), use the mark alone.

| Built file | Where it is used |
|---|---|
| `lockup-light.png`, `lockup-dark.png` | Two lines. README header, for GitHub's light and dark themes |
| `social-preview.png` (1280 x 640) | Word beside. Repository settings > Social preview; link previews |
| `banner.png` (1280 x 320) | Two lines with the brand line. Posts and listings |
| `square.png` (512 x 512), `stacked-light.png`, `stacked-dark.png` | Stacked. Profile pictures and square tiles; the two transparent ones for light and dark pages |
| `logo.png` (256 x 256) | The mark alone, white on the brand green, for the smallest squares |

db.Addin Builder is an independent project; these marks are its own and contain no Autodesk logo.
