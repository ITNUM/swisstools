"""Génère toutes les icônes et bannières PNG exigées par le Microsoft Store (MSIX) à partir du logo officiel."""

from __future__ import annotations

import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# Autoriser l'import direct de make_icon depuis scripts/
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from make_icon import create_logo_badge


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    root = Path(__file__).resolve().parents[1]
    comfortaa_bold = root / "assets" / "fonts" / "Comfortaa-Bold.ttf"
    comfortaa_reg = root / "assets" / "fonts" / "Comfortaa-Regular.ttf"
    candidates = (
        [str(comfortaa_bold), "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else [str(comfortaa_reg), "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _make_square_logo(source_png: Path, size: int, out_path: Path) -> None:
    badge = create_logo_badge(source_png, size=max(size * 2, 128), padding_ratio=0.07)
    final = badge.resize((size, size), Image.Resampling.LANCZOS)
    final.save(out_path, format="PNG", optimize=True)


def _make_wide_banner(
    source_png: Path,
    width: int,
    height: int,
    out_path: Path,
    subtitle: str = "Convertisseur portable",
) -> None:
    img = Image.new("RGBA", (width, height), (15, 23, 42, 255))
    draw = ImageDraw.Draw(img)

    # Fond sombre dégradé cohérent avec l'interface
    for y in range(height):
        t = y / max(height - 1, 1)
        r = int(15 + (28 - 15) * t)
        g = int(23 + (36 - 23) * t)
        b = int(42 + (56 - 42) * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b, 255))

    # Liseré tricolore discret en bas de la bannière (clin d'oeil à la lame du logo)
    bar_h = max(3, height // 45)
    third = width // 3
    draw.rectangle([(0, height - bar_h), (third, height)], fill=(37, 99, 235, 230))
    draw.rectangle([(third, height - bar_h), (2 * third, height)], fill=(248, 250, 252, 220))
    draw.rectangle([(2 * third, height - bar_h), (width, height)], fill=(220, 38, 38, 235))

    badge_size = int(height * 0.56)
    badge = create_logo_badge(source_png, size=badge_size * 2, padding_ratio=0.07).resize(
        (badge_size, badge_size), Image.Resampling.LANCZOS
    )
    badge_x = int(width * 0.08)
    badge_y = (height - badge_size) // 2
    img.alpha_composite(badge, (badge_x, badge_y))

    text_x = badge_x + badge_size + int(width * 0.045)
    max_text_w = width - text_x - int(width * 0.06)

    # Ajuster automatiquement la taille de police pour qu'aucun texte ne soit jamais tronqué
    title_px = max(14, int(height * 0.21))
    title_font = _load_font(title_px, bold=True)
    while title_px > 12 and draw.textlength("SwissTools", font=title_font) > max_text_w:
        title_px -= 1
        title_font = _load_font(title_px, bold=True)

    sub_px = max(10, int(height * 0.085))
    sub_font = _load_font(sub_px, bold=False)
    while sub_px > 9 and draw.textlength(subtitle, font=sub_font) > max_text_w:
        sub_px -= 1
        sub_font = _load_font(sub_px, bold=False)

    title_bbox = draw.textbbox((0, 0), "SwissTools", font=title_font)
    sub_bbox = draw.textbbox((0, 0), subtitle, font=sub_font)
    title_h = title_bbox[3] - title_bbox[1]
    sub_h = sub_bbox[3] - sub_bbox[1]
    gap = max(10, int(height * 0.06))
    total_h = title_h + gap + sub_h
    top_y = (height - total_h) // 2
    title_y = top_y - title_bbox[1]
    sub_y = top_y + title_h + gap - sub_bbox[1]

    draw.text((text_x, title_y), "SwissTools", fill=(248, 250, 252, 255), font=title_font)
    draw.text((text_x, sub_y), subtitle, fill=(148, 163, 184, 255), font=sub_font)

    img.save(out_path, format="PNG", optimize=True)


def generate_all_msix_assets(source_png: Path, assets_dir: Path) -> None:
    if not source_png.exists():
        raise FileNotFoundError(f"Logo source introuvable : {source_png}")

    assets_dir.mkdir(parents=True, exist_ok=True)

    square_specs = {
        "StoreLogo.png": 50,
        "StoreLogo.scale-200.png": 100,
        "Square44x44Logo.png": 44,
        "Square44x44Logo.scale-200.png": 88,
        "Square44x44Logo.targetsize-24_altform-unplated.png": 24,
        "Square44x44Logo.targetsize-48_altform-unplated.png": 48,
        "Square44x44Logo.targetsize-256_altform-unplated.png": 256,
        "Square150x150Logo.png": 150,
        "Square150x150Logo.scale-200.png": 300,
        "Square310x310Logo.png": 310,
        "StoreListingLogo_300x300.png": 300,
    }

    for filename, px in square_specs.items():
        _make_square_logo(source_png, px, assets_dir / filename)

    _make_wide_banner(source_png, 310, 150, assets_dir / "Wide310x150Logo.png")
    _make_wide_banner(source_png, 620, 300, assets_dir / "Wide310x150Logo.scale-200.png")
    _make_wide_banner(
        source_png, 620, 300, assets_dir / "SplashScreen.png",
        subtitle="PDF · Word · Images · Excel · Audio & Vidéo",
    )
    _make_wide_banner(
        source_png, 1240, 600, assets_dir / "SplashScreen.scale-200.png",
        subtitle="PDF · Word · Images · Excel · Audio & Vidéo",
    )

    print(f"{len(square_specs) + 4} visuels MSIX harmonisés générés dans : {assets_dir}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    generate_all_msix_assets(root / "assets" / "logo_source.png", root / "msix" / "Assets")
