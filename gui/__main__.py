"""프로그램 실행: uv run python -m gui"""

import logging
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from gui.main_window import MainWindow
from tools.pipeline import LazyGemini, Pipeline
from tools.records import Store
from tools.settings import CONFIG_PATH, SettingsError, load_settings

ROOT = Path(__file__).resolve().parents[1]


def _setup_logging() -> None:
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    logging.basicConfig(
        filename=logs / "blogtomd.log",
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def main() -> int:
    app = QApplication(sys.argv)
    _setup_logging()
    try:
        settings = load_settings(CONFIG_PATH)
    except SettingsError as error:
        QMessageBox.critical(None, "BlogtoMD", f"설정 파일(config.ini)에 문제가 있어 시작하지 못했습니다.\n\n{error}")
        return 1
    pipeline = Pipeline(Store(ROOT / "output"), settings, LazyGemini(settings))
    window = MainWindow(pipeline)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
