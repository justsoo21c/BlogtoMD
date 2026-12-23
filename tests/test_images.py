"""사진 내려받기 테스트(완성 기준 8, 17): 원래 순서 번호, 작은 그림 제외, 받지 못한 사진 표시."""

import dataclasses

import httpx
import pytest

from tests.helpers import image_bytes
from tools.article import Article, Block
from tools.images import FigureFile, TooManyImages, download_images
from tools.settings import load_settings

SETTINGS = load_settings()
BIG = image_bytes(400, 300)
ICON = image_bytes(40, 40)


def _article(*urls: str) -> Article:
    blocks = []
    for number, url in enumerate(urls, start=1):
        blocks += [Block("text", f"앞 문장 {number}"), Block("figure", figure_no=number, image_url=url)]
    return Article(title="t", blocks=blocks)


def _client(files: dict[str, bytes | int]) -> httpx.Client:
    def handler(request):
        content = files.get(str(request.url))
        if isinstance(content, int):
            return httpx.Response(content)
        return httpx.Response(200, content=content) if content is not None else httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_사진을_원래_순서의_번호로_저장한다(tmp_path):
    article = _article("https://x/a", "https://x/b")
    files = download_images(
        article, tmp_path, _client({"https://x/a": BIG, "https://x/b": image_bytes(500, 200, fmt="JPEG")}), SETTINGS
    )
    assert files == [
        FigureFile(1, "001.png", "image/png", 400, 300),
        FigureFile(2, "002.jpg", "image/jpeg", 500, 200),
    ]
    assert (tmp_path / "001.png").read_bytes() == BIG
    assert (tmp_path / "002.jpg").exists()


def test_작은_그림은_사진으로_세지_않고_뒤_번호를_당긴다(tmp_path):
    article = _article("https://x/a", "https://x/icon", "https://x/c")
    files = download_images(
        article, tmp_path, _client({"https://x/a": BIG, "https://x/icon": ICON, "https://x/c": BIG}), SETTINGS
    )
    assert [(f.figure_no, f.file_name) for f in files] == [(1, "001.png"), (2, "002.png")]
    assert [b.figure_no for b in article.blocks if b.kind == "figure"] == [1, 2]
    assert not (tmp_path / "003.png").exists()


def test_받지_못한_사진은_번호를_유지하고_이유를_남긴다(tmp_path):
    article = _article("https://x/a", "https://x/missing", "https://x/c")
    files = download_images(article, tmp_path, _client({"https://x/a": BIG, "https://x/c": BIG}), SETTINGS)
    assert [(f.figure_no, f.file_name) for f in files] == [(1, "001.png"), (2, None), (3, "003.png")]
    assert "받지 못" in files[1].error and files[0].error is None


def test_그림이_아닌_응답은_받지_못한_사진으로_다룬다(tmp_path):
    article = _article("https://x/a")
    files = download_images(article, tmp_path, _client({"https://x/a": b"<html>blocked</html>"}), SETTINGS)
    assert files[0].file_name is None and "그림" in files[0].error


def test_연결_오류도_받지_못한_사진으로_다루고_멈추지_않는다(tmp_path):
    def handler(request):
        raise httpx.ConnectError("boom", request=request)

    article = _article("https://x/a")
    files = download_images(article, tmp_path, httpx.Client(transport=httpx.MockTransport(handler)), SETTINGS)
    assert files[0].file_name is None and files[0].error


def test_사진이_한도보다_많으면_받기_전에_멈추고_알린다(tmp_path):
    limit = dataclasses.replace(SETTINGS, max_images=2)
    article = _article("https://x/a", "https://x/b", "https://x/c")
    with pytest.raises(TooManyImages) as caught:
        download_images(article, tmp_path, _client({}), limit)
    assert (caught.value.count, caught.value.limit) == (3, 2)
    assert list(tmp_path.iterdir()) == []


def test_진행_상황을_알린다(tmp_path):
    article = _article("https://x/a", "https://x/b")
    seen = []
    download_images(
        article,
        tmp_path,
        _client({"https://x/a": BIG, "https://x/b": BIG}),
        SETTINGS,
        lambda done, total: seen.append((done, total)),
    )
    assert sorted(seen) == [(1, 2), (2, 2)]


def test_사진도_페이지와_같은_브라우저_머리글로_요청한다(tmp_path):
    seen = []

    def handler(request):
        seen.append(request.headers["user-agent"])
        return httpx.Response(200, content=BIG)

    download_images(_article("https://x/a"), tmp_path, httpx.Client(transport=httpx.MockTransport(handler)), SETTINGS)
    assert seen and "Mozilla/5.0" in seen[0]


def test_사진이_없는_글은_빈_목록이다(tmp_path):
    assert download_images(Article(title="t", blocks=[Block("text", "글")]), tmp_path, _client({}), SETTINGS) == []


def test_형식이_깨진_사진_주소도_받지_못한_사진으로_다루고_멈추지_않는다(tmp_path):
    def handler(request):
        raise httpx.InvalidURL("bad address")

    article = _article("https://x/a")
    files = download_images(article, tmp_path, httpx.Client(transport=httpx.MockTransport(handler)), SETTINGS)
    assert files[0].file_name is None and files[0].error
