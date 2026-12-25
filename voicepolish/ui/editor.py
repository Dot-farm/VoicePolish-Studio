"""Audio editor and video editor pages."""
import shutil
from pathlib import Path

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog,
                               QMessageBox, QScrollArea, QScrollBar, QSlider, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView)

from .. import media, models, video
from ..audio import PRESETS, Peaks, Settings
from ..core import log, save_settings
from ..project import Project, check_destination
from . import theme
from .common import button, card, label, row
from .waveform import Waveform, clock

FILTER = "Media (" + " ".join(f"*{e}" for e in sorted(media.EXTENSIONS)) + ")"


class Player:
    """A QMediaPlayer with its audio output."""

    def __init__(self, parent):
        self.media, self.out = QMediaPlayer(parent), QAudioOutput(parent)
        self.media.setAudioOutput(self.out)
        self.media.errorOccurred.connect(lambda _, text: log.error("playback: %s", text))

    def load(self, path):
        self.media.stop()
        self.media.setSource(QUrl.fromLocalFile(str(path)) if path else QUrl())


class Control(QWidget):
    """Labelled slider with a value read-out."""

    def __init__(self, text, lo, hi, scale=1.0, unit="", tip=""):
        super().__init__()
        self.scale, self.unit = scale, unit
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(lo / scale), int(hi / scale))
        self.value_label = label("", "muted")
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addLayout(row(label(text), stretch=True))
        line = QHBoxLayout()
        line.addWidget(self.slider)
        line.addWidget(self.value_label)
        self.value_label.setMinimumWidth(70)
        box.addLayout(line)
        self.setToolTip(tip)
        self.slider.valueChanged.connect(
            lambda _: self.value_label.setText(f"{self.value():g} {self.unit}"))
        self.slider.valueChanged.emit(self.slider.value())

    def value(self):
        return round(self.slider.value() * self.scale, 2)

    def set(self, value):
        self.slider.setValue(round(value / self.scale))
        self.value_label.setText(f"{self.value():g} {self.unit}")


class AudioEditor(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.project, self.showing_enhanced = win, None, False
        self.setAcceptDrops(True)
        self.players = [Player(self), Player(self)]        # original, enhanced
        for i, p in enumerate(self.players):
            p.media.positionChanged.connect(lambda ms, i=i: self._moved(i, ms))

        self.name = label("Drop an audio or video file here", "h2")
        self.status = label("", "muted", wrap=True)
        self.status.setMinimumHeight(36)
        self.waves = [Waveform("Original", theme.ACCENT), Waveform("Enhanced", theme.ENH)]
        for w in self.waves:
            w.seek.connect(self.seek)
            w.view_changed.connect(self._sync_view)
        self.scroll = QScrollBar(Qt.Horizontal)
        self.scroll.valueChanged.connect(self._scrolled)

        self.play_button = button("▶ Play", self.toggle)
        self.ab = button("A: Original", self.switch, tip="Switch at the same position (Tab)")
        self.ab.setMinimumWidth(130)
        QShortcut(QKeySequence("Tab"), self, self.switch, context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence("Space"), self, self.toggle, context=Qt.WidgetWithChildrenShortcut)
        self.position = label("00:00.0 / 00:00.0")
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(win.settings["volume"])
        self.volume.setFixedWidth(120)
        self.volume.valueChanged.connect(self._volume)
        self.match = QCheckBox("Match loudness")
        self.match.setChecked(win.settings["level_match"])
        self.match.toggled.connect(self._volume)

        transport = row(self.play_button, button("■ Stop", self.stop), self.ab, self.position,
                        self.match, label("Volume"), self.volume, stretch=False)
        transport.insertStretch(4)
        zoom = row(button("Zoom +", lambda: self.waves[0].zoom(0.5)),
                   button("Zoom −", lambda: self.waves[0].zoom(2)),
                   label("Wheel zooms · Shift+wheel pans · click to seek", "muted"))

        main = QVBoxLayout()
        head = row(button("Import…", self.browse), self.name)
        main.addLayout(head)
        for w in self.waves:
            main.addWidget(card(w), 1)
        main.addWidget(self.scroll)
        main.addLayout(zoom)
        main.addWidget(card(transport))
        main.addWidget(self.status)

        layout = QHBoxLayout(self)
        layout.addLayout(main, 1)
        layout.addWidget(self._controls())
        self.apply_preset(win.settings["preset"])
        self.refresh()

    # ---------------- enhancement controls ----------------
    def _controls(self):
        self.preset = QComboBox()
        self.preset.addItems(PRESETS)
        self.preset.setCurrentText(self.win.settings["preset"])
        self.preset.currentTextChanged.connect(self.apply_preset)
        self.model = QComboBox()
        for m in models.REGISTRY.values():
            self.model.addItem(m.info.name, m.info.id)
        self.model.currentIndexChanged.connect(self._model_changed)
        self.reduction = Control("Noise reduction limit (AI)", 6, 100, unit="dB",
                                 tip="DeepFilterNet's own attenuation limit. 100 = no limit.")
        self.strength = Control("Enhancement strength (mix)", 0, 100, unit="%",
                                tip="Blends the AI result with your original.")
        self.clarity = Control("Voice clarity", 0, 6, 0.5, "dB")
        self.bass = Control("Bass EQ", -6, 6, 0.5, "dB")
        self.treble = Control("Treble EQ", -6, 6, 0.5, "dB")
        self.lufs = Control("Loudness target", -24, -10, 1, "LUFS")
        self.peak = Control("Peak limit", -6, -0.5, 0.5, "dBFS")
        self.normalize = QCheckBox("Normalise loudness")
        self.highpass = QCheckBox("Rumble filter (70 Hz)")
        self.compress = QCheckBox("Gentle compression")
        self.dereverb = QCheckBox("Room echo reduction")
        self.dereverb.setToolTip("Signal processing (WPE), not AI. Moderate effect; slower.")
        self.enhance_button = button("✦ Enhance", self.enhance, primary=True)
        self.wav_button = button("Export WAV", lambda: self.export(".wav"))
        self.mp3_button = button("Export MP3", lambda: self.export(".mp3"))
        model_id = self.win.settings["active_model"]
        self.model.setCurrentIndex(max(0, self.model.findData(model_id)))
        panel = card(label("Enhancement", "h2"), label("Preset", "muted"), self.preset,
                     label("AI model", "muted"), self.model, label("AI CONTROL", "muted"),
                     self.reduction, label("ORDINARY AUDIO PROCESSING", "muted"), self.strength,
                     self.clarity, self.bass, self.treble, self.highpass, self.compress,
                     self.normalize, self.lufs, self.peak, self.dereverb, self.enhance_button,
                     row(self.wav_button, self.mp3_button))
        area = QScrollArea()
        area.setWidget(panel)
        area.setWidgetResizable(True)
        area.setFixedWidth(310)
        self._model_changed()
        return area

    def _model_changed(self):
        engine = models.get(self.model.currentData())
        self.reduction.setEnabled(engine.info.attenuation_control)

    def apply_preset(self, name):
        s = PRESETS.get(name, Settings())
        self.reduction.set(s.noise_reduction_db)
        self.strength.set(s.strength * 100)
        self.clarity.set(s.clarity_db)
        self.bass.set(s.bass_db)
        self.treble.set(s.treble_db)
        self.lufs.set(s.loudness_lufs or -16)
        self.peak.set(s.peak_db)
        self.normalize.setChecked(s.loudness_lufs is not None)
        self.highpass.setChecked(s.highpass)
        self.compress.setChecked(s.compress)
        self.dereverb.setChecked(s.dereverb)
        self.win.settings["preset"] = name

    def settings(self) -> Settings:
        return Settings(strength=self.strength.value() / 100,
                        noise_reduction_db=self.reduction.value(),
                        clarity_db=self.clarity.value(), bass_db=self.bass.value(),
                        treble_db=self.treble.value(), peak_db=self.peak.value(),
                        loudness_lufs=self.lufs.value() if self.normalize.isChecked() else None,
                        highpass=self.highpass.isChecked(), compress=self.compress.isChecked(),
                        dereverb=self.dereverb.isChecked())

    # ---------------- project ----------------
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        url = e.mimeData().urls()[0]
        if url.isLocalFile():
            self.import_file(url.toLocalFile())

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import recording", "", FILTER)
        if path:
            self.import_file(path)

    def import_file(self, path):
        def inspect(progress, cancel):
            return media.probe(path)

        def choose(info):
            ordinal = 0
            if len(info.audio) > 1:
                names = [info.describe_audio(s) for s in info.audio]
                pick, ok = QInputDialog.getItem(self, "Audio track", "Enhance which track?",
                                                names, 0, False)
                if not ok:
                    return
                ordinal = names.index(pick)
            self.win.run_job("Importing", lambda p, c: self._loaded(
                Project.create(path, ordinal, c, p)), self.show_project)

        self.win.run_job("Inspecting", inspect, choose)

    def open_project(self, folder):
        self.win.run_job("Opening project", lambda p, c: self._loaded(Project.open(folder)),
                         self.show_project)

    @staticmethod
    def _loaded(project):
        """Waveform analysis happens on the worker thread too."""
        peaks = [Peaks(project.original),
                 Peaks(project.enhanced) if project.enhanced.is_file() else None]
        project.info                      # probe here so the UI thread never waits
        return project, peaks

    def release(self):
        """Close media files (Windows cannot replace a file that is open)."""
        for p in self.players:
            p.load(None)
        self.waves[1].set_peaks(None)     # zoomed waveforms read the file while painting
        self.play_button.setText("▶ Play")

    def show_project(self, loaded):
        self.release()
        self.project, peaks = loaded
        for wave, peak, path, player in zip(self.waves, peaks,
                                            (self.project.original, self.project.enhanced),
                                            self.players):
            wave.set_peaks(peak)
            wave.set_position(0)
            if peak:
                player.load(path)
        self.showing_enhanced = bool(peaks[1])
        self._sync_view(self.waves[0].start, self.waves[0].end)
        self.refresh()
        self.win.project_changed(self.project, peaks)

    def refresh(self):
        p = self.project
        ready = bool(p and p.enhanced.is_file())
        self.enhance_button.setEnabled(bool(p))
        self.wav_button.setEnabled(ready)
        self.mp3_button.setEnabled(ready)
        self.ab.setEnabled(ready)
        self.showing_enhanced = self.showing_enhanced and ready
        self.ab.setText("B: Enhanced" if self.showing_enhanced else "A: Original")
        if p:
            self.name.setText(p.data["name"])
            lines = [f"{p.data['sample_rate']} Hz · {p.data['samples']:,} samples · "
                     f"audio starts {p.data['start_offset']:.3f} s into the file"]
            if ready:
                a, b = p.data.get("loudness_original"), p.data.get("loudness_enhanced")
                lines.append(f"Enhanced with {models.get(p.data['model']).info.name} · "
                             f"loudness {a} → {b} LUFS")
            self.status.setText("\n".join(lines))
        self._volume()

    def enhance(self):
        if not self.project:
            return
        project, settings = self.project, self.settings()
        model_id = self.model.currentData()
        self.win.settings["active_model"] = model_id
        save_settings(self.win.settings)
        self.release()
        self.win.release_video()

        def work(progress, cancel):
            project.enhance(settings, model_id, cancel, progress)
            return self._loaded(project)

        self.win.run_job("Enhancing", work, self.show_project,
                         on_fail=lambda: self.show_project(self._loaded(project)))

    def export(self, ext):
        project = self.project
        suggested = str(Path(project.source).with_name(f"{project.source.stem}_polished{ext}"))
        path, _ = QFileDialog.getSaveFileName(self, "Export", suggested, f"*{ext}")
        if not path:
            return
        path = path if path.lower().endswith(ext) else path + ext
        self.win.run_job("Exporting", lambda p, c: project.export_audio(path, c, overwrite=True),
                         lambda _: self.win.info(f"Saved {path}"))

    # ---------------- playback ----------------
    def active(self) -> Player:
        return self.players[int(self.showing_enhanced)]

    def toggle(self):
        if not self.project:
            return
        m = self.active().media
        if m.playbackState() == QMediaPlayer.PlayingState:
            m.pause()
            self.play_button.setText("▶ Play")
        else:
            m.play()
            self.play_button.setText("❚❚ Pause")

    def stop(self):
        for p in self.players:
            p.media.stop()
        self.play_button.setText("▶ Play")
        self.seek(0)

    def switch(self):
        if not self.ab.isEnabled():
            return
        old = self.active().media
        playing, ms = old.playbackState() == QMediaPlayer.PlayingState, old.position()
        old.pause()
        self.showing_enhanced = not self.showing_enhanced
        new = self.active().media
        new.setPosition(ms)
        if playing:
            new.play()
        self.ab.setText("B: Enhanced" if self.showing_enhanced else "A: Original")

    def seek(self, seconds):
        for p in self.players:
            p.media.setPosition(int(seconds * 1000))
        self._show_time(seconds)

    def _moved(self, index, ms):
        if index == int(self.showing_enhanced):
            self._show_time(ms / 1000)
            if ms and self.players[index].media.playbackState() == QMediaPlayer.StoppedState:
                self.play_button.setText("▶ Play")

    def _show_time(self, seconds):
        for w in self.waves:
            w.set_position(seconds)
        self.position.setText(f"{clock(seconds)} / {clock(self.waves[0].duration)}")

    def _volume(self, *_):
        level = self.volume.value() / 100
        gains = [level, level]
        data = self.project.data if self.project else {}
        a, b = data.get("loudness_original"), data.get("loudness_enhanced")
        if self.match.isChecked() and a is not None and b is not None:
            quietest = min(a, b)              # only ever turn the louder one down
            gains = [level * 10 ** ((quietest - x) / 20) for x in (a, b)]
        for p, g in zip(self.players, gains):
            p.out.setVolume(g)
        self.win.settings.update(volume=self.volume.value(), level_match=self.match.isChecked())

    # ---------------- waveform view ----------------
    def _sync_view(self, start, end):
        for w in self.waves:
            w.set_view(start, end)
        total = self.waves[0].duration
        self.scroll.blockSignals(True)
        self.scroll.setRange(0, int(max(0, total - (end - start)) * 1000))
        self.scroll.setPageStep(int((end - start) * 1000))
        self.scroll.setValue(int(start * 1000))
        self.scroll.blockSignals(False)

    def _scrolled(self, value):
        span = self.waves[0].end - self.waves[0].start
        for w in self.waves:
            w.set_view(value / 1000, value / 1000 + span)


class VideoEditor(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.project, self.preview = win, None, None
        self.player = Player(self)
        self.view = QVideoWidget()
        self.view.setMinimumHeight(200)
        self.player.media.setVideoOutput(self.view)
        self.player.media.positionChanged.connect(self._moved)
        self.seekbar = QSlider(Qt.Horizontal)
        self.seekbar.sliderMoved.connect(self.player.media.setPosition)
        self.player.media.durationChanged.connect(lambda ms: self.seekbar.setRange(0, ms))
        self.time = label("00:00.0")
        self.waves = [Waveform("Original audio", theme.ACCENT), Waveform("Enhanced audio", theme.ENH)]
        for w in self.waves:
            w.seek.connect(lambda s: self.player.media.setPosition(
                int((s + self.project.data["start_offset"]) * 1000)))
            w.view_changed.connect(lambda a, b: [x.set_view(a, b) for x in self.waves])
            w.setMinimumHeight(60)
        self.info = label("Import a video in the Audio Editor.", "muted", wrap=True)
        self.replace_button = button("Replace Audio", self.replace, primary=True,
                                     tip="Build a preview with the enhanced audio and verify it")
        self.export_button = button("Export Video…", self.export)
        self.checks = [button(t, lambda f=f: self.jump(f)) for t, f in
                       (("Check beginning", 0.0), ("Check middle", 0.5), ("Check end", 1.0))]
        self.report = QTableWidget(0, 4)
        self.report.setHorizontalHeaderLabels(["Check", "Original", "Exported", "Result"])
        self.report.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.report.verticalHeader().hide()
        self.report.setEditTriggers(QTableWidget.NoEditTriggers)
        self.verdict = label("", "h2", wrap=True)
        box = QVBoxLayout(self)
        box.addWidget(self.view, 3)
        box.addLayout(row(button("▶ / ❚❚", self.toggle), button("■ Stop", self.player.media.stop),
                          self.time, *self.checks))
        box.addWidget(self.seekbar)
        for w in self.waves:
            box.addWidget(w, 1)
        box.addWidget(self.info)
        box.addLayout(row(self.replace_button, self.export_button))
        box.addWidget(self.verdict)
        box.addWidget(self.report, 2)
        self.set_project(None)

    def set_project(self, project, peaks=(None, None)):
        self.release()
        self.project = project
        has_video = bool(project and project.info.video)
        ready = has_video and project.enhanced.is_file()
        for w, peak in zip(self.waves, peaks):
            w.set_peaks(peak if has_video else None)
        self.replace_button.setEnabled(bool(ready))
        self.export_button.setEnabled(False)
        for b in self.checks:
            b.setEnabled(has_video)
        self.report.setRowCount(0)
        self.verdict.setText("")
        if not has_video:
            self.info.setText("Import a video in the Audio Editor.")
            return
        v, s = project.info.video, project.stream
        self.info.setText(
            f"{v.get('codec_name')} {v.get('width')}×{v.get('height')} at "
            f"{media.frame_rate(v):.3f} fps · time base {v.get('time_base')} · video starts "
            f"{project.info.offset(v):.3f} s · audio {s.get('codec_name')} starts "
            f"{project.data['start_offset']:.3f} s")
        self.player.load(project.source)

    def release(self):
        self.player.load(None)
        self.waves[1].set_peaks(None)
        if self.preview:
            self.preview.unlink(missing_ok=True)
            self.preview = None

    def toggle(self):
        m = self.player.media
        m.pause() if m.playbackState() == QMediaPlayer.PlayingState else m.play()

    def jump(self, fraction):
        length = self.player.media.duration()
        self.player.media.setPosition(int(max(0, length - 5000) * fraction))
        self.player.media.play()

    def _moved(self, ms):
        self.seekbar.setValue(ms)
        self.time.setText(clock(ms / 1000))
        if self.project:
            for w in self.waves:
                w.set_position(ms / 1000 - self.project.data["start_offset"])

    def replace(self):
        project = self.project
        enhanced_peaks = self.waves[1].peaks
        self.release()
        self.waves[1].set_peaks(enhanced_peaks)
        target = project.folder / f"preview{project.source.suffix.lower()}"

        def work(progress, cancel):
            progress(0.2, "Replacing the audio track (video is copied, not re-encoded)")
            video.export_video(project, target, cancel, overwrite=True)
            progress(0.6, "Verifying synchronisation")
            return video.verify_sync(project, target, cancel)

        def done(result):
            self.preview = target
            self.player.load(target)
            self.show_report(result)

        self.win.run_job("Replacing audio", work, done,
                         on_fail=lambda: self.player.load(project.source))

    def show_report(self, result):
        self.report.setRowCount(len(result["checks"]))
        for r, c in enumerate(result["checks"]):
            values = [c["check"], c["original"], c["exported"],
                      "✔ pass" if c["passed"] else "✖ FAIL"]
            for col, text in enumerate(values):
                self.report.setItem(r, col, QTableWidgetItem(text))
        self.export_button.setEnabled(result["passed"])
        if result["passed"]:
            self.verdict.setText("Sync check passed. Now check lips by eye.")
        else:
            self.verdict.setText("SYNC CHECK FAILED. Export is disabled.")

    def export(self):
        ext = self.project.source.suffix.lower()
        suggested = str(self.project.source.with_name(f"{self.project.source.stem}_polished{ext}"))
        path, _ = QFileDialog.getSaveFileName(self, "Export video", suggested, f"*{ext}")
        if not path:
            return
        path = path if path.lower().endswith(ext) else path + ext
        preview, source = self.preview, self.project.source

        def work(progress, cancel):
            progress(0.5, "Saving the verified video")
            dest = check_destination(path, source, overwrite=True)
            partial = dest.with_name(dest.name + ".part")
            try:
                shutil.copyfile(preview, partial)
                partial.replace(dest)
            finally:
                partial.unlink(missing_ok=True)

        self.win.run_job("Exporting video", work, lambda _: self.win.info(f"Saved {path}"))
