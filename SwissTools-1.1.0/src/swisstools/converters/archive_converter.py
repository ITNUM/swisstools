"""Convertisseur et gestionnaire d'archives 100% local (ZIP et 7Z, AES-256 + protections anti-attaques)."""

from __future__ import annotations

import stat
import tempfile
import zlib
from pathlib import Path
from typing import Optional

import py7zr
import py7zr.exceptions
import pyzipper

from ..formats import canonical_ext
from .base import (
    CancelCheck,
    ConversionOptions,
    ConversionResult,
    ProgressCallback,
    check_cancelled,
    notify,
    resolve_output_path,
    resolve_output_subfolder,
)

# Limites anti-bombe de décompression (Zip Bomb / 7z Bomb)
MAX_ARCHIVE_FILES = 20_000
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 4 * 1024 * 1024 * 1024  # 4 Go max au total
MAX_ARCHIVE_SINGLE_FILE_BYTES = 2 * 1024 * 1024 * 1024   # 2 Go max par fichier
MAX_ARCHIVE_COMPRESSION_RATIO = 150
RATIO_CHECK_MIN_BYTES = 50 * 1024 * 1024                 # Actif au-delà de 50 Mo décompressés
_CHUNK_SIZE = 65_536

# Noms de périphériques réservés par Windows (interdits même avec une extension, ex. CON.txt)
_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}


class ArchivePasswordRequired(Exception):
    """Levée lorsqu'une archive chiffrée nécessite un mot de passe."""


class ArchiveWrongPassword(Exception):
    """Levée lorsque le mot de passe fourni pour déchiffrer l'archive est incorrect."""


class ArchiveSecurityError(ValueError):
    """Levée lorsqu'une archive tente une action dangereuse (Zip Slip, Zip Bomb, symlink, nom réservé)."""


def is_archive_encrypted(archive_path: Path) -> bool:
    """Détecte rapidement si une archive ZIP ou 7Z est protégée par mot de passe (AES-256 / ZipCrypto)."""
    source = canonical_ext(archive_path)
    try:
        if source == "zip":
            with pyzipper.AESZipFile(archive_path, "r") as zf:
                return any(bool(info.flag_bits & 0x1) for info in zf.infolist())
        if source == "7z":
            try:
                with py7zr.SevenZipFile(archive_path, mode="r") as sz:
                    return bool(sz.needs_password())
            except py7zr.exceptions.PasswordRequired:
                return True
    except Exception:
        return False
    return False


def _safe_target_path(dest_dir: Path, member_name: str) -> Path:
    """Valide un chemin d'entrée d'archive contre Zip Slip, flux NTFS (:), caractères de contrôle et noms réservés Windows."""
    if not member_name or "\x00" in member_name:
        raise ArchiveSecurityError("Chemin d'archive invalide (vide ou octet nul).")
    if any(ord(ch) < 32 for ch in member_name):
        raise ArchiveSecurityError(f"Chemin d'archive contenant un caractère de contrôle refusé : {member_name!r}")
    if ":" in member_name:
        raise ArchiveSecurityError(f"Chemin d'archive contenant ':' (lecteur ou flux NTFS) refusé : {member_name}")

    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/"):
        raise ArchiveSecurityError(f"Chemin d'archive absolu refusé : {member_name}")

    parts = [p for p in normalized.split("/") if p != ""]
    for part in parts:
        if part in (".", ".."):
            raise ArchiveSecurityError(f"Traversée de répertoire refusée : {member_name}")
        if part.endswith(" ") or part.endswith("."):
            raise ArchiveSecurityError(f"Nom de fichier se terminant par un espace ou un point refusé : {member_name}")
        base_upper = part.split(".", 1)[0].upper()
        if base_upper in _WINDOWS_RESERVED_NAMES:
            raise ArchiveSecurityError(f"Nom réservé Windows refusé dans l'archive : {member_name}")

    dest_root = dest_dir.resolve()
    candidate = (dest_root / normalized).resolve()
    if candidate != dest_root and dest_root not in candidate.parents:
        raise ArchiveSecurityError(f"Chemin d'archive non sécurisé refusé : {member_name}")
    return candidate


def _is_zip_symlink(info: pyzipper.ZipInfo) -> bool:
    """Détecte une entrée de lien symbolique UNIX (S_IFLNK) dans une archive ZIP."""
    unix_mode = info.external_attr >> 16
    return stat.S_ISLNK(unix_mode)


def _check_bomb_limits(total_bytes: int, archive_size: int) -> None:
    if total_bytes > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
        raise ArchiveSecurityError(
            "Archive refusée : limite de taille décompressée dépassée (protection anti-bombe)."
        )
    if total_bytes >= RATIO_CHECK_MIN_BYTES and archive_size > 0:
        if (total_bytes / archive_size) > MAX_ARCHIVE_COMPRESSION_RATIO:
            raise ArchiveSecurityError(
                "Archive refusée : taux de compression anormalement élevé (protection anti-bombe)."
            )


def _secure_wipe_dir(directory: Path) -> None:
    """Écrase par des zéros les fichiers temporaires déchiffrés avant suppression (meilleur effort)."""
    if not directory.exists():
        return
    zero_block = b"\x00" * _CHUNK_SIZE
    for p in directory.rglob("*"):
        if p.is_file():
            try:
                size = p.stat().st_size
                with p.open("r+b") as fh:
                    remaining = size
                    while remaining > 0:
                        chunk = min(remaining, _CHUNK_SIZE)
                        fh.write(zero_block[:chunk])
                        remaining -= chunk
                    fh.flush()
            except OSError:
                pass


def _extract_archive_to_dir(
    archive_path: Path,
    dest_dir: Path,
    password: Optional[str] = None,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> int:
    """Extrait en toute sécurité une archive ZIP ou 7Z (normale ou AES-256) dans dest_dir."""
    source = canonical_ext(archive_path)
    archive_size = archive_path.stat().st_size
    dest_dir.mkdir(parents=True, exist_ok=True)
    extracted = 0

    if source == "zip":
        with pyzipper.AESZipFile(archive_path, "r") as zf:
            members = zf.infolist()
            if len(members) > MAX_ARCHIVE_FILES:
                raise ArchiveSecurityError(
                    f"Archive refusée : trop de fichiers ({len(members)} > {MAX_ARCHIVE_FILES}, protection anti-bombe)."
                )

            has_encrypted = any(bool(info.flag_bits & 0x1) for info in members)
            if has_encrypted and not password:
                raise ArchivePasswordRequired("Cette archive ZIP est protégée par un mot de passe (AES-256 / ZipCrypto).")
            if password:
                zf.setpassword(password.encode("utf-8"))

            # Pré-vérification des chemins, symlinks et tailles déclarées avant toute écriture
            declared_total = 0
            for info in members:
                if _is_zip_symlink(info):
                    raise ArchiveSecurityError(f"Lien symbolique refusé dans l'archive ZIP : {info.filename}")
                _safe_target_path(dest_dir, info.filename)
                if info.file_size > MAX_ARCHIVE_SINGLE_FILE_BYTES:
                    raise ArchiveSecurityError(
                        f"Archive refusée : le fichier '{info.filename}' dépasse la limite de taille autorisée."
                    )
                declared_total += info.file_size
            _check_bomb_limits(declared_total, archive_size)

            # Extraction en streaming avec comptage réel des octets (protège contre les en-têtes ZIP falsifiés)
            actual_total = 0
            total = max(len(members), 1)
            for idx, info in enumerate(members, start=1):
                check_cancelled(cancel_check)
                target = _safe_target_path(dest_dir, info.filename)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    file_bytes = 0
                    try:
                        with zf.open(info, "r") as src, target.open("wb") as dst:
                            while True:
                                check_cancelled(cancel_check)
                                chunk = src.read(_CHUNK_SIZE)
                                if not chunk:
                                    break
                                file_bytes += len(chunk)
                                actual_total += len(chunk)
                                if file_bytes > MAX_ARCHIVE_SINGLE_FILE_BYTES:
                                    raise ArchiveSecurityError(
                                        f"Archive refusée : '{info.filename}' dépasse la limite réelle autorisée (anti-bombe)."
                                    )
                                _check_bomb_limits(actual_total, archive_size)
                                dst.write(chunk)
                    except ArchiveSecurityError:
                        target.unlink(missing_ok=True)
                        raise
                    except (RuntimeError, zlib.error, ValueError) as exc:
                        target.unlink(missing_ok=True)
                        msg = str(exc).lower()
                        if "password" in msg or "hmac" in msg or "authentication" in msg or "bad crc" in msg or has_encrypted:
                            if not password:
                                raise ArchivePasswordRequired("Mot de passe requis pour ouvrir cette archive ZIP.") from exc
                            raise ArchiveWrongPassword("Mot de passe incorrect pour cette archive ZIP.") from exc
                        raise
                    extracted += 1
                notify(progress_cb, int((idx / total) * 85), f"Extraction {idx}/{total}...")

    elif source == "7z":
        try:
            sz_ctx = py7zr.SevenZipFile(archive_path, mode="r", password=password or None)
        except py7zr.exceptions.PasswordRequired as exc:
            if not password:
                raise ArchivePasswordRequired("Cette archive 7-Zip est protégée par un mot de passe (AES-256).") from exc
            raise ArchiveWrongPassword("Mot de passe incorrect pour cette archive 7-Zip.") from exc
        except Exception as exc:
            if password:
                raise ArchiveWrongPassword("Mot de passe incorrect pour cette archive 7-Zip.") from exc
            raise

        try:
            with sz_ctx as sz:
                if sz.needs_password() and not password:
                    raise ArchivePasswordRequired("Cette archive 7-Zip est protégée par un mot de passe (AES-256).")

                infos = sz.list()
                if len(infos) > MAX_ARCHIVE_FILES:
                    raise ArchiveSecurityError(
                        f"Archive refusée : trop de fichiers ({len(infos)} > {MAX_ARCHIVE_FILES}, protection anti-bombe)."
                    )

                total_uncompressed = 0
                for info in infos:
                    if info.is_symlink:
                        raise ArchiveSecurityError(f"Lien symbolique refusé dans l'archive 7-Zip : {info.filename}")
                    _safe_target_path(dest_dir, info.filename)
                    size_val = int(info.uncompressed or 0)
                    if size_val > MAX_ARCHIVE_SINGLE_FILE_BYTES:
                        raise ArchiveSecurityError(
                            f"Archive refusée : '{info.filename}' dépasse la limite de taille autorisée."
                        )
                    total_uncompressed += size_val
                _check_bomb_limits(total_uncompressed, archive_size)

                check_cancelled(cancel_check)
                notify(progress_cb, 45, "Extraction de l'archive 7-Zip...")
                try:
                    sz.extractall(path=dest_dir)
                except py7zr.exceptions.PasswordRequired as exc:
                    raise ArchivePasswordRequired("Mot de passe requis pour ouvrir cette archive 7-Zip.") from exc
                except Exception as exc:
                    if sz.needs_password() or password:
                        raise ArchiveWrongPassword("Mot de passe incorrect pour cette archive 7-Zip.") from exc
                    raise
                extracted = sum(1 for p in dest_dir.rglob("*") if p.is_file())
        except (ArchivePasswordRequired, ArchiveWrongPassword, ArchiveSecurityError):
            raise
        except py7zr.exceptions.PasswordRequired as exc:
            if not password:
                raise ArchivePasswordRequired("Mot de passe requis pour ouvrir cette archive 7-Zip.") from exc
            raise ArchiveWrongPassword("Mot de passe incorrect pour cette archive 7-Zip.") from exc
        except Exception as exc:
            if password:
                raise ArchiveWrongPassword("Mot de passe incorrect pour cette archive 7-Zip.") from exc
            raise
    else:
        raise ValueError(f"Format d'archive source non pris en charge : {source}")

    return extracted


def _collect_files_with_arcnames(paths: list[Path], base_dir: Optional[Path] = None) -> list[tuple[Path, str]]:
    """Collecte les paires (chemin_réel, chemin_relatif_dans_archive)."""
    entries: list[tuple[Path, str]] = []
    if base_dir is not None:
        for p in sorted(base_dir.rglob("*")):
            if p.is_file() and not p.is_symlink():
                entries.append((p, p.relative_to(base_dir).as_posix()))
        return entries

    used_names: dict[str, int] = {}
    for p in paths:
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and not child.is_symlink():
                    arc = f"{p.name}/{child.relative_to(p).as_posix()}"
                    entries.append((child, arc))
        elif p.is_file():
            name = p.name
            if name in used_names:
                used_names[name] += 1
                name = f"{p.stem}_{used_names[name]}{p.suffix}"
            else:
                used_names[name] = 0
            entries.append((p, name))
    return entries


def _write_archive_from_entries(
    entries: list[tuple[Path, str]],
    output_path: Path,
    target: str,
    password: Optional[str] = None,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    total = max(len(entries), 1)

    if target == "zip":
        if password:
            with pyzipper.AESZipFile(
                output_path,
                "w",
                compression=pyzipper.ZIP_DEFLATED,
                compresslevel=6,
                encryption=pyzipper.WZ_AES,
            ) as zf:
                zf.setpassword(password.encode("utf-8"))
                zf.setencryption(pyzipper.WZ_AES, nbits=256)
                for idx, (src, arcname) in enumerate(entries, start=1):
                    check_cancelled(cancel_check)
                    zf.write(src, arcname=arcname)
                    notify(progress_cb, int(50 + (idx / total) * 45), f"Compression ZIP AES-256 {idx}/{total}...")
        else:
            with pyzipper.AESZipFile(
                output_path,
                "w",
                compression=pyzipper.ZIP_DEFLATED,
                compresslevel=6,
            ) as zf:
                for idx, (src, arcname) in enumerate(entries, start=1):
                    check_cancelled(cancel_check)
                    zf.write(src, arcname=arcname)
                    notify(progress_cb, int(50 + (idx / total) * 45), f"Compression ZIP {idx}/{total}...")

    elif target == "7z":
        kwargs: dict[str, object] = {}
        if password:
            kwargs["password"] = password
            kwargs["header_encryption"] = True
        with py7zr.SevenZipFile(output_path, "w", **kwargs) as sz:  # type: ignore[arg-type]
            for idx, (src, arcname) in enumerate(entries, start=1):
                check_cancelled(cancel_check)
                sz.write(src, arcname=arcname)
                label = "7Z AES-256" if password else "7Z"
                notify(progress_cb, int(50 + (idx / total) * 45), f"Compression {label} {idx}/{total}...")
    else:
        raise ValueError(f"Format d'archive cible non pris en charge : {target}")


def convert_archive(
    input_path: Path,
    target_format: str,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    target = target_format.strip().lower()
    password = options.archive_password or None

    if target == "extract":
        out_dir = resolve_output_subfolder(input_path, "", options)
        notify(progress_cb, 10, f"Ouverture de {input_path.name}...")
        try:
            count = _extract_archive_to_dir(
                input_path, out_dir, password=password, progress_cb=progress_cb, cancel_check=cancel_check
            )
        except Exception:
            if out_dir.exists() and not any(out_dir.iterdir()):
                out_dir.rmdir()
            raise
        notify(progress_cb, 100, "Terminé")
        return ConversionResult(
            success=True,
            input_path=input_path,
            target_format="extract",
            output_paths=[out_dir],
            message=f"{count} fichier(s) extrait(s) dans {out_dir.name}/",
        )

    canon_target = canonical_ext(target)
    out_path = resolve_output_path(input_path, canon_target, options)

    with tempfile.TemporaryDirectory(prefix="swisstools_arc_") as tmp_str:
        tmp_dir = Path(tmp_str)
        try:
            notify(progress_cb, 10, f"Lecture de {input_path.name}...")
            _extract_archive_to_dir(
                input_path,
                tmp_dir,
                password=password,
                progress_cb=lambda pct, msg: notify(progress_cb, int(pct * 0.5), msg),
                cancel_check=cancel_check,
            )
            entries = _collect_files_with_arcnames([], base_dir=tmp_dir)
            notify(progress_cb, 52, f"Création de {out_path.name}...")
            _write_archive_from_entries(
                entries, out_path, canon_target, password=password, progress_cb=progress_cb, cancel_check=cancel_check
            )
        finally:
            if password:
                _secure_wipe_dir(tmp_dir)

    notify(progress_cb, 100, "Terminé")
    enc_tag = " (AES-256)" if password else ""
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format=canon_target,
        output_paths=[out_path],
        message=f"Archive convertie en {out_path.name}{enc_tag} ({len(entries)} fichier(s))",
    )


def create_archive(
    input_paths: list[Path],
    output_path: Path,
    archive_format: str,
    password: Optional[str] = None,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    """Compresse un lot de fichiers/dossiers en une unique archive ZIP ou 7Z (AES-256 optionnel)."""
    if not input_paths:
        raise ValueError("Aucun fichier à archiver.")

    canon_target = canonical_ext(archive_format)
    entries = _collect_files_with_arcnames(input_paths)
    if not entries:
        raise ValueError("Aucun fichier valide trouvé à archiver.")

    notify(progress_cb, 20, f"Préparation de {len(entries)} fichier(s)...")
    _write_archive_from_entries(
        entries,
        output_path,
        canon_target,
        password=password or None,
        progress_cb=lambda pct, msg: notify(progress_cb, pct, msg),
        cancel_check=cancel_check,
    )
    notify(progress_cb, 100, "Terminé")
    enc_tag = " (AES-256)" if password else ""
    return ConversionResult(
        success=True,
        input_path=input_paths[0],
        target_format=canon_target,
        output_paths=[output_path],
        message=f"{len(entries)} fichier(s) archivé(s) dans {output_path.name}{enc_tag}",
    )
