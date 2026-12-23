"""원문 칸에 넣을 HTML을 만든다. Qt 위젯 없이 글자만 다루므로 따로 테스트한다.

Qt 글 상자가 알아듣는 단순한 HTML만 쓴다(표, 문단, 배경색). 근거 문장은 노란 배경, 근거 사진은 굵은 노란 테두리다.
"""

from html import escape

from tools.article import Article, Block, Span, find_quote
from tools.images import FigureFile
from tools.review import Item

MARK_COLOR = "#fff176"
FIGURE_COLOR = "#f2c200"
ANCHOR = "evidence"


def locate(item: Item, blocks: list[Block]) -> tuple[dict[int, list[tuple[int, int]]], set[int]]:
    """항목의 근거가 원문의 어디인지: ({글 조각 번호: [(시작, 끝)...]}, {그림 번호...}). 못 찾은 근거는 뺀다."""
    article = Article(title="", blocks=blocks)
    spans: dict[int, list[tuple[int, int]]] = {}
    figures: set[int] = set()
    for evidence in item.evidence:
        if evidence.kind == "figure":
            if evidence.found and evidence.figure_no is not None:
                figures.add(evidence.figure_no)
        elif evidence.found:
            span: Span
            for span in find_quote(article, evidence.quote):
                spans.setdefault(span.block_index, []).append((span.start, span.end))
    return spans, figures


def _merge(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _text(text: str) -> str:
    return escape(text).replace("\n", "<br>")


def _marked(text: str, ranges: list[tuple[int, int]]) -> tuple[str, bool]:
    if not ranges:
        return _text(text), False
    out, at = [], 0
    for start, end in _merge(ranges):
        out.append(_text(text[at:start]))
        out.append(f'<span style="background-color:{MARK_COLOR}">{_text(text[start:end])}</span>')
        at = end
    out.append(_text(text[at:]))
    return "".join(out), True


def _figure(block: Block, file: FigureFile | None, marked: bool, width: int | None) -> str:
    border = 4 if marked else 1
    color = FIGURE_COLOR if marked else "#cccccc"
    number = block.figure_no
    if file is None or not file.file_name:
        reason = file.error if file and file.error else "사진을 받지 못했습니다"
        inner = f'<span style="color:#6b6b6b">그림 {number} · {escape(reason)}</span>'
    else:
        size = f' width="{width}"' if width else ""  # 이미 알맞게 줄인 그림은 크기를 따로 정하지 않는다
        inner = f'<img src="fig:{number}"{size}><br><span style="color:#6b6b6b">그림 {number}</span>'
    return (
        f'<table border="{border}" bordercolor="{color}" cellpadding="6" cellspacing="0" width="100%">'
        f"<tr><td>{inner}</td></tr></table><p></p>"
    )


def build_html(
    blocks: list[Block],
    figures: list[FigureFile],
    marks: dict[int, list[tuple[int, int]]] | None = None,
    marked_figures: set[int] | None = None,
    width: int | None = None,
) -> str:
    """marks: {글 조각 번호: [(시작, 끝)...]}, marked_figures: 테두리를 칠 그림 번호. 첫 근거 앞에 이동용 표시(ANCHOR)가 붙는다."""
    marks = marks or {}
    marked_figures = marked_figures or set()
    by_number = {f.figure_no: f for f in figures}
    parts: list[str] = []
    anchored = False
    for index, block in enumerate(blocks):
        if block.kind == "figure":
            hit = block.figure_no in marked_figures
            if hit and not anchored:
                parts.append(f'<a name="{ANCHOR}"></a>')
                anchored = True
            parts.append(_figure(block, by_number.get(block.figure_no), hit, width))
            continue
        body, hit = _marked(block.text, marks.get(index, []))
        if hit and not anchored:
            body = f'<a name="{ANCHOR}"></a>{body}'
            anchored = True
        if block.kind == "heading":
            parts.append(f"<h4>{body}</h4>")
        elif block.kind == "code":
            parts.append(f'<pre style="background-color:#f4f4f4">{body}</pre>')
        elif block.kind == "table":
            parts.append(f'<p style="font-family:Consolas">{body}</p>')
        elif block.kind == "quote":
            parts.append(f'<blockquote style="color:#444444">{body}</blockquote>')
        else:
            parts.append(f"<p>{body}</p>")
    return "".join(parts)
