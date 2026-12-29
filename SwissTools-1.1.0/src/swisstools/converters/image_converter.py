"""Convertisseur d'images avancé (JPG, PNG, WebP, HEIC/HEIF iPhone, AVIF, BMP, ICO, TIFF, GIF, PDF)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps

# Activer les plugins HEIC/HEIF (pillow-heif) et AVIF (Pillow 11+)
try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except Exception:
    pass

try:
    from PIL import AvifImagePlugin  # noqa: F401
except Exception:
    pass

from ..formats import canonical_ext
from .base import (
    CancelCheck,
    ConversionOptions,
    ConversionResult,
    ProgressCallback,
    check_cancelled,
    notify,
    resolve_output_path,
)


def _flatten_alpha(img: Image.Image, bg_color: tuple[int, int, int] = (255, 255, 255)) -> Image.Image:
    """Convertit une image avec transparence en RGB sur fond uni."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, bg_color)
        background.paste(rgba, mask=rgba.split()[3])
        return background
    if img.mode != "RGB":
        return img.convert("RGB")
    return img


def _apply_image_transforms(img: Image.Image, options: ConversionOptions) -> Image.Image:
    """Applique redimensionnement (pourcentage ou bord max) et conversion noir & blanc."""
    w, h = img.size

    if 0 < options.image_scale_percent < 100:
        factor = options.image_scale_percent / 100.0
        new_w = max(1, int(round(w * factor)))
        new_h = max(1, int(round(h * factor)))
        img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        w, h = img.size

    if options.image_max_size > 0 and max(w, h) > options.image_max_size:
        scale = options.image_max_size / float(max(w, h))
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    if options.image_grayscale:
        if "A" in img.mode or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            alpha = rgba.split()[3]
            gray = rgba.convert("L")
            img = Image.merge("LA", (gray, alpha))
        else:
            img = img.convert("L")

    return img


def convert_image(
    input_path: Path,
    target_format: str,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    target = canonical_ext(target_format)
    out_path = resolve_output_path(input_path, target, options)

    check_cancelled(cancel_check)
    notify(progress_cb, 15, f"Chargement de {input_path.name}...")

    with Image.open(input_path) as raw_img:
        img = ImageOps.exif_transpose(raw_img)
        img = _apply_image_transforms(img, options)
        check_cancelled(cancel_check)
        notify(progress_cb, 50, f"Conversion vers {target.upper()}...")

        if target == "jpg":
            rgb = img if img.mode == "L" else _flatten_alpha(img)
            rgb.save(out_path, format="JPEG", quality=options.image_quality, optimize=True)
        elif target == "png":
            if img.mode == "CMYK":
                img = img.convert("RGB")
            img.save(out_path, format="PNG", optimize=True)
        elif target == "webp":
            if img.mode == "CMYK":
                img = img.convert("RGB")
            elif img.mode == "LA":
                img = img.convert("RGBA")
            elif img.mode == "L":
                img = img.convert("RGB")
            img.save(out_path, format="WEBP", quality=options.image_quality, method=4)
        elif target == "heic":
            if img.mode in ("RGBA", "LA"):
                save_img = img.convert("RGBA")
            elif img.mode != "RGB":
                save_img = img.convert("RGB")
            else:
                save_img = img
            save_img.save(out_path, format="HEIF", quality=options.image_quality)
        elif target == "avif":
            if img.mode in ("RGBA", "LA"):
                save_img = img.convert("RGBA")
            elif img.mode != "RGB":
                save_img = img.convert("RGB")
            else:
                save_img = img
            save_img.save(out_path, format="AVIF", quality=options.image_quality)
        elif target == "bmp":
            rgb = img if img.mode == "L" else _flatten_alpha(img)
            rgb.save(out_path, format="BMP")
        elif target == "tiff":
            if img.mode not in ("RGB", "RGBA", "L"):
                img = img.convert("RGB")
            img.save(out_path, format="TIFF", compression="tiff_deflate")
        elif target == "gif":
            rgba = img.convert("RGBA")
            pal = rgba.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
            pal.save(out_path, format="GIF", optimize=True)
        elif target == "ico":
            rgba = img.convert("RGBA")
            side = max(rgba.size)
            canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            offset = ((side - rgba.width) // 2, (side - rgba.height) // 2)
            canvas.paste(rgba, offset)
            sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
            canvas.save(out_path, format="ICO", sizes=sizes)
        elif target == "pdf":
            rgb = _flatten_alpha(img)
            rgb.save(out_path, format="PDF", resolution=float(options.pdf_dpi))
        else:
            raise ValueError(f"Format image cible non pris en charge : {target}")

    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format=target,
        output_paths=[out_path],
        message=f"Converti en {out_path.name}",
    )


def merge_images_to_pdf(
    input_paths: list[Path],
    output_path: Path,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    """Fusionne plusieurs images en un seul document PDF multi-pages."""
    if not input_paths:
        raise ValueError("Aucune image à fusionner.")

    rgb_images: list[Image.Image] = []
    total = len(input_paths)
    try:
        for idx, path in enumerate(input_paths, start=1):
            check_cancelled(cancel_check)
            notify(progress_cb, int((idx / (total + 1)) * 90), f"Lecture image {idx}/{total}...")
            with Image.open(path) as raw_img:
                img = ImageOps.exif_transpose(raw_img)
                img = _apply_image_transforms(img, options)
                rgb_images.append(_flatten_alpha(img).copy())

        output_path.parent.mkdir(parents=True, exist_ok=True)
        notify(progress_cb, 92, "Génération du PDF multi-pages...")
        first, rest = rgb_images[0], rgb_images[1:]
        first.save(
            output_path,
            format="PDF",
            save_all=True,
            append_images=rest,
            resolution=float(options.pdf_dpi),
        )
    finally:
        for im in rgb_images:
            im.close()

    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_paths[0],
        target_format="pdf",
        output_paths=[output_path],
        message=f"{total} images fusionnées dans {output_path.name}",
    )
