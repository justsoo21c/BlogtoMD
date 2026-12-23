"""변환 화면: 진행 단계와 안내 상자. 어떤 안내를 언제 보일지는 MainWindow가 정한다."""

from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from gui.notice import Notice

STEPS = ["글 읽는 중", "사진 받는 중", "AI가 인자를 정리하는 중 (보통 30초~1분)", "근거가 원문에 있는지 검사하는 중"]


def _set_role(label: QLabel, role: str) -> None:
    label.setProperty("role", role)
    label.style().unpolish(label)
    label.style().polish(label)


class ConvertPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.group = QGroupBox("변환 중")
        self._marks: list[QLabel] = []
        self._texts: list[QLabel] = []
        steps = QVBoxLayout()
        steps.setSpacing(4)
        for text in STEPS:
            row = QHBoxLayout()
            mark = QLabel("○")
            mark.setFixedWidth(16)
            label = QLabel(text)
            row.addWidget(mark)
            row.addWidget(label)
            row.addStretch()
            steps.addLayout(row)
            self._marks.append(mark)
            self._texts.append(label)
        self._photo_note = ""  # "(12장)" 같은 사진 수. 사진 단계에서 받아 이후 단계에도 계속 보인다
        self.bar = QProgressBar()
        self.bar.setRange(0, len(STEPS))
        self.bar.setTextVisible(False)
        box = QVBoxLayout(self.group)
        box.addLayout(steps)
        box.addWidget(self.bar)
        self.group.hide()

        self.notice = Notice()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        layout.addWidget(self.group)
        layout.addWidget(self.notice)
        layout.addStretch()
        self.setMaximumWidth(780)

    def show_progress(self, step: int, note: str = "") -> None:
        """step: 지금 하는 단계(1~4). 앞 단계는 ✓, 지금은 ▶, 뒤는 ○."""
        self.notice.clear()
        self.group.show()
        if step == 1:
            self._photo_note = ""
        elif step == 2 and note:
            self._photo_note = note
        for index, (mark, label) in enumerate(zip(self._marks, self._texts, strict=True), start=1):
            if index < step:
                mark.setText("✓")
                _set_role(mark, "mark-done")
            elif index == step:
                mark.setText("▶")
                _set_role(mark, "mark-now")
            else:
                mark.setText("○")
                _set_role(mark, "mark-todo")
            text = STEPS[index - 1]
            label.setText(f"{text} {self._photo_note}" if index == 2 and index <= step and self._photo_note else text)
            font = label.font()
            font.setBold(index == step)
            label.setFont(font)
        self.bar.setValue(step - 1)

    def hide_progress(self) -> None:
        self.group.hide()
