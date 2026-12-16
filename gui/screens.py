"""화면 사진 도구(tools/snapshot.py)가 찍을 화면 상태 목록.

새 화면이나 상태(빈 상태, 오류, 긴 글자 등)를 만들면 여기에 한 줄씩 더한다.
상태는 실제 사용자 조작(글자 입력, 버튼 클릭)으로 만들어서 진짜 화면과 똑같이 보이게 한다.
"""

from collections.abc import Callable

from PySide6.QtWidgets import QWidget

from gui.main_window import MainWindow


def _main_with(name: str | None) -> MainWindow:
    window = MainWindow()
    if name is not None:
        window.name_input.setText(name)
        window.greet_button.click()
    return window


SCREENS: dict[str, Callable[[], QWidget]] = {
    "main-empty": lambda: _main_with(None),
    "main-greeted": lambda: _main_with("홍길동"),
    "main-error": lambda: _main_with(""),
    "main-long-name": lambda: _main_with("아주아주긴이름을가진사람" * 4),
}
