import threading

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..core import AppError, log


class Job(QThread):
    """Runs fn(progress, cancel) off the UI thread."""
    progress = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn, self.cancel = fn, threading.Event()

    def run(self):
        try:
            self.done.emit(self.fn(self.progress.emit, self.cancel))
        except AppError as exc:
            self.failed.emit(str(exc))
        except MemoryError:
            self.failed.emit("Not enough memory to finish this step.")
        except Exception:
            log.exception("job failed")
            self.failed.emit("An unexpected error occurred. See the log file for details.")


def label(text="", name="", wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)      # file names must never be read as HTML
    w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text, slot=None, primary=False, tip=""):
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    if slot:
        b.clicked.connect(lambda *_: slot())
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def card(*items, spacing=8):
    frame = QFrame()
    frame.setObjectName("card")
    box = QVBoxLayout(frame)
    box.setContentsMargins(14, 12, 14, 12)
    box.setSpacing(spacing)
    for item in items:
        if isinstance(item, QHBoxLayout):
            box.addLayout(item)
        else:
            box.addWidget(item)
    return frame


def row(*items, stretch=True):
    box = QHBoxLayout()
    for item in items:
        box.addWidget(item)
    if stretch:
        box.addStretch()
    return box
