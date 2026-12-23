"""페이지 받기 테스트. 실제 인터넷 대신 가짜 응답을 쓴다(외부 경계만 가짜로 만든다)."""

import httpx
import pytest

from tools.fetch import BlockedError, FetchedPage, FetchError, fetch_page
from tools.reader import LoginRequired


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_정상_응답은_주소와_글자를_돌려준다():
    page = fetch_page("https://example.com/a", _client(lambda r: httpx.Response(200, text="<p>안녕</p>")))
    assert page == FetchedPage(url="https://example.com/a", html="<p>안녕</p>")


def test_브라우저처럼_보이는_머리글과_한국어_우선을_보낸다():
    seen = {}

    def handler(request):
        seen.update(request.headers)
        return httpx.Response(200, text="x")

    fetch_page("https://example.com/a", _client(handler))
    assert "Mozilla/5.0" in seen["user-agent"]
    assert seen["accept-language"].startswith("ko")


def test_사이트가_접속을_막으면_BlockedError에_사이트_이름을_담는다():
    with pytest.raises(BlockedError) as caught:
        fetch_page("https://alphaarchitect.com/x", _client(lambda r: httpx.Response(403, text="Forbidden")))
    assert caught.value.host == "alphaarchitect.com"


def test_너무_자주_요청해_막힌_429도_접속_막힘이다():
    with pytest.raises(BlockedError):
        fetch_page("https://example.com/a", _client(lambda r: httpx.Response(429)))


def test_401은_로그인_필요다():
    with pytest.raises(LoginRequired):
        fetch_page("https://example.com/a", _client(lambda r: httpx.Response(401)))


def test_없는_글은_읽지_못한_이유를_알린다():
    with pytest.raises(FetchError, match="찾을 수 없"):
        fetch_page("https://example.com/a", _client(lambda r: httpx.Response(404)))


def test_서버_오류는_사이트_문제라고_알린다():
    with pytest.raises(FetchError, match="사이트"):
        fetch_page("https://example.com/a", _client(lambda r: httpx.Response(503)))


def test_연결이_안_되면_인터넷_확인을_알린다():
    def handler(request):
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(FetchError, match="인터넷"):
        fetch_page("https://example.com/a", _client(handler))


def test_응답이_너무_늦으면_시간_초과를_알린다():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(FetchError, match="시간"):
        fetch_page("https://example.com/a", _client(handler))


def test_넘어간_뒤_최종_주소를_돌려준다():
    def handler(request):
        if request.url.path == "/a":
            return httpx.Response(302, headers={"location": "https://nid.naver.com/nidlogin.login"})
        return httpx.Response(200, text="login")

    assert fetch_page("https://example.com/a", _client(handler)).url == "https://nid.naver.com/nidlogin.login"


def test_글자_인코딩이_EUC_KR이어도_한글이_깨지지_않는다():
    body = "<html><head><meta charset='euc-kr'></head><body>한글 본문</body></html>".encode("euc-kr")
    page = fetch_page("https://example.com/a", _client(lambda r: httpx.Response(200, content=body)))
    assert "한글 본문" in page.html


def test_형식이_깨진_주소는_읽지_못한_이유로_알린다():
    def handler(request):
        raise httpx.InvalidURL("bad address")

    with pytest.raises(FetchError, match="주소"):
        fetch_page("https://example.com/a", _client(handler))
