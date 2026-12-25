from pathlib import Path

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QFileDialog, QSlider, QVBoxLayout, QWidget

from .. import picture
from ..core import app_dir
from .common import button, card, label, row


class PicturePage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.source = win, None
        self.name = label("No video chosen.", "muted", wrap=True)
        self.mode = QComboBox()
        self.mode.addItems(["AI (Real-ESRGAN, very slow)", "Quick sharpen (not AI, fast)"])
        self.strength = QSlider(Qt.Horizontal)
        self.strength.setRange(20, 100)
        self.strength.setValue(70)
        self.strength_text = label("AI strength: 70% (lower looks more natural)")
        self.strength.valueChanged.connect(lambda v: self.strength_text.setText(
            f"AI strength: {v}% (lower looks more natural)"))
        self.mode.currentIndexChanged.connect(lambda i: self.strength.setEnabled(i == 0))
        self.at = QDoubleSpinBox()
        self.at.setRange(0, 36000)
        self.at.setSuffix(" s")
        self.preview_button = button("Preview 4 seconds", self.preview)
        self.full_button = button("Enhance whole video…", self.full, primary=True)
        self.preview_button.setEnabled(False)
        self.full_button.setEnabled(False)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 20, 24, 20)
        box.addWidget(label("Picture", "h1"))
        box.addWidget(label("Makes a new, sharper video at twice the size. Sound is copied as it "
                            "is. Use the video you exported from Video Editor. It cannot bring back "
                            "detail that was lost, so an original file is always better.",
                            "muted", True))
        box.addWidget(card(row(button("Choose video…", self.choose)), self.name, self.mode,
                           self.strength_text, self.strength,
                           row(label("Preview starts at"), self.at, self.preview_button),
                           row(self.full_button)))
        box.addWidget(label("The preview shows before (left) and after (right). For long AI jobs, "
                            "keep the laptop plugged in and stop it from sleeping.", "muted", True))
        box.addStretch()

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose video", "",
                                              "Video (*.mp4 *.mov *.mkv *.webm *.avi)")
        if path:
            self.win.run_job("Inspecting", lambda p, c: (path, picture.plan(path)), self.loaded)

    def loaded(self, result):
        path, (info, w, h, fps, frames) = result
        self.source = Path(path)
        self.name.setText(f"{self.source.name}\n{w}×{h} → {w * 2}×{h * 2} · {frames} frames")
        self.preview_button.setEnabled(True)
        self.full_button.setEnabled(True)

    def options(self):
        return dict(use_ai=self.mode.currentIndex() == 0, strength=self.strength.value() / 100)

    def preview(self):
        out = app_dir() / "cache" / "picture_preview.mp4"
        source, options, start = self.source, self.options(), self.at.value()
        self.win.run_job("Making preview", lambda p, c: picture.enhance_video(
            source, out, start=start, seconds=4, compare=True, cancel=c, progress=p,
            overwrite=True, **options),
            lambda path: QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))))

    def full(self):
        suggested = str(self.source.with_name(f"{self.source.stem}_sharp.mp4"))
        path, _ = QFileDialog.getSaveFileName(self, "Save sharper video", suggested, "*.mp4")
        if not path:
            return
        path = path if path.lower().endswith(".mp4") else path + ".mp4"
        source, options = self.source, self.options()
        self.win.run_job("Enhancing picture", lambda p, c: picture.enhance_video(
            source, path, cancel=c, progress=p, overwrite=True, **options),
            lambda out: self.win.info(f"Saved {out}"))
