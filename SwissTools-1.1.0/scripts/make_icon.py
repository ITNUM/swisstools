"""Génère les icônes Windows (.ico) et le badge PNG haute définition à partir de assets/logo_source.png."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def create_logo_badge(source_png: Path, size: int = 512, padding_ratio: float = 0.08) -> Image.Image:
    """Place le logo transparent centré dans un médaillon carré arrondi lumineux très lisible sur tous les thèmes."""
    raw = Image.open(source_png).convert("RGBA")
    bbox = raw.getbbox()
    if bbox:
        raw = raw.crop(bbox)

    # Fond carré arrondi perle clair (met en valeur les contours noirs, le rouge suisse et le bleu/blanc/rouge)
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    for y in range(size):
        t = y / max(size - 1, 1)
        r = int(252 + (236 - 252) * t)
        g = int(253 + (240 - 253) * t)
        b = int(255 + (246 - 255) * t)
        gdraw.line([(0, y), (size, y)], fill=(r, g, b, 255))

    margin = max(2, int(size * 0.035))
    radius = max(6, int(size * 0.22))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [(margin, margin), (size - margin - 1, size - margin - 1)],
        radius=radius,
        fill=255,
    )

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(grad, (0, 0), mask)

    # Liseré subtil rouge suisse / ardoise
    border_w = max(2, int(size * 0.018))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        [(margin + 1, margin + 1), (size - margin - 2, size - margin - 2)],
        radius=radius,
        outline=(220, 38, 38, 210),
        width=border_w,
    )

    # Redimensionnement proportionnel haute qualité du logo centré
    inner = int(size * (1.0 - 2 * padding_ratio - 0.06))
    scale = min(inner / raw.width, inner / raw.height)
    new_w = max(1, int(round(raw.width * scale)))
    new_h = max(1, int(round(raw.height * scale)))
    resized = raw.resize((new_w, new_h), Image.Resampling.LANCZOS)

    offset_x = (size - new_w) // 2
    offset_y = (size - new_h) // 2
    canvas.alpha_composite(resized, (offset_x, offset_y))
    return canvas


def generate_icon(assets_dir: Path) -> None:
    assets_dir.mkdir(parents=True, exist_ok=True)
    source_png = assets_dir / "logo_source.png"
    if not source_png.exists():
        raise FileNotFoundError(f"Logo source introuvable : {source_png}")

    badge_512 = create_logo_badge(source_png, size=512, padding_ratio=0.07)
    badge_path = assets_dir / "logo_badge.png"
    badge_512.save(badge_path, format="PNG", optimize=True)

    # Générer chaque taille d'icône Windows avec LANCZOS pour une netteté maximale
    ico_path = assets_dir / "icon.ico"
    badge_256 = badge_512.resize((256, 256), Image.Resampling.LANCZOS)
    badge_256.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Badge généré : {badge_path}")
    print(f"Icône générée : {ico_path}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    generate_icon(root / "assets")
