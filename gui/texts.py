"""화면에 보이는 글자를 만드는 곳. 위젯 없이 테스트한다."""

from tools.document import BLOG_KIND
from tools.records import Record, format_when
from tools.review import Evidence, Item, remaining

ABSENT_VALUE = "글에 없음"
NOT_FOUND = "원문에서 이 문장을 찾지 못했습니다"
FILL_HINT = '글에 없음. 사장님이 아는 값을 넣으면 "사장이 채움"으로 표시됩니다.'


def _evidence_line(evidence: Evidence) -> str:
    if evidence.kind == "figure":
        return (
            f"그림 {evidence.figure_no}" if evidence.found else f"그림 {evidence.figure_no} (이 번호의 사진이 없습니다)"
        )
    quote = f'"{evidence.quote}"'
    return quote if evidence.found else f"{quote} — {NOT_FOUND}"


def evidence_text(item: Item) -> str:
    """편집 칸 아래 '근거' 칸. 사장이 채운 값에는 AI 근거를 보이지 않는다(문서와 같다)."""
    if item.status == "filled":
        return "사장이 채움"
    return "\n".join(_evidence_line(e) for e in item.evidence) or "—"


def ai_value_text(item: Item) -> str:
    return item.ai_value or f"({ABSENT_VALUE})"


def remaining_text(record: Record) -> str:
    left = remaining(record.strategies)
    if record.stage == "done":
        return "MD를 완성했습니다 (사장 검수함)"
    return f"확인할 인자 {left}개 남음" if left else "모든 인자를 확인했습니다"


def meta_text(record: Record) -> str:
    parts = [BLOG_KIND.get(record.kind, record.kind)]
    if record.author:
        parts.append(record.author)
    pictures = sum(1 for f in record.figures if f.file_name)
    if pictures:
        parts.append(f"사진 {pictures}장")
    parts.append(f"전략 {len(record.strategies)}개")
    return " · ".join(parts)


def resume_title(record: Record) -> str:
    left = remaining(record.strategies)
    state = f"확인할 인자 {left}개 남음" if left else "모든 인자 확인함"
    return f"이 글은 검수하던 중입니다. ({format_when(record.converted_at)} 변환, {state})"


def done_title(record: Record) -> str:
    return f"이 글은 {format_when(record.completed_at or record.converted_at)}에 MD를 완성했습니다. (사장 검수함)"
