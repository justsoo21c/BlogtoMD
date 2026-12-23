"""화면 글자와 원문 HTML 테스트(완성 기준 6~8). 창 없이 글자만 본다."""

from gui.source_html import ANCHOR, FIGURE_COLOR, MARK_COLOR, build_html, locate
from gui.texts import (
    NOT_FOUND,
    ai_value_text,
    done_title,
    evidence_text,
    meta_text,
    remaining_text,
    resume_title,
)
from tools.article import Block
from tools.images import FigureFile
from tools.records import Record
from tools.review import Evidence, Item, Strategy

BLOCKS = [
    Block("heading", "투자 대상"),
    Block("text", "SPY와 QQQ에 투자합니다. 매월 말에 리밸런싱합니다."),
    Block("figure", figure_no=1, image_url="https://x/1"),
    Block("text", "4개만 넘어도 자산 전체를 안전자산에 넣습니다."),
    Block("figure", figure_no=2, image_url="https://x/2"),
]
FIGURES = [
    FigureFile(1, "001.png", "image/png", 300, 200),
    FigureFile(2, None, "", 0, 0, "사진을 받지 못했습니다 (오류 404)"),
]


def _item(status="sure", evidence=None, value="v", ai_value="v", ai_status=None) -> Item:
    return Item("인자", value, status, ai_value, ai_status or status, evidence or [])


def _record(**kw) -> Record:
    base = dict(  # noqa: C408 (이름 붙인 인자가 읽기 쉽다)
        key="k", kind="naver", slug="s", source_url="https://x", title="제목", converted_at="2026-12-22T14:15:00+09:00",
        model="m", author="감부", figures=FIGURES, strategies=[Strategy("S", [_item("check")], [])],
    )  # fmt: skip
    return Record(**(base | kw))


# ── 근거 칸 ──


def test_글자_근거는_따옴표로_감싸고_그림_근거는_번호로_보인다():
    item = _item(evidence=[Evidence("text", "SPY와 QQQ에 투자합니다.", None, True), Evidence("figure", "", 4, True)])
    assert evidence_text(item) == '"SPY와 QQQ에 투자합니다."\n그림 4'


def test_원문에서_못_찾은_근거_문장에는_이유가_붙는다():
    text = evidence_text(_item("check", [Evidence("text", "없는 문장", None, False)]))
    assert text == f'"없는 문장" — {NOT_FOUND}'
    assert NOT_FOUND == "원문에서 이 문장을 찾지 못했습니다"


def test_사장이_채운_값은_근거_칸에_사장이_채움이라고_보인다():
    assert evidence_text(_item("filled", [Evidence("text", "AI 근거", None, True)])) == "사장이 채움"


def test_근거가_없으면_줄표다():
    assert evidence_text(_item("absent")) == "—"


def test_AI_값이_비어_있으면_글에_없음이라고_보인다():
    assert ai_value_text(_item(ai_value="")) == "(글에 없음)"
    assert ai_value_text(_item(ai_value="월 1회")) == "월 1회"


# ── 아래 막대·머리 글자 ──


def test_남은_인자_수_문구():
    assert remaining_text(_record()) == "확인할 인자 1개 남음"
    done = _record(strategies=[Strategy("S", [_item("confirmed")], [])])
    assert remaining_text(done) == "모든 인자를 확인했습니다"
    assert remaining_text(_record(stage="done")) == "MD를 완성했습니다 (사장 검수함)"


def test_글_정보_줄은_종류_글쓴이_사진_전략_수를_보인다():
    assert meta_text(_record()) == "네이버 블로그 · 감부 · 사진 1장 · 전략 1개"
    assert meta_text(_record(author=None, figures=[])) == "네이버 블로그 · 전략 1개"


def test_다시_넣은_글의_안내_제목():
    assert resume_title(_record()) == "이 글은 검수하던 중입니다. (2026-12-22 오후 2:15 변환, 확인할 인자 1개 남음)"
    clean = _record(strategies=[Strategy("S", [_item("confirmed")], [])])
    assert "모든 인자 확인함" in resume_title(clean)
    assert done_title(_record(completed_at="2026-12-20T15:41:00+09:00")) == (
        "이 글은 2026-12-20 오후 3:41에 MD를 완성했습니다. (사장 검수함)"
    )


# ── 원문 HTML ──


def test_근거_문장은_노란색으로_표시되고_이동_표시가_붙는다():
    item = _item(evidence=[Evidence("text", "4개만 넘어도 자산 전체를", None, True)])
    marks, figs = locate(item, BLOCKS)
    html = build_html(BLOCKS, FIGURES, marks, figs)
    assert f'<span style="background-color:{MARK_COLOR}">4개만 넘어도 자산 전체를</span> 안전자산에 넣습니다.' in html
    assert html.count(f'name="{ANCHOR}"') == 1


def test_근거가_그림이면_그_그림에만_굵은_테두리가_쳐진다():
    marks, figs = locate(_item(evidence=[Evidence("figure", "", 1, True)]), BLOCKS)
    html = build_html(BLOCKS, FIGURES, marks, figs)
    assert html.count(f'bordercolor="{FIGURE_COLOR}"') == 1 and 'border="4"' in html
    assert html.index(f'bordercolor="{FIGURE_COLOR}"') < html.index("그림 2")


def test_애매함은_본문과_그림_두_곳이_모두_표시되고_먼저_나오는_곳으로_이동한다():
    item = _item("ambiguous", [Evidence("figure", "", 1, True), Evidence("text", "4개만 넘어도", None, True)])
    marks, figs = locate(item, BLOCKS)
    html = build_html(BLOCKS, FIGURES, marks, figs)
    assert html.count(f'bordercolor="{FIGURE_COLOR}"') == 1 and f"background-color:{MARK_COLOR}" in html
    assert html.count(f'name="{ANCHOR}"') == 1 and html.index(f'name="{ANCHOR}"') < html.index("<table")


def test_원문에서_못_찾은_근거는_아무것도_표시하지_않는다():
    item = _item("check", [Evidence("text", "없는 문장", None, False), Evidence("figure", "", 99, False)])
    marks, figs = locate(item, BLOCKS)
    assert marks == {} and figs == set()
    html = build_html(BLOCKS, FIGURES, marks, figs)
    assert MARK_COLOR not in html and FIGURE_COLOR not in html and ANCHOR not in html


def test_글자는_원래_순서대로_나오고_사진_번호가_붙는다():
    html = build_html(BLOCKS, FIGURES)
    order = [html.index(s) for s in ("투자 대상", "SPY와 QQQ", "그림 1", "4개만 넘어도", "그림 2")]
    assert order == sorted(order)
    assert 'src="fig:1"' in html and "<h4>투자 대상</h4>" in html


def test_받지_못한_사진은_자리에_이유를_보인다():
    assert "그림 2 · 사진을 받지 못했습니다 (오류 404)" in build_html(BLOCKS, FIGURES)
    assert 'src="fig:2"' not in build_html(BLOCKS, FIGURES)


def test_원문_글자의_꺾쇠와_앰퍼샌드는_그대로_글자로_보인다():
    blocks = [Block("text", "<script>alert(1)</script> A&B")]
    html = build_html(blocks, [])
    assert "<script>" not in html and "&lt;script&gt;" in html and "A&amp;B" in html


def test_줄바꿈과_코드는_모양을_지킨다():
    html = build_html([Block("code", "a = 1\nb = 2"), Block("table", "a | b\nc | d")], [])
    assert "a = 1<br>b = 2" in html and "<pre" in html and "a | b<br>c | d" in html


def test_겹치는_근거는_하나로_합쳐_표시한다():
    item = _item(
        evidence=[
            Evidence("text", "SPY와 QQQ에 투자합니다.", None, True),
            Evidence("text", "QQQ에 투자합니다. 매월", None, True),
        ]
    )
    marks, figs = locate(item, BLOCKS)
    html = build_html(BLOCKS, FIGURES, marks, figs)
    assert html.count(f"background-color:{MARK_COLOR}") == 1
