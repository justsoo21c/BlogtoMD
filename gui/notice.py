"""안내 상자(시안의 .notice). 종류(kind)는 error, warn, info, ok. 버튼은 이름(key)으로 구별한다."""

from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class Notice(QFrame):
    action = Signal(str)  # 누른 버튼의 key

    def __init__(self, inline: bool = False) -> None:
        """inline: 제목과 설명을 한 문단으로 이어 붙이고 여백을 줄인다(검수 화면 머리의 좁은 경고)."""
        super().__init__()
        self._inline = inline
        self.setObjectName("notice")
        self.title = QLabel()
        self.title.setWordWrap(True)
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.actions = QHBoxLayout()
        self.actions.setContentsMargins(0, 4, 0, 0)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 5 if inline else 8, 10, 5 if inline else 8)
        layout.setSpacing(2)
        layout.addWidget(self.title)
        layout.addWidget(self.body)
        layout.addLayout(self.actions)
        self.buttons: dict[str, QPushButton] = {}
        self._plain = ""
        self.hide()

    def show_notice(self, kind: str, title: str, body: str = "", buttons: list[tuple[str, str]] | None = None) -> None:
        """buttons: [(key, 글자)]. 첫 버튼이 기본 버튼(파란색)이다."""
        self.clear_buttons()
        self.setProperty("kind", kind)
        for widget in (self, self.title, self.body):  # 안쪽 글자 색은 상자의 kind를 따라가므로 함께 다시 칠한다
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        if self._inline:
            self.title.setTextFormat(Qt.TextFormat.RichText)
            self.title.setText(f"<b>{escape(title)}</b> {escape(body)}")
            self.body.setVisible(False)
        else:
            self.title.setText(title)
            self.body.setText(body)
            self.body.setVisible(bool(body))
        self._plain = f"{title} {body}".strip()
        for index, (key, text) in enumerate(buttons or []):
            button = QPushButton(text)
            if index == 0:
                button.setProperty("primary", True)
            button.clicked.connect(lambda _=False, k=key: self.action.emit(k))
            self.actions.addWidget(button)
            self.buttons[key] = button
        self.actions.addStretch()
        self.show()

    def text(self) -> str:
        """지금 보이는 글자(제목 + 설명). 안내가 없으면 빈 글자."""
        return self._plain if self.isVisible() or not self.isHidden() else ""

    def clear_buttons(self) -> None:
        while self.actions.count():
            item = self.actions.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.buttons.clear()

    def clear(self) -> None:
        self.clear_buttons()
        self.title.clear()
        self.body.clear()
        self._plain = ""
        self.hide()
