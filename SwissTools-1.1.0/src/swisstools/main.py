"""Point d'entrée principal de SwissTools."""

from __future__ import annotations

import ctypes
import json
import math
import os
import struct
import sys
import tempfile
import wave
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication

from swisstools import __app_name__, __version__
from swisstools.ui.main_window import MainWindow


def _resolve_asset(filename: str) -> Path | None:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidate = Path(sys._MEIPASS) / "assets" / filename
        if candidate.exists():
            return candidate
    local = Path(__file__).resolve().parents[2] / "assets" / filename
    return local if local.exists() else None


def _resolve_icon_path() -> Path | None:
    return _resolve_asset("icon.ico")


def _resolve_logo_path() -> Path | None:
    return _resolve_asset("logo_badge.png") or _resolve_asset("logo_source.png")


def _load_bundled_fonts() -> list[str]:
    """Charge la police Comfortaa embarquée dans assets/fonts/ pour un rendu identique hors-ligne."""
    loaded_families: list[str] = []
    fonts_dir = _resolve_asset("fonts")
    if fonts_dir is None or not fonts_dir.is_dir():
        return loaded_families

    for ttf in sorted(fonts_dir.glob("*.ttf")):
        font_id = QFontDatabase.addApplicationFont(str(ttf))
        if font_id != -1:
            for fam in QFontDatabase.applicationFontFamilies(font_id):
                if fam not in loaded_families:
                    loaded_families.append(fam)
    return loaded_families


def _run_self_test(report_path: Path) -> int:
    """Auto-test complet exécuté directement depuis le .exe compilé."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    results: dict[str, dict[str, object]] = {}
    all_ok = True

    try:
        import pymupdf as fitz
        from docx import Document
        from PIL import Image

        from swisstools.converters.base import ConversionOptions
        from swisstools.converters.media_converter import get_ffmpeg_executable
        from swisstools.converters.registry import convert_file

        # 1. Vérifier que l'interface PySide6 s'instancie sans erreur et charge Comfortaa
        app = QApplication([])
        fonts_loaded = _load_bundled_fonts()
        if "Comfortaa" in fonts_loaded:
            app.setFont(QFont("Comfortaa"))
        win = MainWindow(icon_path=_resolve_icon_path(), logo_path=_resolve_logo_path())
        results["ui_init"] = {"ok": True, "title": win.windowTitle(), "fonts_loaded": fonts_loaded}
        win.close()
        app.quit()

        # 2. Vérifier chaque moteur de conversion sur des fichiers temporaires réels
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            out_dir = tmp / "out"
            opts = ConversionOptions(output_dir=out_dir, pdf_dpi=100)

            # Image PNG -> JPG, HEIC, AVIF
            png = tmp / "test.png"
            Image.new("RGBA", (64, 64), (80, 120, 240, 255)).save(png)
            r_img = convert_file(png, "jpg", opts)
            results["png_to_jpg"] = {"ok": r_img.success, "error": r_img.error}
            r_heic = convert_file(png, "heic", opts)
            results["png_to_heic"] = {"ok": r_heic.success, "error": r_heic.error}
            r_avif = convert_file(png, "avif", opts)
            results["png_to_avif"] = {"ok": r_avif.success, "error": r_avif.error}

            # PDF -> JPG & PDF -> DOCX
            pdf = tmp / "test.pdf"
            doc = fitz.open()
            page = doc.new_page()
            page.insert_text((72, 90), "Test autonome SwissTools", fontsize=16)
            doc.save(str(pdf))
            doc.close()

            r_pdf_jpg = convert_file(pdf, "jpg", opts)
            results["pdf_to_jpg"] = {"ok": r_pdf_jpg.success, "error": r_pdf_jpg.error}

            r_pdf_docx = convert_file(pdf, "docx", opts)
            results["pdf_to_docx"] = {"ok": r_pdf_docx.success, "error": r_pdf_docx.error}

            # DOCX -> PDF
            docx = tmp / "test.docx"
            d = Document()
            d.add_heading("Document portable", level=1)
            d.add_paragraph("Converti sans Word ni LibreOffice.")
            d.save(str(docx))
            r_docx_pdf = convert_file(docx, "pdf", opts)
            results["docx_to_pdf"] = {"ok": r_docx_pdf.success, "error": r_docx_pdf.error}

            # CSV -> XLSX
            csv_file = tmp / "data.csv"
            csv_file.write_text("Nom;Score\nAlice;95\nBob;88\n", encoding="utf-8")
            r_csv_xlsx = convert_file(csv_file, "xlsx", opts)
            results["csv_to_xlsx"] = {"ok": r_csv_xlsx.success, "error": r_csv_xlsx.error}

            # Archive ZIP -> 7Z
            from swisstools.converters.archive_converter import create_archive

            z_path = tmp / "pack.zip"
            create_archive([csv_file, png], z_path, "zip")
            r_zip_7z = convert_file(z_path, "7z", opts)
            results["zip_to_7z"] = {"ok": r_zip_7z.success, "error": r_zip_7z.error}

            # Audio WAV -> MP3 (FFmpeg embarqué)
            wav = tmp / "tone.wav"
            with wave.open(str(wav), "w") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(22050)
                frames = b"".join(
                    struct.pack("<h", int(10000 * math.sin(2 * math.pi * 440 * i / 22050)))
                    for i in range(6000)
                )
                wf.writeframes(frames)
            r_wav_mp3 = convert_file(wav, "mp3", opts)
            results["wav_to_mp3"] = {
                "ok": r_wav_mp3.success,
                "error": r_wav_mp3.error,
                "ffmpeg": get_ffmpeg_executable(),
            }

        all_ok = all(bool(v.get("ok")) for v in results.values())
    except Exception as exc:
        all_ok = False
        results["fatal_exception"] = {"ok": False, "error": repr(exc)}

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps({"all_ok": all_ok, "frozen": getattr(sys, "frozen", False), "results": results}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return 0 if all_ok else 1


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--self-test":
        return _run_self_test(Path(sys.argv[2]))

    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SwissTools.FileConverter.1")
        except Exception:
            pass

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")

    fonts_loaded = _load_bundled_fonts()
    if "Comfortaa" in fonts_loaded:
        app.setFont(QFont("Comfortaa"))

    icon_path = _resolve_icon_path()
    if icon_path and icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow(icon_path=icon_path, logo_path=_resolve_logo_path())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
