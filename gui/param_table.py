"""인자표: 전략별로 묶고 '백테스트 인자'와 '블로그 주장 성과'로 나눈다. 확인할 인자에는 ● 표시가 붙는다."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from gui.style import STATUS_COLOR
from gui.texts import ABSENT_VALUE
from tools.review import NEEDS_REVIEW, STATUS_LABEL, Item, Strategy

_GROUP_BG = QColor("#f7f7f7")
_SUB_BG = QColor("#fbfbfb")
_MUTED = QColor("#6b6b6b")


def _label(item: Item) -> str:
    return ("● " if item.status in NEEDS_REVIEW else "") + STATUS_LABEL[item.status]


class ParamTable(QTableWidget):
    item_selected = Signal(object)  # 고른 Item

    def __init__(self) -> None:
        super().__init__(0, 3)
        self.setHorizontalHeaderLabels(["인자", "값", "상태"])
        self.verticalHeader().hide()
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        header = self.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(0, 132)
        self.setColumnWidth(2, 112)
        self._items: dict[int, Item] = {}
        self.itemSelectionChanged.connect(self._on_selection)

    def _on_selection(self) -> None:
        rows = {index.row() for index in self.selectedIndexes()}
        item = self._items.get(next(iter(rows), -1))
        if item is not None:
            self.item_selected.emit(item)

    def _span_row(self, text: str, background: QColor, bold: bool, indent: bool = False) -> None:
        row = self.rowCount()
        self.insertRow(row)
        cell = QTableWidgetItem(("   " if indent else "") + text)
        cell.setFlags(Qt.ItemFlag.ItemIsEnabled)
        cell.setBackground(QBrush(background))
        if bold:
            font = QFont(self.font())
            font.setBold(True)
            cell.setFont(font)
        else:
            cell.setForeground(QBrush(_MUTED))
        self.setItem(row, 0, cell)
        self.setSpan(row, 0, 1, 3)

    def _item_row(self, item: Item) -> None:
        row = self.rowCount()
        self.insertRow(row)
        self._items[row] = item
        name = QTableWidgetItem(item.name)
        name.setToolTip(item.name)
        shown = item.value.replace("\n", " ") if item.value else ABSENT_VALUE
        value = QTableWidgetItem(shown)
        value.setToolTip(item.value or ABSENT_VALUE)
        if not item.value:
            value.setForeground(QBrush(_MUTED))
            font = QFont(self.font())
            font.setItalic(True)
            value.setFont(font)
        status = QTableWidgetItem(_label(item))
        status.setForeground(QBrush(QColor(STATUS_COLOR[item.status])))
        if item.status in NEEDS_REVIEW:
            font = QFont(self.font())
            font.setBold(True)
            status.setFont(font)
        for column, cell in enumerate((name, value, status)):
            self.setItem(row, column, cell)

    def set_strategies(self, strategies: list[Strategy], selected: Item | None = None) -> None:
        """표를 다시 그린다. selected가 있으면 그 행을 다시 고른다(고른 줄이 그대로 남도록)."""
        self.blockSignals(True)
        self.clearSpans()
        self.setRowCount(0)
        self._items = {}
        for number, strategy in enumerate(strategies, start=1):
            self._span_row(f"전략 {number}. {strategy.name}", _GROUP_BG, bold=True)
            self._span_row("백테스트 인자", _SUB_BG, bold=False, indent=True)
            for item in strategy.params:
                self._item_row(item)
            for performance in strategy.performances:
                detail = " · ".join(part for part in (performance.period, performance.source) if part)
                self._span_row(
                    f"블로그 주장 성과 · {performance.label}" + (f" ({detail})" if detail else ""),
                    _SUB_BG,
                    bold=False,
                    indent=True,
                )
                for item in performance.items:
                    self._item_row(item)
        self.blockSignals(False)
        if selected is not None:
            self.select_item(selected, emit=False)

    def select_item(self, item: Item, emit: bool = True) -> None:
        for row, candidate in self._items.items():
            if candidate is item:
                self.blockSignals(True)
                self.selectRow(row)
                self.blockSignals(False)
                self.scrollToItem(self.item(row, 0))
                if emit:
                    self.item_selected.emit(item)
                return

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        row = self.currentRow()
        if row >= 0 and self.item(row, 0) is not None:
            self.scrollToItem(self.item(row, 0))  # 창 크기가 바뀌어도 고른 줄이 보이게

    def items(self) -> list[Item]:
        return [self._items[row] for row in sorted(self._items)]
