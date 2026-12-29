"""Script de compilation PyInstaller produisant un unique fichier portable dist/SwissTools.exe."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC_DIR = ROOT / "src"
ASSETS_DIR = ROOT / "assets"
ICON_PATH = ASSETS_DIR / "icon.ico"
DIST_DIR = ROOT / "dist"
BUILD_DIR = ROOT / "build"


def ensure_icon() -> None:
    if not ICON_PATH.exists():
        subprocess.check_call([sys.executable, str(ROOT / "scripts" / "make_icon.py")])


def build() -> None:
    ensure_icon()

    import imageio_ffmpeg

    ffmpeg_src = Path(imageio_ffmpeg.get_ffmpeg_exe())
    if not ffmpeg_src.exists():
        raise FileNotFoundError(f"FFmpeg introuvable : {ffmpeg_src}")

    # Préparer une copie nommée exactement ffmpeg.exe pour un chemin déterministe dans _MEIPASS/ffmpeg_bin
    staging_ffmpeg_dir = BUILD_DIR / "ffmpeg_staging"
    staging_ffmpeg_dir.mkdir(parents=True, exist_ok=True)
    staged_ffmpeg = staging_ffmpeg_dir / "ffmpeg.exe"
    shutil.copy2(ffmpeg_src, staged_ffmpeg)

    excluded_modules = [
        "tkinter",
        "_tkinter",
        "pytest",
        "unittest",
        "matplotlib",
        "scipy",
        "IPython",
        "jupyter",
        "notebook",
        "onnxruntime",
        "pymupdf4llm",
        "pymupdf_layout",
        "networkx",
        "google.protobuf",
        "PySide6.QtWebEngine",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic",
        "PySide6.Qt3DAnimation",
        "PySide6.Qt3DExtras",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtQml",
        "PySide6.QtSql",
        "PySide6.QtNetwork",
        "PySide6.QtBluetooth",
        "PySide6.QtNfc",
        "PySide6.QtPositioning",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtTest",
        "PySide6.QtSvg",
        "PySide6.QtSvgWidgets",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtPrintSupport",
    ]

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "SwissTools",
        "--icon", str(ICON_PATH),
        "--paths", str(SRC_DIR),
        "--add-data", f"{ASSETS_DIR};assets",
        "--add-binary", f"{staged_ffmpeg};ffmpeg_bin",
        "--hidden-import", "pdf2docx",
        "--hidden-import", "openpyxl",
        "--hidden-import", "pillow_heif",
        "--hidden-import", "PIL.AvifImagePlugin",
        "--hidden-import", "py7zr",
        "--hidden-import", "pyzipper",
        "--hidden-import", "pyppmd",
        "--hidden-import", "pybcj",
        "--hidden-import", "inflate64",
        "--hidden-import", "multivolumefile",
        "--hidden-import", "brotli",
        "--hidden-import", "backports.zstd",
        "--hidden-import", "Cryptodome",
        "--hidden-import", "Cryptodome.Cipher.AES",
        "--hidden-import", "Cryptodome.Protocol.KDF",
        "--hidden-import", "markdown.extensions.extra",
        "--hidden-import", "markdown.extensions.tables",
        "--hidden-import", "markdown.extensions.fenced_code",
        "--hidden-import", "markdown.extensions.nl2br",
    ]

    for mod in excluded_modules:
        cmd += ["--exclude-module", mod]

    cmd.append(str(SRC_DIR / "swisstools" / "main.py"))

    print("Lancement de PyInstaller...")
    subprocess.check_call(cmd, cwd=str(ROOT))

    exe_path = DIST_DIR / "SwissTools.exe"
    if not exe_path.exists():
        raise RuntimeError("La compilation s'est terminée sans produire dist/SwissTools.exe")

    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print(f"\nCompilation réussie : {exe_path} ({size_mb:.1f} Mo)")


if __name__ == "__main__":
    build()
