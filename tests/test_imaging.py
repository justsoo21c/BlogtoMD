"""사진 처리 테스트: 크기 재기, AI용으로 줄이기(투명 배경 주의), 형식 알아내기."""

import pytest
from PySide6.QtGui import QImage

from tests.helpers import image_bytes
from tools.imaging import for_ai, mime_and_extension, probe


def _decode(data: bytes) -> QImage:
    image = QImage()
    assert image.loadFromData(data)
    return image


def test_그림_파일의_가로_세로를_잰다():
    assert probe(image_bytes(300, 200)) == (300, 200)


def test_그림이_아닌_바이트는_None이다():
    assert probe(b"<html>not an image</html>") is None
    assert probe(b"") is None


def test_긴_변이_기준보다_크면_비율을_지키며_줄인다():
    jpeg = for_ai(image_bytes(3200, 1600), max_side=1600, quality=88)
    image = _decode(jpeg)
    assert (image.width(), image.height()) == (1600, 800)


def test_기준보다_작은_그림은_크기를_그대로_둔다():
    image = _decode(for_ai(image_bytes(400, 300), max_side=1600, quality=88))
    assert (image.width(), image.height()) == (400, 300)


def test_AI용_그림은_JPEG다():
    assert mime_and_extension(for_ai(image_bytes(100, 100), 1600, 88)) == ("image/jpeg", "jpg")


def test_투명_배경은_검은색이_아니라_흰색으로_채운다():
    transparent = image_bytes(50, 50, color="#00000000", alpha=True)
    pixel = _decode(for_ai(transparent, 1600, 95)).pixelColor(25, 25)
    assert pixel.red() > 240 and pixel.green() > 240 and pixel.blue() > 240


def test_그림이_아닌_바이트는_AI용으로_바꾸지_못하고_예외를_낸다():
    with pytest.raises(ValueError):
        for_ai(b"nope", 1600, 88)


def test_형식은_파일_내용으로_알아낸다_주소_확장자가_틀려도():
    assert mime_and_extension(image_bytes(10, 10, fmt="PNG")) == ("image/png", "png")
    assert mime_and_extension(image_bytes(10, 10, fmt="JPEG")) == ("image/jpeg", "jpg")
    assert mime_and_extension(b"GIF89a\x01\x00\x01\x00") == ("image/gif", "gif")
    assert mime_and_extension(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == ("image/webp", "webp")
    assert mime_and_extension(b"plain") == ("application/octet-stream", "bin")
