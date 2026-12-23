"""읽어 온 블로그 글의 구조와, 근거 문장이 원문에 있는지 찾는 일.

근거 검사는 AI 판단이 아니라 이 코드가 한다(스펙 완성 기준 18). 글자는 한 글자도 바꾸지 않은 것만 찾은 것으로 친다.
공백(줄바꿈 포함)의 개수와 보이지 않는 글자만 무시한다.
"""

import re
from dataclasses import dataclass, field

_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))
TEXT_KINDS = ("heading", "text", "quote", "table", "code")


@dataclass
class Block:
    kind: str  # heading | text | quote | table | code | figure
    text: str = ""
    figure_no: int | None = None
    image_url: str = ""
    alt: str = ""


@dataclass(frozen=True)
class Span:
    block_index: int
    start: int
    end: int


@dataclass
class Article:
    title: str
    blocks: list[Block] = field(default_factory=list)
    author: str | None = None
    published: str | None = None
    truncated: bool = False


def clean_text(text: str) -> str:
    """보이지 않는 글자를 없애고, 연속된 공백을 한 칸으로 줄인다."""
    return re.sub(r"\s+", " ", text.translate(_INVISIBLE)).strip()


def _text_blocks(article: Article) -> list[tuple[int, str]]:
    return [(i, b.text) for i, b in enumerate(article.blocks) if b.kind in TEXT_KINDS]


def source_text(article: Article) -> str:
    return "\n".join(text for _, text in _text_blocks(article))


def find_quote(article: Article, quote: str) -> list[Span]:
    """근거 문장이 원문에 있으면 그 위치(처음 나온 곳)를 글 조각별로 돌려준다. 없으면 빈 목록.

    여러 곳에 같은 문장이 있어도 처음 나온 곳만 돌려준다. 있는지 없는지 판단하는 데는 충분하다.
    """
    tokens = quote.translate(_INVISIBLE).split()
    if not tokens:
        return []
    pattern = re.compile(r"\s+".join(re.escape(token) for token in tokens))
    blocks = _text_blocks(article)
    haystack = "\n".join(text for _, text in blocks)
    match = pattern.search(haystack)
    if not match:
        return []
    spans = []
    offset = 0
    for index, text in blocks:
        start, end = max(match.start(), offset), min(match.end(), offset + len(text))
        if start < end:
            spans.append(Span(index, start - offset, end - offset))
        offset += len(text) + 1
    return spans


def renumber_figures(article: Article, drop: set[int]) -> dict[int, int]:
    """버릴 사진을 빼고 남은 사진에 원래 순서대로 1번부터 다시 번호를 매긴다. {옛 번호: 새 번호}를 돌려준다."""
    kept = [b for b in article.blocks if not (b.kind == "figure" and b.figure_no in drop)]
    mapping: dict[int, int] = {}
    for block in kept:
        if block.kind == "figure":
            mapping[block.figure_no] = len(mapping) + 1
            block.figure_no = mapping[block.figure_no]
    article.blocks = kept
    return mapping
