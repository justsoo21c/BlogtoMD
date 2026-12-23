"""화면·흐름 테스트용 가짜 인터넷과 가짜 AI. 외부 경계만 가짜로 만들고 나머지는 진짜 부품을 쓴다."""

import json
import threading

import httpx

from tests.helpers import image_bytes
from tools.extraction import CORE_PARAMS, parse_payload
from tools.gemini import AIResult

PAGE_URL = "https://blog.test/post/1"
IMAGE_URL = "https://img.test/a.png"
HTML = (
    "<html><head><title>테스트 글</title></head><body><article><div class='entry-content'>"
    "<p>SPY와 QQQ에 투자합니다. 매월 말에 리밸런싱합니다.</p>"
    f"<img src='{IMAGE_URL}'>"
    "<p>하락 종목이 4개만 넘어도 전부 안전자산에 넣습니다.</p>"
    "<p>연평균 수익률은 12.9%였습니다.</p></div></article></body></html>"
)


def _item(value="", status="absent", evidence=()):
    return {"value": value, "status": status, "evidence": list(evidence)}


def _quote(text):
    return {"kind": "text", "quote": text, "figure": 0}


def _figure(number):
    return {"kind": "figure", "quote": "", "figure": number}


def rich_payload(strategies: int = 1):
    """확실·그림에서 읽음·애매함·확인 필요·글에 없음이 모두 나오는 AI 답."""
    core = {key: _item() for key, _ in CORE_PARAMS}
    core["target"] = _item("SPY, QQQ", "sure", [_quote("SPY와 QQQ에 투자합니다.")])
    core["signal"] = _item("12×1M + 4×3M", "picture", [_figure(1)])
    core["weights"] = _item("4개 이상 100%", "ambiguous", [_figure(1), _quote("4개만 넘어도 전부 안전자산에")])
    core["rebalance_period"] = _item("월 1회", "sure", [_quote("매월 말에 리밸런싱합니다.")])
    core["period"] = _item("20년", "sure", [_quote("원문에 없는 문장입니다.")])  # 코드가 '확인 필요'로 바꾼다
    performance = {
        "label": "블로그 본문",
        "period": "20년",
        "source": "블로그 본문",
        "metrics": [{"name": "연평균 수익률", **_item("12.9%", "sure", [_quote("연평균 수익률은 12.9%였습니다.")])}],
    }
    one = {"name": "테스트 전략", "core": core, "extra": [], "performances": [performance]}
    return parse_payload(json.dumps({"has_strategy": True, "strategies": [one] * strategies}))


class FakeExtractor:
    """부를 때마다 기록하고, gate를 주면 풀어 줄 때까지 기다린다(변환 중 화면을 확인할 때)."""

    def __init__(self, result=None, error=None, gate: threading.Event | None = None):
        self.result = result or AIResult(rich_payload(), "fake-model", "")
        self.error = error
        self.gate = gate
        self.calls = 0

    def extract(self, article, figures, image_dir):
        self.calls += 1
        if self.gate is not None:
            assert self.gate.wait(10), "시험이 변환을 풀어 주지 않았다"
        if self.error:
            raise self.error
        return self.result


def mock_client(pages: dict | None = None, status: int = 200) -> httpx.Client:
    pages = {PAGE_URL: HTML} if pages is None else pages

    def handler(request):
        url = str(request.url)
        if url == IMAGE_URL:
            return httpx.Response(200, content=image_bytes(300, 200))
        if url in pages:
            return httpx.Response(status, text=pages[url])
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
