"""Project lifecycle: import, enhance, export. Source files are only ever read."""
import json
import os
import shutil
import time
import uuid
from pathlib import Path

import soundfile as sf

from . import media, models
from .dereverb import dereverb_file
from .audio import Settings, loudness, mix, post_process, process_in_chunks
from .core import AppError, app_dir, log, write_json


class Project:
    def __init__(self, folder: Path, data: dict):
        self.folder, self.data = Path(folder), data
        self._info = None

    original = property(lambda self: self.folder / "original.wav")
    enhanced = property(lambda self: self.folder / "enhanced.wav")
    source = property(lambda self: Path(self.data["source"]))

    @property
    def info(self) -> media.MediaInfo:
        if self._info is None:
            self._info = media.probe(self.source)
        return self._info

    @property
    def stream(self) -> dict:
        return next(s for s in self.info.streams if s["index"] == self.data["stream_index"])

    def save(self):
        write_json(self.folder / "project.json", self.data)

    @classmethod
    def create(cls, source, audio_ordinal=0, cancel=None, progress=lambda f, m: None):
        source = Path(source).resolve()
        progress(0.1, "Inspecting media")
        info = media.probe(source)
        stream = info.audio[audio_ordinal]
        channels = int(stream.get("channels", 0))
        if not 1 <= channels <= 8:
            raise AppError(f"{channels}-channel audio is not supported.")
        folder = app_dir() / "projects" / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
        need = info.duration * int(stream.get("sample_rate", 48000)) * channels * 4 * 6
        if need > shutil.disk_usage(app_dir()).free:
            raise AppError(f"Not enough disk space: about {need / 2**30:.1f} GB is needed.")
        folder.mkdir(parents=True)
        self = cls(folder, {"name": source.name, "source": str(source),
                            "stream_index": stream["index"], "created": time.time()})
        self._info = info
        try:
            progress(0.3, "Extracting audio")
            media.extract_audio(source, stream["index"], self.original, cancel)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        self.data["start_offset"] = media.audio_start(info, stream)
        self.data["samples"] = sf.info(self.original).frames
        self.data["sample_rate"] = sf.info(self.original).samplerate
        self.save()
        return self

    @classmethod
    def open(cls, folder):
        folder = Path(folder)
        try:
            self = cls(folder, json.loads((folder / "project.json").read_text("utf-8")))
        except (OSError, ValueError) as exc:
            raise AppError("This project could not be opened.") from exc
        if not self.original.is_file():
            raise AppError("The project's audio is missing.")
        return self

    def enhance(self, settings: Settings, model_id: str, cancel=None,
                progress=lambda f, m: None):
        engine = models.get(model_id)
        engine.require_working()
        engine.check_memory()
        work = self.folder / "work"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir()
        try:
            progress(0.02, "Preparing audio for the model")
            model_in, model_out = work / "model_in.wav", work / "model_out.wav"
            dry = self.original
            if settings.dereverb:
                dry = work / "dry.wav"
                dereverb_file(self.original, dry, cancel,
                              lambda f: progress(0.02 + 0.03 * f, "Reducing room echo"))
            media.convert_rate(dry, model_in, engine.info.sample_rate, cancel)

            def run_files(pairs):
                engine.process_files(pairs, settings.noise_reduction_db, cancel,
                                     lambda f, m: progress(0.05 + 0.7 * f, m))

            try:
                process_in_chunks(model_in, model_out, work / "chunks", run_files)
            except ValueError as exc:
                log.error("chunking: %s", exc)
                raise AppError("The model returned an unexpected amount of audio.") from exc
            progress(0.78, "Restoring the original sample rate")
            restored, mixed = work / "restored.wav", work / "mixed.wav"
            media.convert_rate(model_out, restored, self.data["sample_rate"], cancel)
            mix(dry, restored, mixed, settings.strength)
            progress(0.85, "Applying tone, loudness and limiting")
            result = work / "enhanced.wav"
            post_process(mixed, result, settings, work, cancel)
            if sf.info(result).frames != self.data["samples"]:
                raise AppError("Duration check failed: the result was discarded.")
            os.replace(result, self.enhanced)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        progress(0.95, "Measuring loudness")
        self.data.update(model=model_id, settings=settings.to_dict(),
                         loudness_original=loudness(self.original, cancel),
                         loudness_enhanced=loudness(self.enhanced, cancel))
        self.save()
        add_history("Enhanced", self.data["name"], models.get(model_id).info.name, self.folder)
        progress(1.0, "Enhancement finished")

    def export_audio(self, dest, cancel=None, overwrite=False):
        dest = check_destination(dest, self.source, overwrite)
        if not self.enhanced.is_file():
            raise AppError("Enhance the recording before exporting.")
        codecs = {".wav": ["-c:a", "pcm_s24le", "-rf64", "auto"],
                  ".mp3": ["-c:a", "libmp3lame", "-b:a", "192k"]}
        if dest.suffix.lower() not in codecs:
            raise AppError("Audio can be exported as .wav or .mp3.")
        args = codecs[dest.suffix.lower()]
        if dest.suffix.lower() == ".mp3":
            if int(sf.info(self.enhanced).channels) > 2:
                raise AppError("MP3 supports only mono or stereo. Export WAV instead.")
            if self.data["sample_rate"] > 48000:
                args = args + ["-ar", "48000"]
        tmp = dest.with_name(f".{uuid.uuid4().hex[:8]}{dest.suffix}")
        try:
            media.ffmpeg(["-i", self.enhanced, *args, tmp], cancel, "Audio export")
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
        add_history("Exported audio", self.data["name"], str(dest), self.folder)


def check_destination(dest, source, overwrite) -> Path:
    dest = Path(dest).resolve()
    if dest == Path(source).resolve() or (dest.exists() and os.path.samefile(dest, source)):
        raise AppError("The original file is never overwritten. Choose another name.")
    if dest.exists() and not overwrite:
        raise AppError("That file already exists. Choose another name.")
    return dest


def history() -> list:
    try:
        return json.loads((app_dir() / "settings" / "history.json").read_text("utf-8"))
    except (OSError, ValueError):
        return []


def add_history(action, name, detail, folder):
    entry = {"time": time.strftime("%Y-%m-%d %H:%M"), "action": action, "name": name,
             "detail": detail, "project": str(folder)}
    write_json(app_dir() / "settings" / "history.json", ([entry] + history())[:200])


def recent_projects(limit=10) -> list:
    found = []
    for folder in sorted((app_dir() / "projects").iterdir(), reverse=True):
        try:
            data = json.loads((folder / "project.json").read_text("utf-8"))
            found.append((folder, data["name"]))
        except (OSError, ValueError, KeyError):
            continue
        if len(found) >= limit:
            break
    return found
