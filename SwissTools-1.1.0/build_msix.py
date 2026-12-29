"""Construit le package MSIX de SwissTools prêt à être téléversé sur le Microsoft Store."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import xml.sax.saxutils as saxutils
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC_DIR = ROOT / "src"
ASSETS_DIR = ROOT / "assets"
ICON_PATH = ASSETS_DIR / "icon.ico"
MSIX_DIR = ROOT / "msix"
DIST_DIR = ROOT / "dist"
BUILD_DIR = ROOT / "build"


def find_sdk_tool(exe_name: str) -> Path | None:
    """Recherche un outil du Windows SDK (makeappx.exe, makepri.exe) dans le PATH ou Windows Kits."""
    on_path = shutil.which(exe_name) or shutil.which(exe_name.removesuffix(".exe"))
    if on_path:
        return Path(on_path)

    sdk_root = Path(r"C:\Program Files (x86)\Windows Kits\10\bin")
    if sdk_root.exists():
        candidates = sorted(sdk_root.glob(f"10.*/x64/{exe_name}"), reverse=True)
        if candidates:
            return candidates[0]
        direct = sdk_root / "x64" / exe_name
        if direct.exists():
            return direct
    return None


def find_makeappx() -> Path | None:
    """Recherche makeappx.exe dans le PATH ou dans les dossiers du Windows SDK."""
    return find_sdk_tool("makeappx.exe")


def build_resources_pri(staging: Path, makepri: Path) -> None:
    """Génère resources.pri à partir des visuels MSIX (variantes scale-200 et targetsize)."""
    pri_work = BUILD_DIR / "msix_pri_work"
    if pri_work.exists():
        shutil.rmtree(pri_work)
    pri_root = pri_work / "root"
    pri_root.mkdir(parents=True, exist_ok=True)

    shutil.copy2(staging / "AppxManifest.xml", pri_root / "AppxManifest.xml")
    shutil.copytree(staging / "Assets", pri_root / "Assets")

    priconfig = pri_work / "priconfig.xml"
    out_pri = staging / "resources.pri"

    subprocess.check_call(
        [str(makepri), "createconfig", "/cf", str(priconfig), "/dq", "fr-FR", "/pv", "10.0.0", "/o"]
    )
    # Package .msix unique (pas un .msixbundle) : désactiver <packaging> pour regrouper
    # tous les qualifieurs (scale-200, targetsize, unplated) dans un seul resources.pri.
    import xml.etree.ElementTree as ET

    tree = ET.parse(priconfig)
    root = tree.getroot()
    packaging_elem = root.find("packaging")
    if packaging_elem is not None:
        root.remove(packaging_elem)
    tree.write(priconfig, encoding="utf-8", xml_declaration=True)

    subprocess.check_call(
        [
            str(makepri),
            "new",
            "/pr",
            str(pri_root),
            "/cf",
            str(priconfig),
            "/mn",
            str(pri_root / "AppxManifest.xml"),
            "/of",
            str(out_pri),
            "/o",
        ]
    )


def build_onedir_app() -> Path:
    """Compile SwissTools en mode --onedir (recommandé pour MSIX : démarrage instantané, pas de double compression)."""
    if not ICON_PATH.exists():
        subprocess.check_call([sys.executable, str(ROOT / "scripts" / "make_icon.py")])

    import imageio_ffmpeg

    ffmpeg_src = Path(imageio_ffmpeg.get_ffmpeg_exe())
    staging_ffmpeg_dir = BUILD_DIR / "ffmpeg_staging"
    staging_ffmpeg_dir.mkdir(parents=True, exist_ok=True)
    staged_ffmpeg = staging_ffmpeg_dir / "ffmpeg.exe"
    shutil.copy2(ffmpeg_src, staged_ffmpeg)

    excluded_modules = [
        "tkinter", "_tkinter", "pytest", "unittest", "matplotlib", "scipy",
        "IPython", "jupyter", "notebook", "onnxruntime", "pymupdf4llm",
        "pymupdf_layout", "networkx", "google.protobuf",
        "PySide6.QtWebEngine", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
        "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic", "PySide6.Qt3DAnimation", "PySide6.Qt3DExtras",
        "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
        "PySide6.QtQml", "PySide6.QtSql", "PySide6.QtNetwork", "PySide6.QtBluetooth",
        "PySide6.QtNfc", "PySide6.QtPositioning", "PySide6.QtSensors",
        "PySide6.QtSerialPort", "PySide6.QtTest", "PySide6.QtSvg",
        "PySide6.QtSvgWidgets", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
        "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtPrintSupport",
    ]

    onedir_dist = BUILD_DIR / "pyinstaller_onedir_dist"
    onedir_work = BUILD_DIR / "pyinstaller_onedir_work"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name", "SwissTools",
        "--icon", str(ICON_PATH),
        "--distpath", str(onedir_dist),
        "--workpath", str(onedir_work),
        "--specpath", str(onedir_work),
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

    print("1/5 — Compilation PyInstaller (--onedir) pour MSIX...")
    subprocess.check_call(cmd, cwd=str(ROOT))
    app_dir = onedir_dist / "SwissTools"
    if not (app_dir / "SwissTools.exe").exists():
        raise RuntimeError(f"Exécutable introuvable dans {app_dir}")
    return app_dir


def render_manifest(config: dict[str, str], dest_path: Path) -> None:
    template = (MSIX_DIR / "AppxManifest.template.xml").read_text(encoding="utf-8")
    replacements = {
        "__PACKAGE_IDENTITY_NAME__": saxutils.escape(config["package_identity_name"]),
        "__PUBLISHER_CN__": saxutils.escape(config["publisher_cn"]),
        "__PUBLISHER_DISPLAY_NAME__": saxutils.escape(config["publisher_display_name"]),
        "__DISPLAY_NAME__": saxutils.escape(config["display_name"]),
        "__DESCRIPTION__": saxutils.escape(config["description"]),
        "__VERSION__": saxutils.escape(config["version"]),
    }
    rendered = template
    for key, val in replacements.items():
        rendered = rendered.replace(key, val)
    dest_path.write_text(rendered, encoding="utf-8")


def build_msix(skip_pyinstaller: bool = False) -> None:
    print("0/5 — Génération des visuels Microsoft Store (MSIX Assets)...")
    subprocess.check_call([sys.executable, str(ROOT / "scripts" / "make_msix_assets.py")])

    config = json.loads((MSIX_DIR / "store_config.json").read_text(encoding="utf-8"))
    version = config["version"]

    app_dir = BUILD_DIR / "pyinstaller_onedir_dist" / "SwissTools"
    if not skip_pyinstaller or not (app_dir / "SwissTools.exe").exists():
        app_dir = build_onedir_app()
    else:
        print("1/5 — Réutilisation du build --onedir existant...")

    print("2/5 — Assemblage du répertoire de staging MSIX...")
    staging = BUILD_DIR / "msix_staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)

    render_manifest(config, staging / "AppxManifest.xml")
    shutil.copytree(
        MSIX_DIR / "Assets",
        staging / "Assets",
        ignore=shutil.ignore_patterns("StoreListingLogo_300x300.png"),
    )
    shutil.copytree(app_dir, staging / "app")

    # Supprimer le dossier source non compressé de python-docx : il contient [Content_Types].xml
    # et _rels/.rels qui font échouer makeappx.exe (0x8007007b). python-docx n'utilise que default.docx.
    docx_unpacked_tpl = staging / "app" / "_internal" / "docx" / "templates" / "default-docx-template"
    if docx_unpacked_tpl.exists():
        shutil.rmtree(docx_unpacked_tpl)

    licenses_file = ROOT / "THIRD_PARTY_LICENSES.txt"
    if licenses_file.exists():
        shutil.copy2(licenses_file, staging / "THIRD_PARTY_LICENSES.txt")

    print("3/5 — Recherche des outils Windows SDK (makeappx.exe, makepri.exe)...")
    makeappx = find_sdk_tool("makeappx.exe")
    makepri = find_sdk_tool("makepri.exe")
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    out_msix = DIST_DIR / f"SwissTools_{version}_x64.msix"

    if makeappx is None or makepri is None:
        missing = ", ".join(
            name for name, tool in [("makeappx.exe", makeappx), ("makepri.exe", makepri)] if tool is None
        )
        print("\n[INFO] Dossier MSIX prêt dans :", staging)
        print(f"[ACTION REQUISE] Outil(s) Windows SDK manquant(s) : {missing}")
        print("Installez le Windows SDK avec :")
        print("  winget install --id Microsoft.WindowsSDK.10.0.26100 -e")
        print("Puis relancez :")
        print("  .\\.venv\\Scripts\\python.exe build_msix.py --skip-pyinstaller")
        return

    print(f"4/5 — Génération de resources.pri avec {makepri}...")
    build_resources_pri(staging, makepri)

    print(f"5/5 — Empaquetage MSIX avec {makeappx}...")
    subprocess.check_call(
        [str(makeappx), "pack", "/d", str(staging), "/p", str(out_msix), "/o"]
    )
    size_mb = out_msix.stat().st_size / (1024 * 1024)
    print(f"\nPackage MSIX généré avec succès : {out_msix} ({size_mb:.1f} Mo)")
    print("Note : Pour le Microsoft Store, vous pouvez téléverser ce fichier .msix tel quel")
    print("(Microsoft le signe automatiquement lors de la publication).")


if __name__ == "__main__":
    skip = "--skip-pyinstaller" in sys.argv
    build_msix(skip_pyinstaller=skip)
