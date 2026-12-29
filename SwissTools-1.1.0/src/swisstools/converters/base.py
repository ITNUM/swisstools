"""Types de base et utilitaires communs pour tous les convertisseurs."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from ..formats import get_base_stem

ProgressCallback = Callable[[int, str], None]
CancelCheck = Callable[[], bool]


class ConversionCancelled(Exception):
    """Levée lorsque l'utilisateur annule la conversion en cours."""


@dataclass
class ConversionOptions:
    output_dir: Optional[Path] = None
    image_quality: int = 90
    image_max_size: int = 0        # 0 = original, sinon bord max en pixels (ex. 1920, 1280, 800)
    image_scale_percent: int = 100 # 100 = original, sinon pourcentage (ex. 75, 50)
    image_grayscale: bool = False
    pdf_dpi: int = 200
    overwrite: bool = False
    audio_bitrate: str = "192k"
    gif_fps: int = 12
    gif_width: int = 640
    archive_password: Optional[str] = None


@dataclass
class ConversionResult:
    success: bool
    input_path: Path
    target_format: str
    output_paths: list[Path] = field(default_factory=list)
    message: str = ""
    error: Optional[str] = None
    needs_password: bool = False
    wrong_password: bool = False


def resolve_output_path(
    input_path: Path,
    target_ext: str,
    options: ConversionOptions,
    suffix: str = "",
) -> Path:
    """Calcule un chemin de sortie propre sans écraser un fichier existant (sauf option overwrite)."""
    out_dir = options.output_dir if options.output_dir else input_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_ext = target_ext.lstrip(".").lower()
    base_stem = f"{get_base_stem(input_path)}{suffix}"
    candidate = out_dir / f"{base_stem}.{clean_ext}"

    if options.overwrite or not candidate.exists():
        return candidate

    counter = 1
    while True:
        candidate = out_dir / f"{base_stem}_{counter}.{clean_ext}"
        if not candidate.exists():
            return candidate
        counter += 1


def resolve_output_subfolder(
    input_path: Path,
    target_ext: str,
    options: ConversionOptions,
) -> Path:
    """Crée un sous-dossier dédié lorsqu'une conversion génère plusieurs fichiers (ex. PDF multi-pages -> JPG ou extraction d'archive)."""
    parent_dir = options.output_dir if options.output_dir else input_path.parent
    parent_dir.mkdir(parents=True, exist_ok=True)
    stem = get_base_stem(input_path)
    base_name = f"{stem}_{target_ext.lower()}" if target_ext else stem
    candidate = parent_dir / base_name

    if options.overwrite or not candidate.exists():
        candidate.mkdir(parents=True, exist_ok=True)
        return candidate

    counter = 1
    while True:
        candidate = parent_dir / f"{base_name}_{counter}"
        if not candidate.exists():
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate
        counter += 1


def notify(callback: Optional[ProgressCallback], percent: int, message: str) -> None:
    if callback is not None:
        callback(max(0, min(100, int(percent))), message)


def check_cancelled(cancel_check: Optional[CancelCheck]) -> None:
    if cancel_check is not None and cancel_check():
        raise ConversionCancelled("Conversion annulée par l'utilisateur.")
