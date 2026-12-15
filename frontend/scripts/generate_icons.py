"""Generate the PWA icon set from the master SVGs in design/app-icon/.

Each master is a 1024x1024 SVG with a `<rect id="bg" ...>` background and a
`<g id="art">` foreground. From it we derive:

  icon.svg                   rounded master (favicon / manifest "any")
  pwa-192x192.png            rounded, transparent corners
  pwa-512x512.png            rounded, transparent corners
  maskable-512x512.png       full-bleed background, art shrunk into the safe zone
  apple-touch-icon-180x180.png  full-bleed square (iOS rounds it itself)
  favicon.ico                16/32/48

Every concept goes to frontend/public/icons/<name>/, and the active one is also
copied to frontend/public/ where index.html and the manifest point.

Usage:  python3 frontend/scripts/generate_icons.py [active]   (default: letter-s)
Needs:  pip install cairosvg pillow
"""

import io
import re
import shutil
import sys
from pathlib import Path

import cairosvg
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
MASTERS = ROOT / "design" / "app-icon"
PUBLIC = ROOT / "frontend" / "public"
OUT = PUBLIC / "icons"

# Maskable icons may be cropped to a circle of 80% diameter; keep the art inside it.
MASKABLE_SCALE = 0.78

FILES = [
    "icon.svg",
    "pwa-192x192.png",
    "pwa-512x512.png",
    "maskable-512x512.png",
    "apple-touch-icon-180x180.png",
    "favicon.ico",
]


def full_bleed(svg: str) -> str:
    return re.sub(r'(<rect id="bg"[^>]*?) rx="\d+"', r"\1", svg)


def maskable(svg: str) -> str:
    s = MASKABLE_SCALE
    offset = 512 * (1 - s)
    return full_bleed(svg).replace(
        '<g id="art">', f'<g id="art" transform="translate({offset:g} {offset:g}) scale({s})">'
    )


def png(svg: str, size: int) -> Image.Image:
    data = cairosvg.svg2png(bytestring=svg.encode(), output_width=size, output_height=size)
    return Image.open(io.BytesIO(data)).convert("RGBA")


def build(master: Path) -> Path:
    svg = master.read_text()
    dest = OUT / master.stem
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "icon.svg").write_text(svg)
    png(svg, 192).save(dest / "pwa-192x192.png")
    png(svg, 512).save(dest / "pwa-512x512.png")
    png(maskable(svg), 512).save(dest / "maskable-512x512.png")
    png(full_bleed(svg), 180).convert("RGB").save(dest / "apple-touch-icon-180x180.png")
    png(svg, 256).save(dest / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    return dest


def main() -> None:
    active = sys.argv[1] if len(sys.argv) > 1 else "letter-s"
    built = {m.stem: build(m) for m in sorted(MASTERS.glob("*.svg"))}
    if active not in built:
        sys.exit(f"unknown icon '{active}', choose from: {', '.join(built)}")
    for name in FILES:
        shutil.copyfile(built[active] / name, PUBLIC / name)
    print(f"built {', '.join(built)}; active: {active}")


if __name__ == "__main__":
    main()
