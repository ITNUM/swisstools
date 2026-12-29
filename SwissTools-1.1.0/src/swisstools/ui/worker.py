"""Threads d'exécution en arrière-plan pour ne jamais bloquer l'interface SwissTools."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal

from ..converters.base import (
    CancelCheck,
    ConversionOptions,
    ConversionResult,
    ProgressCallback,
)
from ..converters.image_converter import merge_images_to_pdf
from ..converters.registry import convert_file


@dataclass
class BatchItem:
    row_id: str
    input_path: Path
    target_format: str
    archive_password: str | None = None


class ConversionWorker(QThread):
    item_started = Signal(str)
    item_progress = Signal(str, int, str)
    item_finished = Signal(str, object)  # row_id, ConversionResult
    overall_progress = Signal(int, int)  # completed, total
    batch_finished = Signal(int, int, bool)  # success_count, error_count, cancelled

    def __init__(self, items: list[BatchItem], options: ConversionOptions, parent=None) -> None:
        super().__init__(parent)
        self._items = items
        self._options = options
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def run(self) -> None:
        total = len(self._items)
        success_count = 0
        error_count = 0

        for idx, item in enumerate(self._items):
            if self._cancel_event.is_set():
                break

            self.item_started.emit(item.row_id)

            def _progress(pct: int, msg: str, rid: str = item.row_id) -> None:
                self.item_progress.emit(rid, pct, msg)

            item_opts = self._options
            if item.archive_password is not None:
                from dataclasses import replace

                item_opts = replace(self._options, archive_password=item.archive_password)

            try:
                result = convert_file(
                    input_path=item.input_path,
                    target_format=item.target_format,
                    options=item_opts,
                    progress_cb=_progress,
                    cancel_check=self.is_cancelled,
                )
            finally:
                # Ne pas conserver inutilement le mot de passe en mémoire après traitement
                item.archive_password = None

            if result.success:
                success_count += 1
            else:
                error_count += 1

            self.item_finished.emit(item.row_id, result)
            self.overall_progress.emit(idx + 1, total)

        self.batch_finished.emit(success_count, error_count, self._cancel_event.is_set())


class MergePdfWorker(QThread):
    progress = Signal(int, str)
    finished_merge = Signal(object)  # ConversionResult

    def __init__(self, image_paths: list[Path], output_path: Path, options: ConversionOptions, parent=None) -> None:
        super().__init__(parent)
        self._image_paths = image_paths
        self._output_path = output_path
        self._options = options
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            res = merge_images_to_pdf(
                self._image_paths,
                self._output_path,
                self._options,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
                cancel_check=self._cancel_event.is_set,
            )
        except Exception as exc:
            res = ConversionResult(
                success=False,
                input_path=self._image_paths[0],
                target_format="pdf",
                error=str(exc),
            )
        self.finished_merge.emit(res)


class TaskWorker(QThread):
    """Worker générique pour les actions ponctuelles (fusion/découpage/compression/rotation PDF, création d'archive)."""

    progress = Signal(int, str)
    finished_task = Signal(object)  # ConversionResult

    def __init__(
        self,
        fn: Callable[[ProgressCallback, CancelCheck], ConversionResult],
        fallback_path: Path,
        fallback_format: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._fn = fn
        self._fallback_path = fallback_path
        self._fallback_format = fallback_format
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            res = self._fn(
                lambda pct, msg: self.progress.emit(pct, msg),
                self._cancel_event.is_set,
            )
        except Exception as exc:
            res = ConversionResult(
                success=False,
                input_path=self._fallback_path,
                target_format=self._fallback_format,
                error=str(exc),
            )
        self.finished_task.emit(res)
