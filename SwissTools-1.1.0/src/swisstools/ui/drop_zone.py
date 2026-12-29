"""Zone interactive de glisser-déposer (fichiers et dossiers multiples) avec badges de formats lisibles."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent, QMouseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout


class DropZone(QFrame):
    files_dropped = Signal(list)
    clicked = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(134)
        self.setMaximumHeight(156)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(8)

        self.title_label = QLabel("Glissez-déposez vos fichiers ou dossiers ici")
        self.title_label.setObjectName("DropTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Badges lisibles regroupés par famille de fichiers (2 lignes aérées)
        badges_col = QVBoxLayout()
        badges_col.setSpacing(6)
        badges_col.setAlignment(Qt.AlignmentFlag.AlignCenter)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        row1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row1.addWidget(self._make_chip("PDF · DOCX · TXT · MD · HTML", "#ef4444", "rgba(239, 68, 68, 0.16)"))
        row1.addWidget(self._make_chip("JPG · PNG · WEBP · HEIC · AVIF · ICO · TIFF · BMP · GIF", "#f59e0b", "rgba(245, 158, 11, 0.16)"))
        row1.addWidget(self._make_chip("XLSX · CSV · JSON", "#10b981", "rgba(16, 185, 129, 0.16)"))

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row2.addWidget(self._make_chip("ZIP · 7Z", "#14b8a6", "rgba(20, 184, 166, 0.16)"))
        row2.addWidget(self._make_chip("MP3 · WAV · OGG · FLAC · M4A · AAC · WMA · OPUS", "#ec4899", "rgba(236, 72, 153, 0.16)"))
        row2.addWidget(self._make_chip("MP4 · MKV · WEBM · AVI · MOV · WMV · FLV", "#818cf8", "rgba(99, 102, 241, 0.18)"))

        badges_col.addLayout(row1)
        badges_col.addLayout(row2)

        self.click_label = QLabel("ou cliquez n'importe où dans ce cadre pour parcourir votre ordinateur")
        self.click_label.setStyleSheet(
            "color: #fca5a5; font-size: 12px; font-weight: 600; background: transparent;"
        )
        self.click_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(self.title_label)
        layout.addLayout(badges_col)
        layout.addWidget(self.click_label)

    @staticmethod
    def _make_chip(text: str, accent_hex: str, bg_rgba: str) -> QLabel:
        chip = QLabel(text)
        chip.setStyleSheet(
            f"background-color: {bg_rgba};"
            f"color: #f8fafc;"
            f"border: 1px solid {accent_hex};"
            "border-radius: 9px;"
            "padding: 3px 9px;"
            "font-size: 10.5px;"
            "font-weight: 700;"
        )
        chip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        return chip

    def _set_dragging(self, active: bool) -> None:
        self.setProperty("dragging", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            self._set_dragging(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._set_dragging(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self._set_dragging(False)
        paths: list[Path] = []
        for url in event.mimeData().urls():
            if url.isLocalFile():
                paths.append(Path(url.toLocalFile()))
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
