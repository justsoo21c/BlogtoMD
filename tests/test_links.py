"""링크 해석 테스트. 완성 기준 5(네이버 세 주소 = 같은 글), 22(링크 아님), 기본값 '같은 글 판단'."""

import re

import pytest

from tools.links import InvalidLink, parse_link

NAVER_PC = "https://blog.naver.com/kimwh253967/222990512771"
NAVER_POSTVIEW = "https://blog.naver.com/PostView.naver?blogId=kimwh253967&logNo=222990512771"
NAVER_MOBILE = "https://m.blog.naver.com/kimwh253967/222990512771"


@pytest.mark.parametrize("url", [NAVER_PC, NAVER_POSTVIEW, NAVER_MOBILE])
def test_네이버_세_가지_주소는_같은_글로_읽고_같은_키로_기록한다(url):
    ref = parse_link(url)
    assert ref.kind == "naver"
    assert ref.key == "naver:kimwh253967/222990512771"
    assert ref.slug == "kimwh253967_222990512771"


@pytest.mark.parametrize("url", [NAVER_PC, NAVER_POSTVIEW, NAVER_MOBILE])
def test_네이버는_어떤_주소든_모바일_주소로_읽는다(url):
    assert parse_link(url).fetch_url == NAVER_MOBILE


def test_원래_링크는_사장이_넣은_주소_그대로_남긴다():
    assert parse_link("  " + NAVER_POSTVIEW + "  ").source_url == NAVER_POSTVIEW


def test_네이버_모바일_PostView_주소도_같은_글이다():
    url = "https://m.blog.naver.com/PostView.naver?blogId=kimwh253967&logNo=222990512771&navType=by"
    assert parse_link(url).key == "naver:kimwh253967/222990512771"


def test_티스토리는_블로그_주소와_글번호로_판단한다():
    ref = parse_link("https://psystat.tistory.com/177?category=1#top")
    assert (ref.kind, ref.key, ref.slug) == ("tistory", "tistory:psystat.tistory.com/177", "psystat.tistory.com_177")
    assert ref.fetch_url == "https://psystat.tistory.com/177?category=1"


def test_티스토리_모바일_주소와_PC_주소는_같은_글이다():
    assert parse_link("https://psystat.tistory.com/m/177").key == parse_link("https://psystat.tistory.com/177").key


def test_티스토리_제목_주소도_글이다():
    ref = parse_link("https://psystat.tistory.com/entry/some-title")
    assert ref.kind == "tistory"
    assert ref.key == "tistory:psystat.tistory.com/entry/some-title"


def test_그_밖의_블로그는_물음표와_해시_뒤를_뺀_주소로_판단한다():
    ref = parse_link("https://allocatesmartly.com/vigilant-asset-allocation/?utm_source=x#comments")
    assert ref.kind == "other"
    assert ref.key == "other:https://allocatesmartly.com/vigilant-asset-allocation/"
    assert re.fullmatch(r"allocatesmartly\.com_vigilant-asset-allocation-[0-9a-f]{8}", ref.slug)


def test_주소가_다른_글은_이름이_간추려져_같아져도_폴더_이름이_겹치지_않는다():
    first = parse_link("https://example.com/x_y")
    second = parse_link("https://example.com/x/y")
    assert first.key != second.key
    assert first.slug != second.slug


def test_같은_글은_몇_번을_넣어도_폴더_이름이_같다():
    assert parse_link("https://example.com/a/b?x=1").slug == parse_link("https://example.com/a/b?x=2#c").slug


def test_글_주소에_물음표가_있어도_읽을_때는_해시만_뺀다():
    ref = parse_link("https://example.com/?p=123#c")
    assert ref.fetch_url == "https://example.com/?p=123"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "VAA 중도형 전략",
        "blog.naver.com/kimwh253967/222990512771",
        "ftp://example.com/a",
        "https://",
        "https://localhost/a",
        "https://blog.naver.com/kimwh253967",  # 블로그 첫 화면은 글이 아니다
        "https://blog.naver.com/PostView.naver?blogId=kimwh253967",  # 글번호 없음
        "https://example.com",  # 사이트 첫 화면
    ],
)
def test_블로그_글_주소가_아니면_거부한다(text):
    with pytest.raises(InvalidLink):
        parse_link(text)


def test_티스토리_제목_주소는_제목이_거의_같아도_폴더_이름이_겹치지_않는다():
    long_prefix = "가" * 70
    for first, second in [
        ("https://x.tistory.com/entry/a:b", "https://x.tistory.com/entry/a_b"),
        (f"https://x.tistory.com/entry/{long_prefix}1", f"https://x.tistory.com/entry/{long_prefix}2"),
    ]:
        a, b = parse_link(first), parse_link(second)
        assert a.key != b.key and a.slug != b.slug


@pytest.mark.parametrize("text", ["https://[blog.naver.com/abc/123", "http://[abc", "https://example.com:abc/post/1"])
def test_형식이_깨진_주소는_오류가_아니라_주소가_아니라고_거부한다(text):
    with pytest.raises(InvalidLink):
        parse_link(text)
