"""블로그 글 주소 해석: 어느 블로그인지, 같은 글인지(기록 키), 실제로 읽을 주소.

같은 글 판단(스펙 '기본값'): 네이버는 아이디와 글번호, 티스토리는 블로그 주소와 글번호,
그 밖은 주소에서 ? 뒤와 # 뒤를 뺀 나머지. 단, 사이트 첫 화면에 ?p=123 처럼 글 번호만 달린 주소는
? 뒤가 글을 가리키므로 남긴다(안 남기면 그 사이트의 모든 글이 같은 글로 합쳐진다).
"""

import hashlib
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlsplit

_NAVER_HOSTS = {"blog.naver.com", "m.blog.naver.com"}
_NAVER_ID = re.compile(r"[A-Za-z0-9._-]+")
_NAVER_NO = re.compile(r"\d+")
_TISTORY_HOST = re.compile(r"[a-z0-9-]+\.tistory\.com")
_UNSAFE_FOR_NAME = re.compile(r"[^0-9A-Za-z._\-가-힣]+")
_SLUG_MAX = 80


class InvalidLink(ValueError):
    """블로그 글 주소가 아니다."""


@dataclass(frozen=True)
class PostRef:
    kind: str  # "naver" | "tistory" | "other"
    key: str  # 같은 글인지 판단하는 기준(변환 기록의 키)
    slug: str  # 폴더 이름에 쓰는 글 식별자
    source_url: str  # 사장이 넣은 원래 링크
    fetch_url: str  # 프로그램이 실제로 읽을 주소


def _slug(text: str) -> str:
    cleaned = _UNSAFE_FOR_NAME.sub("_", text).strip("_.")
    return cleaned[:_SLUG_MAX].rstrip("_.") or "post"


def _naver(parts, source_url: str) -> PostRef:
    path = [segment for segment in parts.path.split("/") if segment]
    query = parse_qs(parts.query)
    if path and path[0].lower() in ("postview.naver", "postview.nhn"):
        blog_id = (query.get("blogId") or [""])[0]
        post_no = (query.get("logNo") or [""])[0]
    elif len(path) == 2:
        blog_id, post_no = path
    else:
        raise InvalidLink("네이버 블로그 글 주소가 아닙니다")
    if not _NAVER_ID.fullmatch(blog_id) or not _NAVER_NO.fullmatch(post_no):
        raise InvalidLink("네이버 블로그 글 주소가 아닙니다")
    return PostRef(
        kind="naver",
        key=f"naver:{blog_id}/{post_no}",
        slug=_slug(f"{blog_id}_{post_no}"),
        source_url=source_url,
        fetch_url=f"https://m.blog.naver.com/{blog_id}/{post_no}",
    )


def _tistory(parts, host: str, source_url: str) -> PostRef:
    path = [segment for segment in parts.path.split("/") if segment]
    if path and path[0] == "m":  # 모바일 주소
        path = path[1:]
    if len(path) == 1 and path[0].isdigit():
        post = path[0]
    elif len(path) == 2 and path[0] == "entry":
        post = f"entry/{unquote(path[1])}"
    else:
        raise InvalidLink("티스토리 글 주소가 아닙니다")
    query = f"?{parts.query}" if parts.query else ""
    slug = _slug(f"{host}_{post.replace('/', '_')}")
    if post.startswith(
        "entry/"
    ):  # 제목 주소는 간추리면 다른 글과 같아질 수 있어 지문을 붙인다(숫자 글번호는 그대로 겹치지 않는다)
        fingerprint = hashlib.sha1(f"{host}/{post}".encode()).hexdigest()[:8]
        slug = f"{slug[: _SLUG_MAX - 9]}-{fingerprint}"
    return PostRef(
        kind="tistory",
        key=f"tistory:{host}/{post}",
        slug=slug,
        source_url=source_url,
        fetch_url=f"https://{host}/{'/'.join(path)}{query}",
    )


def _other(parts, host: str, source_url: str) -> PostRef:
    path = parts.path or "/"
    is_front_page = path == "/"
    if is_front_page and not parts.query:
        raise InvalidLink("사이트 첫 화면은 글이 아닙니다")
    base = f"{parts.scheme}://{parts.netloc}{path}"
    identity = f"{base}?{parts.query}" if is_front_page else base
    fetch = f"{base}?{parts.query}" if parts.query else base
    slug_source = host + path.rstrip("/").replace("/", "_") if not is_front_page else f"{host}_{parts.query}"
    # 주소를 폴더 이름으로 간추리면 서로 다른 글이 같아질 수 있어, 주소 전체의 짧은 지문을 붙여 겹치지 않게 한다.
    fingerprint = hashlib.sha1(identity.encode("utf-8")).hexdigest()[:8]
    slug = f"{_slug(slug_source)[: _SLUG_MAX - 9]}-{fingerprint}"
    return PostRef(kind="other", key=f"other:{identity}", slug=slug, source_url=source_url, fetch_url=fetch)


def parse_link(text: str) -> PostRef:
    source_url = (text or "").strip()
    try:
        parts = urlsplit(source_url)
        parts.port  # noqa: B018 (포트가 숫자가 아니면 여기서 ValueError가 난다)
        host = (parts.hostname or "").lower()
    except ValueError:
        raise InvalidLink("블로그 글 주소가 아닙니다") from None
    if parts.scheme not in ("http", "https") or "." not in host:
        raise InvalidLink("블로그 글 주소가 아닙니다")
    if host in _NAVER_HOSTS:
        return _naver(parts, source_url)
    if _TISTORY_HOST.fullmatch(host):
        return _tistory(parts, host, source_url)
    return _other(parts, host, source_url)
