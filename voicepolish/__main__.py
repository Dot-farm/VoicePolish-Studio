import shutil
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from pathlib import Path

from voicepolish import APP_NAME
from voicepolish.core import app_dir, log, setup_logging
from voicepolish.ui.main_window import MainWindow
from voicepolish.ui.theme import QSS


def main():
    setup_logging()
    sys.excepthook = lambda *e: log.error("unhandled", exc_info=e)
    shutil.rmtree(app_dir() / "cache", ignore_errors=True)   # temporary files only
    app_dir()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent)) / "assets" / "icon.ico"
    app.setWindowIcon(QIcon(str(icon)))
    app.setStyleSheet(QSS)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
