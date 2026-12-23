"""변환 흐름 테스트(완성 기준 3, 5, 20~24). 인터넷과 AI만 가짜로 두고 나머지는 진짜 부품을 쓴다."""

import dataclasses
import json

import httpx
import pytest

from tests.helpers import image_bytes
from tools.extraction import CORE_PARAMS, parse_payload
from tools.gemini import AIError, AIResult, quota_reset_hours
from tools.pipeline import ConvertFailure, Pipeline
from tools.records import Record, Store
from tools.review import Strategy
from tools.settings import load_settings

SETTINGS = load_settings()
PAGE_URL = "https://blog.test/post/1"
IMAGE_URL = "https://img.test/a.png"
NOW = "2026-12-22T14:15:00+09:00"
HTML = (
    "<html><head><title>테스트 글</title></head><body><article><div class='entry-content'>"
    "<p>SPY와 QQQ에 투자합니다. 매월 말에 리밸런싱합니다.</p>"
    f"<img src='{IMAGE_URL}'><p>그림 뒤 문장입니다.</p></div></article></body></html>"
)


def _payload(has: bool = True, quote: str = "SPY와 QQQ에 투자합니다.", strategies: int = 1):
    core = {key: {"value": "", "status": "absent", "evidence": []} for key, _ in CORE_PARAMS}
    core["target"] = {
        "value": "SPY, QQQ",
        "status": "sure",
        "evidence": [{"kind": "text", "quote": quote, "figure": 0}],
    }
    one = {"name": "테스트 전략", "core": core, "extra": [], "performances": []}
    return parse_payload(json.dumps({"has_strategy": has, "strategies": [one] * strategies if has else []}))


class FakeExtractor:
    def __init__(self, result=None, error=None):
        self.result = result if result is not None else AIResult(_payload(), "fake-model", "")
        self.error = error
        self.calls = []

    def extract(self, article, figures, image_dir):
        self.calls.append((article, figures, image_dir))
        if self.error:
            raise self.error
        return self.result


def _client(pages: dict | None = None, status: int = 200) -> httpx.Client:
    pages = {PAGE_URL: HTML} if pages is None else pages

    def handler(request):
        url = str(request.url)
        if url == IMAGE_URL:
            return httpx.Response(200, content=image_bytes(300, 200))
        if url in pages:
            return httpx.Response(status, text=pages[url])
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def _pipeline(tmp_path, extractor=None, client=None, settings=SETTINGS, **kwargs):
    store = Store(tmp_path)
    extractor = extractor or FakeExtractor()
    return (
        Pipeline(store, settings, extractor, client=client or _client(), clock=lambda: NOW, **kwargs),
        store,
        extractor,
    )


def _ref(pipeline, url=PAGE_URL):
    return pipeline.lookup(url).ref


# ── 주소 확인과 기록 찾기 ──


def test_블로그_주소가_아니면_링크_아님으로_멈춘다(tmp_path):
    pipeline, _, extractor = _pipeline(tmp_path)
    with pytest.raises(ConvertFailure) as caught:
        pipeline.lookup("안녕하세요")
    assert caught.value.kind == "invalid_link"
    assert "블로그 글 주소가 아닙니다" in caught.value.title
    assert extractor.calls == []


def test_처음_넣은_글은_기록이_없다(tmp_path):
    pipeline, _, _ = _pipeline(tmp_path)
    found = pipeline.lookup(PAGE_URL)
    assert found.record is None and found.ref.source_url == PAGE_URL


def test_같은_글을_다시_넣으면_저장된_기록을_찾고_AI를_부르지_않는다(tmp_path):
    pipeline, _, extractor = _pipeline(tmp_path)
    ref = _ref(pipeline)
    pipeline.convert(ref)
    again = pipeline.lookup(PAGE_URL + "#comments")
    assert again.record is not None and again.record.key == ref.key
    assert len(extractor.calls) == 1


def test_망가진_저장_파일은_알리고_지우지_않는다(tmp_path):
    pipeline, store, _ = _pipeline(tmp_path)
    ref = _ref(pipeline)
    work = store.work_dir(ref.slug)
    work.mkdir(parents=True)
    (work / "review.json").write_text("{깨진 파일", encoding="utf-8")
    with pytest.raises(ConvertFailure) as caught:
        pipeline.lookup(PAGE_URL)
    assert caught.value.kind == "storage" and "손상" in caught.value.hint
    assert (work / "review.json").read_text(encoding="utf-8") == "{깨진 파일"


# ── 변환 성공 ──


def test_변환하면_검수_중_기록이_저장된다(tmp_path):
    pipeline, store, extractor = _pipeline(tmp_path)
    ref = _ref(pipeline)
    record = pipeline.convert(ref)
    assert (record.stage, record.completed_at, record.doc_folder) == ("reviewing", None, None)
    assert (record.key, record.kind, record.source_url, record.converted_at, record.model) == (
        ref.key,
        "other",
        PAGE_URL,
        NOW,
        "fake-model",
    )
    assert "테스트" in record.title
    assert [s.name for s in record.strategies] == ["테스트 전략"]
    assert [(f.figure_no, f.file_name) for f in record.figures] == [(1, "001.png")]
    assert (store.image_dir(ref.slug) / "001.png").is_file()
    assert store.find(ref) == record
    assert extractor.calls[0][2].name == "images"


def test_AI에는_받은_글과_사진_목록이_간다(tmp_path):
    pipeline, _, extractor = _pipeline(tmp_path)
    pipeline.convert(_ref(pipeline))
    article, figures, _ = extractor.calls[0]
    assert any("SPY와 QQQ" in b.text for b in article.blocks) and [f.figure_no for f in figures] == [1]


def test_근거_검사는_AI_답을_받은_뒤_코드가_한다(tmp_path):
    fake = FakeExtractor(AIResult(_payload(quote="원문에 없는 문장입니다."), "fake-model", ""))
    pipeline, _, _ = _pipeline(tmp_path, extractor=fake)
    record = pipeline.convert(_ref(pipeline))
    target = next(i for i in record.strategies[0].params if i.name == "투자 대상")
    assert target.status == "check"


def test_진행_단계가_순서대로_알려진다(tmp_path):
    pipeline, _, _ = _pipeline(tmp_path)
    seen = []
    pipeline.convert(_ref(pipeline), progress=lambda step, note="": seen.append((step, note)))
    steps = [step for step, _ in seen]
    assert steps[0] == 1 and steps[-1] == 4 and steps == sorted(steps) and set(steps) == {1, 2, 3, 4}
    assert (2, "(1장)") in seen


def test_사진_받기_진행은_몇_장_받았는지_알린다(tmp_path):
    pipeline, _, _ = _pipeline(tmp_path)
    seen = []
    pipeline.convert(_ref(pipeline), progress=lambda step, note="": seen.append((step, note)))
    assert (2, "(1/1장)") in seen


def test_글이_잘렸을_수_있다는_표시를_기록에_옮긴다(tmp_path):
    html = HTML.replace("그림 뒤 문장입니다.", "회원 전용 내용입니다. 이어서 보려면 가입하세요.")
    pipeline, _, _ = _pipeline(tmp_path, client=_client({PAGE_URL: html}))
    assert pipeline.convert(_ref(pipeline)).truncated is True


def test_잘리지_않은_글은_표시가_없다(tmp_path):
    pipeline, _, _ = _pipeline(tmp_path)
    assert pipeline.convert(_ref(pipeline)).truncated is False


# ── 실패: 아무것도 남기지 않는다 ──


def _files(tmp_path):
    """실패한 뒤 남은 파일과 치우지 못한 작업 폴더(.new, .old). 빈 _work 폴더 자체는 흔적으로 보지 않는다."""
    if not tmp_path.exists():
        return []
    return sorted(
        str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*") if p.is_file() or p.name.endswith((".new", ".old"))
    )


def test_사이트가_막으면_접속_막힘이고_사이트_이름을_알린다(tmp_path):
    pipeline, _, extractor = _pipeline(tmp_path, client=_client(status=403))
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    assert caught.value.kind == "blocked" and "blog.test" in caught.value.title
    assert extractor.calls == [] and _files(tmp_path) == []


def test_로그인이_필요한_글은_로그인_필요로_멈춘다(tmp_path):
    pipeline, _, extractor = _pipeline(tmp_path, client=_client(status=401))
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    assert caught.value.kind == "login" and extractor.calls == [] and _files(tmp_path) == []


def test_없는_글은_읽기_실패로_이유를_알린다(tmp_path):
    pipeline, _, _ = _pipeline(tmp_path, client=_client({}))
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    assert caught.value.kind == "read" and "찾을 수 없" in caught.value.hint and _files(tmp_path) == []


def test_본문을_못_찾으면_전략_없음이_아니라_읽기_실패다(tmp_path):
    pipeline, _, extractor = _pipeline(tmp_path, client=_client({PAGE_URL: "<html><body></body></html>"}))
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    assert caught.value.kind == "read" and extractor.calls == [] and _files(tmp_path) == []


def test_사진이_너무_많으면_받기_전에_멈추고_알린다(tmp_path):
    many = "".join(f"<img src='https://img.test/{n}.png'>" for n in range(3))
    html = HTML.replace(f"<img src='{IMAGE_URL}'>", many)
    small = dataclasses.replace(SETTINGS, max_images=2)
    pipeline, _, extractor = _pipeline(tmp_path, client=_client({PAGE_URL: html}), settings=small)
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    assert caught.value.kind == "too_many_images" and "3장" in caught.value.title and "2장" in caught.value.hint
    assert extractor.calls == [] and _files(tmp_path) == []


def test_전략이_없는_글은_전략_없음으로_멈춘다(tmp_path):
    fake = FakeExtractor(AIResult(_payload(has=False), "fake-model", ""))
    pipeline, _, _ = _pipeline(tmp_path, extractor=fake)
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    assert caught.value.kind == "no_strategy" and "투자 전략을 찾지 못했습니다" in caught.value.title
    assert _files(tmp_path) == []


def test_전략이_있다면서_내용이_하나도_없는_답은_전략_없음이_아니라_AI_실패다(tmp_path):
    empty = parse_payload(
        json.dumps(
            {
                "has_strategy": True,
                "strategies": [
                    {
                        "name": "빈 전략",
                        "core": {key: {"value": "", "status": "absent", "evidence": []} for key, _ in CORE_PARAMS},
                        "extra": [],
                        "performances": [],
                    }
                ],
            }
        )
    )
    pipeline, _, _ = _pipeline(tmp_path, extractor=FakeExtractor(AIResult(empty, "fake-model", "")))
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    assert caught.value.kind == "ai" and _files(tmp_path) == []


def test_무료_한도를_넘으면_다시_채워지는_시각을_알린다(tmp_path):
    pipeline, _, _ = _pipeline(tmp_path, extractor=FakeExtractor(error=AIError("quota", "429")))
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    winter, summer = quota_reset_hours()
    assert caught.value.kind == "ai" and caught.value.retry
    assert "무료 사용 한도" in caught.value.title
    assert f"오후 {winter - 12}시(여름에는 {summer - 12}시)" in caught.value.hint
    assert _files(tmp_path) == []


@pytest.mark.parametrize(
    "reason, retry",
    [("timeout", True), ("network", True), ("server", True), ("bad_response", True), ("incomplete", True),
     ("account", False), ("model", False), ("too_large", False), ("request", False)],
)  # fmt: skip
def test_AI_실패_종류마다_알리고_기록을_남기지_않는다(tmp_path, reason, retry):
    pipeline, _, _ = _pipeline(tmp_path, extractor=FakeExtractor(error=AIError(reason, "자세한 내용")))
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    assert caught.value.kind == "ai" and caught.value.retry is retry
    assert caught.value.title and caught.value.hint and _files(tmp_path) == []


def test_AI_실패_안내에는_키_값이_들어가지_않는다(tmp_path):
    pipeline, _, _ = _pipeline(tmp_path, extractor=FakeExtractor(error=AIError("account", "key=***")))
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    assert "GEMINI_API_KEY" in caught.value.hint  # 이름만 알리고 값은 알리지 않는다


# ── 다시 변환 ──


def _finished(pipeline, store, ref) -> Record:
    record = pipeline.convert(ref)
    record.stage, record.completed_at, record.doc_folder = "done", "2026-12-20T15:41:00+09:00", "2026-12-20_other_x"
    for strategy in record.strategies:
        for item in strategy.params:
            item.value = "내가 고친 값" if item.name == "투자 대상" else item.value
    store.save(record)
    return record


def test_다시_변환하면_검수하던_내용을_버리고_새로_만든다_완성일과_문서_폴더는_이어받는다(tmp_path):
    pipeline, store, extractor = _pipeline(tmp_path)
    ref = _ref(pipeline)
    _finished(pipeline, store, ref)
    fresh = pipeline.convert(ref)
    assert (fresh.stage, fresh.completed_at, fresh.doc_folder) == (
        "reviewing", "2026-12-20T15:41:00+09:00", "2026-12-20_other_x"
    )  # fmt: skip
    assert next(i for i in fresh.strategies[0].params if i.name == "투자 대상").value == "SPY, QQQ"
    assert store.find(ref) == fresh and len(extractor.calls) == 2


def test_다시_변환이_실패하면_하던_검수_내용은_그대로_남는다(tmp_path):
    pipeline, store, _ = _pipeline(tmp_path)
    ref = _ref(pipeline)
    before = _finished(pipeline, store, ref)
    broken = Pipeline(
        store, SETTINGS, FakeExtractor(error=AIError("quota", "429")), client=_client(), clock=lambda: NOW
    )
    with pytest.raises(ConvertFailure):
        broken.convert(ref)
    assert store.find(ref) == before
    assert not store.work_dir(ref.slug).with_name(ref.slug + ".new").exists()


# ── 완성과 다시 검수 ──


def _all_confirmed(record: Record) -> None:
    for strategy in record.strategies:
        for item in strategy.params:
            if item.status in ("check", "picture", "ambiguous"):
                item.status = "confirmed"


def test_확인할_인자가_남았으면_완성이_거부되고_기록은_그대로다(tmp_path):
    fake = FakeExtractor(AIResult(_payload(quote="원문에 없는 문장입니다."), "fake-model", ""))
    pipeline, store, _ = _pipeline(tmp_path, extractor=fake)
    ref = _ref(pipeline)
    record = pipeline.convert(ref)
    with pytest.raises(ConvertFailure) as caught:
        pipeline.finish(record)
    assert caught.value.kind == "storage" and "확인할 인자" in caught.value.hint
    assert store.find(ref).stage == "reviewing"


def test_완성하면_문서가_저장되고_다시_검수로_열_수_있다(tmp_path):
    pipeline, store, _ = _pipeline(tmp_path)
    ref = _ref(pipeline)
    record = pipeline.convert(ref)
    _all_confirmed(record)
    path = pipeline.finish(record)
    assert path.is_file() and path.parent.parent == tmp_path
    assert (record.stage, record.completed_at) == ("done", NOW)
    assert store.find(ref).stage == "done"
    pipeline.reopen(record)
    assert store.find(ref).stage == "reviewing" and store.find(ref).doc_folder == record.doc_folder
    assert path.is_file()  # 다시 완성하기 전까지 기존 문서는 그대로 둔다


def test_전략_목록은_전략_객체다(tmp_path):
    pipeline, _, _ = _pipeline(tmp_path)
    record = pipeline.convert(_ref(pipeline))
    assert all(isinstance(s, Strategy) for s in record.strategies)


# ── 화면이 쓰는 저장·경로 ──


def test_저장하면_다시_열었을_때_같은_내용이다(tmp_path):
    pipeline, store, _ = _pipeline(tmp_path)
    ref = _ref(pipeline)
    record = pipeline.convert(ref)
    record.strategies[0].params[0].value = "고친 값"
    pipeline.save(record)
    assert store.find(ref).strategies[0].params[0].value == "고친 값"


def test_저장하지_못하면_메시지와_함께_알린다(tmp_path):
    pipeline, store, _ = _pipeline(tmp_path)
    ref = _ref(pipeline)
    record = pipeline.convert(ref)
    import shutil

    shutil.rmtree(store.work_dir(ref.slug))  # 저장할 폴더가 사라진 상황
    with pytest.raises(ConvertFailure) as caught:
        pipeline.save(record)
    assert caught.value.kind == "storage" and "저장하지 못했습니다" in caught.value.hint


def test_완성한_문서와_사진_위치를_알려_준다(tmp_path):
    pipeline, store, _ = _pipeline(tmp_path)
    record = pipeline.convert(_ref(pipeline))
    assert pipeline.document_path(record) is None  # 아직 완성하지 않았다
    _all_confirmed(record)
    path = pipeline.finish(record)
    assert pipeline.document_path(record) == path
    assert pipeline.image_dir(record) == store.image_dir(record.slug)


# ── 키가 없을 때 ──


def test_키가_없으면_변환할_때_어디에_넣는지_알리고_기록을_남기지_않는다(tmp_path, monkeypatch):
    from tools.pipeline import LazyGemini

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    lazy = LazyGemini(SETTINGS, env_path=tmp_path / "없는.env")
    pipeline, _, _ = _pipeline(tmp_path / "out", extractor=lazy)
    with pytest.raises(ConvertFailure) as caught:
        pipeline.convert(_ref(pipeline))
    assert caught.value.kind == "ai" and "AI 키" in caught.value.title and ".env" in caught.value.hint
    assert not caught.value.retry and _files(tmp_path / "out") == []
