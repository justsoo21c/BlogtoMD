"""원문 칸: 뽑아 온 글자와 내려받은 사진을 원래 순서대로 보이고, 고른 인자의 근거 위치로 이동해 노랗게 표시한다."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QImage, QTextDocument
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from gui.source_html import ANCHOR, build_html, locate
from tools.records import Record
from tools.review import Item

_MARGIN = 76  # 글 상자 좌우 여백, 그림 상자의 테두리·안쪽 여백, 세로 스크롤바 몫


class SourceView(QWidget):
    open_browser_clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        caption = QLabel("원문 (글자와 사진) · 고른 인자의 근거 위치로 이동합니다")
        caption.setProperty("role", "hint")
        caption.setMinimumWidth(10)
        self.open_button = QPushButton("원문 열기(브라우저)")
        bar = QFrame()
        bar.setObjectName("rbar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(10, 6, 10, 6)
        row.addWidget(caption, 1)
        row.addWidget(self.open_button)
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.setOpenExternalLinks(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(bar)
        layout.addWidget(self.browser, 1)
        self.open_button.clicked.connect(self.open_browser_clicked)

        self._record: Record | None = None
        self._image_dir: Path | None = None
        self._item: Item | None = None
        self._originals: dict[int, QImage] = {}
        self._width = 0
        self.html = ""
        self._scaled: dict[tuple[int, int], QImage] = {}

    def set_record(self, record: Record, image_dir: Path) -> None:
        self._record, self._image_dir, self._item = record, image_dir, None
        self._originals, self._scaled = {}, {}
        self._render()
        self.browser.verticalScrollBar().setValue(0)

    def show_item(self, item: Item | None) -> None:
        self._item = item
        self._render()

    def _available_width(self) -> int:
        return max(160, self.browser.viewport().width() - _MARGIN)

    def _original(self, number: int, file_name: str) -> QImage | None:
        if number not in self._originals:
            self._originals[number] = QImage(str(self._image_dir / file_name)) if self._image_dir else QImage()
        image = self._originals[number]
        return None if image.isNull() else image

    def _fitted(self, number: int, file_name: str, width: int) -> QImage | None:
        """보이는 너비에 맞춘 사진. 너비마다 한 번만 줄인다."""
        key = (number, width)
        if key not in self._scaled:
            image = self._original(number, file_name)
            if image is None:
                return None
            fitted = (
                image.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
                if image.width() > width
                else image
            )
            self._scaled[key] = fitted
        return self._scaled[key]

    def _render(self) -> None:
        if self._record is None:
            return
        bar = self.browser.verticalScrollBar()
        keep = bar.value()
        width = self._available_width()
        if width != self._width:
            self._scaled = {}  # 옛 너비로 줄인 사진은 더 쓰지 않는다(메모리)
        self._width = width
        marks, figures = locate(self._item, self._record.blocks) if self._item else ({}, set())
        scaled: dict[int, QImage] = {}
        document = self.browser.document()
        for figure in self._record.figures:
            if not figure.file_name:
                continue
            image = self._fitted(figure.figure_no, figure.file_name, width)
            if image is not None:
                scaled[figure.figure_no] = image
                document.addResource(QTextDocument.ResourceType.ImageResource, QUrl(f"fig:{figure.figure_no}"), image)
        # 사진 파일을 읽지 못한 그림은 받지 못한 사진처럼 보인다
        shown = [f for f in self._record.figures if f.figure_no in scaled or not f.file_name]
        self.html = build_html(self._record.blocks, shown, marks, figures)
        self.browser.setHtml(self.html)
        if marks or figures:
            self.browser.scrollToAnchor(ANCHOR)
        else:
            bar.setValue(keep)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._maybe_rerender()

    def _maybe_rerender(self) -> None:
        if self._record is not None and abs(self._available_width() - self._width) >= 24:
            self._render()

    def sizeHint(self) -> QSize:
        return QSize(420, 400)
