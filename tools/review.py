"""검수 모델: 인자·성과 한 줄(Item)과, 사장이 하는 확인·수정·되돌리기."""

from dataclasses import dataclass, field

# 상태. AI가 정리한 직후: sure, picture, ambiguous, absent, check / 검수 뒤: confirmed, edited, filled
STATUS_LABEL = {
    "sure": "확실",
    "picture": "그림에서 읽음",
    "ambiguous": "애매함",
    "absent": "글에 없음",
    "check": "확인 필요",
    "confirmed": "사장 확인",
    "edited": "사장 수정",
    "filled": "사장이 채움",
}
NEEDS_REVIEW = {"picture", "ambiguous", "check"}


class ReviewError(ValueError):
    """사장에게 그대로 보여 줄 수 있는 메시지를 담는다."""


@dataclass
class Evidence:
    kind: str  # "text" | "figure"
    quote: str = ""
    figure_no: int | None = None
    found: bool = True  # 글자 근거가 원문에서 발견되었는가


@dataclass
class Item:
    name: str
    value: str
    status: str
    ai_value: str
    ai_status: str
    evidence: list[Evidence] = field(default_factory=list)


@dataclass
class Performance:
    label: str
    period: str
    source: str
    items: list[Item] = field(default_factory=list)


@dataclass
class Strategy:
    name: str
    params: list[Item] = field(default_factory=list)
    performances: list[Performance] = field(default_factory=list)


def all_items(strategies: list[Strategy]) -> list[Item]:
    items = []
    for strategy in strategies:
        items += strategy.params
        for performance in strategy.performances:
            items += performance.items
    return items


def remaining(strategies: list[Strategy]) -> int:
    """아직 확인하지 않은 확인할 인자의 수. 0이 되어야 MD를 완성할 수 있다."""
    return sum(item.status in NEEDS_REVIEW for item in all_items(strategies))


def confirm(item: Item) -> None:
    if item.status not in NEEDS_REVIEW:
        raise ReviewError("확인할 인자가 아닙니다.")
    item.status = "confirmed"


def save_value(item: Item, text: str) -> bool:
    """사장이 쓴 값을 저장한다. 바뀌었으면 True.

    - 글에 없던 인자에 값을 넣으면 '사장이 채움', AI가 찾은 인자를 고치면 '사장 수정'.
    - AI가 정리한 값을 그대로 다시 쓰면 고친 것이 아니다. 확인할 인자였으면 '사장 확인', 아니면 AI가 정리한 상태로 돌아간다.
    - AI가 찾은 값을 비우는 저장은 막는다(틀렸다면 맞는 값을 넣어야 문서가 완성된다).
    """
    value = text.strip()
    if value == item.value:
        return False
    if not value:
        if item.ai_status != "absent":
            raise ReviewError("값을 비울 수 없습니다. 틀린 값이면 맞는 값을 넣어 주세요.")
        item.value, item.status = "", "absent"
        return True
    item.value = value
    if value == item.ai_value:
        item.status = "confirmed" if item.ai_status in NEEDS_REVIEW else item.ai_status
    else:
        item.status = "filled" if item.ai_status == "absent" else "edited"
    return True


def revert(item: Item) -> None:
    item.value, item.status = item.ai_value, item.ai_status
