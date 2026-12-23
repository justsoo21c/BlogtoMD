"""글 읽기 테스트. 실제 블로그 구조를 흉내 낸 짧은 HTML로 본문·표·사진 위치·머리말 정보를 확인한다.

실제 글 전체는 저작권이 있어 저장소에 넣지 않는다. 실제 글로 읽히는지는 실행으로 따로 확인한다.
"""

import pytest

from tools.links import parse_link
from tools.reader import LoginRequired, Unreadable, parse_article

NAVER = parse_link("https://m.blog.naver.com/kimwh253967/222990512771")
TISTORY = parse_link("https://psystat.tistory.com/177")
OTHER = parse_link("https://example.com/post/1")

NAVER_HTML = """
<html><head><title>퀀트투자, VAA 중도형 전략 : 네이버 블로그</title>
<meta property="og:title" content="퀀트투자, VAA 중도형 전략"></head><body>
<div class="blog_author">감부</div><div class="blog_date">2023. 1. 21. 17:55</div>
<div class="se-title-text">퀀트투자, VAA 중도형 전략</div>
<div class="se-main-container">
  <div class="se-component se-text"><p class="se-text-paragraph">안녕하세요 감주입니다.</p>
    <p class="se-text-paragraph">&#8203;</p>
    <p class="se-text-paragraph">리밸런싱은 월 1회를<br>원칙으로 합니다.</p></div>
  <div class="se-component se-image"><img class="se-image-resource" src="https://mblogthumb-phinf.pstatic.net/a/b.png?type=w80_blur"
       data-lazy-src="https://mblogthumb-phinf.pstatic.net/a/b.png?type=w800" data-width="886"></div>
  <div class="se-component se-sticker"><img class="se-sticker-image" src="https://ssl.pstatic.net/sticker.png"></div>
  <div class="se-component se-quotation"><p class="se-text-paragraph">VAA 중도형 전략 (Balanced)</p></div>
  <div class="se-component se-table"><table><tr><td><p>인자</p></td><td><p>값</p></td></tr>
     <tr><td><p>주기</p></td><td><p>월 1회</p></td></tr></table></div>
  <div class="se-component se-oglink"><img src="https://link.preview/x.png"><p>링크 미리보기 제목</p></div>
</div></body></html>
"""

TISTORY_HTML = """
<html><head><meta property="og:title" content="[백테스팅] 유대인 전략">
<meta property="article:published_time" content="2022-09-04T12:43:46+09:00">
<meta name="author" content="Shift+Window"></head><body>
<div class="contents_style">
  <h2>1. 들어가며</h2><p>첫 문단입니다.</p>
  <pre>import yfinance as yf
df = yf.Ticker('SPY')</pre>
  <figure><img src="https://blog.kakaocdn.net/img.png" srcset="x 2x"></figure>
  <table><tr><th>연도</th><th>수익률</th></tr><tr><td>2020</td><td>12%</td></tr></table>
  <ul><li>항목 하나</li><li>항목 둘</li></ul>
</div><div class="comments"><p>댓글입니다</p></div></body></html>
"""

GENERIC_HTML = """
<html><head><title>Dual Momentum | Some Blog</title>
<script type="application/ld+json">{"@type":"Article","headline":"Dual Momentum","author":{"@type":"Person","name":"Jane Doe"},"datePublished":"2021-03-05T09:00:00Z"}</script>
</head><body><nav><a href="/">Home</a><ul><li>Menu</li></ul></nav>
<article><h1>Dual Momentum</h1>
<div class="entry-content"><p>We rebalance monthly and hold the best asset.</p><p>Results cover 1974 to 2013.</p>
<img src="/images/chart.png"><p>CAGR was 17.4%.</p></div></article>
<footer><p>Copyright</p></footer></body></html>
"""


def _kinds(article):
    return [b.kind for b in article.blocks]


def test_네이버_본문은_문단별_글자와_사진과_표로_뽑는다():
    article = parse_article(NAVER_HTML, NAVER)
    assert article.title == "퀀트투자, VAA 중도형 전략"
    assert [b.text for b in article.blocks if b.kind == "text"] == [
        "안녕하세요 감주입니다.",
        "리밸런싱은 월 1회를 원칙으로 합니다.",
        "VAA 중도형 전략 (Balanced)",
    ]
    table = [b for b in article.blocks if b.kind == "table"]
    assert [b.text for b in table] == ["인자 | 값\n주기 | 월 1회"]


def test_네이버_글쓴이와_게시일을_읽는다():
    article = parse_article(NAVER_HTML, NAVER)
    assert (article.author, article.published) == ("감부", "2023-01-21")


def test_네이버_사진은_원래_순서로_번호가_붙고_큰_그림_주소를_쓴다():
    article = parse_article(NAVER_HTML, NAVER)
    figures = [b for b in article.blocks if b.kind == "figure"]
    assert [(f.figure_no, f.image_url) for f in figures] == [
        (1, "https://mblogthumb-phinf.pstatic.net/a/b.png?type=w966")
    ]
    assert _kinds(article) == ["text", "text", "figure", "text", "table"]  # 사진은 두 번째 문단 바로 뒤


def test_스티커와_링크_미리보기는_본문이_아니다():
    article = parse_article(NAVER_HTML, NAVER)
    assert all("sticker" not in b.image_url and "link.preview" not in b.image_url for b in article.blocks)
    assert all("링크 미리보기" not in b.text for b in article.blocks)


def test_광고_배너_그림은_사진으로_세지_않는다():
    html = (
        "<html><body><article><p>" + "본문입니다. " * 20 + "</p>"
        '<img src="https://s.com/uploads/chart.png"><img src="https://s.com/uploads/sx/banner.300x250.png"></article></body></html>'
    )
    assert [b.image_url for b in parse_article(html, OTHER).blocks if b.kind == "figure"] == [
        "https://s.com/uploads/chart.png"
    ]


def test_티스토리_본문은_제목_문단_코드_표_사진_목록을_순서대로_뽑는다():
    article = parse_article(TISTORY_HTML, TISTORY)
    assert _kinds(article) == ["heading", "text", "code", "figure", "table", "text", "text"]
    assert article.blocks[2].text == "import yfinance as yf\ndf = yf.Ticker('SPY')"
    assert article.blocks[4].text == "연도 | 수익률\n2020 | 12%"
    assert all("댓글" not in b.text for b in article.blocks)


def test_티스토리_제목_게시일_글쓴이를_읽는다():
    article = parse_article(TISTORY_HTML, TISTORY)
    assert (article.title, article.published, article.author) == (
        "[백테스팅] 유대인 전략",
        "2022-09-04",
        "Shift+Window",
    )


def test_그_밖의_블로그는_글_영역만_뽑고_메뉴와_바닥글은_뺀다():
    article = parse_article(GENERIC_HTML, OTHER)
    texts = [b.text for b in article.blocks if b.kind != "figure"]
    assert texts == ["We rebalance monthly and hold the best asset.", "Results cover 1974 to 2013.", "CAGR was 17.4%."]
    assert [b.image_url for b in article.blocks if b.kind == "figure"] == ["https://example.com/images/chart.png"]


def test_그_밖의_블로그도_머리말_정보를_읽는다():
    article = parse_article(GENERIC_HTML, OTHER)
    assert (article.title, article.author, article.published) == ("Dual Momentum", "Jane Doe", "2021-03-05")


def test_글쓴이와_게시일이_없으면_None으로_둔다():
    html = "<html><body><article><p>" + "본문입니다. " * 30 + "</p></article></body></html>"
    article = parse_article(html, OTHER)
    assert (article.author, article.published) == (None, None)


def test_본문_영역이_없는_페이지는_읽지_못한_것이다():
    with pytest.raises(Unreadable):
        parse_article("<html><body><p>삭제되었거나 존재하지 않는 게시글입니다.</p></body></html>", NAVER)


def test_빈_페이지는_읽지_못한_것이다():
    with pytest.raises(Unreadable):
        parse_article("", OTHER)


def test_로그인_화면으로_넘어간_주소면_로그인_필요다():
    with pytest.raises(LoginRequired):
        parse_article(
            "<html><body><p>x</p></body></html>", NAVER, page_url="https://nid.naver.com/nidlogin.login?url=a"
        )


def test_본문이_없고_비밀번호_입력칸이_있으면_로그인_필요다():
    html = '<html><body><form><input type="text" name="id"><input type="password" name="pw"></form></body></html>'
    with pytest.raises(LoginRequired):
        parse_article(html, OTHER)


def test_글자가_많은_빈_껍데기_페이지는_메뉴에_로그인이_있어도_로그인_필요가_아니다():
    html = "<html><body><div id='app'></div><a>로그인</a>" + "<span>메뉴</span>" * 400 + "</body></html>"
    with pytest.raises(Unreadable):
        parse_article(html, OTHER)


def test_글자가_거의_없고_로그인_안내만_있으면_로그인_필요다():
    with pytest.raises(LoginRequired):
        parse_article("<html><body><h1>로그인이 필요합니다</h1></body></html>", OTHER)


def test_본문이_있으면_글에_로그인_글자가_있어도_로그인_필요가_아니다():
    html = "<html><body><article><p>" + "로그인 없이도 읽히는 글입니다. " * 20 + "</p></article></body></html>"
    assert parse_article(html, OTHER).blocks


@pytest.mark.parametrize(
    "marker",
    [
        "이 글은 회원 전용 콘텐츠입니다.",
        "멤버십 전용 글입니다",
        "Members only content below",
        "Subscribe to continue reading",
    ],
)
def test_회원_전용_표시가_있으면_본문이_잘렸을_수_있다고_표시한다(marker):
    html = f"<html><body><article><p>{'일반 본문입니다. ' * 20}</p><p>{marker}</p></article></body></html>"
    assert parse_article(html, OTHER).truncated is True


def test_회원_전용_표시가_없으면_잘린_것으로_보지_않는다():
    assert parse_article(GENERIC_HTML, OTHER).truncated is False


def test_파일_이름에_tracking이나_banner가_들어가도_진짜_차트는_사진으로_센다():
    html = (
        "<html><body><article><p>" + "본문입니다. " * 20 + "</p>"
        '<img src="https://s.com/uploads/trend_tracking_chart.png">'
        '<img src="https://s.com/uploads/banner-equity-curve.png">'
        '<img src="https://s.com/ads/promo.png"></article></body></html>'
    )
    urls = [b.image_url for b in parse_article(html, OTHER).blocks if b.kind == "figure"]
    assert urls == ["https://s.com/uploads/trend_tracking_chart.png", "https://s.com/uploads/banner-equity-curve.png"]


def test_주소가_깨진_사진_태그는_그_사진만_건너뛰고_글은_읽는다():
    html = (
        "<html><body><article><p>" + "본문입니다. " * 20 + "</p>"
        '<img src="http://[bad"><img src="https://s.com/uploads/chart.png"></article></body></html>'
    )
    urls = [b.image_url for b in parse_article(html, OTHER).blocks if b.kind == "figure"]
    assert urls == ["https://s.com/uploads/chart.png"]
