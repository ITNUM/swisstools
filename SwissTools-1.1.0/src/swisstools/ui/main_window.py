"""Fenêtre principale moderne de l'application SwissTools."""

from __future__ import annotations

import os
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QDragEnterEvent, QDropEvent, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__, __version__
from ..converters.archive_converter import create_archive, is_archive_encrypted
from ..converters.base import ConversionOptions, ConversionResult
from ..converters.pdf_tools import compress_pdf, merge_pdfs, rotate_pdf, split_pdf
from ..formats import (
    FORMATS,
    canonical_ext,
    get_default_target,
    get_format_info,
    get_supported_filter_string,
    get_target_formats,
    get_target_label,
    is_supported_input,
)
from .drop_zone import DropZone
from .styles import build_dark_stylesheet
from .worker import BatchItem, ConversionWorker, MergePdfWorker, TaskWorker


def _human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("o", "Ko", "Mo", "Go"):
        if size < 1024.0 or unit == "Go":
            return f"{size:.0f} {unit}" if unit == "o" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{num_bytes} o"


def _open_path_in_explorer(path: Path) -> None:
    if not path.exists():
        return
    target = path if path.is_dir() else path.parent
    if not target.is_dir():
        return
    if os.name == "nt":
        if path.is_file():
            subprocess.Popen(["explorer", "/select,", str(path.resolve())])
        else:
            os.startfile(str(target.resolve()))  # type: ignore[attr-defined]
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.resolve())))


@dataclass
class QueueEntry:
    row_id: str
    path: Path
    combo: QComboBox
    progress_bar: QProgressBar
    status_label: QLabel
    open_btn: QPushButton
    remove_btn: QPushButton
    last_output: Optional[Path] = None


class MainWindow(QMainWindow):
    def __init__(self, icon_path: Optional[Path] = None, logo_path: Optional[Path] = None) -> None:
        super().__init__()
        self.setWindowTitle(f"{__app_name__} v{__version__} — Convertisseur de fichiers portable")
        self.resize(1120, 770)
        self.setMinimumSize(960, 660)
        self.setAcceptDrops(True)

        self._logo_path = logo_path
        if icon_path and icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        assets_dir = icon_path.parent if icon_path and icon_path.exists() else (
            logo_path.parent if logo_path and logo_path.exists() else None
        )
        self.setStyleSheet(build_dark_stylesheet(assets_dir))

        self._entries: dict[str, QueueEntry] = {}
        self._row_order: list[str] = []
        self._worker: Optional[ConversionWorker] = None
        self._merge_worker: Optional[MergePdfWorker] = None
        self._task_worker: Optional[TaskWorker] = None
        self._last_output_dir: Optional[Path] = None
        self._custom_output_dir: Optional[Path] = None

        self._build_ui()
        self._refresh_controls()

    # ------------------------------------------------------------------
    # Construction de l'interface
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(13)

        # 1. En-tête
        header_row = QHBoxLayout()
        header_row.setSpacing(10)

        if self._logo_path and self._logo_path.exists():
            logo_lbl = QLabel()
            pix = QPixmap(str(self._logo_path)).scaled(
                48,
                48,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            logo_lbl.setPixmap(pix)
            logo_lbl.setFixedSize(50, 50)
            logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            logo_lbl.setStyleSheet("background: transparent;")
            header_row.addWidget(logo_lbl)

        title_line = QHBoxLayout()
        title_line.setSpacing(10)
        title_line.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        app_title = QLabel(__app_name__)
        app_title.setObjectName("AppTitle")
        badge = QLabel("Portable · 100% hors-ligne")
        badge.setObjectName("BadgePortable")
        title_line.addWidget(app_title)
        title_line.addWidget(badge)
        title_line.addStretch()

        header_row.addLayout(title_line, stretch=1)

        self.btn_add_files = QPushButton("+ Fichiers")
        self.btn_add_files.clicked.connect(self._browse_files)
        self.btn_add_folder = QPushButton("+ Dossier")
        self.btn_add_folder.clicked.connect(self._browse_folder)

        # Menu Outils PDF avancés
        self.btn_pdf_tools = QPushButton("Outils PDF ▾")
        self.btn_pdf_tools.setToolTip("Fusionner, compresser, extraire des pages ou pivoter des PDF")
        pdf_menu = QMenu(self)
        act_merge_pdf = QAction("Fusionner les PDF de la liste", self)
        act_merge_pdf.triggered.connect(self._merge_queued_pdfs)
        act_compress_pdf = QAction("Compresser un PDF", self)
        act_compress_pdf.triggered.connect(self._compress_pdf_dialog)
        act_extract_pdf = QAction("Extraire certaines pages d'un PDF", self)
        act_extract_pdf.triggered.connect(self._extract_pdf_dialog)
        act_rotate_pdf = QAction("Pivoter un PDF (90° / 180° / 270°)", self)
        act_rotate_pdf.triggered.connect(self._rotate_pdf_dialog)
        pdf_menu.addAction(act_merge_pdf)
        pdf_menu.addSeparator()
        pdf_menu.addAction(act_compress_pdf)
        pdf_menu.addAction(act_extract_pdf)
        pdf_menu.addAction(act_rotate_pdf)
        self.btn_pdf_tools.setMenu(pdf_menu)

        # Menu Archiver / Fusion images
        self.btn_archive_tools = QPushButton("Archiver ▾")
        self.btn_archive_tools.setToolTip("Compresser les fichiers de la liste en ZIP ou 7Z")
        arc_menu = QMenu(self)
        for fmt_key, fmt_lbl in [
            ("zip", "Compresser la liste en ZIP (.zip)"),
            ("7z", "Compresser la liste en 7-Zip (.7z)"),
        ]:
            act = QAction(fmt_lbl, self)
            act.triggered.connect(lambda _=False, fk=fmt_key: self._create_archive_from_queue(fk))
            arc_menu.addAction(act)
        self.btn_archive_tools.setMenu(arc_menu)

        self.btn_merge_pdf = QPushButton("Images → PDF")
        self.btn_merge_pdf.setToolTip("Fusionne toutes les images de la liste en un seul fichier PDF multi-pages")
        self.btn_merge_pdf.clicked.connect(self._merge_images_pdf)

        header_row.addWidget(self.btn_add_files)
        header_row.addWidget(self.btn_add_folder)
        header_row.addWidget(self.btn_pdf_tools)
        header_row.addWidget(self.btn_archive_tools)
        header_row.addWidget(self.btn_merge_pdf)
        root.addLayout(header_row)

        # 2. Zone de glisser-déposer
        self.drop_zone = DropZone()
        self.drop_zone.files_dropped.connect(self._handle_dropped_paths)
        self.drop_zone.clicked.connect(self._browse_files)
        root.addWidget(self.drop_zone)

        # 3. Barre d'actions par lot
        batch_bar = QHBoxLayout()
        batch_bar.setSpacing(10)

        self.queue_count_label = QLabel("File d'attente : 0 fichier")
        self.queue_count_label.setStyleSheet("font-weight: 600; color: #cbd5e1;")
        batch_bar.addWidget(self.queue_count_label)
        batch_bar.addStretch()

        apply_lbl = QLabel("Format global :")
        apply_lbl.setStyleSheet("color: #94a3b8;")
        self.global_format_combo = QComboBox()
        self.global_format_combo.setMinimumWidth(180)
        self._populate_global_format_combo()
        self.btn_apply_global = QPushButton("Appliquer aux compatibles")
        self.btn_apply_global.clicked.connect(self._apply_global_format)

        batch_bar.addWidget(apply_lbl)
        batch_bar.addWidget(self.global_format_combo)
        batch_bar.addWidget(self.btn_apply_global)
        root.addLayout(batch_bar)

        # 4. Tableau de la file d'attente
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            "Type",
            "Fichier source",
            "Taille",
            "Convertir vers",
            "Progression / Statut",
            "Actions",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(46)
        self.table.setShowGrid(False)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 84)
        self.table.setColumnWidth(2, 82)
        self.table.setColumnWidth(3, 175)
        self.table.setColumnWidth(4, 245)
        self.table.setColumnWidth(5, 86)

        root.addWidget(self.table, stretch=1)

        # 5. Carte d'options
        options_card = QFrame()
        options_card.setObjectName("Card")
        opt_layout = QVBoxLayout(options_card)
        opt_layout.setContentsMargins(14, 12, 14, 12)
        opt_layout.setSpacing(10)

        # Ligne dossier de sortie
        out_row = QHBoxLayout()
        out_row.setSpacing(8)
        out_lbl = QLabel("Dossier de sortie :")
        out_lbl.setStyleSheet("font-weight: 600; color: #cbd5e1; background: transparent;")
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setReadOnly(True)
        self.output_dir_edit.setPlaceholderText("Même dossier que chaque fichier source (par défaut)")
        self.btn_choose_out = QPushButton("Choisir...")
        self.btn_choose_out.clicked.connect(self._choose_output_dir)
        self.btn_reset_out = QPushButton("Par défaut")
        self.btn_reset_out.clicked.connect(self._reset_output_dir)

        out_row.addWidget(out_lbl)
        out_row.addWidget(self.output_dir_edit, stretch=1)
        out_row.addWidget(self.btn_choose_out)
        out_row.addWidget(self.btn_reset_out)
        opt_layout.addLayout(out_row)

        # Ligne paramètres qualité / redimensionnement / noir & blanc / DPI / audio / écrasement
        params_row = QHBoxLayout()
        params_row.setSpacing(12)

        q_lbl = QLabel("Qualité (%) :")
        q_lbl.setStyleSheet("color: #94a3b8; background: transparent;")
        self.spin_quality = QSpinBox()
        self.spin_quality.setRange(40, 100)
        self.spin_quality.setValue(90)
        self.spin_quality.setSingleStep(5)
        self.spin_quality.setFixedWidth(82)
        self.spin_quality.setFixedHeight(32)

        res_lbl = QLabel("Taille image :")
        res_lbl.setStyleSheet("color: #94a3b8; background: transparent;")
        self.combo_resize = QComboBox()
        self.combo_resize.addItem("Originale", ("orig", 0))
        self.combo_resize.addItem("Max 1920 px", ("max", 1920))
        self.combo_resize.addItem("Max 1280 px", ("max", 1280))
        self.combo_resize.addItem("Max 800 px", ("max", 800))
        self.combo_resize.addItem("Réduire à 75 %", ("pct", 75))
        self.combo_resize.addItem("Réduire à 50 %", ("pct", 50))
        self.combo_resize.setFixedWidth(128)

        self.chk_grayscale = QCheckBox("Noir & blanc")

        dpi_lbl = QLabel("DPI PDF :")
        dpi_lbl.setStyleSheet("color: #94a3b8; background: transparent;")
        self.combo_dpi = QComboBox()
        self.combo_dpi.addItems(["100", "150", "200", "300"])
        self.combo_dpi.setCurrentText("200")
        self.combo_dpi.setFixedWidth(70)

        audio_lbl = QLabel("Audio :")
        audio_lbl.setStyleSheet("color: #94a3b8; background: transparent;")
        self.combo_bitrate = QComboBox()
        self.combo_bitrate.addItems(["128k", "192k", "256k", "320k"])
        self.combo_bitrate.setCurrentText("192k")
        self.combo_bitrate.setFixedWidth(76)

        self.chk_overwrite = QCheckBox("Écraser existants")

        params_row.addWidget(q_lbl)
        params_row.addWidget(self.spin_quality)
        params_row.addWidget(res_lbl)
        params_row.addWidget(self.combo_resize)
        params_row.addWidget(self.chk_grayscale)
        params_row.addWidget(dpi_lbl)
        params_row.addWidget(self.combo_dpi)
        params_row.addWidget(audio_lbl)
        params_row.addWidget(self.combo_bitrate)
        params_row.addStretch()
        params_row.addWidget(self.chk_overwrite)
        opt_layout.addLayout(params_row)

        root.addWidget(options_card)

        # 6. Pied de page : progression globale + boutons principaux
        footer_row = QHBoxLayout()
        footer_row.setSpacing(10)

        progress_col = QVBoxLayout()
        progress_col.setSpacing(4)
        self.overall_status = QLabel("Prêt à convertir.")
        self.overall_status.setStyleSheet("color: #94a3b8; font-size: 12px;")
        self.overall_progress = QProgressBar()
        self.overall_progress.setRange(0, 100)
        self.overall_progress.setValue(0)
        self.overall_progress.setFixedHeight(20)
        progress_col.addWidget(self.overall_status)
        progress_col.addWidget(self.overall_progress)
        footer_row.addLayout(progress_col, stretch=1)

        self.btn_clear = QPushButton("Vider la liste")
        self.btn_clear.clicked.connect(self._clear_queue)

        self.btn_open_output = QPushButton("Ouvrir le dossier de sortie")
        self.btn_open_output.setObjectName("SuccessButton")
        self.btn_open_output.clicked.connect(self._open_last_output)
        self.btn_open_output.setEnabled(False)

        self.btn_convert = QPushButton("Convertir tout")
        self.btn_convert.setObjectName("PrimaryButton")
        self.btn_convert.setMinimumWidth(180)
        self.btn_convert.clicked.connect(self._on_convert_or_cancel)

        footer_row.addWidget(self.btn_clear)
        footer_row.addWidget(self.btn_open_output)
        footer_row.addWidget(self.btn_convert)
        root.addLayout(footer_row)

    def _populate_global_format_combo(self) -> None:
        self.global_format_combo.clear()
        common_targets = [
            "jpg", "png", "webp", "heic", "avif", "pdf", "docx", "txt", "md", "html",
            "xlsx", "csv", "json", "mp3", "wav", "mp4", "gif", "ico",
            "extract", "zip", "7z",
        ]
        for key in common_targets:
            if key == "extract":
                self.global_format_combo.addItem("Extraire les archives", key)
            else:
                info = FORMATS.get(key)
                label = f"{key.upper()} — {info.label}" if info else key.upper()
                self.global_format_combo.addItem(label, key)

    # ------------------------------------------------------------------
    # Glisser-déposer au niveau de la fenêtre entière
    # ------------------------------------------------------------------

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self._handle_dropped_paths(paths)
            event.acceptProposedAction()

    # ------------------------------------------------------------------
    # Gestion de la file d'attente
    # ------------------------------------------------------------------

    def _browse_files(self) -> None:
        if self._is_running():
            return
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Sélectionner des fichiers à convertir",
            "",
            get_supported_filter_string(),
        )
        if files:
            self._add_files([Path(f) for f in files])

    def _browse_folder(self) -> None:
        if self._is_running():
            return
        folder = QFileDialog.getExistingDirectory(self, "Sélectionner un dossier à importer")
        if folder:
            self._handle_dropped_paths([Path(folder)])

    def _handle_dropped_paths(self, paths: list[Path]) -> None:
        if self._is_running():
            return
        collected: list[Path] = []
        for p in paths:
            if p.is_dir():
                for child in sorted(p.rglob("*")):
                    if child.is_file() and is_supported_input(child):
                        collected.append(child)
            elif p.is_file():
                collected.append(p)
        self._add_files(collected)

    def _add_files(self, paths: list[Path]) -> None:
        existing_paths = {e.path.resolve() for e in self._entries.values()}
        unsupported: list[str] = []
        added = 0

        for p in paths:
            resolved = p.resolve()
            if resolved in existing_paths:
                continue
            if not is_supported_input(p):
                unsupported.append(p.name)
                continue
            self._insert_queue_row(p)
            existing_paths.add(resolved)
            added += 1

        self._refresh_controls()
        if added > 0:
            self.overall_status.setText(f"{added} fichier(s) ajouté(s) à la file d'attente.")
        if unsupported:
            preview = ", ".join(unsupported[:5])
            extra = f" (+{len(unsupported) - 5} autres)" if len(unsupported) > 5 else ""
            QMessageBox.information(
                self,
                "Formats non pris en charge ignorés",
                f"Les fichiers suivants n'ont pas un format supporté :\n{preview}{extra}",
            )

    def _insert_queue_row(self, path: Path) -> None:
        row_id = uuid.uuid4().hex
        row_idx = self.table.rowCount()
        self.table.insertRow(row_idx)

        info = get_format_info(path)
        ext_upper = (info.ext if info else path.suffix.lstrip(".")).upper()
        badge_color = info.badge_color if info else "#64748b"

        # Col 0 : Badge format source
        badge_wrap = QWidget()
        badge_wrap.setStyleSheet("background: transparent;")
        b_lay = QHBoxLayout(badge_wrap)
        b_lay.setContentsMargins(6, 4, 6, 4)
        b_lbl = QLabel(ext_upper)
        b_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        b_lbl.setStyleSheet(
            f"background-color: {badge_color}; color: #ffffff; font-weight: 700;"
            "font-size: 10px; border-radius: 6px; padding: 3px 6px;"
        )
        b_lay.addWidget(b_lbl)
        self.table.setCellWidget(row_idx, 0, badge_wrap)

        # Col 1 : Nom fichier
        name_item = QTableWidgetItem(path.name)
        name_item.setToolTip(str(path))
        self.table.setItem(row_idx, 1, name_item)

        # Col 2 : Taille
        try:
            size_text = _human_size(path.stat().st_size)
        except OSError:
            size_text = "—"
        size_item = QTableWidgetItem(size_text)
        size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        size_item.setForeground(Qt.GlobalColor.lightGray)
        self.table.setItem(row_idx, 2, size_item)

        # Col 3 : Format cible
        combo = QComboBox()
        targets = get_target_formats(path)
        default_target = get_default_target(path)
        for t in targets:
            combo.addItem(get_target_label(t), t)
        default_idx = combo.findData(default_target)
        if default_idx >= 0:
            combo.setCurrentIndex(default_idx)

        combo_wrap = QWidget()
        combo_wrap.setStyleSheet("background: transparent;")
        c_lay = QHBoxLayout(combo_wrap)
        c_lay.setContentsMargins(4, 4, 4, 4)
        c_lay.addWidget(combo)
        self.table.setCellWidget(row_idx, 3, combo_wrap)

        # Col 4 : Progression + statut
        prog_wrap = QWidget()
        prog_wrap.setStyleSheet("background: transparent;")
        p_lay = QVBoxLayout(prog_wrap)
        p_lay.setContentsMargins(6, 4, 6, 4)
        p_lay.setSpacing(2)
        pbar = QProgressBar()
        pbar.setRange(0, 100)
        pbar.setValue(0)
        pbar.setFixedHeight(14)
        pbar.setTextVisible(False)
        status_lbl = QLabel("En attente")
        status_lbl.setStyleSheet("color: #94a3b8; font-size: 11px; background: transparent;")
        p_lay.addWidget(pbar)
        p_lay.addWidget(status_lbl)
        self.table.setCellWidget(row_idx, 4, prog_wrap)

        # Col 5 : Boutons d'action
        act_wrap = QWidget()
        act_wrap.setStyleSheet("background: transparent;")
        a_lay = QHBoxLayout(act_wrap)
        a_lay.setContentsMargins(4, 4, 4, 4)
        a_lay.setSpacing(4)

        open_btn = QPushButton("📂")
        open_btn.setObjectName("IconButton")
        open_btn.setToolTip("Ouvrir le fichier converti dans l'Explorateur")
        open_btn.setEnabled(False)
        open_btn.clicked.connect(lambda _=False, rid=row_id: self._open_entry_output(rid))

        remove_btn = QPushButton("✕")
        remove_btn.setObjectName("IconButton")
        remove_btn.setToolTip("Retirer de la liste")
        remove_btn.clicked.connect(lambda _=False, rid=row_id: self._remove_entry(rid))

        a_lay.addWidget(open_btn)
        a_lay.addWidget(remove_btn)
        self.table.setCellWidget(row_idx, 5, act_wrap)

        self._entries[row_id] = QueueEntry(
            row_id=row_id,
            path=path,
            combo=combo,
            progress_bar=pbar,
            status_label=status_lbl,
            open_btn=open_btn,
            remove_btn=remove_btn,
        )
        self._row_order.append(row_id)

    def _remove_entry(self, row_id: str) -> None:
        if self._is_running() or row_id not in self._entries:
            return
        idx = self._row_order.index(row_id)
        self.table.removeRow(idx)
        self._row_order.pop(idx)
        del self._entries[row_id]
        self._refresh_controls()

    def _clear_queue(self) -> None:
        if self._is_running():
            return
        self.table.setRowCount(0)
        self._entries.clear()
        self._row_order.clear()
        self.overall_progress.setValue(0)
        self.overall_status.setText("Liste vidée.")
        self._refresh_controls()

    def _apply_global_format(self) -> None:
        if self._is_running():
            return
        chosen = self.global_format_combo.currentData()
        if not chosen:
            return
        updated = 0
        for rid in self._row_order:
            entry = self._entries[rid]
            idx = entry.combo.findData(chosen)
            if idx >= 0:
                entry.combo.setCurrentIndex(idx)
                updated += 1
        label = "Extraction" if chosen == "extract" else chosen.upper()
        self.overall_status.setText(f"Action « {label} » appliquée à {updated} fichier(s) compatible(s).")

    # ------------------------------------------------------------------
    # Options
    # ------------------------------------------------------------------

    def _choose_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choisir le dossier de sortie")
        if folder:
            self._custom_output_dir = Path(folder)
            self.output_dir_edit.setText(str(self._custom_output_dir))

    def _reset_output_dir(self) -> None:
        self._custom_output_dir = None
        self.output_dir_edit.clear()

    def _collect_options(self) -> ConversionOptions:
        mode, val = self.combo_resize.currentData()
        max_size = val if mode == "max" else 0
        scale_pct = val if mode == "pct" else 100
        return ConversionOptions(
            output_dir=self._custom_output_dir,
            image_quality=self.spin_quality.value(),
            image_max_size=max_size,
            image_scale_percent=scale_pct,
            image_grayscale=self.chk_grayscale.isChecked(),
            pdf_dpi=int(self.combo_dpi.currentText()),
            overwrite=self.chk_overwrite.isChecked(),
            audio_bitrate=self.combo_bitrate.currentText(),
        )

    # ------------------------------------------------------------------
    # Conversion par lots
    # ------------------------------------------------------------------

    def _is_running(self) -> bool:
        return (
            (self._worker is not None and self._worker.isRunning())
            or (self._merge_worker is not None and self._merge_worker.isRunning())
            or (self._task_worker is not None and self._task_worker.isRunning())
        )

    def _on_convert_or_cancel(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.overall_status.setText("Annulation en cours...")
            self.btn_convert.setEnabled(False)
            return
        if self._task_worker is not None and self._task_worker.isRunning():
            self._task_worker.cancel()
            self.overall_status.setText("Annulation en cours...")
            self.btn_convert.setEnabled(False)
            return

        if not self._row_order:
            return

        items: list[BatchItem] = []
        for rid in self._row_order:
            entry = self._entries[rid]
            target = entry.combo.currentData()
            if not target:
                continue

            arc_pwd: Optional[str] = None
            info = get_format_info(entry.path)
            if info and info.category == "archive" and is_archive_encrypted(entry.path):
                arc_pwd = self._ask_password_dialog(
                    "Archive protégée (AES-256)",
                    f"L'archive « {entry.path.name} » est chiffrée.\nEntrez son mot de passe pour continuer :",
                    optional=False,
                )
                if arc_pwd is None:
                    self.overall_status.setText("Conversion annulée (mot de passe requis).")
                    return

            entry.progress_bar.setValue(0)
            entry.status_label.setText("En file...")
            entry.status_label.setStyleSheet("color: #94a3b8; font-size: 11px; background: transparent;")
            entry.open_btn.setEnabled(False)
            items.append(
                BatchItem(
                    row_id=rid,
                    input_path=entry.path,
                    target_format=target,
                    archive_password=arc_pwd,
                )
            )

        if not items:
            return

        self.overall_progress.setValue(0)
        self.overall_status.setText(f"Conversion de {len(items)} fichier(s) en cours...")
        self._set_running_ui(True)

        self._worker = ConversionWorker(items, self._collect_options(), parent=self)
        self._worker.item_started.connect(self._on_item_started)
        self._worker.item_progress.connect(self._on_item_progress)
        self._worker.item_finished.connect(self._on_item_finished)
        self._worker.overall_progress.connect(self._on_overall_progress)
        self._worker.batch_finished.connect(self._on_batch_finished)
        self._worker.start()

    def _on_item_started(self, row_id: str) -> None:
        entry = self._entries.get(row_id)
        if not entry:
            return
        entry.progress_bar.setValue(5)
        entry.status_label.setText("Démarrage...")
        entry.status_label.setStyleSheet("color: #f87171; font-size: 11px; background: transparent;")

    def _on_item_progress(self, row_id: str, pct: int, msg: str) -> None:
        entry = self._entries.get(row_id)
        if not entry:
            return
        entry.progress_bar.setValue(pct)
        entry.status_label.setText(msg)

    def _on_item_finished(self, row_id: str, result: ConversionResult) -> None:
        entry = self._entries.get(row_id)
        if not entry:
            return
        if result.success:
            entry.progress_bar.setValue(100)
            entry.status_label.setText(f"✓ {result.message}")
            entry.status_label.setStyleSheet("color: #34d399; font-size: 11px; font-weight: 600; background: transparent;")
            entry.status_label.setToolTip("\n".join(str(p) for p in result.output_paths))
            if result.output_paths:
                first_out = result.output_paths[0]
                entry.last_output = first_out
                self._last_output_dir = first_out if first_out.is_dir() else first_out.parent
                entry.open_btn.setEnabled(True)
                self.btn_open_output.setEnabled(True)
        else:
            entry.progress_bar.setValue(0)
            short_err = (result.error or "Erreur inconnue").splitlines()[0][:80]
            if result.wrong_password:
                short_err = "Mot de passe incorrect"
            elif result.needs_password:
                short_err = "Mot de passe requis (AES-256)"
            entry.status_label.setText(f"✗ {short_err}")
            entry.status_label.setToolTip(result.error or "Erreur inconnue")
            entry.status_label.setStyleSheet("color: #f87171; font-size: 11px; background: transparent;")

    def _on_overall_progress(self, completed: int, total: int) -> None:
        pct = int((completed / max(total, 1)) * 100)
        self.overall_progress.setValue(pct)
        self.overall_status.setText(f"Progression : {completed} / {total} fichier(s) traité(s)...")

    def _on_batch_finished(self, success_count: int, error_count: int, cancelled: bool) -> None:
        self._set_running_ui(False)
        if cancelled:
            self.overall_status.setText(
                f"Conversion annulée — {success_count} réussi(s), {error_count} erreur(s)."
            )
        elif error_count == 0:
            self.overall_progress.setValue(100)
            self.overall_status.setText(
                f"✓ Terminé ! {success_count} fichier(s) converti(s) avec succès."
            )
        else:
            self.overall_status.setText(
                f"Terminé avec alertes : {success_count} réussi(s), {error_count} erreur(s)."
            )

    # ------------------------------------------------------------------
    # Helper d'exécution d'une tâche ponctuelle (PDF avancés / Archives)
    # ------------------------------------------------------------------

    def _run_background_task(self, title: str, status_msg: str, fallback_path: Path, fmt: str, fn) -> None:
        self._set_running_ui(True)
        self.overall_progress.setValue(5)
        self.overall_status.setText(status_msg)
        self._task_worker = TaskWorker(fn, fallback_path, fmt, parent=self)
        self._task_worker.progress.connect(
            lambda pct, msg: (self.overall_progress.setValue(pct), self.overall_status.setText(msg))
        )
        self._task_worker.finished_task.connect(lambda res, t=title: self._on_task_finished(t, res))
        self._task_worker.start()

    def _on_task_finished(self, title: str, result: ConversionResult) -> None:
        self._set_running_ui(False)
        if result.success and result.output_paths:
            self.overall_progress.setValue(100)
            first = result.output_paths[0]
            self._last_output_dir = first if first.is_dir() else first.parent
            self.btn_open_output.setEnabled(True)
            self.overall_status.setText(f"✓ {result.message}")
            QMessageBox.information(self, title, f"{result.message}\n\nEmplacement :\n{first}")
        else:
            self.overall_progress.setValue(0)
            self.overall_status.setText(f"✗ Erreur : {result.error}")
            QMessageBox.warning(self, "Erreur", f"L'opération a échoué :\n{result.error}")

    # ------------------------------------------------------------------
    # Outils PDF avancés
    # ------------------------------------------------------------------

    def _get_queued_pdfs(self) -> list[Path]:
        return [
            self._entries[rid].path
            for rid in self._row_order
            if canonical_ext(self._entries[rid].path) == "pdf"
        ]

    def _pick_single_pdf(self, dialog_title: str) -> Optional[Path]:
        pdfs = self._get_queued_pdfs()
        if len(pdfs) == 1:
            return pdfs[0]
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            dialog_title,
            str(self._custom_output_dir or ""),
            "Documents PDF (*.pdf)",
        )
        return Path(file_path) if file_path else None

    def _merge_queued_pdfs(self) -> None:
        if self._is_running():
            return
        pdfs = self._get_queued_pdfs()
        if len(pdfs) < 2:
            files, _ = QFileDialog.getOpenFileNames(
                self,
                "Sélectionner au moins 2 PDF à fusionner",
                str(self._custom_output_dir or ""),
                "Documents PDF (*.pdf)",
            )
            pdfs = [Path(f) for f in files]
            if len(pdfs) < 2:
                return

        default_dir = str(self._custom_output_dir or pdfs[0].parent)
        out_file, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le PDF fusionné",
            str(Path(default_dir) / "documents_fusionnes.pdf"),
            "Document PDF (*.pdf)",
        )
        if not out_file:
            return
        out_path = Path(out_file)
        if out_path.suffix.lower() != ".pdf":
            out_path = out_path.with_suffix(".pdf")

        self._run_background_task(
            "PDF fusionné",
            f"Fusion de {len(pdfs)} PDF...",
            pdfs[0],
            "pdf",
            lambda pcb, ccb: merge_pdfs(pdfs, out_path, pcb, ccb),
        )

    def _compress_pdf_dialog(self) -> None:
        if self._is_running():
            return
        pdf_path = self._pick_single_pdf("Choisir un PDF à compresser")
        if not pdf_path:
            return

        levels = [
            "Équilibrée (recommandée — bon compromis qualité/taille)",
            "Légère (sans perte sur les images)",
            "Forte (taille minimale — idéal pour e-mail)",
        ]
        choice, ok = QInputDialog.getItem(
            self,
            "Compresser un PDF",
            f"Niveau de compression pour « {pdf_path.name} » :",
            levels,
            0,
            False,
        )
        if not ok:
            return
        level = "medium"
        if choice.startswith("Légère"):
            level = "light"
        elif choice.startswith("Forte"):
            level = "strong"

        default_dir = str(self._custom_output_dir or pdf_path.parent)
        out_file, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le PDF compressé",
            str(Path(default_dir) / f"{pdf_path.stem}_compresse.pdf"),
            "Document PDF (*.pdf)",
        )
        if not out_file:
            return
        out_path = Path(out_file)
        if out_path.suffix.lower() != ".pdf":
            out_path = out_path.with_suffix(".pdf")

        self._run_background_task(
            "PDF compressé",
            f"Compression de {pdf_path.name}...",
            pdf_path,
            "pdf",
            lambda pcb, ccb: compress_pdf(pdf_path, out_path, level=level, progress_cb=pcb, cancel_check=ccb),
        )

    def _extract_pdf_dialog(self) -> None:
        if self._is_running():
            return
        pdf_path = self._pick_single_pdf("Choisir un PDF")
        if not pdf_path:
            return

        default_parent = self._custom_output_dir or pdf_path.parent
        ranges, ok = QInputDialog.getText(
            self,
            "Extraire des pages",
            f"Pages à extraire de « {pdf_path.name} » (ex. : 1-3, 5, 8) :",
        )
        if not ok or not ranges.strip():
            return
        out_file, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer les pages extraites",
            str(default_parent / f"{pdf_path.stem}_extrait.pdf"),
            "Document PDF (*.pdf)",
        )
        if not out_file:
            return
        out_path = Path(out_file)
        if out_path.suffix.lower() != ".pdf":
            out_path = out_path.with_suffix(".pdf")

        self._run_background_task(
            "Pages extraites",
            f"Extraction des pages de {pdf_path.name}...",
            pdf_path,
            "pdf",
            lambda pcb, ccb: split_pdf(
                pdf_path,
                out_path.parent,
                mode="extract",
                page_ranges=ranges,
                output_file=out_path,
                progress_cb=pcb,
                cancel_check=ccb,
            ),
        )

    def _rotate_pdf_dialog(self) -> None:
        if self._is_running():
            return
        pdf_path = self._pick_single_pdf("Choisir un PDF à pivoter")
        if not pdf_path:
            return

        angles = ["90° (horaire)", "180° (retournement)", "270° (anti-horaire)"]
        choice, ok = QInputDialog.getItem(
            self,
            "Pivoter un PDF",
            f"Angle de rotation pour « {pdf_path.name} » :",
            angles,
            0,
            False,
        )
        if not ok:
            return
        angle = 90 if choice.startswith("90") else (180 if choice.startswith("180") else 270)

        default_dir = str(self._custom_output_dir or pdf_path.parent)
        out_file, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le PDF pivoté",
            str(Path(default_dir) / f"{pdf_path.stem}_pivot_{angle}.pdf"),
            "Document PDF (*.pdf)",
        )
        if not out_file:
            return
        out_path = Path(out_file)
        if out_path.suffix.lower() != ".pdf":
            out_path = out_path.with_suffix(".pdf")

        self._run_background_task(
            "PDF pivoté",
            f"Rotation de {pdf_path.name} ({angle}°)...",
            pdf_path,
            "pdf",
            lambda pcb, ccb: rotate_pdf(pdf_path, out_path, angle=angle, progress_cb=pcb, cancel_check=ccb),
        )

    # ------------------------------------------------------------------
    # Création d'archive à partir de la file d'attente (AES-256 optionnel)
    # ------------------------------------------------------------------

    def _ask_password_dialog(self, title: str, message: str, *, optional: bool = False) -> Optional[str]:
        """Ouvre une boîte de dialogue sombre propre pour saisir un mot de passe d'archive."""
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.setMinimumWidth(400)
        dlg.setModal(True)

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        lbl = QLabel(message)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color: #e2e8f0; background: transparent;")
        lay.addWidget(lbl)

        pwd_edit = QLineEdit()
        pwd_edit.setEchoMode(QLineEdit.EchoMode.Password)
        pwd_edit.setPlaceholderText("Laisser vide pour ne pas chiffrer" if optional else "Mot de passe")
        lay.addWidget(pwd_edit)

        show_chk = QCheckBox("Afficher le mot de passe")
        show_chk.toggled.connect(
            lambda checked: pwd_edit.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        lay.addWidget(show_chk)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Valider")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Annuler")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)

        pwd_edit.setFocus()
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None
        return pwd_edit.text()

    def _create_archive_from_queue(self, fmt_key: str) -> None:
        if self._is_running():
            return
        files = [self._entries[rid].path for rid in self._row_order]
        if not files:
            QMessageBox.information(
                self,
                "Créer une archive",
                "Ajoutez d'abord des fichiers dans la liste pour les compresser en archive.",
            )
            return

        default_dir = str(self._custom_output_dir or files[0].parent)
        ext_filter = f"Archive {fmt_key.upper()} (*.{fmt_key})"
        out_file, _ = QFileDialog.getSaveFileName(
            self,
            f"Enregistrer l'archive {fmt_key.upper()}",
            str(Path(default_dir) / f"archive_swisstools.{fmt_key}"),
            ext_filter,
        )
        if not out_file:
            return
        out_path = Path(out_file)
        if not out_path.name.lower().endswith(f".{fmt_key}"):
            out_path = Path(f"{out_path}.{fmt_key}")

        pwd = self._ask_password_dialog(
            f"Chiffrement AES-256 ({fmt_key.upper()})",
            "Mot de passe optionnel pour chiffrer l'archive en AES-256.\nLaissez vide pour une archive normale :",
            optional=True,
        )
        if pwd is None:
            return

        enc_note = " (AES-256)" if pwd else ""
        self._run_background_task(
            "Archive créée",
            f"Compression de {len(files)} fichier(s) en {fmt_key.upper()}{enc_note}...",
            files[0],
            fmt_key,
            lambda pcb, ccb: create_archive(
                files, out_path, fmt_key, password=pwd or None, progress_cb=pcb, cancel_check=ccb
            ),
        )

    # ------------------------------------------------------------------
    # Fusion multi-images vers 1 seul PDF
    # ------------------------------------------------------------------

    def _get_queued_images(self) -> list[Path]:
        imgs: list[Path] = []
        for rid in self._row_order:
            p = self._entries[rid].path
            info = get_format_info(p)
            if info and info.category == "image":
                imgs.append(p)
        return imgs

    def _merge_images_pdf(self) -> None:
        if self._is_running():
            return
        images = self._get_queued_images()
        if len(images) < 2:
            QMessageBox.information(
                self,
                "Fusionner des images en PDF",
                "Ajoutez au moins 2 images dans la liste pour les fusionner en un seul PDF multi-pages.",
            )
            return

        default_dir = str(self._custom_output_dir or images[0].parent)
        out_file, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le PDF fusionné",
            str(Path(default_dir) / "images_fusionnees.pdf"),
            "Document PDF (*.pdf)",
        )
        if not out_file:
            return

        out_path = Path(out_file)
        if out_path.suffix.lower() != ".pdf":
            out_path = out_path.with_suffix(".pdf")

        self._set_running_ui(True)
        self.overall_progress.setValue(5)
        self.overall_status.setText(f"Fusion de {len(images)} images en PDF...")

        self._merge_worker = MergePdfWorker(images, out_path, self._collect_options(), parent=self)
        self._merge_worker.progress.connect(
            lambda pct, msg: (self.overall_progress.setValue(pct), self.overall_status.setText(msg))
        )
        self._merge_worker.finished_merge.connect(self._on_merge_finished)
        self._merge_worker.start()

    def _on_merge_finished(self, result: ConversionResult) -> None:
        self._set_running_ui(False)
        if result.success and result.output_paths:
            self.overall_progress.setValue(100)
            self._last_output_dir = result.output_paths[0].parent
            self.btn_open_output.setEnabled(True)
            self.overall_status.setText(f"✓ {result.message}")
            QMessageBox.information(self, "PDF créé", f"{result.message}\n\nEmplacement :\n{result.output_paths[0]}")
        else:
            self.overall_status.setText(f"✗ Erreur de fusion : {result.error}")
            QMessageBox.warning(self, "Erreur", f"Impossible de fusionner les images :\n{result.error}")

    # ------------------------------------------------------------------
    # Utilitaires d'état UI
    # ------------------------------------------------------------------

    def _open_entry_output(self, row_id: str) -> None:
        entry = self._entries.get(row_id)
        if entry and entry.last_output and entry.last_output.exists():
            _open_path_in_explorer(entry.last_output)

    def _open_last_output(self) -> None:
        target = self._custom_output_dir or self._last_output_dir
        if target and target.exists():
            _open_path_in_explorer(target)

    def _set_running_ui(self, running: bool) -> None:
        for w in (
            self.btn_add_files,
            self.btn_add_folder,
            self.btn_pdf_tools,
            self.btn_archive_tools,
            self.btn_merge_pdf,
            self.btn_clear,
            self.btn_apply_global,
            self.global_format_combo,
            self.btn_choose_out,
            self.btn_reset_out,
            self.spin_quality,
            self.combo_resize,
            self.chk_grayscale,
            self.combo_dpi,
            self.combo_bitrate,
            self.chk_overwrite,
            self.drop_zone,
        ):
            w.setEnabled(not running)

        for entry in self._entries.values():
            entry.combo.setEnabled(not running)
            entry.remove_btn.setEnabled(not running)

        if running:
            self.btn_convert.setObjectName("DangerButton")
            self.btn_convert.setText("Annuler")
            self.btn_convert.setEnabled(True)
        else:
            self.btn_convert.setObjectName("PrimaryButton")
            self._refresh_controls()

        self.btn_convert.style().unpolish(self.btn_convert)
        self.btn_convert.style().polish(self.btn_convert)

    def _refresh_controls(self) -> None:
        count = len(self._row_order)
        plural = "s" if count > 1 else ""
        self.queue_count_label.setText(f"File d'attente : {count} fichier{plural}")
        self.btn_convert.setText(f"Convertir tout ({count})" if count > 0 else "Convertir tout")
        self.btn_convert.setEnabled(count > 0)
        self.btn_clear.setEnabled(count > 0)
        self.btn_apply_global.setEnabled(count > 0)
        self.btn_merge_pdf.setEnabled(len(self._get_queued_images()) >= 2)
