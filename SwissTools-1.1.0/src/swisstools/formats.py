"""Registre central des formats de fichiers et matrice de conversions supportées."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FormatInfo:
    ext: str
    label: str
    category: str  # "image", "document", "data", "audio", "video", "archive"
    category_label: str
    badge_color: str


FORMATS: dict[str, FormatInfo] = {
    # Images (incluant HEIC/HEIF iPhone et AVIF)
    "jpg": FormatInfo("jpg", "JPG (JPEG)", "image", "Image", "#f59e0b"),
    "jpeg": FormatInfo("jpeg", "JPEG", "image", "Image", "#f59e0b"),
    "png": FormatInfo("png", "PNG", "image", "Image", "#f59e0b"),
    "webp": FormatInfo("webp", "WebP", "image", "Image", "#f59e0b"),
    "heic": FormatInfo("heic", "HEIC (iPhone)", "image", "Image", "#d97706"),
    "heif": FormatInfo("heif", "HEIF", "image", "Image", "#d97706"),
    "avif": FormatInfo("avif", "AVIF", "image", "Image", "#d97706"),
    "bmp": FormatInfo("bmp", "BMP", "image", "Image", "#f59e0b"),
    "ico": FormatInfo("ico", "ICO (Icône)", "image", "Image", "#f59e0b"),
    "tiff": FormatInfo("tiff", "TIFF", "image", "Image", "#f59e0b"),
    "tif": FormatInfo("tif", "TIFF", "image", "Image", "#f59e0b"),
    "gif": FormatInfo("gif", "GIF", "image", "Image / Anim.", "#f59e0b"),
    # Documents
    "pdf": FormatInfo("pdf", "PDF", "document", "Document", "#ef4444"),
    "docx": FormatInfo("docx", "Word (.docx)", "document", "Document", "#3b82f6"),
    "txt": FormatInfo("txt", "Texte (.txt)", "document", "Document", "#64748b"),
    "md": FormatInfo("md", "Markdown (.md)", "document", "Document", "#8b5cf6"),
    "html": FormatInfo("html", "HTML (.html)", "document", "Document", "#f97316"),
    "htm": FormatInfo("htm", "HTML (.htm)", "document", "Document", "#f97316"),
    # Données / Tableurs
    "csv": FormatInfo("csv", "CSV", "data", "Données", "#10b981"),
    "xlsx": FormatInfo("xlsx", "Excel (.xlsx)", "data", "Tableur", "#10b981"),
    "json": FormatInfo("json", "JSON", "data", "Données", "#06b6d4"),
    # Audio
    "mp3": FormatInfo("mp3", "MP3", "audio", "Audio", "#ec4899"),
    "wav": FormatInfo("wav", "WAV", "audio", "Audio", "#ec4899"),
    "ogg": FormatInfo("ogg", "OGG", "audio", "Audio", "#ec4899"),
    "flac": FormatInfo("flac", "FLAC", "audio", "Audio", "#ec4899"),
    "m4a": FormatInfo("m4a", "M4A", "audio", "Audio", "#ec4899"),
    "aac": FormatInfo("aac", "AAC", "audio", "Audio", "#ec4899"),
    "wma": FormatInfo("wma", "WMA", "audio", "Audio", "#ec4899"),
    "opus": FormatInfo("opus", "OPUS", "audio", "Audio", "#ec4899"),
    # Vidéo
    "mp4": FormatInfo("mp4", "MP4", "video", "Vidéo", "#6366f1"),
    "mkv": FormatInfo("mkv", "MKV", "video", "Vidéo", "#6366f1"),
    "webm": FormatInfo("webm", "WebM", "video", "Vidéo", "#6366f1"),
    "avi": FormatInfo("avi", "AVI", "video", "Vidéo", "#6366f1"),
    "mov": FormatInfo("mov", "MOV", "video", "Vidéo", "#6366f1"),
    "wmv": FormatInfo("wmv", "WMV", "video", "Vidéo", "#6366f1"),
    "flv": FormatInfo("flv", "FLV", "video", "Vidéo", "#6366f1"),
    # Archives
    "zip": FormatInfo("zip", "ZIP (.zip)", "archive", "Archive", "#14b8a6"),
    "7z": FormatInfo("7z", "7-Zip (.7z)", "archive", "Archive", "#0d9488"),
}

# Actions virtuelles affichées dans les menus déroulants
TARGET_LABELS: dict[str, str] = {
    "extract": "Extraire (dossier)",
}

IMAGE_TARGETS = ["jpg", "png", "webp", "heic", "avif", "bmp", "ico", "tiff", "gif", "pdf"]
PDF_TARGETS = ["jpg", "png", "webp", "avif", "tiff", "bmp", "docx", "txt", "md", "html"]
DOCX_TARGETS = ["pdf", "txt", "md", "html"]
TEXT_TARGETS = ["pdf", "docx", "html", "md", "txt"]
DATA_TARGETS = ["xlsx", "csv", "json", "html", "pdf", "txt"]
AUDIO_TARGETS = ["mp3", "wav", "ogg", "flac", "m4a", "aac"]
VIDEO_TARGETS = ["mp4", "mkv", "webm", "avi", "mov", "gif", "mp3", "wav", "ogg", "flac", "m4a", "aac"]
ARCHIVE_TARGETS = ["extract", "zip", "7z"]


def normalize_ext(path_or_ext: str | Path) -> str:
    """Retourne l'extension normalisée en minuscules sans point."""
    if isinstance(path_or_ext, Path):
        return path_or_ext.suffix.lstrip(".").lower()

    s = str(path_or_ext).strip().lower()
    if s.startswith(".") and "/" not in s and "\\" not in s and s.count(".") == 1:
        return s.lstrip(".")
    if "." in s:
        return Path(s).suffix.lstrip(".").lower()
    return s


def get_base_stem(path: Path) -> str:
    """Retourne le nom du fichier sans extension."""
    return path.stem


def canonical_ext(ext: str) -> str:
    """Regroupe les alias d'extensions (jpeg -> jpg, tif -> tiff, htm -> html, heif -> heic)."""
    e = normalize_ext(ext)
    aliases = {
        "jpeg": "jpg",
        "tif": "tiff",
        "htm": "html",
        "heif": "heic",
    }
    return aliases.get(e, e)


def get_format_info(path_or_ext: str | Path) -> FormatInfo | None:
    ext = normalize_ext(path_or_ext)
    return FORMATS.get(ext)


def get_target_label(target_key: str) -> str:
    if target_key in TARGET_LABELS:
        return TARGET_LABELS[target_key]
    info = FORMATS.get(target_key)
    return info.label if info else target_key.upper()


def is_supported_input(path: str | Path) -> bool:
    return normalize_ext(path) in FORMATS


def get_target_formats(path_or_ext: str | Path) -> list[str]:
    """Retourne la liste ordonnée des formats cibles possibles pour un fichier source."""
    ext = normalize_ext(path_or_ext)
    canon = canonical_ext(ext)
    info = FORMATS.get(ext)
    if not info:
        return []

    if canon == "pdf":
        targets = list(PDF_TARGETS)
    elif canon == "docx":
        targets = list(DOCX_TARGETS)
    elif canon in {"txt", "md", "html"}:
        targets = list(TEXT_TARGETS)
    elif canon == "gif":
        targets = list(IMAGE_TARGETS) + ["mp4", "webm"]
    elif info.category == "image":
        targets = list(IMAGE_TARGETS)
    elif info.category == "data":
        targets = list(DATA_TARGETS)
    elif info.category == "audio":
        targets = list(AUDIO_TARGETS)
    elif info.category == "video":
        targets = list(VIDEO_TARGETS)
    elif info.category == "archive":
        targets = list(ARCHIVE_TARGETS)
    else:
        targets = []

    if info.category not in {"audio", "video"}:
        targets = [t for t in targets if t == "extract" or canonical_ext(t) != canon]
    return targets


def get_default_target(path_or_ext: str | Path) -> str:
    """Retourne le format cible par défaut le plus pertinent pour une source donnée."""
    canon = canonical_ext(normalize_ext(path_or_ext))
    defaults = {
        "pdf": "jpg",
        "docx": "pdf",
        "txt": "pdf",
        "md": "pdf",
        "html": "pdf",
        "jpg": "png",
        "png": "jpg",
        "webp": "png",
        "heic": "jpg",
        "avif": "jpg",
        "bmp": "png",
        "ico": "png",
        "tiff": "jpg",
        "gif": "mp4",
        "csv": "xlsx",
        "xlsx": "csv",
        "json": "xlsx",
        "mp4": "mp3",
        "mkv": "mp4",
        "webm": "mp4",
        "avi": "mp4",
        "mov": "mp4",
        "wmv": "mp4",
        "flv": "mp4",
        "wav": "mp3",
        "mp3": "wav",
        "ogg": "mp3",
        "flac": "mp3",
        "m4a": "mp3",
        "aac": "mp3",
        "wma": "mp3",
        "opus": "mp3",
        "zip": "extract",
        "7z": "extract",
    }
    targets = get_target_formats(path_or_ext)
    if canon in defaults and defaults[canon] in targets:
        return defaults[canon]
    return targets[0] if targets else ""


def get_supported_filter_string() -> str:
    """Filtre pour QFileDialog listant tous les formats supportés."""
    all_exts = " ".join(f"*.{e}" for e in sorted(FORMATS.keys()))
    img_exts = " ".join(f"*.{e}" for e, f in FORMATS.items() if f.category == "image")
    doc_exts = " ".join(f"*.{e}" for e, f in FORMATS.items() if f.category == "document")
    data_exts = " ".join(f"*.{e}" for e, f in FORMATS.items() if f.category == "data")
    audio_exts = " ".join(f"*.{e}" for e, f in FORMATS.items() if f.category == "audio")
    video_exts = " ".join(f"*.{e}" for e, f in FORMATS.items() if f.category == "video")
    archive_exts = " ".join(f"*.{e}" for e, f in FORMATS.items() if f.category == "archive")
    return ";;".join([
        f"Tous les fichiers supportés ({all_exts})",
        f"Documents ({doc_exts})",
        f"Images ({img_exts})",
        f"Archives ({archive_exts})",
        f"Tableurs et données ({data_exts})",
        f"Audio ({audio_exts})",
        f"Vidéo ({video_exts})",
        "Tous les fichiers (*.*)",
    ])
