"""Génère des petites icônes UI PNG blanches nettes (flèches haut/bas pour QSpinBox et QComboBox)."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def _draw_chevron(out_path: Path, direction: str, size: int = 32, color=(255, 255, 255, 255)) -> None:
    """Dessine un chevron anti-aliasé haute résolution puis le réduit proprement pour un rendu net."""
    scale = 4
    canvas_size = size * scale
    img = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    w = int(canvas_size * 0.24)
    cy = canvas_size // 2
    cx = canvas_size // 2
    dx = int(canvas_size * 0.28)
    dy = int(canvas_size * 0.16)

    if direction == "up":
        pts = [(cx - dx, cy + dy), (cx, cy - dy), (cx + dx, cy + dy)]
    else:
        pts = [(cx - dx, cy - dy), (cx, cy + dy), (cx + dx, cy - dy)]

    draw.line(pts, fill=color, width=max(4, w // 2), joint="curve")
    # Arrondir proprement les extrémités
    r = max(2, w // 4)
    for x, y in (pts[0], pts[2]):
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color)

    final = img.resize((size, size), Image.Resampling.LANCZOS)
    final.save(out_path, format="PNG", optimize=True)


def generate_ui_icons(assets_dir: Path) -> None:
    assets_dir.mkdir(parents=True, exist_ok=True)
    _draw_chevron(assets_dir / "arrow_up.png", "up", size=24, color=(255, 255, 255, 255))
    _draw_chevron(assets_dir / "arrow_down.png", "down", size=24, color=(255, 255, 255, 255))
    print(f"Flèches blanches générées dans : {assets_dir}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    generate_ui_icons(root / "assets")
