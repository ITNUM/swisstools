"""Suite de tests de sécurité adversariaux pour SwissTools (archives, FFmpeg, HTML, CSV, audit statique)."""

from __future__ import annotations

import json
import re
import stat
import zipfile
from pathlib import Path

import pymupdf as fitz
import pytest

from swisstools.converters import archive_converter
from swisstools.converters.archive_converter import ArchiveSecurityError, _safe_target_path, create_archive
from swisstools.converters.base import ConversionOptions
from swisstools.converters.data_converter import _sanitize_csv_cell
from swisstools.converters.document_converter import _sanitize_html_fragment
from swisstools.converters.media_converter import _build_ffmpeg_command
from swisstools.converters.registry import convert_file


# ---------------------------------------------------------------------------
# 1. Traversée de chemin, noms réservés Windows, flux NTFS (:), contrôles
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "evil_name",
    [
        "../evil.txt",
        r"..\..\Windows\System32\evil.dll",
        "sub/../../escape.txt",
        "C:/Windows/win.ini",
        r"C:\evil.exe",
        r"\\server\share\payload.exe",
        "/etc/passwd",
        "normal.txt:hidden_stream",
        "CON",
        "CON.txt",
        "subdir/nul.log",
        "COM1.dat",
        "LPT9",
        "bad\x00name.txt",
        "bad\x07ctrl.txt",
        "trailing_dot.",
        "trailing_space ",
    ],
)
def test_archive_safe_path_rejects_malicious_names(tmp_path: Path, evil_name: str) -> None:
    with pytest.raises(ArchiveSecurityError):
        _safe_target_path(tmp_path, evil_name)


def test_archive_zip_symlink_rejected(tmp_path: Path) -> None:
    zip_path = tmp_path / "symlink.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zi = zipfile.ZipInfo("link.txt")
        zi.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(zi, "/etc/passwd")

    res = convert_file(zip_path, "extract", ConversionOptions(output_dir=tmp_path / "out"))
    assert not res.success
    assert "lien symbolique" in (res.error or "").lower()


def test_archive_zip_bomb_size_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(archive_converter, "MAX_ARCHIVE_UNCOMPRESSED_BYTES", 8_192)
    zip_path = tmp_path / "bomb.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("zeros.bin", b"\x00" * 40_000)

    out_dir = tmp_path / "out"
    res = convert_file(zip_path, "extract", ConversionOptions(output_dir=out_dir))
    assert not res.success
    assert "anti-bombe" in (res.error or "").lower()
    assert not (out_dir / "bomb" / "zeros.bin").exists()


def test_archive_zip_bomb_file_count_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(archive_converter, "MAX_ARCHIVE_FILES", 4)
    zip_path = tmp_path / "many.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for i in range(6):
            zf.writestr(f"f{i}.txt", "x")

    res = convert_file(zip_path, "extract", ConversionOptions(output_dir=tmp_path / "out"))
    assert not res.success
    assert "trop de fichiers" in (res.error or "").lower()


def test_archive_7z_bomb_size_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = tmp_path / "big.bin"
    payload.write_bytes(b"\x00" * 50_000)
    arc_7z = tmp_path / "bomb.7z"
    assert create_archive([payload], arc_7z, "7z").success

    monkeypatch.setattr(archive_converter, "MAX_ARCHIVE_UNCOMPRESSED_BYTES", 8_192)
    res = convert_file(arc_7z, "extract", ConversionOptions(output_dir=tmp_path / "out"))
    assert not res.success
    assert "anti-bombe" in (res.error or "").lower()


def test_archive_zip_bomb_ratio_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(archive_converter, "RATIO_CHECK_MIN_BYTES", 10_000)
    monkeypatch.setattr(archive_converter, "MAX_ARCHIVE_COMPRESSION_RATIO", 50)
    zip_path = tmp_path / "ratio_bomb.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("zeros.bin", b"\x00" * 100_000)

    res = convert_file(zip_path, "extract", ConversionOptions(output_dir=tmp_path / "out"))
    assert not res.success
    assert "taux de compression" in (res.error or "").lower()


# ---------------------------------------------------------------------------
# 2. Liste blanche FFmpeg (fichiers locaux uniquement, pas de réseau/stdin)
# ---------------------------------------------------------------------------

def test_ffmpeg_command_uses_file_protocol_whitelist_and_nostdin(tmp_path: Path) -> None:
    inp = tmp_path / "video.mp4"
    out = tmp_path / "audio.mp3"
    cmd = _build_ffmpeg_command("ffmpeg.exe", inp, out, "mp3", ConversionOptions())
    assert "-nostdin" in cmd
    idx = cmd.index("-protocol_whitelist")
    assert cmd[idx + 1] == "file"
    assert idx < cmd.index("-i")


# ---------------------------------------------------------------------------
# 3. Neutralisation d'injection de formules CSV / Excel
# ---------------------------------------------------------------------------

def test_csv_formula_injection_sanitized_without_breaking_numbers(tmp_path: Path) -> None:
    assert _sanitize_csv_cell("=CMD|'/C calc'!A0").startswith("'")
    assert _sanitize_csv_cell("@SUM(1+1)").startswith("'")
    assert _sanitize_csv_cell("+CMD|' /C calc'!A0").startswith("'")
    assert _sanitize_csv_cell("-2+3+cmd|' /C calc'!A0").startswith("'")
    assert _sanitize_csv_cell("\t=1+1").startswith("'")

    # Les nombres négatifs et numéros de téléphone restent intacts
    assert _sanitize_csv_cell("-42.50") == "-42.50"
    assert _sanitize_csv_cell("+33 6 12 34 56 78") == "+33 6 12 34 56 78"
    assert _sanitize_csv_cell("Bonjour") == "Bonjour"

    src_json = tmp_path / "evil.json"
    src_json.write_text(
        json.dumps([{"Nom": "=HYPERLINK(\"http://evil\")", "Solde": "-15.50"}]),
        encoding="utf-8",
    )
    res = convert_file(src_json, "csv", ConversionOptions(output_dir=tmp_path / "out"))
    assert res.success, res.error
    csv_text = res.output_paths[0].read_text(encoding="utf-8-sig")
    assert "'=HYPERLINK" in csv_text
    assert ";-15.50" in csv_text


# ---------------------------------------------------------------------------
# 4. Nettoyage HTML avant rendu PDF
# ---------------------------------------------------------------------------

def test_html_sanitization_strips_active_tags(tmp_path: Path) -> None:
    raw = '<script>alert("xss")</script><iframe src="http://evil"></iframe><p>Texte propre</p>'
    cleaned = _sanitize_html_fragment(raw)
    assert "<script" not in cleaned.lower()
    assert "<iframe" not in cleaned.lower()
    assert "Texte propre" in cleaned

    html_file = tmp_path / "page.html"
    html_file.write_text(raw, encoding="utf-8")
    res = convert_file(html_file, "pdf", ConversionOptions(output_dir=tmp_path / "out"))
    assert res.success, res.error
    doc = fitz.open(str(res.output_paths[0]))
    assert "Texte propre" in doc[0].get_text("text")
    assert "alert" not in doc[0].get_text("text")
    doc.close()


# ---------------------------------------------------------------------------
# 5. Audit statique automatisé du code source SwissTools
# ---------------------------------------------------------------------------

def test_static_audit_no_network_or_unsafe_primitives() -> None:
    src_root = Path(__file__).resolve().parents[1] / "src" / "swisstools"
    forbidden = [
        (re.compile(r"\beval\("), "eval() interdit"),
        (re.compile(r"(?<!\.)\bexec\("), "exec() Python interdit"),
        (re.compile(r"\bpickle\b"), "pickle interdit"),
        (re.compile(r"shell\s*=\s*True"), "shell=True interdit"),
        (re.compile(r"\bos\.system\("), "os.system interdit"),
        (re.compile(r"\burllib\b|\brequests\b|\bhttp\.client\b|\bsocket\b"), "module réseau interdit"),
    ]
    for py_file in src_root.rglob("*.py"):
        code = py_file.read_text(encoding="utf-8")
        for pattern, reason in forbidden:
            assert not pattern.search(code), f"{reason} trouvé dans {py_file.name}"
