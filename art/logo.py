"""Render the hand-authored WOOD vector logo into crisp PNGs and multi-size ICO files.

Run: .\\.venv-win\\Scripts\\python.exe art/logo.py
Uses local Chromium (Playwright channel="chrome") for vector rasterization and Pillow LANCZOS.
Never uses paid image models.
"""
from io import BytesIO
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "frontend/public"
SVG = (ROOT / "art/wood-logo.svg").read_text(encoding="utf-8")

# Adaptive-icon foreground: transparent, mark scaled into the 66/108 safe zone (108dp @ xxxhdpi = 432px).
FOREGROUND = (
    SVG
    .replace('<rect id="badge" x="8" y="8" width="496" height="496" rx="116" fill="url(#bg)"/>', "")
    .replace('<rect id="rim" x="16" y="16" width="480" height="480" rx="108" fill="none" stroke="#ffffff" stroke-opacity="0.09" stroke-width="2.5"/>', "")
    .replace('<rect x="8" y="8" width="496" height="496" rx="116" fill="url(#glow)" pointer-events="none" id="sheen"/>', "")
    .replace('<g id="mark">', '<g id="mark" transform="translate(256 246) scale(0.60) translate(-256 -256)">')
)

# Maskable icon: full-bleed square background, mark scaled inside the maskable safe zone.
MASKABLE = (
    SVG
    .replace('<rect id="badge" x="8" y="8" width="496" height="496" rx="116" fill="url(#bg)"/>',
             '<rect id="badge" x="0" y="0" width="512" height="512" rx="0" fill="url(#bg)"/>')
    .replace('<rect id="rim" x="16" y="16" width="480" height="480" rx="108" fill="none" stroke="#ffffff" stroke-opacity="0.09" stroke-width="2.5"/>', "")
    .replace('<rect x="8" y="8" width="496" height="496" rx="116" fill="url(#glow)" pointer-events="none" id="sheen"/>', "")
    .replace('<g id="mark">', '<g id="mark" transform="translate(256 246) scale(0.76) translate(-256 -256)">')
)


def render(browser, svg: str, size: int) -> Image.Image:
    page = browser.new_page(viewport={"width": size, "height": size}, device_scale_factor=1)
    page.set_content(
        f'<!doctype html><html><body style="margin:0;padding:0;overflow:hidden;background:transparent">'
        f'<div id="s" style="width:{size}px;height:{size}px">'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 512 512" style="display:block">'
        + svg.split(">", 1)[1].rsplit("</svg>", 1)[0]
        + "</svg></div></body></html>"
    )
    raw = page.locator("#s").screenshot(omit_background=True)
    page.close()
    return Image.open(BytesIO(raw)).convert("RGBA")


def main():
    PUBLIC.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        master = render(browser, SVG, 1024)
        maskable_master = render(browser, MASKABLE, 1024)
        fg_master = render(browser, FOREGROUND, 1024)
        browser.close()

    def save_lanczos(source: Image.Image, path: Path, size: int):
        source.resize((size, size), Image.Resampling.LANCZOS).save(path, optimize=True)

    save_lanczos(master, PUBLIC / "wood.png", 512)
    save_lanczos(master, PUBLIC / "wood-192.png", 192)
    save_lanczos(master, PUBLIC / "wood-512.png", 512)
    save_lanczos(maskable_master, PUBLIC / "wood-maskable-192.png", 192)
    save_lanczos(maskable_master, PUBLIC / "wood-maskable-512.png", 512)
    save_lanczos(maskable_master, PUBLIC / "apple-touch-icon.png", 180)

    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(ROOT / "art/wood.ico", format="ICO", sizes=sizes)
    for target in (PUBLIC / "wood.ico", ROOT / "desktop/wood.ico"):
        target.write_bytes((ROOT / "art/wood.ico").read_bytes())

    # Android adaptive icon foreground and round preview sources.
    android_src = ROOT / "android/icon-src"
    android_src.mkdir(parents=True, exist_ok=True)
    save_lanczos(fg_master, android_src / "ic_launcher_foreground.png", 432)
    save_lanczos(maskable_master, android_src / "ic_launcher_legacy.png", 432)
    print("Rendered WOOD logo PNGs, adaptive icon assets and art/wood.ico")


if __name__ == "__main__":
    main()
