"""Waveform with timeline ruler, zoom (wheel), pan (Shift+wheel) and click to seek."""
from PySide6.QtCore import QLineF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from . import theme

RULER = 18


def clock(seconds: float, decimals=1) -> str:
    seconds = max(0.0, seconds)
    return f"{int(seconds // 60):02d}:{seconds % 60:0{3 + decimals if decimals else 2}.{decimals}f}"


class Waveform(QWidget):
    seek = Signal(float)                 # seconds
    view_changed = Signal(float, float)  # seconds

    def __init__(self, title, color):
        super().__init__()
        self.title, self.color = title, QColor(color)
        self.peaks, self.start, self.end, self.position = None, 0.0, 1.0, 0.0
        self.setMinimumHeight(90)

    @property
    def duration(self):
        return self.peaks.frames / self.peaks.rate if self.peaks else 0.0

    def set_peaks(self, peaks):
        self.peaks = peaks
        self.start, self.end = 0.0, max(self.duration, 0.001)
        self.update()

    def set_view(self, start, end):
        self.start, self.end = start, end
        self.update()

    def set_position(self, seconds):
        self.position = seconds
        self.update()

    def time_at(self, x):
        return self.start + x / max(1, self.width()) * (self.end - self.start)

    def zoom(self, factor, centre=None):
        if not self.peaks:
            return
        centre = (self.start + self.end) / 2 if centre is None else centre
        span = min(self.duration, max(0.02, (self.end - self.start) * factor))
        ratio = (centre - self.start) / max(1e-9, self.end - self.start)
        start = min(max(0.0, centre - ratio * span), max(0.0, self.duration - span))
        self.set_view(start, start + span)
        self.view_changed.emit(self.start, self.end)

    def pan(self, fraction):
        span = self.end - self.start
        start = min(max(0.0, self.start + span * fraction), max(0.0, self.duration - span))
        self.set_view(start, start + span)
        self.view_changed.emit(self.start, self.end)

    def wheelEvent(self, e):
        delta = e.angleDelta().y() or e.angleDelta().x()
        if e.modifiers() & Qt.ShiftModifier:
            self.pan(-0.15 if delta > 0 else 0.15)
        else:
            self.zoom(0.75 if delta > 0 else 1.33, self.time_at(e.position().x()))

    def mousePressEvent(self, e):
        if self.peaks:
            self.seek.emit(min(self.duration, self.time_at(e.position().x())))

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(theme.PANEL))
        p.setPen(QColor(theme.MUTED))
        if not self.peaks:
            p.drawText(self.rect(), Qt.AlignCenter, f"{self.title}: nothing loaded yet")
            return
        span = self.end - self.start
        step = next((s for s in (0.01, 0.05, 0.1, 0.5, 1, 2, 5, 10, 30, 60, 300, 600)
                     if s * w / span >= 80), 1800)
        t = (self.start // step) * step
        while t <= self.end:
            x = int((t - self.start) / span * w)
            p.setPen(QColor(theme.LINE))
            p.drawLine(x, 0, x, h)
            p.setPen(QColor(theme.MUTED))
            p.drawText(x + 3, 13, clock(t, 2 if step < 0.1 else 1 if step < 1 else 0))
            t += step
        rate = self.peaks.rate
        a, b = int(self.start * rate), int(self.end * rate)
        # Columns only cover real samples, so a shorter file is not stretched.
        cols = max(1, int(w * (min(b, self.peaks.frames) - a) / max(1, b - a)))
        low, high = self.peaks.columns(a, b, cols)
        mid, scale = RULER + (h - RULER) / 2, (h - RULER) / 2 - 2
        p.setPen(self.color)
        p.drawLines([QLineF(x, mid - min(1, hi) * scale, x, mid - max(-1, lo) * scale + 1)
                     for x, (lo, hi) in enumerate(zip(low.tolist(), high.tolist()))])
        p.setPen(QColor(theme.TEXT))
        p.drawText(6, h - 6, self.title)
        if self.start <= self.position <= self.end:
            x = int((self.position - self.start) / span * w)
            p.setPen(QColor(theme.WARN))
            p.drawLine(x, 0, x, h)
