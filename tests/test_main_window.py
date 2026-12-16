"""견본 창 동작 검사.

한글은 qtbot.keyClicks로 치지 않고 setText로 넣는다. Windows에서 한글 keyClicks는 Qt를 강제 종료시킨다
(0xC0000409, PySide6 6.12.1에서 확인). 실제 한글 입력은 입력기(IME)를 거치므로 keyClicks로는 어차피 재현되지 않는다.
버튼 클릭과 Enter 같은 조작만 흉내 낸다.
"""

from PySide6.QtCore import Qt

from gui.main_window import NAME_MAX_LENGTH, MainWindow
from gui.screens import SCREENS


def make_window(qtbot) -> MainWindow:
    window = MainWindow()
    qtbot.addWidget(window)
    return window


def test_starts_empty_with_guidance(qtbot):
    window = make_window(qtbot)
    assert window.state() == "empty"
    assert "인사하기" in window.result_label.text()


def test_click_shows_greeting(qtbot):
    window = make_window(qtbot)
    window.name_input.setText("홍길동")
    qtbot.mouseClick(window.greet_button, Qt.MouseButton.LeftButton)
    assert window.result_label.text() == "홍길동님, 안녕하세요!"
    assert window.state() == "ok"


def test_enter_key_also_greets(qtbot):
    window = make_window(qtbot)
    window.name_input.setText("홍길동")
    qtbot.keyClick(window.name_input, Qt.Key.Key_Return)
    assert window.state() == "ok"


def test_blank_name_shows_error(qtbot):
    window = make_window(qtbot)
    qtbot.mouseClick(window.greet_button, Qt.MouseButton.LeftButton)
    assert window.result_label.text() == "이름을 입력하세요."
    assert window.state() == "error"


def test_error_clears_after_valid_name(qtbot):
    window = make_window(qtbot)
    window.greet()
    window.name_input.setText("홍길동")
    window.greet()
    assert window.state() == "ok"


def test_name_is_limited_so_result_fits(qtbot):
    window = make_window(qtbot)
    window.name_input.setText("가" * 50)
    window.greet()
    assert window.result_label.text() == "가" * NAME_MAX_LENGTH + "님, 안녕하세요!"


def test_every_listed_screen_builds(qtbot):
    for name, build in SCREENS.items():
        widget = build()
        qtbot.addWidget(widget)
        assert widget.minimumSize().width() > 0, name
