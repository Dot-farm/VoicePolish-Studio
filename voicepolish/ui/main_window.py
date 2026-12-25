from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QListWidget, QMainWindow, QMessageBox,
                               QProgressBar, QStackedWidget, QWidget)

from .. import APP_NAME, __version__, models
from ..core import app_dir, load_settings, save_settings
from ..models.base import NOT_INSTALLED, WORKING
from .common import Job, button, label
from .editor import AudioEditor, VideoEditor
from .pages import History, Home, Models, Settings
from .picture_page import PicturePage

NAV = ["Home", "Audio Editor", "Video Editor", "Picture", "AI Models", "Processing History", "Settings"]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.job = None
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1200, 800)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.addItems(NAV)
        self.nav.setFixedWidth(190)
        self.stack = QStackedWidget()
        self.editor = AudioEditor(self)
        self.video = VideoEditor(self)
        self.pages = [Home(self), self.editor, self.video, PicturePage(self), Models(self), History(self),
                      Settings(self)]
        for page in self.pages:
            self.stack.addWidget(page)
        self.nav.currentRowChanged.connect(self._show)
        root = QWidget()
        box = QHBoxLayout(root)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.nav)
        box.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.message = label("Ready")
        self.bar = QProgressBar()
        self.bar.setFixedWidth(220)
        self.cancel_button = button("Cancel", self.cancel_job)
        self.statusBar().addWidget(self.message, 1)
        self.statusBar().addPermanentWidget(self.bar)
        self.statusBar().addPermanentWidget(self.cancel_button)
        self.bar.hide()
        self.cancel_button.hide()
        self.nav.setCurrentRow(0)

    def _show(self, index):
        self.stack.setCurrentIndex(index)
        page = self.pages[index]
        if hasattr(page, "build"):
            page.refresh()

    def go(self, name):
        self.nav.setCurrentRow(NAV.index(name))

    # ---------------- jobs: one at a time, so only one model is ever loaded ----------------
    def busy(self):
        return self.job is not None

    def run_job(self, title, fn, on_done=lambda _: None, on_fail=None):
        if self.busy():
            self.info("Another job is still running.")
            return
        job = self.job = Job(fn)
        self.message.setText(title)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.cancel_button.show()
        self.stack.setEnabled(False)
        outcome = {}
        job.progress.connect(self._progress)
        job.done.connect(lambda result: outcome.update(result=result))
        job.failed.connect(lambda text: outcome.update(error=text))

        def finished():
            job.wait()
            self.job = None
            self.bar.hide()
            self.cancel_button.hide()
            self.stack.setEnabled(True)
            self.message.setText("Ready")
            if "error" in outcome:
                if on_fail:
                    on_fail()
                self.error(outcome["error"])
            else:
                on_done(outcome.get("result"))

        job.finished.connect(finished)
        job.start()

    def _progress(self, fraction, text):
        self.bar.setRange(0, 1000)
        self.bar.setValue(int(fraction * 1000))
        self.message.setText(text)

    def cancel_job(self):
        if self.job:
            self.job.cancel.set()
            self.message.setText("Cancelling…")

    def info(self, text):
        self.message.setText(text)
        QMessageBox.information(self, APP_NAME, text)

    def error(self, text):
        self.message.setText(text)
        QMessageBox.warning(self, APP_NAME, text)

    # ---------------- projects ----------------
    def new_project(self):
        self.go("Audio Editor")
        self.editor.browse()

    def quick_enhance(self):
        if models.get("deepfilternet3").status != WORKING:
            self.go("AI Models")
            self.info("Install DeepFilterNet3 first (one small download).")
            return
        self.new_project()

    def open_project_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open project", str(app_dir() / "projects"),
                                              "Project (project.json)")
        if path:
            self.open_project(str(Path(path).parent))

    def open_project(self, folder):
        self.go("Audio Editor")
        self.editor.open_project(folder)

    def project_changed(self, project, peaks):
        self.video.set_project(project, peaks)

    def release_video(self):
        self.video.release()

    def closeEvent(self, event):
        if self.job:
            self.job.cancel.set()
            self.job.wait(10000)
        self.editor.release()
        self.video.release()
        save_settings(self.settings)
        event.accept()
