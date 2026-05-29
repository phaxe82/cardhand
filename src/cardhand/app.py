"""QApplication bootstrap, app metadata, and global stylesheet."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication

from .ui.main_window import MainWindow


APP_NAME = "Cardhand"
APP_ORG = "MediaMap"
APP_BUNDLE_ID = "com.mediamap.cardhand"


# Single accent color used across the UI. Picked to read on both light and dark
# backgrounds. Override at runtime by changing this constant.
ACCENT = "#3F8CFF"


def _stylesheet(is_dark: bool) -> str:
    bg = "#1C1C1E" if is_dark else "#F6F6F8"
    card = "#2A2A2D" if is_dark else "#FFFFFF"
    border = "#3A3A3D" if is_dark else "#E4E4E8"
    text = "#F2F2F4" if is_dark else "#1A1A1F"
    muted = "#9A9AA0" if is_dark else "#6B6B72"
    danger = "#FF453A"
    success = "#34C759"

    return f"""
    QMainWindow, QWidget {{
        background-color: {bg};
        color: {text};
        font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
        font-size: 13px;
    }}
    QLabel {{
        background-color: transparent;
    }}

    #DropArea {{
        background-color: {card};
        border: 2px dashed {border};
        border-radius: 18px;
        margin: 28px;
    }}
    #DropArea[dragOver="true"] {{
        border-color: {ACCENT};
        background-color: {card};
    }}
    #DropTitle {{
        font-size: 24px;
        font-weight: 600;
        color: {text};
    }}
    #DropSubtitle {{
        color: {muted};
        font-size: 14px;
    }}
    #DropHint {{
        color: {muted};
        font-size: 11px;
        padding-top: 4px;
    }}

    #StageLabel {{
        font-size: 18px;
        font-weight: 600;
    }}
    QProgressBar {{
        background-color: {border};
        border: none;
        border-radius: 4px;
    }}
    QProgressBar::chunk {{
        background-color: {ACCENT};
        border-radius: 4px;
    }}
    #ClipScroll {{
        background: transparent;
    }}
    #ClipRow {{
        background-color: {card};
        border: 1px solid {border};
        border-radius: 10px;
    }}
    #ClipRow[status="linked"] {{
        border-color: {success};
    }}
    #ClipRow[status="failed"] {{
        border-color: {danger};
    }}
    #ClipName {{
        font-weight: 500;
    }}
    #ClipStatus {{
        color: {muted};
        font-size: 12px;
    }}
    #ClipPairing {{
        color: {ACCENT};
        font-size: 11px;
    }}

    QPushButton {{
        background-color: {card};
        color: {text};
        border: 1px solid {border};
        border-radius: 8px;
        padding: 7px 16px;
        min-width: 88px;
    }}
    QPushButton:hover {{
        border-color: {ACCENT};
    }}
    QPushButton:default, QPushButton[default="true"] {{
        background-color: {ACCENT};
        color: white;
        border: none;
    }}
    QPushButton:default:hover, QPushButton[default="true"]:hover {{
        background-color: {ACCENT};
    }}
    QPushButton:disabled {{
        color: {muted};
    }}

    QLineEdit {{
        background-color: {card};
        color: {text};
        border: 1px solid {border};
        border-radius: 6px;
        padding: 6px 8px;
        selection-background-color: {ACCENT};
    }}
    QLineEdit:focus {{
        border-color: {ACCENT};
    }}

    #DestPath {{
        color: {muted};
        font-family: -apple-system, "SF Mono", "Menlo", monospace;
        font-size: 12px;
    }}
    #CodecLabel {{
        color: {muted};
    }}

    QDialog {{
        background-color: {bg};
    }}
    #DialogTitle {{
        font-size: 20px;
        font-weight: 600;
        color: {text};
    }}
    #DialogSubtitle {{
        color: {muted};
        font-size: 13px;
    }}
    #SectionLabel {{
        color: {muted};
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1.5px;
        padding-bottom: 6px;
    }}
    #SegBtn {{
        background-color: {card};
        color: {text};
        border: 1px solid {border};
        border-radius: 0;
        padding: 7px 18px;
        min-width: 130px;
    }}
    #SegBtn[seg="left"] {{
        border-top-left-radius: 8px;
        border-bottom-left-radius: 8px;
    }}
    #SegBtn[seg="right"] {{
        border-top-right-radius: 8px;
        border-bottom-right-radius: 8px;
        border-left: none;
    }}
    #SegBtn:hover:!checked {{
        border-color: {ACCENT};
    }}
    #SegBtn:checked {{
        background-color: {ACCENT};
        color: white;
        border-color: {ACCENT};
    }}
    #SegBtn:disabled {{
        color: {muted};
        background-color: {bg};
    }}
    #DestPill {{
        background-color: {card};
        border: 1px solid {border};
        border-radius: 10px;
    }}
    #DialogDivider {{
        background-color: {border};
        border: none;
    }}
    #SecondaryBtn {{
        min-width: 0;
        padding: 5px 14px;
    }}

    #DoneTitle {{
        font-size: 24px;
        font-weight: 600;
    }}
    #DoneDetail {{
        color: {muted};
        font-size: 14px;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
    }}
    QScrollBar::handle:vertical {{
        background: {border};
        border-radius: 5px;
        min-height: 24px;
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{
        width: 0; height: 0;
    }}
    """


def _is_dark(app: QApplication) -> bool:
    p = app.palette()
    return p.color(QPalette.ColorRole.Window).value() < 128


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ORG)
    app.setOrganizationDomain("mediamap.tv")
    app.setApplicationDisplayName(APP_NAME)

    app.setStyleSheet(_stylesheet(_is_dark(app)))

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
