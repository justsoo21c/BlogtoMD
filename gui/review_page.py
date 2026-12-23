"""검수 화면: 왼쪽 인자표와 편집 칸, 오른쪽 원문, 아래 남은 인자 수와 [MD 완성]."""

import logging
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSplitter, QVBoxLayout, QWidget

from gui.notice import Notice
from gui.param_editor import ParamEditor
from gui.param_table import ParamTable
from gui.source_view import SourceView
from gui.texts import meta_text, remaining_text
from tools.document import DOC_NAME
from tools.pipeline import ConvertFailure, Pipeline
from tools.records import Record, format_when
from tools.review import NEEDS_REVIEW, Item, ReviewError, all_items, confirm, remaining, revert, save_value

log = logging.getLogger("blogtomd")
REVIEWING_STATUS = "검수 중 · 맞음·값 저장·되돌리기를 누르면 바로 저장됩니다"


def _set(label: QLabel, **props) -> None:
    for key, value in props.items():
        label.setProperty(key, value)
    label.style().unpolish(label)
    label.style().polish(label)


class ReviewPage(QWidget):
    status_changed = Signal(str)  # 창 맨 아래 상태 줄 글자

    def __init__(self, pipeline: Pipeline, opener) -> None:
        super().__init__()
        self._pipeline = pipeline
        self._opener = opener
        self._record: Record | None = None
        self._selected: Item | None = None

        self.title_label = QLabel()
        self.title_label.setProperty("role", "title")
        self.title_label.setMinimumWidth(10)
        self.meta_label = QLabel()
        self.meta_label.setProperty("role", "hint")
        self.check_notice = Notice(inline=True)
        self.truncated_notice = Notice(inline=True)
        self.error_notice = Notice(inline=True)
        head = QFrame()
        head.setObjectName("rhead")
        title_row = QHBoxLayout()
        title_row.addWidget(self.title_label, 1)
        title_row.addWidget(self.meta_label)
        column = QVBoxLayout(head)
        column.setContentsMargins(14, 8, 14, 8)
        column.setSpacing(6)
        column.addLayout(title_row)
        for notice in (self.error_notice, self.check_notice, self.truncated_notice):
            column.addWidget(notice)

        self.table = ParamTable()
        self.editor = ParamEditor()
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        left_layout.addWidget(self.table, 1)
        left_layout.addWidget(self.editor)
        left.setMinimumWidth(420)
        self.source = SourceView()
        self.source.setMinimumWidth(320)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.addWidget(left)
        self.split.addWidget(self.source)
        self.split.setChildrenCollapsible(False)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 1)

        self.count_label = QLabel()
        self.count_label.setProperty("role", "count")
        self.path_label = QLabel()
        self.path_label.setProperty("role", "path")
        self.path_label.setMinimumWidth(10)
        self.open_doc_button = QPushButton("문서 열기")
        self.open_folder_button = QPushButton("폴더 열기")
        self.finish_button = QPushButton("MD 완성")
        self.finish_button.setProperty("primary", True)
        foot = QFrame()
        foot.setObjectName("rfoot")
        foot_row = QHBoxLayout(foot)
        foot_row.setContentsMargins(14, 8, 14, 8)
        foot_row.addWidget(self.count_label, 1)
        foot_row.addWidget(self.path_label)
        for button in (self.open_doc_button, self.open_folder_button, self.finish_button):
            foot_row.addWidget(button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(head)
        layout.addWidget(self.split, 1)
        layout.addWidget(foot)

        self.table.item_selected.connect(self._select)
        self.editor.confirm_clicked.connect(self._on_confirm)
        self.editor.save_clicked.connect(self._on_save)
        self.editor.revert_clicked.connect(self._on_revert)
        self.source.open_browser_clicked.connect(self._open_source)
        self.open_doc_button.clicked.connect(self._open_document)
        self.open_folder_button.clicked.connect(self._open_folder)
        self.finish_button.clicked.connect(self._on_finish)

    # ── 열기 ──

    @property
    def record(self) -> Record | None:
        return self._record

    @property
    def locked(self) -> bool:
        return self._record is not None and self._record.stage == "done"

    def load(self, record: Record) -> None:
        self._record = record
        self.error_notice.clear()
        self.title_label.setText(record.title)
        self.title_label.setToolTip(record.title)
        self.meta_label.setText(meta_text(record))
        self.source.set_record(record, self._pipeline.image_dir(record))
        self.truncated_notice.clear()
        if record.truncated:
            self.truncated_notice.show_notice(
                "warn",
                '본문이 잘렸을 수 있습니다 ("회원 전용" 부분 있음).',
                "빠진 인자가 있을 수 있으니 [원문 열기]로 전체 글을 확인하세요.",
            )
        items = all_items(record.strategies)
        first = next((i for i in items if i.status in NEEDS_REVIEW), items[0] if items else None)
        self._refresh(first)
        if first is not None:
            self._select(first)
        self.status_changed.emit(self._status_text())

    # ── 화면 갱신 ──

    def _status_text(self) -> str:
        if self.locked and self._record.completed_at:
            return f"완성 · {format_when(self._record.completed_at)} 저장"
        return REVIEWING_STATUS

    def _refresh(self, selected: Item | None) -> None:
        record = self._record
        self.table.set_strategies(record.strategies, selected)
        left = remaining(record.strategies)
        self.count_label.setText(remaining_text(record))
        _set(self.count_label, zero="true" if (left == 0 or self.locked) else "false")
        done = self.locked
        self.finish_button.setVisible(not done)
        self.finish_button.setEnabled(left == 0 and not done)
        for widget in (self.open_doc_button, self.open_folder_button, self.path_label):
            widget.setVisible(done)
        if done and record.doc_folder:
            shown = os.path.join("output", record.doc_folder, DOC_NAME)
            self.path_label.setText(shown)
            self.path_label.setToolTip(str(self._pipeline.document_path(record) or shown))
        self.check_notice.clear()
        if any(i.status == "check" for i in all_items(record.strategies)):
            self.check_notice.show_notice(
                "error",
                '근거 문장이 원문에 없는 인자가 있습니다 (빨간 "확인 필요").',
                "지어낸 값일 수 있으니 원문에서 직접 확인하거나 고쳐 주세요.",
            )

    def _select(self, item: Item) -> None:
        self._selected = item
        self.editor.show_item(item, self.locked)
        self.source.show_item(item)

    # ── 누를 때마다 저장하는 동작 ──

    def _persist(self) -> bool:
        try:
            self._pipeline.save(self._record)
        except ConvertFailure as failure:
            log.warning("검수 저장 실패: %s", failure.detail)
            self.error_notice.show_notice("error", failure.title, failure.hint)
            return False
        self.error_notice.clear()
        return True

    def _next_after_change(self) -> None:
        items = all_items(self._record.strategies)
        target = next((i for i in items if i.status in NEEDS_REVIEW), self._selected)
        self._refresh(target)
        if target is not None:
            self._select(target)

    def _on_confirm(self) -> None:
        item = self._selected
        if item is None or self.locked:
            return
        try:
            confirm(item)
        except ReviewError as error:
            self.editor.set_error(str(error))
            return
        self._persist()
        self._next_after_change()

    def _on_save(self, text: str) -> None:
        item = self._selected
        if item is None or self.locked:
            return
        try:
            changed = save_value(item, text)
        except ReviewError as error:
            self.editor.set_error(str(error))
            return
        if not changed:
            self.editor.set_error("")
            return
        self._persist()
        self._next_after_change()

    def _on_revert(self) -> None:
        item = self._selected
        if item is None or self.locked:
            return
        revert(item)
        self._persist()
        self._refresh(item)
        self._select(item)

    def _on_finish(self) -> None:
        if self._record is None or self.locked:
            return
        try:
            self._pipeline.finish(self._record)
        except ConvertFailure as failure:
            log.warning("MD 완성 실패: %s", failure.detail)
            self.error_notice.show_notice("error", failure.title, failure.hint)
            return
        self.error_notice.clear()
        self._refresh(self._selected)
        if self._selected is not None:
            self._select(self._selected)
        self.status_changed.emit(self._status_text())

    # ── 열기 버튼 ──

    def _open_source(self) -> None:
        if self._record is not None and not self._opener.open_url(self._record.source_url):
            self.status_changed.emit("브라우저를 열지 못했습니다")

    def _open_document(self) -> None:
        path = self._pipeline.document_path(self._record) if self._record else None
        if path is None or not path.is_file():
            self.status_changed.emit("문서 파일을 찾지 못했습니다. [다시 검수]로 열어 MD를 다시 완성해 주세요")
        elif not self._opener.open_path(path):
            self.status_changed.emit("문서를 열지 못했습니다")

    def _open_folder(self) -> None:
        path = self._pipeline.document_path(self._record) if self._record else None
        if path is None or not path.parent.is_dir():
            self.status_changed.emit("문서 폴더를 찾지 못했습니다. [다시 검수]로 열어 MD를 다시 완성해 주세요")
        elif not self._opener.open_path(path.parent):
            self.status_changed.emit("폴더를 열지 못했습니다")
