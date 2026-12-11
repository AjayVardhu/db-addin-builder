"""Build the repository's brand images from the db. marks in assets/brand/mark/.

Run from the repository root: python tools/make_brand.py
Needs rsvg-convert and the Inter font installed (the product name is Inter Medium capitals).
The marks themselves are never redrawn here: their shapes are read from the master SVG files.

Rules (assets/brand/README.md): D3 set-out dot is the hero mark, D2 teal dot is for colour at
medium size, D1 round dot is for small and one-colour use.
"""
from pathlib import Path
import re
import subprocess

BRAND = Path(__file__).resolve().parents[1] / "assets" / "brand"
GREEN, INK, PAPER = "#1F3D34", "#17201D", "#F7F8F6"
NAME_ON_LIGHT, NAME_ON_DARK, TEAL_ON_DARK = "#6B7280", "#C9CDD3", "#2FA898"
FONT = "font-family=\"Inter, sans-serif\""


def shapes(mark, prefix):
    """The drawing inside a master SVG (viewBox 0 0 156 100), with its mask id made unique."""
    text = (BRAND / "mark" / mark).read_text(encoding="utf-8")
    inner = re.search(r"<title>.*?</title>(.*)</svg>", text, re.S).group(1)
    return inner.replace('id="sp"', 'id="%s"' % prefix).replace("url(#sp)", "url(#%s)" % prefix)


def lockup(mark, name, name_fill, x, y, height, prefix):
    """The mark with the product name after it, on the mark's baseline. Returns (svg, width)."""
    k = height / 92.0                     # the letters are 92 units tall, from y=4 to y=96
    size = 47.0                           # capitals 0.37 of the letter height
    spacing = size * 0.04
    svg = ('<g transform="translate(%.2f %.2f) scale(%.4f)"><g transform="translate(0 -4)">%s</g>'
           '<text x="186" y="92" %s font-weight="500" font-size="%.1f" letter-spacing="%.2f" fill="%s">%s</text></g>'
           % (x, y, k, shapes(mark, prefix), FONT, size, spacing, name_fill, name))
    return svg


def write(name, width, height, body, background=None, radius=0):
    rect = '<rect width="%d" height="%d" rx="%d" fill="%s"/>' % (width, height, radius, background) if background else ""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">%s%s</svg>\n'
           % (width, height, width, height, rect, body))
    (BRAND / (name + ".svg")).write_text(svg, encoding="utf-8")
    return name


def png(name, zoom=1.0):
    subprocess.check_call(["rsvg-convert", "-z", str(zoom), "-o", str(BRAND / (name + ".png")), str(BRAND / (name + ".svg"))])


# README header: the hero mark and the product name, for GitHub's light and dark themes (shown 72 px tall).
for theme, mark, fill in (("light", "db-D3-setout-dot-green.svg", NAME_ON_LIGHT), ("dark", "db-D3-setout-dot-white.svg", NAME_ON_DARK)):
    png(write("lockup-" + theme, 464, 88, lockup(mark, "ADDIN BUILDER", fill, 8, 8, 72, "s" + theme)), zoom=2)

# Social preview (GitHub: 1280 x 640) and a wide banner.
def words(x, y, size, weight, fill, text, spacing=0):
    return ('<text x="%d" y="%d" %s font-weight="%d" font-size="%d" letter-spacing="%.2f" fill="%s">%s</text>'
            % (x, y, FONT, weight, size, spacing, fill, text))

social = (lockup("db-D3-setout-dot-white.svg", "ADDIN BUILDER", NAME_ON_DARK, 96, 112, 168, "ssocial")
          + words(96, 396, 44, 600, "#FFFFFF", "The Revit rules your AI assistant doesn't know.", -0.5)
          + words(96, 450, 30, 400, NAME_ON_DARK, "Plan, build, check and fix Revit tools, from idea to release.")
          + words(96, 540, 20, 500, TEAL_ON_DARK, "OPEN SOURCE · 15 RULE CARDS · C# · PYREVIT · DYNAMO · REVIT 2021–2027", 0.8))
png(write("social-preview", 1280, 640, social, INK))

banner = (lockup("db-D3-setout-dot-white.svg", "ADDIN BUILDER", NAME_ON_DARK, 80, 72, 120, "sbanner")
          + words(80, 262, 26, 500, "#FFFFFF", "The Revit rules your AI assistant doesn't know."))
png(write("banner", 1280, 320, banner, INK, 24))

# Square logo for avatars and listings: the one-colour mark, white on the brand green.
tile = '<g transform="translate(34 67.5) scale(1.205)">%s</g>' % shapes("db-D1-round-dot-white.svg", "stile")
png(write("logo", 256, 256, tile, GREEN, 56))
print("brand images written to", BRAND)
