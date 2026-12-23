"""근거 문장 찾기(완성 기준 18)와 사진 번호 매기기(완성 기준 8, 17)."""

from tools.article import Article, Block, Span, clean_text, find_quote, renumber_figures, source_text


def _article(*blocks: Block) -> Article:
    return Article(title="제목", blocks=list(blocks))


def test_보이지_않는_글자와_연속_공백을_정리한다():
    assert clean_text("안녕\u200b하세요 \u00a0 감주입니다.\u200b") == "안녕하세요 감주입니다."
    assert clean_text("\u200b") == ""


def test_원문에_그대로_있는_문장은_찾는다():
    article = _article(Block("text", "리밸런싱은 월 1회를 원칙으로 합니다."), Block("text", "다음 문단입니다."))
    assert find_quote(article, "월 1회를 원칙으로") == [Span(0, 6, 16)]


def test_원문에_없는_문장은_찾지_못한다():
    article = _article(Block("text", "리밸런싱은 월 1회를 원칙으로 합니다."))
    assert find_quote(article, "리밸런싱은 연 1회입니다.") == []


def test_글자를_하나라도_바꾸면_찾지_못한다():
    article = _article(Block("text", "CAGR 12.9% · 수익 난 달 73.4%"))
    assert find_quote(article, "CAGR 12.8%") == []
    assert find_quote(article, "cagr 12.9%") == []


def test_공백_차이는_같은_문장으로_본다():
    article = _article(Block("text", "샤프지수는   1.07입니다."))
    assert find_quote(article, "샤프지수는 1.07입니다.")


def test_두_문단에_걸친_인용도_찾는다():
    article = _article(Block("text", "첫 문장입니다."), Block("text", "둘째 문장입니다."))
    spans = find_quote(article, "첫 문장입니다. 둘째 문장입니다.")
    assert [s.block_index for s in spans] == [0, 1]


def test_빈_인용은_찾지_못한다():
    article = _article(Block("text", "내용"))
    assert find_quote(article, "") == []
    assert find_quote(article, "   ") == []


def test_사진_블록은_글자_근거로_쓰이지_않는다():
    article = _article(Block("figure", figure_no=1, alt="월 1회 리밸런싱"))
    assert find_quote(article, "월 1회 리밸런싱") == []


def test_정규식_기호가_들어간_인용도_글자_그대로_찾는다():
    article = _article(Block("text", "수익률 (연) [12.9%] + 3*2"))
    assert find_quote(article, "(연) [12.9%] + 3*2")


def test_원문_글자는_사진을_뺀_블록을_줄바꿈으로_이은_것이다():
    article = _article(Block("text", "가"), Block("figure", figure_no=1), Block("text", "나"))
    assert source_text(article) == "가\n나"


def test_사진을_버리면_남은_사진의_번호를_원래_순서대로_다시_매긴다():
    article = _article(
        Block("figure", figure_no=1), Block("text", "a"), Block("figure", figure_no=2), Block("figure", figure_no=3)
    )
    mapping = renumber_figures(article, drop={2})
    assert mapping == {1: 1, 3: 2}
    assert [b.figure_no for b in article.blocks if b.kind == "figure"] == [1, 2]
    assert [b.kind for b in article.blocks] == ["figure", "text", "figure"]
