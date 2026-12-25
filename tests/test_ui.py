import time

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from voicepolish.ui.main_window import NAV, MainWindow
from voicepolish.ui.theme import QSS


@pytest.fixture
def window(monkeypatch):
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(QSS)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: None)
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    w = MainWindow()
    w.show()
    yield w
    w.close()


def wait(w, seconds=120):
    app, end = QApplication.instance(), time.time() + seconds
    app.processEvents()
    while w.busy() and time.time() < end:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
    assert not w.busy()


def test_pages(window):
    for name in NAV:
        window.go(name)
        QApplication.instance().processEvents()


def test_import_enhance_export(window, wav, dfn, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    window.editor.import_file(str(wav))
    wait(window)
    assert window.editor.waves[0].peaks.frames == 6 * 48000
    window.editor.enhance()
    wait(window)
    assert window.editor.ab.isEnabled() and window.editor.waves[1].peaks
    window.editor.switch()
    out = tmp_path / "ui.wav"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(out), ""))
    window.editor.export(".wav")
    wait(window)
    assert out.is_file()


def test_cancel(window):
    def slow(progress, cancel):
        from voicepolish.core import Cancelled
        cancel.wait(10)
        raise Cancelled()

    window.run_job("slow", slow)
    window.cancel_job()
    wait(window)
