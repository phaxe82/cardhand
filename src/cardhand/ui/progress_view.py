"""Progress view: overall bar + stage label + per-clip rows.

Listens to Orchestrator signals via slots set up from `MainWindow`.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


_STATUS_LABEL = {
    "pending": "Waiting",
    "copying": "Copying",
    "copied": "Copied",
    "imported": "Imported",
    "transcoding": "Proxy",
    "linked": "Linked",
    "failed": "Failed",
    "skipped": "Audio (skipped)",
}


class ClipRow(QWidget):
    def __init__(self, display_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ClipRow")
        self._name = QLabel(display_name, self)
        self._name.setObjectName("ClipName")
        self._status = QLabel("Waiting", self)
        self._status.setObjectName("ClipStatus")
        self._pairing = QLabel("", self)
        self._pairing.setObjectName("ClipPairing")
        self._pairing.setVisible(False)
        self._bar = QProgressBar(self)
        self._bar.setRange(0, 1000)
        self._bar.setValue(0)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(4)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(self._name, 1)
        top.addWidget(self._status, 0)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)
        layout.addLayout(top)
        layout.addWidget(self._pairing)
        layout.addWidget(self._bar)

    def update_status(self, status: str, progress: float) -> None:
        self._status.setText(_STATUS_LABEL.get(status, status))
        self._bar.setValue(int(max(0.0, min(1.0, progress)) * 1000))
        self.setProperty("status", status)
        self.style().unpolish(self)
        self.style().polish(self)

    def set_paired_audio(self, audio_name: str) -> None:
        self._pairing.setText(f"↪ {audio_name}")
        self._pairing.setVisible(True)


class ProgressView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ProgressView")

        self._stage = QLabel("Preparing…", self)
        self._stage.setObjectName("StageLabel")

        self._overall = QProgressBar(self)
        self._overall.setRange(0, 1000)
        self._overall.setValue(0)
        self._overall.setTextVisible(False)
        self._overall.setFixedHeight(8)

        self._cancel_btn = QPushButton("Cancel", self)
        self._cancel_btn.setObjectName("CancelButton")

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.addWidget(self._stage, 1)
        header_row.addWidget(self._cancel_btn, 0)

        self._rows_container = QWidget(self)
        self._rows_layout = QVBoxLayout(self._rows_container)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(4)
        self._rows_layout.addStretch(1)

        scroll = QScrollArea(self)
        scroll.setWidget(self._rows_container)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setObjectName("ClipScroll")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        layout.addLayout(header_row)
        layout.addWidget(self._overall)
        layout.addWidget(scroll, 1)

        self._rows: dict[str, ClipRow] = {}

    @property
    def cancel_clicked(self):
        return self._cancel_btn.clicked

    # --- slot handlers ---

    def reset(self) -> None:
        for row in self._rows.values():
            row.deleteLater()
        self._rows.clear()
        self._stage.setText("Preparing…")
        self._overall.setValue(0)
        self._cancel_btn.setEnabled(True)
        self._cancel_btn.setText("Cancel")

    def on_stage_changed(self, label: str) -> None:
        self._stage.setText(label)

    def on_clip_added(self, clip_id: str, display_name: str) -> None:
        if clip_id in self._rows:
            return
        row = ClipRow(display_name, self._rows_container)
        # Insert before the stretch at the end.
        self._rows_layout.insertWidget(self._rows_layout.count() - 1, row)
        self._rows[clip_id] = row

    def on_clip_status(self, clip_id: str, status: str, progress: float) -> None:
        row = self._rows.get(clip_id)
        if row:
            row.update_status(status, progress)

    def on_clip_paired(self, clip_id: str, audio_name: str) -> None:
        row = self._rows.get(clip_id)
        if row:
            row.set_paired_audio(audio_name)

    def on_overall_progress(self, pct: float) -> None:
        self._overall.setValue(int(max(0.0, min(1.0, pct)) * 1000))

    def mark_cancelling(self) -> None:
        self._cancel_btn.setEnabled(False)
        self._cancel_btn.setText("Cancelling…")
        self._stage.setText("Cancelling…")
