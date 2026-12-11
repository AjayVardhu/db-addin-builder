"""Build the repository's brand images from the db. marks in assets/brand/mark/.

Run from the repository root: python tools/make_brand.py
Needs rsvg-convert and the Inter font installed (the product name is Inter Medium capitals).
The marks themselves are never redrawn here: their shapes are read from the master SVG files.

Rules (assets/brand/README.md): D3 set-out dot is the hero mark, D2 teal dot is for colour at
medium size, D1 round dot is for small and one-colour use. The product name has three layouts,
chosen by the space: two lines beside the mark, stacked under it, or a word beside it.
"""
from pathlib import Path
import re
import subprocess

BRAND = Path(__file__).resolve().parents[1] / "assets" / "brand"
GREEN, INK = "#1F3D34", "#17201D"
STRONG = {"light": GREEN, "dark": "#FFFFFF"}          # first word of the name, and the word form
SOFT = {"light": "#4F665D", "dark": "#9FB3AB"}        # second word, small capitals, supporting text
TEAL_ON_DARK = "#2FA898"
HERO = {"light": "db-D3-setout-dot-green.svg", "dark": "db-D3-setout-dot-white.svg"}
FONT = "font-family=\"Inter, sans-serif\""
_count = [0]


def shapes(mark):
    """The drawing inside a master SVG (viewBox 0 0 156 100, letters from y=4 to y=96), mask id made unique."""
    _count[0] += 1
    text = (BRAND / "mark" / mark).read_text(encoding="utf-8")
    inner = re.search(r"<title>.*?</title>(.*)</svg>", text, re.S).group(1)
    return inner.replace('id="sp"', 'id="m%d"' % _count[0]).replace("url(#sp)", "url(#m%d)" % _count[0])


def words(x, y, size, weight, fill, text, spacing=0.0):
    """One line of Inter. `spacing` is in em."""
    return ('<text x="%s" y="%s" %s font-weight="%d" font-size="%s" letter-spacing="%.2f" fill="%s">%s</text>'
            % (x, y, FONT, weight, size, size * spacing, fill, text))


# The three layouts, in the mark's own units. Each returns (drawing, width, height).
def two_lines(theme, first, second):
    """Beside the mark, inside the height of the round letters. For wide, low spaces: headers, banners."""
    return (shapes(HERO[theme]) + words(178, 63, 31, 600, STRONG[theme], first, .06)
            + words(178, 96, 31, 400, SOFT[theme], second, .06)), 330, 100


def stacked(theme, name):
    """Small spaced capitals under the mark. For square spaces: avatars, splash screens, covers."""
    return shapes(HERO[theme]) + words(4, 124, 15.2, 500, SOFT[theme], name, .185), 158, 128


def word_beside(theme, name):
    """The name as a word, on the mark's baseline. For headlines, where the name must read at a glance."""
    return shapes(HERO[theme]) + words(174, 96, 52, 600, STRONG[theme], name, -.01), 520, 100


def place(layout, x, y, height):
    """Put a layout at x, y so that the mark's letters are `height` tall. Returns (svg, width, height)."""
    drawing, w, h = layout
    k = height / 92.0
    return '<g transform="translate(%.2f %.2f) scale(%.4f)">%s</g>' % (x, y - 4 * k, k, drawing), w * k, h * k


def write(name, width, height, body, background=None, radius=0):
    rect = '<rect width="%d" height="%d" rx="%d" fill="%s"/>' % (width, height, radius, background) if background else ""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">%s%s</svg>\n'
           % (width, height, width, height, rect, body))
    (BRAND / (name + ".svg")).write_text(svg, encoding="utf-8")
    return name


def png(name, zoom=1.0):
    subprocess.check_call(["rsvg-convert", "-z", str(zoom), "-o", str(BRAND / (name + ".png")), str(BRAND / (name + ".svg"))])


# README header: two lines, for GitHub's light and dark themes. Shown with the letters 72 px tall.
for theme in ("light", "dark"):
    svg, w, _h = place(two_lines(theme, "ADDIN", "BUILDER"), 8, 8, 72)
    png(write("lockup-" + theme, int(w) + 16, 88, svg), zoom=2)

# Social preview (GitHub: 1280 x 640): the word form is the headline.
svg, _w, _h = place(word_beside("dark", "Addin Builder"), 96, 118, 150)
social = (svg + words(96, 388, 42, 600, "#FFFFFF", "The Revit rules your AI assistant doesn't know.", -.01)
          + words(96, 440, 29, 400, SOFT["dark"], "Plan, build, check and fix Revit tools, from idea to release.")
          + words(96, 534, 20, 500, TEAL_ON_DARK, "OPEN SOURCE · 15 RULE CARDS · C# · PYREVIT · DYNAMO · REVIT 2021–2027", .04))
png(write("social-preview", 1280, 640, social, INK))

# Banner (1280 x 320): two lines on the left, a fine rule, the brand line on the right.
svg, w, _h = place(two_lines("dark", "ADDIN", "BUILDER"), 80, 100, 120)
banner = (svg + '<rect x="%.1f" y="100" width="1.5" height="120" fill="%s" opacity=".4"/>' % (80 + w + 8, SOFT["dark"])
          + words(80 + w + 56, 152, 30, 600, "#FFFFFF", "The Revit rules your AI", -.01)
          + words(80 + w + 56, 192, 30, 600, "#FFFFFF", "assistant doesn't know.", -.01)
          + words(80 + w + 56, 230, 15, 500, TEAL_ON_DARK, "C# · PYREVIT · DYNAMO · REVIT 2021–2027", .06))
png(write("banner", 1280, 320, banner, INK, 24))

# Square spaces: the stacked layout on the dark background, and on its own for light and dark pages.
svg, w, h = place(stacked("dark", "ADDIN BUILDER"), 0, 0, 232)
png(write("square", 512, 512, '<g transform="translate(%.1f %.1f)">%s</g>' % ((512 - w) / 2 + 2, (512 - h) / 2 + 4, svg), INK, 96))
for theme in ("light", "dark"):
    svg, w, h = place(stacked(theme, "ADDIN BUILDER"), 8, 8, 120)
    png(write("stacked-" + theme, int(w) + 16, int(h) + 12, svg), zoom=2)

# Smallest square (avatars, listings): the one-colour mark alone, white on the brand green.
tile = '<g transform="translate(34 67.5) scale(1.205)">%s</g>' % shapes("db-D1-round-dot-white.svg")
png(write("logo", 256, 256, tile, GREEN, 56))
print("brand images written to", BRAND)
