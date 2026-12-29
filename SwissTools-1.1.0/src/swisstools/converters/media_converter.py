"""Convertisseur Audio et Vidéo autonome via FFmpeg embarqué (imageio-ffmpeg)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

from ..formats import canonical_ext
from .base import (
    CancelCheck,
    ConversionCancelled,
    ConversionOptions,
    ConversionResult,
    ProgressCallback,
    check_cancelled,
    notify,
    resolve_output_path,
)

DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
TIME_RE = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")

AUDIO_FORMATS = {"mp3", "wav", "ogg", "flac", "m4a", "aac"}
VIDEO_FORMATS = {"mp4", "mkv", "webm", "avi", "mov", "gif"}


def get_ffmpeg_executable() -> str:
    """Résout le chemin vers l'exécutable ffmpeg embarqué (mode dev ou PyInstaller .exe)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        meipass = Path(sys._MEIPASS)
        bundled = meipass / "ffmpeg_bin" / "ffmpeg.exe"
        if bundled.exists():
            return str(bundled)

    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _subprocess_flags() -> int:
    if os.name == "nt":
        return subprocess.CREATE_NO_WINDOW
    return 0


def _hms_to_seconds(h: str, m: str, s: str) -> float:
    return int(h) * 3600.0 + int(m) * 60.0 + float(s)


def _probe_duration(ffmpeg_exe: str, input_path: Path) -> float:
    """Estime la durée d'un fichier média en secondes via ffmpeg -i (restreint aux fichiers locaux)."""
    try:
        proc = subprocess.run(
            [
                ffmpeg_exe,
                "-nostdin",
                "-hide_banner",
                "-protocol_whitelist", "file",
                "-i", str(input_path.resolve()),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_subprocess_flags(),
            timeout=15,
        )
        match = DURATION_RE.search(proc.stderr or "")
        if match:
            return _hms_to_seconds(*match.groups())
    except Exception:
        pass
    return 0.0


def _build_ffmpeg_command(
    ffmpeg_exe: str,
    input_path: Path,
    out_path: Path,
    target: str,
    options: ConversionOptions,
) -> list[str]:
    cmd = [
        ffmpeg_exe,
        "-nostdin",
        "-y",
        "-hide_banner",
        "-protocol_whitelist", "file",
        "-i", str(input_path.resolve()),
    ]

    if target == "mp3":
        cmd += ["-vn", "-c:a", "libmp3lame", "-b:a", options.audio_bitrate]
    elif target == "wav":
        cmd += ["-vn", "-c:a", "pcm_s16le"]
    elif target == "ogg":
        cmd += ["-vn", "-c:a", "libvorbis", "-q:a", "5"]
    elif target == "flac":
        cmd += ["-vn", "-c:a", "flac"]
    elif target == "m4a":
        cmd += ["-vn", "-c:a", "aac", "-b:a", options.audio_bitrate]
    elif target == "aac":
        cmd += ["-vn", "-c:a", "aac", "-b:a", options.audio_bitrate, "-f", "adts"]
    elif target == "mp4":
        cmd += [
            "-c:v", "libx264", "-preset", "medium", "-crf", "23",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", options.audio_bitrate,
        ]
    elif target == "mkv":
        cmd += [
            "-c:v", "libx264", "-preset", "medium", "-crf", "23",
            "-c:a", "aac", "-b:a", options.audio_bitrate,
        ]
    elif target == "webm":
        cmd += [
            "-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0",
            "-c:a", "libopus", "-b:a", "128k",
        ]
    elif target == "avi":
        cmd += ["-c:v", "mpeg4", "-q:v", "4", "-c:a", "libmp3lame", "-b:a", options.audio_bitrate]
    elif target == "mov":
        cmd += [
            "-c:v", "libx264", "-preset", "medium", "-crf", "23",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", options.audio_bitrate,
        ]
    elif target == "gif":
        vf = (
            f"fps={options.gif_fps},"
            f"scale=min({options.gif_width}\\,iw):-1:flags=lanczos,"
            "split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer"
        )
        cmd += ["-vf", vf, "-loop", "0"]
    else:
        raise ValueError(f"Format média cible non pris en charge : {target}")

    cmd.append(str(out_path.resolve()))
    return cmd


def convert_media(
    input_path: Path,
    target_format: str,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    target = canonical_ext(target_format)
    out_path = resolve_output_path(input_path, target, options)

    check_cancelled(cancel_check)
    ffmpeg_exe = get_ffmpeg_executable()
    notify(progress_cb, 5, f"Analyse du média {input_path.name}...")

    total_duration = _probe_duration(ffmpeg_exe, input_path)
    cmd = _build_ffmpeg_command(ffmpeg_exe, input_path, out_path, target, options)

    notify(progress_cb, 10, f"Encodage vers {target.upper()}...")

    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_subprocess_flags(),
    )

    stderr_lines: list[str] = []
    try:
        assert process.stderr is not None
        for line in process.stderr:
            stderr_lines.append(line)
            if cancel_check is not None and cancel_check():
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                if out_path.exists():
                    out_path.unlink(missing_ok=True)
                raise ConversionCancelled("Conversion annulée par l'utilisateur.")

            if total_duration > 0:
                m = TIME_RE.search(line)
                if m:
                    current = _hms_to_seconds(*m.groups())
                    pct = 10 + int(min(1.0, current / total_duration) * 88)
                    notify(progress_cb, pct, f"Encodage {target.upper()} ({pct}%)...")

        return_code = process.wait()
        if return_code != 0:
            if out_path.exists():
                out_path.unlink(missing_ok=True)
            tail = "".join(stderr_lines[-8:]).strip()
            raise RuntimeError(f"Échec FFmpeg (code {return_code}) : {tail}")
    finally:
        if process.poll() is None:
            process.kill()

    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format=target,
        output_paths=[out_path],
        message=f"Converti en {out_path.name}",
    )
