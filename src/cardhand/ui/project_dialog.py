"""Modal sheet asking the user where to put the project and what to call it.

Two modes:
  • Create new project — type a name. Fails if the name already exists in Resolve.
  • Add to existing project — pick from a combo of Resolve projects.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


class IngestMode(Enum):
    CREATE = "create"
    ADD = "add"


@dataclass
class ProjectChoice:
    mode: IngestMode
    project_name: str
    destination: Path


class ProjectDialog(QDialog):
    PAGE_CREATE = 0
    PAGE_ADD = 1

    def __init__(
        self,
        suggested_name: str,
        last_destination: Path | None,
        existing_projects: list[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("New ingest")
        self.setModal(True)
        self.setMinimumWidth(520)

        # --- header ---
        title = QLabel("New ingest", self)
        title.setObjectName("DialogTitle")
        subtitle = QLabel("Where should this footage go?", self)
        subtitle.setObjectName("DialogSubtitle")
        subtitle.setWordWrap(True)

        # --- mode (segmented) ---
        self._seg_create = self._make_segment("New project", "left", checked=True)
        self._seg_add = self._make_segment("Add to existing", "right")
        if not existing_projects:
            self._seg_add.setEnabled(False)
            self._seg_add.setToolTip("No projects in Resolve's current library folder.")

        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self._mode_group.addButton(self._seg_create, self.PAGE_CREATE)
        self._mode_group.addButton(self._seg_add, self.PAGE_ADD)

        seg_row = QHBoxLayout()
        seg_row.setContentsMargins(0, 0, 0, 0)
        seg_row.setSpacing(0)
        seg_row.addWidget(self._seg_create)
        seg_row.addWidget(self._seg_add)
        seg_row.addStretch(1)

        # --- project name / existing ---
        self._name = QLineEdit(suggested_name, self)
        self._name.setPlaceholderText("Project name")

        self._existing = QComboBox(self)
        self._existing.addItems(existing_projects)
        if not existing_projects:
            self._existing.addItem("(no projects available)")
            self._existing.setEnabled(False)

        self._project_stack = QStackedWidget(self)
        self._project_stack.addWidget(self._name)
        self._project_stack.addWidget(self._existing)
        self._project_stack.setCurrentIndex(self.PAGE_CREATE)

        # --- destination pill ---
        self._destination: Path | None = last_destination
        self._dest_label = QLabel(self._dest_label_text(), self)
        self._dest_label.setObjectName("DestPath")
        self._dest_label.setWordWrap(True)

        choose_btn = QPushButton("Choose…", self)
        choose_btn.setObjectName("SecondaryBtn")
        choose_btn.setAutoDefault(False)
        choose_btn.clicked.connect(self._pick_destination)

        dest_pill = QWidget(self)
        dest_pill.setObjectName("DestPill")
        dest_layout = QHBoxLayout(dest_pill)
        dest_layout.setContentsMargins(14, 8, 8, 8)
        dest_layout.setSpacing(12)
        dest_layout.addWidget(self._dest_label, 1)
        dest_layout.addWidget(choose_btn, 0)

        # --- codec (read-only meta) ---
        codec_label = QLabel("ProRes Proxy 1080p", self)
        codec_label.setObjectName("CodecLabel")

        # --- buttons ---
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok,
            parent=self,
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Start ingest")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        self._buttons = buttons

        divider = QFrame(self)
        divider.setObjectName("DialogDivider")
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFixedHeight(1)

        # --- assemble ---
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 22)
        layout.setSpacing(0)
        layout.addWidget(title)
        layout.addSpacing(2)
        layout.addWidget(subtitle)
        layout.addSpacing(22)
        layout.addWidget(self._section_label("Mode"))
        layout.addLayout(seg_row)
        layout.addSpacing(20)
        layout.addWidget(self._section_label("Project"))
        layout.addWidget(self._project_stack)
        layout.addSpacing(20)
        layout.addWidget(self._section_label("Destination"))
        layout.addWidget(dest_pill)
        layout.addSpacing(20)
        layout.addWidget(self._section_label("Proxy codec"))
        layout.addWidget(codec_label)
        layout.addSpacing(24)
        layout.addWidget(divider)
        layout.addSpacing(14)
        layout.addWidget(buttons)

        # wiring
        self._mode_group.idClicked.connect(self._on_mode_changed)
        self._name.textChanged.connect(self._update_ok_state)
        self._existing.currentTextChanged.connect(self._update_ok_state)

        self._update_ok_state()

    # --- public ---

    def choice(self) -> ProjectChoice:
        assert self._destination is not None
        if self._mode_group.checkedId() == self.PAGE_CREATE:
            mode = IngestMode.CREATE
            name = self._name.text().strip()
        else:
            mode = IngestMode.ADD
            name = self._existing.currentText().strip()
        return ProjectChoice(mode=mode, project_name=name, destination=self._destination)

    # --- internals ---

    def _make_segment(self, text: str, side: str, *, checked: bool = False) -> QPushButton:
        btn = QPushButton(text, self)
        btn.setObjectName("SegBtn")
        btn.setProperty("seg", side)
        btn.setCheckable(True)
        btn.setChecked(checked)
        btn.setAutoDefault(False)
        btn.setFlat(False)
        return btn

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text.upper(), self)
        lbl.setObjectName("SectionLabel")
        return lbl

    def _dest_label_text(self) -> str:
        if self._destination is None:
            return "Choose a parent folder…"
        return str(self._destination)

    def _pick_destination(self) -> None:
        start = str(self._destination) if self._destination else str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "Pick a parent folder", start)
        if chosen:
            self._destination = Path(chosen)
            self._dest_label.setText(self._dest_label_text())
            self._dest_label.setProperty("placeholder", False)
            self._dest_label.style().unpolish(self._dest_label)
            self._dest_label.style().polish(self._dest_label)
            self._update_ok_state()

    def _on_mode_changed(self, _id: int) -> None:
        self._project_stack.setCurrentIndex(self._mode_group.checkedId())
        self._update_ok_state()

    def _update_ok_state(self) -> None:
        ok_btn = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        has_dest = self._destination is not None
        if self._mode_group.checkedId() == self.PAGE_CREATE:
            has_project = bool(self._name.text().strip())
        else:
            has_project = (
                self._existing.isEnabled() and bool(self._existing.currentText().strip())
            )
        ok_btn.setEnabled(has_project and has_dest)

    def _on_accept(self) -> None:
        if self._destination is None:
            return
        self.accept()
