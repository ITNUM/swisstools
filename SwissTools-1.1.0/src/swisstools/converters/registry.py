"""Routeur principal sélectionnant le moteur de conversion adapté à chaque couple source -> cible."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..formats import canonical_ext, get_format_info
from .archive_converter import (
    ArchivePasswordRequired,
    ArchiveWrongPassword,
    convert_archive,
)
from .base import (
    CancelCheck,
    ConversionCancelled,
    ConversionOptions,
    ConversionResult,
    ProgressCallback,
)
from .data_converter import convert_data
from .document_converter import convert_document
from .image_converter import convert_image
from .media_converter import convert_media


def convert_file(
    input_path: Path,
    target_format: str,
    options: Optional[ConversionOptions] = None,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    """Convertit un fichier vers le format cible demandé en choisissant le bon moteur."""
    opts = options or ConversionOptions()
    src_path = Path(input_path)
    target = target_format.strip().lower()

    if not src_path.exists():
        return ConversionResult(
            success=False,
            input_path=src_path,
            target_format=target,
            error=f"Fichier introuvable : {src_path}",
        )

    info = get_format_info(src_path)
    if not info:
        return ConversionResult(
            success=False,
            input_path=src_path,
            target_format=target,
            error=f"Format source non pris en charge : {src_path.suffix}",
        )

    src_canon = canonical_ext(info.ext)
    try:
        if info.category == "archive":
            return convert_archive(src_path, target, opts, progress_cb, cancel_check)

        t_canon = canonical_ext(target)
        # Cas particulier : GIF animé vers vidéo (MP4 / WebM) -> FFmpeg
        if src_canon == "gif" and t_canon in {"mp4", "webm"}:
            return convert_media(src_path, t_canon, opts, progress_cb, cancel_check)

        if info.category == "image":
            return convert_image(src_path, t_canon, opts, progress_cb, cancel_check)
        if info.category == "document":
            return convert_document(src_path, t_canon, opts, progress_cb, cancel_check)
        if info.category == "data":
            return convert_data(src_path, t_canon, opts, progress_cb, cancel_check)
        if info.category in {"audio", "video"}:
            return convert_media(src_path, t_canon, opts, progress_cb, cancel_check)

        return ConversionResult(
            success=False,
            input_path=src_path,
            target_format=target,
            error=f"Aucun moteur disponible pour {src_canon} -> {target}",
        )
    except ArchivePasswordRequired as exc:
        return ConversionResult(
            success=False,
            input_path=src_path,
            target_format=target,
            error=str(exc),
            needs_password=True,
        )
    except ArchiveWrongPassword as exc:
        return ConversionResult(
            success=False,
            input_path=src_path,
            target_format=target,
            error=str(exc),
            wrong_password=True,
        )
    except ConversionCancelled as exc:
        return ConversionResult(
            success=False,
            input_path=src_path,
            target_format=target,
            error=str(exc),
        )
    except Exception as exc:
        return ConversionResult(
            success=False,
            input_path=src_path,
            target_format=target,
            error=str(exc),
        )
