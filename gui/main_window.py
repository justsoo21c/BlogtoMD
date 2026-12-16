"""견본 창. 새 프로젝트는 이 틀 위에 화면을 만든다.

화면은 입력을 받아 tools/의 로직을 부르고 결과를 보여 주기만 한다. 계산·파일 처리는 여기에 두지 않는다.
"""

from PySide6.QtWidgets import QLabel, QLineEdit, QMainWindow, QPushButton, QVBoxLayout, QWidget

from tools.greeting import make_greeting

# 띄어쓰기 없는 긴 한글은 줄바꿈할 자리가 없어 최소 크기 창에서 잘린다. 화면 사진 검토에서 찾은 문제다.
NAME_MAX_LENGTH = 20

STYLE = """
QLabel#result[state="error"] { color: #b3261e; }
QLabel#result[state="ok"] { font-weight: bold; }
"""


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("견본 프로그램")
        self.setMinimumSize(360, 200)
        self.resize(520, 300)
        self.setStyleSheet(STYLE)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("이름을 입력하세요")
        self.name_input.setMaxLength(NAME_MAX_LENGTH)
        self.greet_button = QPushButton("인사하기")
        self.result_label = QLabel("이름을 입력하고 '인사하기'를 누르세요.")
        self.result_label.setObjectName("result")
        self.result_label.setWordWrap(True)
        self._set_state("empty")

        layout = QVBoxLayout()
        layout.addWidget(QLabel("이름"))
        layout.addWidget(self.name_input)
        layout.addWidget(self.greet_button)
        layout.addWidget(self.result_label)
        layout.addStretch()
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

        self.greet_button.clicked.connect(self.greet)
        self.name_input.returnPressed.connect(self.greet)

    def greet(self) -> None:
        try:
            self.result_label.setText(make_greeting(self.name_input.text()))
            self._set_state("ok")
        except ValueError as error:
            self.result_label.setText(str(error))
            self._set_state("error")

    def state(self) -> str:
        return self.result_label.property("state")

    def _set_state(self, state: str) -> None:
        # 스타일시트가 state 값에 따라 글자색을 바꾸므로, 값을 바꾼 뒤 다시 칠한다.
        self.result_label.setProperty("state", state)
        self.result_label.style().unpolish(self.result_label)
        self.result_label.style().polish(self.result_label)
