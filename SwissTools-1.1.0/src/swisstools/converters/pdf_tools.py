"""Outils PDF avancés : fusion, découpage / extraction de pages, compression et rotation (100% hors-ligne)."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Optional

import pymupdf as fitz
from PIL import Image

from .base import (
    CancelCheck,
    ConversionOptions,
    ConversionResult,
    ProgressCallback,
    check_cancelled,
    notify,
)


def parse_page_ranges(spec: str, max_pages: int) -> list[int]:
    """Convertit une saisie utilisateur (ex. '1-3, 5, 8-10') en indices 0-based uniques ordonnés."""
    cleaned = spec.strip()
    if not cleaned:
        raise ValueError("Veuillez saisir au moins une page ou une plage (ex. : 1-3, 5).")

    indices: list[int] = []
    seen: set[int] = set()

    for token in re.split(r"[,;\s]+", cleaned):
        if not token:
            continue
        if "-" in token:
            parts = token.split("-", 1)
            if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
                raise ValueError(f"Plage de pages invalide : '{token}' (exemple valide : 1-3).")
            start, end = int(parts[0]), int(parts[1])
            if start < 1 or end < 1 or start > max_pages or end > max_pages:
                raise ValueError(f"La plage '{token}' dépasse le nombre de pages du document ({max_pages}).")
            step = 1 if end >= start else -1
            for p in range(start, end + step, step):
                idx = p - 1
                if idx not in seen:
                    seen.add(idx)
                    indices.append(idx)
        else:
            if not token.isdigit():
                raise ValueError(f"Numéro de page invalide : '{token}'.")
            p = int(token)
            if p < 1 or p > max_pages:
                raise ValueError(f"La page {p} n'existe pas (le PDF contient {max_pages} page(s)).")
            idx = p - 1
            if idx not in seen:
                seen.add(idx)
                indices.append(idx)

    if not indices:
        raise ValueError("Aucune page valide sélectionnée.")
    return indices


def merge_pdfs(
    input_paths: list[Path],
    output_path: Path,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    """Fusionne plusieurs fichiers PDF en un seul document."""
    if len(input_paths) < 2:
        raise ValueError("Sélectionnez au moins 2 fichiers PDF à fusionner.")

    merged = fitz.open()
    total = len(input_paths)
    total_pages = 0
    try:
        for idx, path in enumerate(input_paths, start=1):
            check_cancelled(cancel_check)
            notify(progress_cb, int((idx / (total + 1)) * 90), f"Ajout de {path.name} ({idx}/{total})...")
            src = fitz.open(str(path))
            try:
                total_pages += len(src)
                merged.insert_pdf(src)
            finally:
                src.close()

        output_path.parent.mkdir(parents=True, exist_ok=True)
        notify(progress_cb, 94, "Enregistrement du PDF fusionné...")
        merged.save(str(output_path), garbage=4, deflate=True)
    finally:
        merged.close()

    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_paths[0],
        target_format="pdf",
        output_paths=[output_path],
        message=f"{total} PDF fusionnés ({total_pages} pages) dans {output_path.name}",
    )


def split_pdf(
    input_path: Path,
    output_dir: Path,
    *,
    mode: str = "all",  # "all" (1 PDF/page) ou "extract" (1 PDF avec les pages choisies)
    page_ranges: str = "",
    output_file: Optional[Path] = None,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    """Découpe un PDF page par page ou extrait une sélection de pages."""
    doc = fitz.open(str(input_path))
    output_paths: list[Path] = []
    try:
        total_pages = len(doc)
        if total_pages == 0:
            raise ValueError("Le fichier PDF ne contient aucune page.")

        if mode == "extract":
            indices = parse_page_ranges(page_ranges, total_pages)
            out_path = output_file or (output_dir / f"{input_path.stem}_extrait.pdf")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            notify(progress_cb, 35, f"Extraction de {len(indices)} page(s)...")
            out_doc = fitz.open()
            try:
                for idx in indices:
                    check_cancelled(cancel_check)
                    out_doc.insert_pdf(doc, from_page=idx, to_page=idx)
                out_doc.save(str(out_path), garbage=4, deflate=True)
            finally:
                out_doc.close()
            output_paths.append(out_path)
            msg = f"{len(indices)} page(s) extraite(s) dans {out_path.name}"
        else:
            output_dir.mkdir(parents=True, exist_ok=True)
            for idx in range(total_pages):
                check_cancelled(cancel_check)
                notify(progress_cb, int(((idx + 1) / total_pages) * 95), f"Découpage page {idx + 1}/{total_pages}...")
                page_doc = fitz.open()
                try:
                    page_doc.insert_pdf(doc, from_page=idx, to_page=idx)
                    out_path = output_dir / f"{input_path.stem}_page_{idx + 1:03d}.pdf"
                    page_doc.save(str(out_path), garbage=4, deflate=True)
                    output_paths.append(out_path)
                finally:
                    page_doc.close()
            msg = f"{len(output_paths)} fichiers PDF créés dans {output_dir.name}/"
    finally:
        doc.close()

    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format="pdf",
        output_paths=output_paths,
        message=msg,
    )


def rotate_pdf(
    input_path: Path,
    output_path: Path,
    angle: int = 90,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    """Pivote toutes les pages d'un PDF de 90°, 180° ou 270°."""
    doc = fitz.open(str(input_path))
    try:
        total = max(len(doc), 1)
        for idx, page in enumerate(doc, start=1):
            check_cancelled(cancel_check)
            page.set_rotation((page.rotation + angle) % 360)
            notify(progress_cb, int((idx / total) * 90), f"Rotation page {idx}/{total}...")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(output_path), garbage=3, deflate=True)
    finally:
        doc.close()

    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format="pdf",
        output_paths=[output_path],
        message=f"PDF pivoté de {angle}° : {output_path.name}",
    )


def compress_pdf(
    input_path: Path,
    output_path: Path,
    *,
    level: str = "medium",  # "light", "medium", "strong"
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    """Compresse un PDF en optimisant les flux et en ré-échantillonnant les images embarquées."""
    presets = {
        "light": (200, 82),
        "medium": (140, 62),
        "strong": (96, 42),
    }
    max_dpi, jpeg_quality = presets.get(level, presets["medium"])

    orig_size = input_path.stat().st_size
    doc = fitz.open(str(input_path))
    try:
        if level != "light":
            total_pages = max(len(doc), 1)
            processed_xrefs: set[int] = set()
            for p_idx, page in enumerate(doc, start=1):
                check_cancelled(cancel_check)
                notify(progress_cb, int((p_idx / total_pages) * 80), f"Optimisation images page {p_idx}/{total_pages}...")
                for img_info in page.get_images(full=True):
                    xref = img_info[0]
                    if xref in processed_xrefs:
                        continue
                    processed_xrefs.add(xref)
                    try:
                        base_img = doc.extract_image(xref)
                        if not base_img or "image" not in base_img:
                            continue
                        raw_bytes = base_img["image"]
                        pil_img = Image.open(io.BytesIO(raw_bytes))
                        # Conserver les images avec transparence en évitant d'écraser le canal alpha
                        if pil_img.mode in ("RGBA", "LA"):
                            continue
                        if pil_img.mode != "RGB":
                            pil_img = pil_img.convert("RGB")
                        # Limiter la dimension maximale selon le niveau choisi
                        max_px = int(max_dpi * 11.7)  # ~A4 hauteur en pouces * DPI cible
                        if max(pil_img.size) > max_px:
                            pil_img.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
                        buf = io.BytesIO()
                        pil_img.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
                        new_bytes = buf.getvalue()
                        if len(new_bytes) < len(raw_bytes):
                            page.replace_image(xref, stream=new_bytes)
                    except Exception:
                        continue
        else:
            notify(progress_cb, 50, "Nettoyage et compression sans perte des flux PDF...")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        notify(progress_cb, 90, "Écriture du PDF compressé...")
        doc.save(
            str(output_path),
            garbage=4,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
            clean=True,
        )
    finally:
        doc.close()

    new_size = output_path.stat().st_size
    if orig_size > 0:
        ratio = (1.0 - new_size / orig_size) * 100.0
        gain = f"-{ratio:.1f} %" if ratio > 0 else f"+{abs(ratio):.1f} %"
    else:
        gain = "optimisé"

    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format="pdf",
        output_paths=[output_path],
        message=f"Compressé ({gain}) : {output_path.name}",
    )
