"""Main window: drop area -> project dialog -> progress view -> done view."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core import settings
from ..core.orchestrator import IngestMode, IngestRequest, IngestSummary, Orchestrator
from ..resolve import project as resolve_project
from ..resolve.connection import ResolveBootstrapError, ResolveNotRunningError, connect
from .drop_area import DropArea
from .progress_view import ProgressView
from .project_dialog import IngestMode as DialogMode
from .project_dialog import ProjectDialog


class DoneView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DoneView")
        self._title = QLabel("Ingest complete", self)
        self._title.setObjectName("DoneTitle")
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._detail = QLabel("", self)
        self._detail.setObjectName("DoneDetail")
        self._detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._detail.setWordWrap(True)

        self.reveal_btn = QPushButton("Reveal in Finder", self)
        self.new_btn = QPushButton("New ingest", self)
        self.new_btn.setDefault(True)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.reveal_btn)
        buttons.addWidget(self.new_btn)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 28)
        layout.setSpacing(16)
        layout.addStretch(1)
        layout.addWidget(self._title)
        layout.addWidget(self._detail)
        layout.addSpacing(8)
        layout.addLayout(buttons)
        layout.addStretch(1)

    def set_summary(self, summary: IngestSummary | None, *, cancelled: bool = False,
                    error: str | None = None) -> None:
        if error:
            self._title.setText("Ingest failed")
            self._detail.setText(error)
            return
        if cancelled or (summary and summary.cancelled):
            self._title.setText("Ingest cancelled")
            self._detail.setText(
                "Partial files remain on disk. You can drag the same footage again to resume."
            )
            return
        assert summary is not None
        bits = [f"{summary.num_linked} clip(s) imported and proxied"]
        if summary.num_failed:
            bits.append(f"{summary.num_failed} failed")
        num_paired = sum(1 for c in summary.clips if c.paired_audio_source is not None)
        if num_paired:
            bits.append(f"{num_paired} paired with external audio")
        self._title.setText("Ingest complete")
        self._detail.setText(" · ".join(bits) + f"\n{summary.project_paths.root}")


class MainWindow(QMainWindow):
    PAGE_DROP = 0
    PAGE_PROGRESS = 1
    PAGE_DONE = 2

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Cardhand")
        self.resize(820, 560)
        self.setMinimumSize(680, 480)

        self._drop = DropArea(self)
        self._progress = ProgressView(self)
        self._done = DoneView(self)

        self._stack = QStackedWidget(self)
        self._stack.addWidget(self._drop)
        self._stack.addWidget(self._progress)
        self._stack.addWidget(self._done)
        self.setCentralWidget(self._stack)

        self._settings = settings.load()
        self._dropped_paths: list[Path] = []
        self._project_root: Path | None = None
        self._orchestrator = Orchestrator(self)

        # wire signals
        self._drop.pathsDropped.connect(self._on_paths_dropped)
        self._progress.cancel_clicked.connect(self._on_cancel)
        self._done.new_btn.clicked.connect(self._reset_to_drop)
        self._done.reveal_btn.clicked.connect(self._reveal_in_finder)

        self._orchestrator.stage_changed.connect(self._progress.on_stage_changed)
        self._orchestrator.clip_added.connect(self._progress.on_clip_added)
        self._orchestrator.clip_status.connect(self._progress.on_clip_status)
        self._orchestrator.clip_paired.connect(self._progress.on_clip_paired)
        self._orchestrator.overall_progress.connect(self._progress.on_overall_progress)
        self._orchestrator.finished.connect(self._on_finished)
        self._orchestrator.failed.connect(self._on_failed)

    # --- handlers ---

    def _on_paths_dropped(self, paths: list[Path]) -> None:
        self._dropped_paths = paths
        suggested = _suggest_project_name(paths)
        last_dest = Path(self._settings.last_destination) if self._settings.last_destination else None

        try:
            connect()
            existing = resolve_project.list_projects()
        except (ResolveBootstrapError, ResolveNotRunningError) as exc:
            QMessageBox.critical(self, "Resolve not reachable", str(exc))
            return

        dialog = ProjectDialog(suggested, last_dest, existing, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        choice = dialog.choice()
        self._settings.last_destination = str(choice.destination)
        settings.save(self._settings)

        # Switch to progress view, kick off ingest
        self._progress.reset()
        self._stack.setCurrentIndex(self.PAGE_PROGRESS)
        request = IngestRequest(
            project_name=choice.project_name,
            destination=choice.destination,
            sources=paths,
            mode=IngestMode.CREATE if choice.mode == DialogMode.CREATE else IngestMode.ADD,
            workers=self._settings.workers(),
        )
        self._project_root = choice.destination / choice.project_name
        try:
            self._orchestrator.start(request)
        except Exception as exc:
            self._on_failed(f"{type(exc).__name__}: {exc}")

    def _on_cancel(self) -> None:
        self._progress.mark_cancelling()
        self._orchestrator.cancel()

    def _on_finished(self, summary: IngestSummary) -> None:
        self._done.set_summary(summary, cancelled=summary.cancelled)
        self._stack.setCurrentIndex(self.PAGE_DONE)

    def _on_failed(self, error: str) -> None:
        self._done.set_summary(None, error=error)
        self._stack.setCurrentIndex(self.PAGE_DONE)
        QMessageBox.critical(self, "Ingest failed", error)

    def _reset_to_drop(self) -> None:
        self._dropped_paths = []
        self._project_root = None
        self._stack.setCurrentIndex(self.PAGE_DROP)

    def _reveal_in_finder(self) -> None:
        if not self._project_root:
            return
        # `open` is the most reliable way to reveal a folder in Finder on macOS.
        try:
            subprocess.run(["open", str(self._project_root)], check=False)
        except Exception:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._project_root)))


def _suggest_project_name(paths: list[Path]) -> str:
    """Pick a reasonable default project name from the dropped items."""
    if len(paths) == 1 and paths[0].is_dir():
        return paths[0].name
    if paths:
        return paths[0].parent.name or "Untitled"
    return "Untitled"
