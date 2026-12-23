"""고른 인자의 편집 칸: 값, AI가 낸 값, 근거, 그리고 [맞음 (확인)] [고친 값 저장] [AI 값으로 되돌리기]."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from gui.texts import FILL_HINT, ai_value_text, evidence_text
from tools.review import NEEDS_REVIEW, STATUS_LABEL, Item


class ParamEditor(QFrame):
    confirm_clicked = Signal()
    save_clicked = Signal(str)
    revert_clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.name_label = QLabel()
        font = self.name_label.font()
        font.setBold(True)
        self.name_label.setFont(font)
        self.status_label = QLabel()
        self.value_edit = QPlainTextEdit()
        self.value_edit.setFixedHeight(48)
        self.ai_label = QLabel()
        self.ai_label.setMinimumWidth(
            10
        )  # 긴 값은 한 줄로 잘리고, 전체는 마우스를 올리면 보인다(편집 칸 높이가 들쭉날쭉하지 않게)
        self.evidence_view = QPlainTextEdit()
        self.evidence_view.setReadOnly(True)
        self.evidence_view.setFixedHeight(48)
        self.error_label = QLabel()
        self.error_label.setProperty("role", "error")
        self.error_label.setStyleSheet("color: #b3261e;")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        self.confirm_button = QPushButton("맞음 (확인)")
        self.save_button = QPushButton("고친 값 저장")
        self.revert_button = QPushButton("AI 값으로 되돌리기")

        head = QHBoxLayout()
        head.addWidget(self.name_label)
        head.addWidget(self.status_label)
        head.addStretch()
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        for row, (caption, widget) in enumerate((("AI가 낸 값", self.ai_label), ("근거", self.evidence_view))):
            label = QLabel(caption)
            label.setProperty("role", "hint")
            grid.addWidget(label, row, 0)
            grid.addWidget(widget, row, 1)
        grid.setColumnStretch(1, 1)
        buttons = QHBoxLayout()
        for button in (self.confirm_button, self.save_button, self.revert_button):
            buttons.addWidget(button)
        buttons.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)
        layout.addLayout(head)
        layout.addWidget(self.value_edit)
        layout.addLayout(grid)
        layout.addWidget(self.error_label)
        layout.addLayout(buttons)

        self.confirm_button.clicked.connect(self.confirm_clicked)
        self.save_button.clicked.connect(lambda: self.save_clicked.emit(self.value_edit.toPlainText()))
        self.revert_button.clicked.connect(self.revert_clicked)
        self.clear()

    def clear(self) -> None:
        self.name_label.setText("")
        self.status_label.setText("")
        self.value_edit.setPlainText("")
        self.value_edit.setPlaceholderText("")
        self.ai_label.setText("")
        self.evidence_view.setPlainText("")
        for widget in (self.value_edit, self.confirm_button, self.save_button, self.revert_button):
            widget.setEnabled(False)

    def show_item(self, item: Item, locked: bool) -> None:
        """locked: 완성한 글이라 고칠 수 없다."""
        self.set_error("")
        self.name_label.setText(item.name)
        self.status_label.setText(STATUS_LABEL[item.status])
        self.value_edit.setPlainText(item.value)
        self.value_edit.setPlaceholderText(FILL_HINT if item.ai_status == "absent" else "")
        self.value_edit.setReadOnly(locked)
        self.value_edit.setEnabled(True)
        self.ai_label.setText(ai_value_text(item))
        self.ai_label.setToolTip(ai_value_text(item))
        self.evidence_view.setPlainText(evidence_text(item))
        self.confirm_button.setEnabled(not locked and item.status in NEEDS_REVIEW)
        self.save_button.setEnabled(not locked)
        self.revert_button.setEnabled(not locked and (item.value != item.ai_value or item.status != item.ai_status))

    def set_error(self, text: str) -> None:
        self.error_label.setText(text)
        self.error_label.setVisible(bool(text))
