"""블로그 페이지(HTML)에서 본문 글자, 표, 사진 위치를 뽑아 Article로 만든다.

네이버(모바일 주소의 SmartEditor), 티스토리, 그 밖의 블로그를 읽는다. 사이트마다 본문 영역을 찾는 방법만 다르고,
영역 안을 훑으며 글 조각(Block)을 만드는 방법은 같다. 본문을 못 찾으면 "전략 없음"으로 위장하지 않고
Unreadable이나 LoginRequired로 드러낸다.
"""

import json
import re
from datetime import date
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from tools.article import Article, Block, clean_text
from tools.links import PostRef


class LoginRequired(Exception):
    """로그인해야 보이는 글이다."""


class Unreadable(Exception):
    """페이지는 받았지만 본문을 찾지 못했다(삭제·비공개·구조 변경)."""


_NAVER_ROOTS = [".se-main-container", "#postViewArea", ".post_ct"]
_TISTORY_ROOTS = [".tt_article_useless_p_margin", ".contents_style", ".entry-content", "article"]
_GENERIC_ROOTS = [
    "[itemprop=articleBody]",
    "article .entry-content",
    ".entry-content",
    ".post-content",
    ".post-body",
    ".article-body",
    ".article-content",
    ".td-post-content",
    "article",
    "main",
]
_MIN_ROOT_TEXT = 80  # 이보다 짧은 영역은 본문으로 보지 않는다(머리말 상자나 빈 껍데기)
_SKIP_TAGS = {
    "script", "style", "noscript", "svg", "iframe", "form", "button", "nav", "footer", "aside", "select",
    "option", "template", "head", "canvas", "video", "audio", "object", "embed", "input", "textarea",
}  # fmt: skip
_SKIP_CLASSES = {"se-sticker", "se-oglink", "se-module-oglink", "se-sticker-image", "se-module-map"}
_BLOCK_TAGS = {
    "p", "div", "section", "article", "main", "ul", "ol", "li", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6",
    "dl", "dt", "dd", "figure", "figcaption", "header", "address", "details", "summary", "center",
}  # fmt: skip
_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_LAZY_ATTRS = ("data-lazy-src", "data-src", "data-original", "data-origin-src", "src")
_NAVER_IMAGE_TYPE = "w966"  # 네이버 사진은 주소 끝의 type으로 크기가 정해진다. w800보다 슬라이드 글자가 선명하다.
_TRUNCATED = re.compile(
    r"회원\s*전용|멤버십\s*(전용|회원)|구독자\s*전용|members?[\s-]*only|"
    r"(subscribe|sign\s*in|log\s*in)\s+to\s+(continue|read|view)",
    re.IGNORECASE,
)
# 광고는 주소의 사이트·폴더 이름이나 광고 규격 파일 이름(banner.300x250.png)으로만 거른다. 파일 이름에 banner·tracking이 들어간 진짜 차트는 남긴다.
_AD_HOST_OR_DIR = re.compile(r"(^|[./_-])(banners?|ads?|adserver|doubleclick|tracking|pixel)([./_-]|$)", re.IGNORECASE)
_AD_FILE = re.compile(r"banner[._-]?\d+x\d+|pixel\.", re.IGNORECASE)


def _is_ad_image(url: str) -> bool:
    parts = urlsplit(url)
    folders, _, name = parts.path.rpartition("/")
    return bool(_AD_HOST_OR_DIR.search(f"{parts.hostname or ''}{folders}/") or _AD_FILE.search(name))


_LOGIN_URL = re.compile(r"nidlogin|/login|/signin|/sign-in|accounts\.|/auth/", re.IGNORECASE)
_LOGIN_WORDS = re.compile(r"로그인|sign\s*in|log\s*in", re.IGNORECASE)
_LOGIN_PAGE_MAX_TEXT = 600


def _is_skipped(tag: Tag) -> bool:
    return tag.name in _SKIP_TAGS or bool(_SKIP_CLASSES & set(tag.get("class") or []))


def _text_length(tag: Tag) -> int:
    return len(clean_text(tag.get_text(" ")))


def _find_root(soup: BeautifulSoup, selectors: list[str]) -> Tag | None:
    for selector in selectors:
        for tag in soup.select(selector):
            if _text_length(tag) >= _MIN_ROOT_TEXT or tag.find("img"):
                return tag
    return None


def _densest(soup: BeautifulSoup) -> Tag | None:
    """선택자로 못 찾을 때: 문단 글자가 가장 많은 영역 가운데 가장 안쪽 것."""
    scored = []
    for tag in soup.find_all(["div", "section", "main", "article", "td"]):
        score = sum(len(clean_text(p.get_text())) for p in tag.find_all("p") if not p.find_parent(_SKIP_TAGS))
        if score:
            scored.append((score, tag))
    if not scored:
        return None
    best = max(score for score, _ in scored)
    if best < _MIN_ROOT_TEXT:
        return None
    near_best = [tag for score, tag in scored if score >= best * 0.9]
    return max(near_best, key=lambda tag: len(list(tag.parents)))


def _image_url(img: Tag, page_url: str) -> str:
    for attr in _LAZY_ATTRS:
        value = (img.get(attr) or "").strip()
        if value and not value.startswith("data:"):
            try:
                url = urljoin(page_url, value)
                parts = urlsplit(url)
            except ValueError:  # 주소 형식이 깨진 사진은 건너뛴다
                return ""
            break
    else:
        return ""
    if parts.hostname and parts.hostname.endswith(".pstatic.net"):
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "type"]
        url = parts._replace(query=urlencode(query + [("type", _NAVER_IMAGE_TYPE)])).geturl()
    return url


class _Collector:
    def __init__(self, page_url: str) -> None:
        self.page_url = page_url
        self.blocks: list[Block] = []
        self._buffer: list[str] = []
        self._figures = 0

    def flush(self, kind: str = "text") -> None:
        text = clean_text("".join(self._buffer))
        self._buffer = []
        if text:
            self.blocks.append(Block(kind, text))

    def figure(self, img: Tag) -> None:
        url = _image_url(img, self.page_url)
        if not url or _is_ad_image(url):
            return
        self.flush()
        self._figures += 1
        self.blocks.append(
            Block("figure", figure_no=self._figures, image_url=url, alt=clean_text(img.get("alt") or ""))
        )

    def table(self, table: Tag) -> None:
        self.flush()
        rows = []
        for tr in table.find_all("tr"):
            cells = [clean_text(cell.get_text(" ")) for cell in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(" | ".join(cells))
        if rows:
            self.blocks.append(Block("table", "\n".join(rows)))
        for img in table.find_all("img"):
            if not _is_skipped(img):
                self.figure(img)

    def code(self, pre: Tag) -> None:
        self.flush()
        raw = pre.get_text().translate(dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff")))
        text = "\n".join(line.rstrip() for line in raw.strip("\n").splitlines()).strip("\n")
        if text.strip():
            self.blocks.append(Block("code", text))

    def walk(self, parent: Tag) -> None:
        for child in parent.children:
            if isinstance(child, Comment):
                continue
            if isinstance(child, NavigableString):
                self._buffer.append(str(child))
                continue
            if not isinstance(child, Tag) or _is_skipped(child):
                continue
            name = child.name
            if name == "br":
                self._buffer.append(" ")
            elif name == "img":
                self.figure(child)
            elif name == "table":
                self.table(child)
            elif name == "pre":
                self.code(child)
            elif name in _HEADINGS:
                self.flush()
                self.walk(child)
                self.flush("heading")
            elif name in _BLOCK_TAGS:
                self.flush()
                self.walk(child)
                self.flush()
            else:  # 글 중간의 span, a, b 같은 글자 꾸밈 태그
                self.walk(child)
        # 끝에서 flush는 호출한 쪽이 한다


def _first_date(text: str | None) -> str | None:
    match = re.search(r"(\d{4})\D{1,3}(\d{1,2})\D{1,3}(\d{1,2})", text or "")
    if not match:
        return None
    try:
        return date(*map(int, match.groups())).isoformat()
    except ValueError:
        return None


def _json_ld(soup: BeautifulSoup) -> list[dict]:
    found: list[dict] = []

    def visit(node) -> None:
        if isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, dict):
            found.append(node)
            visit(node.get("@graph"))

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            visit(json.loads(script.string or ""))
        except ValueError:
            continue
    return found


def _author_from_ld(nodes: list[dict]) -> str | None:
    for node in nodes:
        author = node.get("author")
        if isinstance(author, list) and author:
            author = author[0]
        if isinstance(author, dict):
            author = author.get("name")
        if isinstance(author, str) and author.strip():
            return clean_text(author)
    return None


def _meta(soup: BeautifulSoup, *names: str) -> str | None:
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        content = clean_text((tag.get("content") if tag else "") or "")
        if content:
            return content
    return None


def _title(soup: BeautifulSoup, ref: PostRef) -> str:
    if ref.kind == "naver":
        tag = soup.select_one(".se-title-text")
        if tag and clean_text(tag.get_text()):
            return clean_text(tag.get_text())
    title = _meta(soup, "og:title")
    if title:
        return title
    h1 = soup.find("h1")
    if h1 and clean_text(h1.get_text()):
        return clean_text(h1.get_text())
    raw = clean_text(soup.title.get_text()) if soup.title else ""
    return re.sub(r"\s*:\s*네이버 블로그$", "", raw)


def _author(soup: BeautifulSoup, ref: PostRef, nodes: list[dict]) -> str | None:
    if ref.kind == "naver":
        tag = soup.select_one(".blog_author")
        if tag and clean_text(tag.get_text()):
            return clean_text(tag.get_text())
    author = _author_from_ld(nodes) or _meta(soup, "author", "article:author")
    return None if not author or author.startswith(("http://", "https://")) else author


def _published(soup: BeautifulSoup, ref: PostRef, nodes: list[dict]) -> str | None:
    if ref.kind == "naver":
        tag = soup.select_one(".blog_date")
        if tag:
            return _first_date(tag.get_text())
    for node in nodes:
        if _first_date(str(node.get("datePublished") or "")):
            return _first_date(str(node["datePublished"]))
    published = _meta(soup, "article:published_time", "og:regDate", "datePublished")
    if published:
        return _first_date(published)
    time_tag = soup.find("time", attrs={"datetime": True})
    return _first_date(time_tag["datetime"]) if time_tag else None


def _is_login_page(soup: BeautifulSoup, kind: str) -> bool:
    """본문이 없는 페이지가 로그인 화면인가. 비밀번호 칸이 있거나, 글자가 거의 없는데 로그인 안내만 있을 때다.

    메뉴에 '로그인' 링크가 있을 뿐인 빈 껍데기(자바스크립트로 그리는 페이지)를 로그인 글로 오판하지 않도록,
    글자가 많은 페이지는 단어만으로 판단하지 않는다. 네이버는 모든 페이지 위쪽에 로그인 링크가 있어 단어로 판단하지 않는다.
    """
    if soup.find("input", attrs={"type": "password"}):
        return True
    text = clean_text(soup.get_text(" "))
    return kind != "naver" and len(text) < _LOGIN_PAGE_MAX_TEXT and bool(_LOGIN_WORDS.search(text))


def parse_article(html: str, ref: PostRef, page_url: str | None = None) -> Article:
    page_url = page_url or ref.fetch_url
    if _LOGIN_URL.search(urlsplit(page_url).netloc + urlsplit(page_url).path) and not _LOGIN_URL.search(
        urlsplit(ref.fetch_url).netloc + urlsplit(ref.fetch_url).path
    ):
        raise LoginRequired("로그인 화면으로 이동했습니다")
    soup = BeautifulSoup(html or "", "lxml")
    if ref.kind == "naver":
        selectors = _NAVER_ROOTS
    elif ref.kind == "tistory":
        selectors = _TISTORY_ROOTS
    else:
        selectors = _GENERIC_ROOTS
    root = _find_root(soup, selectors) or (_densest(soup) if ref.kind == "other" else None)
    if root is None:
        if _is_login_page(soup, ref.kind):
            raise LoginRequired("본문 대신 로그인 화면이 있습니다")
        raise Unreadable("글 본문을 찾지 못했습니다")

    nodes = _json_ld(soup)
    collector = _Collector(page_url)
    collector.walk(root)
    collector.flush()
    if not collector.blocks:
        raise Unreadable("글 본문을 찾지 못했습니다")
    body = "\n".join(b.text for b in collector.blocks)
    return Article(
        title=_title(soup, ref),
        blocks=collector.blocks,
        author=_author(soup, ref, nodes),
        published=_published(soup, ref, nodes),
        truncated=bool(_TRUNCATED.search(body)),
    )
