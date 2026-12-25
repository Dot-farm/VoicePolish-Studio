"""Home, AI Models, History and Settings pages."""
import os
import shutil
from pathlib import Path

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QScrollArea, QVBoxLayout, QWidget)

from .. import models
from ..core import app_dir, find_tool, save_settings, AppError
from ..hardware import detect
from ..models.base import NOT_INSTALLED, WORKING
from ..project import history, recent_projects
from .common import button, card, label, row


class Page(QWidget):
    """Scrollable page rebuilt each time it is shown."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        outer.addWidget(self.area)

    def refresh(self):
        body = QWidget()
        self.box = QVBoxLayout(body)
        self.box.setContentsMargins(24, 20, 24, 20)
        self.box.setSpacing(12)
        self.build()
        self.box.addStretch()
        self.area.setWidget(body)

    def add_list(self, items, on_open):
        widget = QListWidget()
        for text, value in items:
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, value)
            widget.addItem(item)
        widget.itemDoubleClicked.connect(lambda i: on_open(i.data(Qt.UserRole)))
        widget.setMinimumHeight(180)
        self.box.addWidget(widget)
        return widget


class Home(Page):
    def build(self):
        self.box.addWidget(label("VoicePolish Studio", "h1"))
        self.box.addWidget(label("Clean up voice recordings on your own computer. "
                                 "Your files are never uploaded or changed.", "muted", True))
        self.box.addLayout(row(
            button("✦ Quick enhance…", self.win.quick_enhance, primary=True),
            button("New project…", self.win.new_project),
            button("Open existing project…", self.win.open_project_dialog)))
        self.box.addWidget(label("Recent recordings (double-click to open)", "h2"))
        self.add_list([(name, str(folder)) for folder, name in recent_projects()],
                      self.win.open_project)
        installed = [f"{m.info.name}: {m.status}" for m in models.REGISTRY.values()]
        self.box.addWidget(card(label("AI models", "h2"), label("\n".join(installed))))
        facts = "\n".join(f"{k}: {v}" for k, v in detect().items())
        self.box.addWidget(card(label("This computer", "h2"), label(facts, wrap=True)))


class Models(Page):
    def build(self):
        self.box.addWidget(label("AI Models", "h1"))
        self.box.addWidget(label("Models are downloaded only when you ask. No account is needed "
                                 "and recordings are never sent anywhere.", "muted", True))
        for engine in models.REGISTRY.values():
            self.box.addWidget(self.model_card(engine))

    def model_card(self, engine):
        i, state = engine.info, engine.state()
        status = state.get("status", NOT_INSTALLED)
        active = self.win.settings["active_model"] == i.id
        mode = "Lightweight mode" if i.id == "deepfilternet3" else "Advanced mode (optional)"
        details = (f"Provider: {i.provider} · Task: {i.task} · {mode}\n"
                   f"Download about {i.download_mb} MB · disk {i.disk_mb} MB · free RAM "
                   f"{i.ram_gb} GB · {i.sample_rate // 1000} kHz · CPU: {'yes' if i.cpu else 'no'}\n"
                   f"Needs: {i.dependencies}\nLicence: {i.licence} · Version: {i.revision}\n"
                   f"Checksum: {i.checksum_note}")
        if state.get("error"):
            details += f"\nLast error: {state['error']}"
        if state.get("test_reduction_db"):
            details += f"\nInference test: noise reduced by {state['test_reduction_db']} dB"
        buttons = []
        if status == NOT_INSTALLED:
            buttons.append(button("Install", lambda: self.install(engine), primary=True))
        else:
            update = state.get("revision") != i.revision
            buttons.append(button("Update" if update else "Reinstall", lambda: self.install(engine)))
            buttons.append(button("Verify", lambda: self.verify(engine)))
            buttons.append(button("Delete", lambda: self.delete(engine)))
        if status == WORKING:
            use = button("Active ✔" if active else "Activate", lambda: self.activate(i.id))
            use.setEnabled(not active)
            buttons.append(use)
        buttons.append(button("Repository", lambda: QDesktopServices.openUrl(QUrl(i.repository))))
        buttons.append(button("Model card", lambda: QDesktopServices.openUrl(QUrl(i.model_card))))
        return card(label(f"{i.name}   [{status}]", "h2"), label(i.description, wrap=True),
                    label(details, "muted", True), row(*buttons))

    def install(self, engine):
        i = engine.info
        question = (f"Install {i.name}?\n\nDownload: about {i.download_mb} MB\nDisk: {i.disk_mb} MB"
                    f"\nFree RAM needed: {i.ram_gb} GB\nLicence: {i.licence}\nNeeds: {i.dependencies}")
        if QMessageBox.question(self, "Install model", question) == QMessageBox.Yes:
            self.win.run_job(f"Installing {i.name}", lambda p, c: engine.install(p, c),
                             lambda _: self.refresh(), on_fail=self.refresh)

    def verify(self, engine):
        self.win.run_job("Verifying", lambda p, c: engine.verify(p, c),
                         lambda _: self.refresh(), on_fail=self.refresh)

    def delete(self, engine):
        if self.win.busy():
            return self.win.info("Wait for the current job to finish.")
        if QMessageBox.question(self, "Delete model",
                                f"Delete {engine.info.name} from this computer?") == QMessageBox.Yes:
            engine.uninstall()
            self.refresh()

    def activate(self, model_id):
        self.win.settings["active_model"] = model_id
        save_settings(self.win.settings)
        editor = self.win.editor
        editor.model.setCurrentIndex(editor.model.findData(model_id))
        self.refresh()


class History(Page):
    def build(self):
        self.box.addWidget(label("Processing History", "h1"))
        self.box.addWidget(label("Double-click an entry to open its project.", "muted"))
        items = [(f"{e['time']}   {e['action']}   {e['name']}   {e['detail']}", e["project"])
                 for e in history()]
        self.list = self.add_list(items, self.win.open_project)
        self.list.setMinimumHeight(360)
        self.box.addLayout(row(button("Delete selected project…", self.delete)))

    def delete(self):
        item = self.list.currentItem()
        if not item:
            return
        folder = Path(item.data(Qt.UserRole)).resolve()
        root = (app_dir() / "projects").resolve()
        if folder.parent != root or not folder.is_dir():
            return self.win.info("That project no longer exists.")
        if self.win.editor.project and self.win.editor.project.folder.resolve() == folder:
            return self.win.info("That project is open. Open another one first.")
        if QMessageBox.question(self, "Delete project", "Delete this project's working audio?\n"
                                "Your original and exported files are kept.") == QMessageBox.Yes:
            shutil.rmtree(folder)
            self.refresh()


class Settings(Page):
    def build(self):
        self.box.addWidget(label("Settings", "h1"))
        path = QLineEdit(self.win.settings.get("python_path", ""))
        path.setPlaceholderText("Optional: full path to python.exe (3.9–3.12) for ClearerVoice")

        def save():
            self.win.settings["python_path"] = path.text().strip().strip('"')
            save_settings(self.win.settings)
            self.win.info("Settings saved.")

        self.box.addWidget(card(label("Advanced mode", "h2"), path, row(button("Save", save))))
        tools = []
        for name in ("ffmpeg", "ffprobe"):
            try:
                tools.append(f"{name}: {find_tool(name)}")
            except AppError as exc:
                tools.append(str(exc))
        self.box.addWidget(card(label("FFmpeg", "h2"), label("\n".join(tools), wrap=True)))
        self.box.addWidget(card(
            label("Data folder", "h2"), label(str(app_dir()), wrap=True),
            row(button("Open folder", lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(app_dir())))))))
