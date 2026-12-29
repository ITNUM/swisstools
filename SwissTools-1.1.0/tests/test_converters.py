"""Tests complets de tous les moteurs de conversion (images, PDF, Word, données, audio/vidéo)."""

from __future__ import annotations

import json
import math
import struct
import subprocess
import wave
from pathlib import Path

import pymupdf as fitz
import pytest
from docx import Document
from PIL import Image

from swisstools.converters.archive_converter import create_archive, is_archive_encrypted
from swisstools.converters.base import ConversionOptions
from swisstools.converters.image_converter import merge_images_to_pdf
from swisstools.converters.media_converter import get_ffmpeg_executable
from swisstools.converters.pdf_tools import (
    compress_pdf,
    merge_pdfs,
    parse_page_ranges,
    rotate_pdf,
    split_pdf,
)
from swisstools.converters.registry import convert_file


# ---------------------------------------------------------------------------
# Fixtures génératrices de vrais fichiers
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_png(tmp_path: Path) -> Path:
    path = tmp_path / "photo.png"
    img = Image.new("RGBA", (120, 80), (60, 120, 240, 180))
    img.save(path, format="PNG")
    return path


@pytest.fixture
def sample_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "rapport.pdf"
    doc = fitz.open()
    for i in range(1, 3):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 90), f"Rapport Page {i}", fontsize=20)
        page.insert_text((72, 130), f"Ceci est un paragraphe de test français avec accents : éèêàç (page {i}).", fontsize=12)
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def sample_docx(tmp_path: Path) -> Path:
    path = tmp_path / "contrat.docx"
    doc = Document()
    doc.add_heading("Titre principal du contrat", level=1)
    p = doc.add_paragraph("Texte normal avec ")
    p.add_run("du gras").bold = True
    p.add_run(" et ")
    p.add_run("de l'italique").italic = True
    p.add_run(".")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Produit"
    table.rows[0].cells[1].text = "Prix"
    table.rows[1].cells[0].text = "Café"
    table.rows[1].cells[1].text = "3,50 €"
    doc.save(str(path))
    return path


@pytest.fixture
def sample_csv(tmp_path: Path) -> Path:
    path = tmp_path / "ventes.csv"
    path.write_text("Nom;Ville;Montant\nÉlodie;Paris;120\nFrançois;Lyon;250\n", encoding="utf-8")
    return path


@pytest.fixture
def sample_wav(tmp_path: Path) -> Path:
    path = tmp_path / "son.wav"
    sample_rate = 22050
    duration = 0.6
    n_samples = int(sample_rate * duration)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            val = int(12000 * math.sin(2 * math.pi * 440.0 * i / sample_rate))
            frames += struct.pack("<h", val)
        wf.writeframes(bytes(frames))
    return path


@pytest.fixture
def sample_mp4(tmp_path: Path) -> Path:
    path = tmp_path / "clip.mp4"
    ffmpeg = get_ffmpeg_executable()
    subprocess.check_call(
        [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=blue:s=160x120:d=1",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(path),
        ]
    )
    return path


# ---------------------------------------------------------------------------
# Tests Images
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("target", ["jpg", "webp", "heic", "avif", "bmp", "ico", "tiff", "gif", "pdf"])
def test_image_conversions(sample_png: Path, tmp_path: Path, target: str) -> None:
    opts = ConversionOptions(output_dir=tmp_path / "out")
    res = convert_file(sample_png, target, opts)
    assert res.success, f"Échec PNG -> {target}: {res.error}"
    assert len(res.output_paths) == 1
    assert res.output_paths[0].exists()
    assert res.output_paths[0].stat().st_size > 0


def test_heic_and_avif_roundtrip(sample_png: Path, tmp_path: Path) -> None:
    opts = ConversionOptions(output_dir=tmp_path / "out")
    r_heic = convert_file(sample_png, "heic", opts)
    assert r_heic.success, r_heic.error
    r_back_jpg = convert_file(r_heic.output_paths[0], "jpg", opts)
    assert r_back_jpg.success, r_back_jpg.error
    assert r_back_jpg.output_paths[0].stat().st_size > 0

    r_avif = convert_file(sample_png, "avif", opts)
    assert r_avif.success, r_avif.error
    r_back_png = convert_file(r_avif.output_paths[0], "png", opts)
    assert r_back_png.success, r_back_png.error
    assert r_back_png.output_paths[0].stat().st_size > 0


def test_image_resize_and_grayscale(tmp_path: Path) -> None:
    big = tmp_path / "grande.png"
    Image.new("RGB", (400, 200), (200, 80, 40)).save(big)

    opts_max = ConversionOptions(output_dir=tmp_path / "out1", image_max_size=100, image_grayscale=True)
    res_max = convert_file(big, "png", opts_max)
    assert res_max.success, res_max.error
    with Image.open(res_max.output_paths[0]) as im:
        assert im.size == (100, 50)
        assert im.mode == "L"

    opts_pct = ConversionOptions(output_dir=tmp_path / "out2", image_scale_percent=50)
    res_pct = convert_file(big, "jpg", opts_pct)
    assert res_pct.success, res_pct.error
    with Image.open(res_pct.output_paths[0]) as im:
        assert im.size == (200, 100)


def test_merge_images_to_pdf(sample_png: Path, tmp_path: Path) -> None:
    img2 = tmp_path / "photo2.jpg"
    Image.new("RGB", (100, 100), (220, 80, 60)).save(img2, format="JPEG")
    out_pdf = tmp_path / "fusion.pdf"
    res = merge_images_to_pdf([sample_png, img2], out_pdf, ConversionOptions())
    assert res.success
    doc = fitz.open(str(out_pdf))
    assert len(doc) == 2
    doc.close()


# ---------------------------------------------------------------------------
# Tests Documents (PDF, Word, MD, TXT, HTML)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("target", ["jpg", "png", "webp", "avif"])
def test_pdf_to_images(sample_pdf: Path, tmp_path: Path, target: str) -> None:
    opts = ConversionOptions(output_dir=tmp_path / "out", pdf_dpi=100)
    res = convert_file(sample_pdf, target, opts)
    assert res.success, res.error
    assert len(res.output_paths) == 2
    for p in res.output_paths:
        assert p.exists() and p.stat().st_size > 0


def test_pdf_to_docx(sample_pdf: Path, tmp_path: Path) -> None:
    opts = ConversionOptions(output_dir=tmp_path / "out")
    res = convert_file(sample_pdf, "docx", opts)
    assert res.success, res.error
    out = res.output_paths[0]
    assert out.exists()
    doc = Document(str(out))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Rapport Page 1" in full_text


@pytest.mark.parametrize("target", ["txt", "md", "html"])
def test_pdf_to_text_formats(sample_pdf: Path, tmp_path: Path, target: str) -> None:
    opts = ConversionOptions(output_dir=tmp_path / "out")
    res = convert_file(sample_pdf, target, opts)
    assert res.success, res.error
    content = res.output_paths[0].read_text(encoding="utf-8")
    assert "Rapport Page 1" in content


@pytest.mark.parametrize("target", ["pdf", "txt", "md", "html"])
def test_docx_conversions(sample_docx: Path, tmp_path: Path, target: str) -> None:
    opts = ConversionOptions(output_dir=tmp_path / "out")
    res = convert_file(sample_docx, target, opts)
    assert res.success, res.error
    out = res.output_paths[0]
    assert out.exists() and out.stat().st_size > 0
    if target == "pdf":
        doc = fitz.open(str(out))
        assert len(doc) >= 1
        assert "Titre principal" in doc[0].get_text("text")
        doc.close()


def test_markdown_to_pdf_and_docx(tmp_path: Path) -> None:
    md_file = tmp_path / "notes.md"
    md_file.write_text("# Bonjour\n\n- Élément 1\n- Élément 2\n\n**Texte en gras**", encoding="utf-8")
    opts = ConversionOptions(output_dir=tmp_path / "out")
    for target in ("pdf", "docx", "html", "txt"):
        res = convert_file(md_file, target, opts)
        assert res.success, f"Échec MD -> {target}: {res.error}"
        assert res.output_paths[0].exists()


# ---------------------------------------------------------------------------
# Tests Tableurs & Données (CSV <-> XLSX <-> JSON -> PDF/HTML/TXT)
# ---------------------------------------------------------------------------

def test_data_roundtrip(sample_csv: Path, tmp_path: Path) -> None:
    opts = ConversionOptions(output_dir=tmp_path / "out")

    r_xlsx = convert_file(sample_csv, "xlsx", opts)
    assert r_xlsx.success, r_xlsx.error

    r_json = convert_file(r_xlsx.output_paths[0], "json", opts)
    assert r_json.success, r_json.error
    parsed = json.loads(r_json.output_paths[0].read_text(encoding="utf-8"))
    assert len(parsed) == 2
    assert parsed[0]["Nom"] == "Élodie"

    r_csv2 = convert_file(r_json.output_paths[0], "csv", opts)
    assert r_csv2.success, r_csv2.error

    r_pdf = convert_file(sample_csv, "pdf", opts)
    assert r_pdf.success, r_pdf.error
    assert r_pdf.output_paths[0].stat().st_size > 0


# ---------------------------------------------------------------------------
# Tests Audio & Vidéo (FFmpeg embarqué)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("target", ["mp3", "ogg", "flac", "m4a"])
def test_audio_conversions(sample_wav: Path, tmp_path: Path, target: str) -> None:
    opts = ConversionOptions(output_dir=tmp_path / "out")
    res = convert_file(sample_wav, target, opts)
    assert res.success, f"Échec WAV -> {target}: {res.error}"
    assert res.output_paths[0].exists() and res.output_paths[0].stat().st_size > 0


@pytest.mark.parametrize("target", ["gif", "mp3", "mkv"])
def test_video_conversions(sample_mp4: Path, tmp_path: Path, target: str) -> None:
    opts = ConversionOptions(output_dir=tmp_path / "out")
    res = convert_file(sample_mp4, target, opts)
    assert res.success, f"Échec MP4 -> {target}: {res.error}"
    assert res.output_paths[0].exists() and res.output_paths[0].stat().st_size > 0


# ---------------------------------------------------------------------------
# Tests Outils PDF avancés
# ---------------------------------------------------------------------------

def test_parse_page_ranges() -> None:
    assert parse_page_ranges("1-3, 5, 2", 6) == [0, 1, 2, 4]
    with pytest.raises(ValueError):
        parse_page_ranges("1-9", 5)
    with pytest.raises(ValueError):
        parse_page_ranges("abc", 5)


def test_pdf_tools_workflow(sample_pdf: Path, tmp_path: Path) -> None:
    # Fusion de 2 PDF (2 + 2 = 4 pages)
    merged = tmp_path / "merged.pdf"
    r_merge = merge_pdfs([sample_pdf, sample_pdf], merged)
    assert r_merge.success
    doc = fitz.open(str(merged))
    assert len(doc) == 4
    doc.close()

    # Découpage page par page
    split_dir = tmp_path / "split"
    r_split = split_pdf(merged, split_dir, mode="all")
    assert r_split.success and len(r_split.output_paths) == 4

    # Extraction de pages spécifiques
    extracted = tmp_path / "extracted.pdf"
    r_ext = split_pdf(merged, tmp_path, mode="extract", page_ranges="1, 3-4", output_file=extracted)
    assert r_ext.success
    doc = fitz.open(str(extracted))
    assert len(doc) == 3
    doc.close()

    # Rotation 90°
    rotated = tmp_path / "rotated.pdf"
    r_rot = rotate_pdf(sample_pdf, rotated, angle=90)
    assert r_rot.success
    doc = fitz.open(str(rotated))
    assert doc[0].rotation == 90
    doc.close()

    # Compression (light / medium / strong)
    for lvl in ("light", "medium", "strong"):
        out_c = tmp_path / f"comp_{lvl}.pdf"
        r_comp = compress_pdf(merged, out_c, level=lvl)
        assert r_comp.success and out_c.exists() and out_c.stat().st_size > 0


# ---------------------------------------------------------------------------
# Tests Archives (ZIP, 7Z, TAR, TAR.GZ) + Sécurité Zip Slip
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fmt", ["zip", "7z"])
def test_archive_create_and_extract(tmp_path: Path, fmt: str) -> None:
    f1 = tmp_path / "notes.txt"
    f2 = tmp_path / "data.json"
    f1.write_text("Bonjour SwissTools éèê", encoding="utf-8")
    f2.write_text('{"ok": true}', encoding="utf-8")

    arc_path = tmp_path / f"pack.{fmt}"
    r_create = create_archive([f1, f2], arc_path, fmt)
    assert r_create.success and arc_path.exists() and arc_path.stat().st_size > 0

    opts = ConversionOptions(output_dir=tmp_path / f"ext_{fmt}")
    r_ext = convert_file(arc_path, "extract", opts)
    assert r_ext.success, r_ext.error
    ext_dir = r_ext.output_paths[0]
    assert (ext_dir / "notes.txt").read_text(encoding="utf-8") == "Bonjour SwissTools éèê"
    assert (ext_dir / "data.json").read_text(encoding="utf-8") == '{"ok": true}'


def test_archive_format_conversions(tmp_path: Path) -> None:
    f1 = tmp_path / "rapport.txt"
    f1.write_text("Contenu test conversion d'archive", encoding="utf-8")
    zip_path = tmp_path / "source.zip"
    assert create_archive([f1], zip_path, "zip").success

    opts = ConversionOptions(output_dir=tmp_path / "conv")
    r_7z = convert_file(zip_path, "7z", opts)
    assert r_7z.success and r_7z.output_paths[0].suffix == ".7z"

    r_zip2 = convert_file(r_7z.output_paths[0], "zip", opts)
    assert r_zip2.success and r_zip2.output_paths[0].suffix == ".zip"


def test_archive_zip_slip_blocked(tmp_path: Path) -> None:
    import zipfile

    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../evasion.txt", "boom")

    opts = ConversionOptions(output_dir=tmp_path / "safe_out")
    res = convert_file(evil_zip, "extract", opts)
    assert not res.success
    assert "refusée" in (res.error or "").lower()
    assert not (tmp_path / "evasion.txt").exists()


@pytest.mark.parametrize("fmt", ["zip", "7z"])
def test_archive_aes256_encrypt_decrypt(tmp_path: Path, fmt: str) -> None:
    secret_file = tmp_path / "secret.txt"
    secret_text = "Donnée confidentielle protégée en AES-256 🔐"
    secret_file.write_text(secret_text, encoding="utf-8")

    pwd = "SwissTools!AES256#Test"
    arc_path = tmp_path / f"coffre.{fmt}"
    res_create = create_archive([secret_file], arc_path, fmt, password=pwd)
    assert res_create.success, res_create.error
    assert is_archive_encrypted(arc_path) is True

    # Sans mot de passe -> doit signaler needs_password
    res_no_pwd = convert_file(arc_path, "extract", ConversionOptions(output_dir=tmp_path / f"no_{fmt}"))
    assert not res_no_pwd.success
    assert res_no_pwd.needs_password is True

    # Mauvais mot de passe -> doit signaler wrong_password
    res_bad = convert_file(
        arc_path,
        "extract",
        ConversionOptions(output_dir=tmp_path / f"bad_{fmt}", archive_password="mauvais_mot_de_passe"),
    )
    assert not res_bad.success
    assert res_bad.wrong_password is True

    # Bon mot de passe -> extraction complète et exacte
    res_ok = convert_file(
        arc_path,
        "extract",
        ConversionOptions(output_dir=tmp_path / f"ok_{fmt}", archive_password=pwd),
    )
    assert res_ok.success, res_ok.error
    assert (res_ok.output_paths[0] / "secret.txt").read_text(encoding="utf-8") == secret_text


def test_archive_aes256_zip_to_7z_preserves_encryption(tmp_path: Path) -> None:
    f = tmp_path / "contrat.txt"
    f.write_text("Contrat chiffré bout-en-bout", encoding="utf-8")
    pwd = "MonMotDePasseFort2026!"

    zip_enc = tmp_path / "source_aes.zip"
    assert create_archive([f], zip_enc, "zip", password=pwd).success
    assert is_archive_encrypted(zip_enc)

    opts_conv = ConversionOptions(output_dir=tmp_path / "conv", archive_password=pwd)
    res_conv = convert_file(zip_enc, "7z", opts_conv)
    assert res_conv.success, res_conv.error
    out_7z = res_conv.output_paths[0]
    assert is_archive_encrypted(out_7z) is True

    res_ext = convert_file(out_7z, "extract", ConversionOptions(output_dir=tmp_path / "ext", archive_password=pwd))
    assert res_ext.success, res_ext.error
    assert (res_ext.output_paths[0] / "contrat.txt").read_text(encoding="utf-8") == "Contrat chiffré bout-en-bout"
