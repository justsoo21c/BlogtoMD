"""Gemini 호출 테스트. 진짜 Gemini 대신 가짜 클라이언트를 쓴다(외부 경계만 가짜로 만든다).

AI가 얼마나 정확한지는 이 테스트로 알 수 없다. 그건 평가(evals)가 맡는다. 여기서는 요청의 모양, 실패 처리,
재시도 규칙처럼 코드가 책임지는 부분만 확인한다.
"""

import base64
import dataclasses
import json
import os
from types import SimpleNamespace

import pytest
from google.genai import errors
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage

from tests.helpers import image_bytes
from tools import gemini
from tools.article import Article, Block
from tools.extraction import CORE_PARAMS
from tools.gemini import AIError, GeminiExtractor, build_input, quota_reset_hours
from tools.images import FigureFile
from tools.settings import load_settings

SETTINGS = dataclasses.replace(load_settings(), retry_count=1, retry_wait_seconds=7)
SECRET = "SECRET-KEY-VALUE"


def _good_json() -> str:
    core = {key: {"value": "", "status": "absent", "evidence": []} for key, _ in CORE_PARAMS}
    return json.dumps(
        {"has_strategy": True, "strategies": [{"name": "S", "core": core, "extra": [], "performances": []}]}
    )


def _reply(text: str, status: str = "completed"):
    usage = SimpleNamespace(total_input_tokens=100, total_output_tokens=20, total_tokens=120)
    return SimpleNamespace(status=status, output_text=text, usage=usage)


class FakeClient:
    """create()를 부를 때마다 준비해 둔 응답을 하나씩 꺼낸다. 예외면 던진다."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls: list[dict] = []
        self.interactions = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        step = self.script.pop(0)
        if isinstance(step, BaseException):
            raise step
        return step


def _article():
    return Article(
        title="VAA 중도형",
        author="감부",
        published="2023-01-21",
        blocks=[
            Block("text", "리밸런싱은 월 1회입니다."),
            Block("figure", figure_no=1),
            Block("table", "인자 | 값\n주기 | 월 1회"),
            Block("figure", figure_no=2),
            Block("code", "x = 1"),
            Block("figure", figure_no=3),
        ],
    )


def _files(tmp_path):
    (tmp_path / "001.png").write_bytes(image_bytes(200, 100))
    (tmp_path / "002.png").write_bytes(image_bytes(120, 120))
    return [
        FigureFile(1, "001.png", "image/png", 200, 100),
        FigureFile(2, "002.png", "image/png", 120, 120),
        FigureFile(3, None, "", 0, 0, "사진을 받지 못했습니다 (오류 404)"),
    ]


def _extractor(client, sleeps=None):
    return GeminiExtractor(
        SECRET, SETTINGS, client=client, sleep=(sleeps.append if sleeps is not None else lambda s: None)
    )


def test_무료_한도_안내_시각은_한국_시간_오후_5시_여름에는_4시다():
    assert quota_reset_hours() == (17, 16)


def test_AI에_보내는_글은_원래_순서대로_글자_그림_표시_사진이_이어진다(tmp_path):
    parts = build_input(_article(), _files(tmp_path), tmp_path, SETTINGS)
    assert [p["type"] for p in parts] == ["text", "image", "text", "image", "text"]
    first = parts[0]["text"]
    assert first.startswith("제목: VAA 중도형\n글쓴이: 감부\n게시일: 2023-01-21")
    assert first.endswith("리밸런싱은 월 1회입니다.\n[그림 1]")


def test_표와_코드는_글자로_보내고_코드는_표시로_감싼다(tmp_path):
    parts = build_input(_article(), _files(tmp_path), tmp_path, SETTINGS)
    assert parts[2]["text"] == "인자 | 값\n주기 | 월 1회\n[그림 2]"
    assert parts[4]["text"] == "[코드 시작]\nx = 1\n[코드 끝]\n[그림 3] (사진을 받지 못해 볼 수 없습니다)"


def test_글쓴이와_게시일이_없으면_글에_없음으로_적는다(tmp_path):
    article = Article("제목", [Block("text", "본문")])
    first = build_input(article, [], tmp_path, SETTINGS)[0]["text"]
    assert "글쓴이: 글에 없음" in first and "게시일: 글에 없음" in first


def test_받지_못한_사진은_사진_없이_표시만_보낸다(tmp_path):
    parts = build_input(_article(), _files(tmp_path), tmp_path, SETTINGS)
    assert sum(p["type"] == "image" for p in parts) == 2


def test_사진은_JPEG로_줄여_base64로_보낸다(tmp_path):
    parts = build_input(_article(), _files(tmp_path), tmp_path, SETTINGS)
    image = next(p for p in parts if p["type"] == "image")
    assert image["mime_type"] == "image/jpeg"
    assert base64.b64decode(image["data"])[:3] == b"\xff\xd8\xff"


def test_요청은_저장하지_않고_구조화_JSON과_지시문과_설정값을_담는다(tmp_path):
    client = FakeClient(_reply(_good_json()))
    _extractor(client).extract(_article(), _files(tmp_path), tmp_path)
    call = client.calls[0]
    assert call["model"] == SETTINGS.model
    assert call["store"] is False
    assert call["system_instruction"] == gemini.PROMPT and len(gemini.PROMPT) > 500
    assert call["response_format"] == {
        "type": "text",
        "mime_type": "application/json",
        "schema": gemini.RESPONSE_SCHEMA,
    }
    assert call["generation_config"] == {
        "thinking_level": SETTINGS.thinking_level,
        "max_output_tokens": SETTINGS.max_output_tokens,
    }
    assert call["timeout"] == SETTINGS.timeout_seconds


def test_응답_스키마에_기본_인자_열_개가_모두_필수로_들어_있다():
    core = gemini.RESPONSE_SCHEMA["properties"]["strategies"]["items"]["properties"]["core"]
    assert sorted(core["required"]) == sorted(key for key, _ in CORE_PARAMS)


def test_정상_응답은_읽은_결과와_모델_사용량을_돌려준다(tmp_path):
    result = _extractor(FakeClient(_reply(_good_json()))).extract(_article(), _files(tmp_path), tmp_path)
    assert result.payload.has_strategy is True
    assert result.model == SETTINGS.model
    assert result.raw_text == _good_json()
    assert result.usage["total_input_tokens"] == 100


def test_서버_오류는_한도만큼_기다렸다_다시_시도한다(tmp_path):
    client = FakeClient(errors.ServerError(503, {"error": {"message": "overloaded"}}), _reply(_good_json()))
    sleeps = []
    result = _extractor(client, sleeps).extract(_article(), _files(tmp_path), tmp_path)
    assert len(client.calls) == 2 and sleeps == [7]
    assert result.payload.has_strategy


def test_다시_시도해도_서버_오류면_멈추고_알린다(tmp_path):
    client = FakeClient(*[errors.ServerError(500, {"error": {"message": "x"}})] * 2)
    with pytest.raises(AIError) as caught:
        _extractor(client).extract(_article(), _files(tmp_path), tmp_path)
    assert caught.value.reason == "server" and len(client.calls) == 2


def test_무료_한도를_넘으면_다시_시도하지_않고_한도_초과로_알린다(tmp_path):
    client = FakeClient(errors.ClientError(429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}}))
    with pytest.raises(AIError) as caught:
        _extractor(client).extract(_article(), _files(tmp_path), tmp_path)
    assert caught.value.reason == "quota" and len(client.calls) == 1


def test_키_문제는_다시_시도하지_않고_계정_문제로_알리며_키_값을_감춘다(tmp_path):
    client = FakeClient(
        errors.ClientError(400, {"error": {"message": f"API key not valid {SECRET}", "status": "INVALID_ARGUMENT"}})
    )
    with pytest.raises(AIError) as caught:
        _extractor(client).extract(_article(), _files(tmp_path), tmp_path)
    assert caught.value.reason == "account" and len(client.calls) == 1
    assert SECRET not in str(caught.value) and SECRET not in caught.value.detail


def test_없는_모델_이름은_모델_문제로_알린다(tmp_path):
    client = FakeClient(errors.ClientError(404, {"error": {"message": "models/x is not found", "status": "NOT_FOUND"}}))
    with pytest.raises(AIError) as caught:
        _extractor(client).extract(_article(), _files(tmp_path), tmp_path)
    assert caught.value.reason == "model"


def test_형식이_틀린_응답은_다시_시도하고_계속_틀리면_알린다(tmp_path):
    client = FakeClient(_reply("전략이 있습니다"), _reply("{}"))
    with pytest.raises(AIError) as caught:
        _extractor(client).extract(_article(), _files(tmp_path), tmp_path)
    assert caught.value.reason == "bad_response" and len(client.calls) == 2


def test_첫_응답이_틀려도_다시_시도해_맞으면_성공한다(tmp_path):
    client = FakeClient(_reply(""), _reply(_good_json()))
    assert _extractor(client).extract(_article(), _files(tmp_path), tmp_path).payload.has_strategy


def test_답이_중간에_잘렸으면_다시_시도하지_않고_알린다(tmp_path):
    client = FakeClient(_reply(_good_json()[:50], status="incomplete"))
    with pytest.raises(AIError) as caught:
        _extractor(client).extract(_article(), _files(tmp_path), tmp_path)
    assert caught.value.reason == "incomplete" and len(client.calls) == 1


def test_응답_시간_초과는_다시_시도한_뒤_알린다(tmp_path):
    class APITimeoutError(Exception):
        pass

    client = FakeClient(APITimeoutError("t"), APITimeoutError("t"))
    with pytest.raises(AIError) as caught:
        _extractor(client).extract(_article(), _files(tmp_path), tmp_path)
    assert caught.value.reason == "timeout" and len(client.calls) == 2


def test_연결_오류는_인터넷_문제로_알린다(tmp_path):
    class APIConnectionError(Exception):
        pass

    client = FakeClient(APIConnectionError("c"), APIConnectionError("c"))
    with pytest.raises(AIError) as caught:
        _extractor(client).extract(_article(), _files(tmp_path), tmp_path)
    assert caught.value.reason == "network"


def test_알_수_없는_오류도_삼키지_않고_실패로_알린다(tmp_path):
    client = FakeClient(RuntimeError("뭔가 터짐"))
    with pytest.raises(AIError) as caught:
        _extractor(client).extract(_article(), _files(tmp_path), tmp_path)
    assert caught.value.reason == "unknown" and "RuntimeError" in caught.value.detail


def _noise_png(size: int) -> bytes:
    image = QImage(os.urandom(size * size * 4), size, size, QImage.Format.Format_RGB32).copy()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def test_사진이_너무_크면_요청_한도_안에_들어올_때까지_작게_줄여_보낸다(tmp_path, monkeypatch):
    for number in (1, 2):
        (tmp_path / f"{number:03d}.png").write_bytes(_noise_png(1400))
    files = [FigureFile(n, f"{n:03d}.png", "image/png", 1400, 1400) for n in (1, 2)]
    article = Article("t", [Block("figure", figure_no=1), Block("figure", figure_no=2)])
    full = build_input(article, files, tmp_path, SETTINGS)
    full_bytes = sum(len(base64.b64decode(p["data"])) for p in full if p["type"] == "image")
    monkeypatch.setattr(gemini, "INLINE_BUDGET_BYTES", int(full_bytes * 0.5))
    small = build_input(article, files, tmp_path, SETTINGS)
    small_bytes = sum(len(base64.b64decode(p["data"])) for p in small if p["type"] == "image")
    assert small_bytes <= int(full_bytes * 0.5)


def test_아무리_줄여도_한도를_넘으면_너무_크다고_알린다(tmp_path, monkeypatch):
    (tmp_path / "001.png").write_bytes(_noise_png(600))
    monkeypatch.setattr(gemini, "INLINE_BUDGET_BYTES", 10)
    article = Article("t", [Block("figure", figure_no=1)])
    with pytest.raises(AIError) as caught:
        build_input(article, [FigureFile(1, "001.png", "image/png", 600, 600)], tmp_path, SETTINGS)
    assert caught.value.reason == "too_large"


def test_사진_한도는_base64로_늘어난_크기로_잰다(tmp_path, monkeypatch):
    (tmp_path / "001.png").write_bytes(_noise_png(1400))
    files = [FigureFile(1, "001.png", "image/png", 1400, 1400)]
    article = Article("t", [Block("figure", figure_no=1)])
    full = build_input(article, files, tmp_path, SETTINGS)
    wire = sum(len(p["data"]) for p in full if p["type"] == "image")  # 실제로 보내는 base64 글자 수
    monkeypatch.setattr(gemini, "INLINE_BUDGET_BYTES", int(wire * 0.9))  # 날것 크기로는 들어가지만 base64로는 넘는다
    small = build_input(article, files, tmp_path, SETTINGS)
    assert sum(len(p["data"]) for p in small if p["type"] == "image") <= int(wire * 0.9)
