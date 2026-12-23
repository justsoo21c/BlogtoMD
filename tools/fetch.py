"""블로그 페이지를 받아 온다. 막힘·로그인·실패를 서로 구별해서 알린다."""

from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
from bs4.dammit import UnicodeDammit

from tools.reader import LoginRequired
from tools.settings import Settings

# 사장이 브라우저로 여는 것과 같은 한 페이지를 받는다. 접속을 막는 사이트는 막힌 대로 받아들인다(우회하지 않는다).
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}


class BlockedError(Exception):
    """사이트가 프로그램의 접속을 막았다(403 등)."""

    def __init__(self, host: str) -> None:
        super().__init__(host)
        self.host = host


class FetchError(Exception):
    """페이지를 받지 못했다(연결 실패, 없는 글, 서버 오류). 메시지는 사장에게 그대로 보여 줄 수 있다."""


@dataclass(frozen=True)
class FetchedPage:
    url: str
    html: str


def make_client(settings: Settings) -> httpx.Client:
    return httpx.Client(timeout=settings.page_timeout_seconds, follow_redirects=True)


def _decode(response: httpx.Response) -> str:
    declared = [response.charset_encoding] if response.charset_encoding else []
    return UnicodeDammit(response.content, known_definite_encodings=declared, is_html=True).unicode_markup or ""


def fetch_page(url: str, client: httpx.Client) -> FetchedPage:
    host = urlsplit(url).hostname or url
    try:
        response = client.get(url, headers=HEADERS)
    except httpx.InvalidURL:
        raise FetchError("글 주소 형식이 올바르지 않아 읽지 못했습니다. 주소를 다시 확인해 주세요.") from None
    except (httpx.ConnectError, httpx.ConnectTimeout):
        raise FetchError("사이트에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요.") from None
    except httpx.TimeoutException:
        raise FetchError("사이트가 정해진 시간 안에 응답하지 않았습니다. 잠시 뒤에 다시 시도해 주세요.") from None
    except httpx.HTTPError as error:
        raise FetchError(f"페이지를 받는 중 오류가 났습니다 ({type(error).__name__}).") from None
    status = response.status_code
    if status in (403, 429):
        raise BlockedError(host)
    if status == 401:
        raise LoginRequired("로그인이 필요합니다")
    if status in (404, 410):
        raise FetchError("글을 찾을 수 없습니다. 삭제됐거나 비공개로 바뀐 글일 수 있습니다.")
    if status >= 400:
        raise FetchError(
            f"사이트에서 글을 받지 못했습니다 (오류 {status}). 사이트가 불안정할 수 있으니 나중에 다시 시도해 주세요."
        )
    return FetchedPage(url=str(response.url), html=_decode(response))
