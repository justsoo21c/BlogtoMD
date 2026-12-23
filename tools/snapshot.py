"""화면 사진 도구: gui/screens.py의 화면 상태를 그림 파일로 저장한다.

    uv run python -m tools.snapshot                 # 모든 화면
    uv run python -m tools.snapshot convert-invalid      # 일부만
    uv run python -m tools.snapshot --out 폴더      # 저장 위치 (기본 .tmp/screens)

각 화면을 기본 크기와 최소 크기로 찍는다. 창은 화면에 띄우지 않는다.
offscreen 모드는 글자를 네모(□)로 그려서 검토에 쓸 수 없으므로, 그 모드로 돌면 찍지 않고 실패한다.
"""

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QApplication, QWidget

from gui.screens import SCREENS

DEFAULT_OUT = Path(__file__).resolve().parents[1] / ".tmp" / "screens"


def fail(message: str) -> None:
    sys.stderr.write(f"{message}\n")
    sys.exit(2)


def sizes_to_capture(default: QSize, minimum: QSize) -> list[tuple[str, QSize]]:
    sizes = [("default", default)]
    if minimum.width() > 0 and minimum.height() > 0 and minimum != default:
        sizes.append(("min", minimum))
    return sizes


def measure(widget: QWidget) -> tuple[QSize, QSize]:
    """실제로 열릴 때의 크기와 최소 크기.

    띄우기 전의 크기는 Qt의 임시값(640x480)이라 믿을 수 없다. 화면에 보이지 않게 한 번 띄워서
    레이아웃이 크기를 정하게 한 뒤에 잰다. 최소 크기를 따로 정하지 않은 화면은 레이아웃이 허용하는 최소 크기를 쓴다.
    """
    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    widget.show()
    QApplication.processEvents()
    return widget.size(), widget.minimumSize().expandedTo(widget.minimumSizeHint())


def file_name(name: str, label: str, size: QSize, ratio: float) -> str:
    """이름의 크기는 창 크기(논리 픽셀)다. 화면 배율이 100%가 아니면 그림이 더 크므로 배율을 붙인다."""
    scale = "" if ratio == 1 else f"@{ratio:g}x"
    return f"{name}@{label}-{size.width()}x{size.height()}{scale}.png"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("screens", nargs="*", help="찍을 화면 이름 (생략하면 전부)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="저장 폴더")
    args = parser.parse_args(argv)

    names = args.screens or list(SCREENS)
    unknown = [name for name in names if name not in SCREENS]
    if unknown:
        fail(f"없는 화면 이름: {', '.join(unknown)}\n있는 이름: {', '.join(SCREENS)}")

    # 명령 인자의 -platform은 환경변수 QT_QPA_PLATFORM보다 우선한다. 테스트 환경의 offscreen 설정을 이긴다.
    qt_args = ["snapshot", "-platform", "windows"] if sys.platform == "win32" else ["snapshot"]
    app = QApplication(qt_args)
    if app.platformName() == "offscreen":
        fail("화면 사진을 못 찍었습니다: offscreen 모드에서는 글자가 네모로 그려집니다.")

    args.out.mkdir(parents=True, exist_ok=True)
    for name in names:
        # 창 크기가 바뀌면 파일 이름도 바뀐다. 옛 사진을 보고 판단하지 않도록 이 화면의 옛 사진을 먼저 지운다.
        for old in args.out.glob(f"{name}@*.png"):
            old.unlink()
        widget = SCREENS[name]()
        for label, size in sizes_to_capture(*measure(widget)):
            widget.resize(size)
            app.processEvents()
            picture = widget.grab()
            path = args.out / file_name(name, label, widget.size(), picture.devicePixelRatio())
            if not picture.save(str(path)):
                fail(f"화면 사진을 저장하지 못했습니다: {path}")
            print(path)
        widget.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
