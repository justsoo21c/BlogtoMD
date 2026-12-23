"""BlogtoMD 창: 위쪽 링크 줄, 가운데 변환 화면/검수 화면, 아래 상태 줄.

화면은 입력을 받아 tools/의 Pipeline을 부르고 결과를 보여 주기만 한다. 오래 걸리는 변환은 따로 돌려서 창이 멈추지 않는다.
"""

import logging
import threading

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from gui.convert_page import ConvertPage
from gui.review_page import ReviewPage
from gui.style import STYLE
from gui.texts import done_title, resume_title
from tools.pipeline import ConvertFailure, Lookup, Pipeline
from tools.records import Record

log = logging.getLogger("blogtomd")

PLACEHOLDER = "네이버·티스토리·해외 블로그 글 주소를 붙여 넣으세요"
HINT = "한 번에 글 한 편씩 변환합니다. 변환이 끝나면 인자를 원문과 맞춰 보는 화면으로 넘어갑니다."


class DesktopOpener:
    """파일·폴더·주소를 PC의 기본 프로그램으로 연다."""

    def open_path(self, path) -> bool:
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def open_url(self, url: str) -> bool:
        return QDesktopServices.openUrl(QUrl(url))


def make_reconvert_box(parent: QWidget | None = None) -> QMessageBox:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("BlogtoMD")
    box.setText("처음부터 다시 변환할까요?")
    box.setInformativeText(
        "사장님이 확인하거나 고친 내용이 모두 사라집니다. 완성한 MD가 있으면 새 변환 결과로 바뀝니다."
    )
    box.addButton("다시 변환", QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    return box


class QtDialogs:
    def confirm_reconvert(self, parent: QWidget) -> bool:
        box = make_reconvert_box(parent)
        box.exec()
        return box.clickedButton().text() == "다시 변환"

    def confirm_close(self, parent: QWidget) -> bool:
        box = QMessageBox(parent)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("BlogtoMD")
        box.setText("지금 변환하는 중입니다. 닫을까요?")
        box.setInformativeText("닫으면 이번 변환은 저장되지 않을 수 있습니다.")
        box.addButton("닫기", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        return box.clickedButton().text() == "닫기"


class _Job(QObject):
    """변환을 따로 돌리고 진행·결과를 신호로 알린다. 창 닫을 때 같이 끝나도록 daemon 스레드로 돈다."""

    step = Signal(int, str)
    done = Signal(object)
    failed = Signal(object)

    def __init__(self, pipeline: Pipeline, ref) -> None:
        super().__init__()
        self._pipeline, self._ref = pipeline, ref
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def _run(self) -> None:
        try:
            record = self._pipeline.convert(self._ref, progress=lambda step, note="": self.step.emit(step, note))
        except ConvertFailure as failure:
            self.failed.emit(failure)
        except Exception as error:  # 예상 못 한 오류도 창이 멈추지 않게 알린다. 자세한 내용은 로그에 남는다.
            log.exception("변환 중 예상하지 못한 오류")
            self.failed.emit(
                ConvertFailure(
                    "unknown",
                    "예상하지 못한 오류가 났습니다.",
                    "잠시 뒤에 다시 시도해 주세요. 계속되면 logs 폴더의 기록을 알려 주세요.",
                    retry=True,
                    detail=f"{type(error).__name__}: {error}",
                )
            )
        else:
            self.done.emit(record)


class MainWindow(QMainWindow):
    def __init__(self, pipeline: Pipeline, opener=None, dialogs=None) -> None:
        super().__init__()
        self._pipeline = pipeline
        self._opener = opener or DesktopOpener()
        self._dialogs = dialogs or QtDialogs()
        self._found: Lookup | None = None
        self._job: _Job | None = None
        self.setWindowTitle("BlogtoMD")
        self.setMinimumSize(900, 600)
        self.resize(1120, 720)
        self.setStyleSheet(STYLE)

        self.link_label = QLabel("블로그 글 링크")
        self.link_input = QLineEdit()
        self.link_input.setPlaceholderText(PLACEHOLDER)
        self.link_input.setClearButtonEnabled(False)
        self.action_button = QPushButton("변환")
        self.action_button.setProperty("primary", True)
        self.hint_label = QLabel(HINT)
        self.hint_label.setProperty("role", "hint")
        top = QFrame()
        top.setObjectName("topbar")
        row = QHBoxLayout()
        row.addWidget(self.link_label)
        row.addWidget(self.link_input, 1)
        row.addWidget(self.action_button)
        column = QVBoxLayout(top)
        column.setContentsMargins(14, 10, 14, 8)
        column.setSpacing(4)
        column.addLayout(row)
        column.addWidget(self.hint_label)

        self.convert_page = ConvertPage()
        self.review_page = ReviewPage(pipeline, self._opener)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.convert_page)
        self.stack.addWidget(self.review_page)
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(top)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.action_button.clicked.connect(self._on_action_button)
        self.link_input.returnPressed.connect(self._on_action_button)
        self.convert_page.notice.action.connect(self._on_notice_action)
        self.review_page.status_changed.connect(self._status)
        self.show_empty()

    # ── 화면 바꾸기 ──

    def _status(self, text: str) -> None:
        self.statusBar().showMessage(text)

    def show_empty(self) -> None:
        """변환 화면의 빈 상태."""
        self._found = None
        self.stack.setCurrentWidget(self.convert_page)
        self.convert_page.hide_progress()
        self.convert_page.notice.clear()
        self.link_input.setReadOnly(False)
        self.link_input.setEnabled(True)
        self.action_button.setEnabled(True)
        self.action_button.setText("변환")
        self.hint_label.show()
        self._status("준비됨")

    def _show_review(self, record: Record) -> None:
        self.stack.setCurrentWidget(self.review_page)
        self.link_input.setText(record.source_url)
        self.link_input.setReadOnly(True)
        self.link_input.setEnabled(True)
        self.action_button.setEnabled(True)
        self.action_button.setText("새 글 변환")
        self.hint_label.hide()
        self.review_page.load(record)

    def _set_busy(self, busy: bool) -> None:
        self.link_input.setEnabled(not busy)
        self.action_button.setEnabled(not busy)

    @property
    def busy(self) -> bool:
        return self._job is not None

    # ── 변환하기 ──

    def _on_action_button(self) -> None:
        if self.stack.currentWidget() is self.review_page:
            self.link_input.clear()
            self.show_empty()
            self.link_input.setFocus()
        else:
            self.submit()

    def submit(self) -> None:
        if self.busy:
            return
        self.convert_page.notice.clear()
        try:
            found = self._pipeline.lookup(self.link_input.text())
        except ConvertFailure as failure:
            self._show_failure(failure)
            return
        self._found = found
        record = found.record
        if record is None:
            self._start(found)
        elif record.stage == "done":
            self.convert_page.notice.show_notice(
                "ok",
                done_title(record),
                record.title,
                [("open_doc", "문서 열기"), ("review_again", "다시 검수"), ("reconvert", "처음부터 다시 변환")],
            )
            self._status("이미 완성한 글입니다")
        else:
            self.convert_page.notice.show_notice(
                "info",
                resume_title(record),
                record.title,
                [("resume", "이어서 검수"), ("reconvert", "처음부터 다시 변환")],
            )
            self._status("검수하던 글입니다")

    def _start(self, found: Lookup) -> None:
        self.convert_page.notice.clear()
        self._set_busy(True)
        self._status("변환 중…")
        self.convert_page.show_progress(1)
        job = _Job(self._pipeline, found.ref)
        job.step.connect(self.convert_page.show_progress)
        job.done.connect(self._on_done)
        job.failed.connect(self._on_failed)
        self._job = job
        job.start()

    def _finish_job(self) -> None:
        self._job = None
        self._set_busy(False)
        self.convert_page.hide_progress()

    def _on_done(self, record: Record) -> None:
        self._finish_job()
        self._show_review(record)

    def _on_failed(self, failure: ConvertFailure) -> None:
        self._finish_job()
        self._show_failure(failure)

    def _show_failure(self, failure: ConvertFailure) -> None:
        log.warning("변환 실패(%s): %s %s", failure.kind, failure.title, failure.detail)
        self.stack.setCurrentWidget(self.convert_page)
        buttons = [("retry", "다시 시도")] if failure.retry and failure.kind != "storage" else []
        self.convert_page.notice.show_notice("error", failure.title, failure.hint, buttons)
        self._status("변환하지 못했습니다")

    # ── 안내 상자의 버튼 ──

    def _on_notice_action(self, key: str) -> None:
        record = self._found.record if self._found else None
        if key == "retry":
            self.submit()
        elif key == "resume" and record:
            self._show_review(record)
        elif key == "open_doc" and record:
            self._open_document(record)
        elif key == "review_again" and record:
            try:
                self._pipeline.reopen(record)
            except ConvertFailure as failure:
                self._show_failure(failure)
                return
            self._show_review(record)
        elif key == "reconvert" and self._found and self._dialogs.confirm_reconvert(self):
            self._start(self._found)

    def _open_document(self, record: Record) -> None:
        path = self._pipeline.document_path(record)
        if path is None or not path.is_file():
            self._status("문서 파일을 찾지 못했습니다. [다시 검수]로 열어 MD를 다시 완성해 주세요")
        elif not self._opener.open_path(path):
            self._status("문서를 열지 못했습니다")

    def closeEvent(self, event) -> None:
        if self.busy and not self._dialogs.confirm_close(self):
            event.ignore()
            return
        super().closeEvent(event)
