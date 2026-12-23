"""화면 사진 도구(tools/snapshot.py)가 찍을 화면 상태 목록. 승인된 시안(prototype.html)의 상태와 하나씩 짝이 맞는다.

새 화면이나 상태를 만들면 여기에 한 줄씩 더한다. 상태는 가짜 글(gui/demo_data.py)을 진짜 저장소와 진짜 변환 흐름 위에 올려
실제 조작(링크 넣고 변환, 버튼 누르기)으로 만든다. 그래서 진짜 화면과 똑같이 보인다.
"""

import dataclasses
from collections.abc import Callable

import httpx
from PySide6.QtWidgets import QWidget

from gui import demo_data
from gui.main_window import MainWindow, make_reconvert_box
from tools.gemini import AIError
from tools.pipeline import ConvertFailure, Pipeline
from tools.review import NEEDS_REVIEW, all_items
from tools.settings import load_settings

SETTINGS = load_settings()


class _Unused:
    def extract(self, *args):  # 화면 사진에서는 AI를 부르지 않는다
        raise AssertionError("화면 사진은 AI를 부르지 않는다")


def _window(name: str, *records_and_labels) -> MainWindow:
    store = demo_data.fresh_store(name)
    for record, labels in records_and_labels:
        demo_data.install(store, record, labels)
    pipeline = Pipeline(store, SETTINGS, _Unused(), client=httpx.Client())
    return MainWindow(pipeline)


def _vaa() -> tuple:
    return demo_data.vaa_record(), demo_data.VAA_FIGURES


def _submit(window: MainWindow, link: str) -> MainWindow:
    window.link_input.setText(link)
    window.submit()
    return window


# ── 변환 화면 ──


def convert_empty() -> QWidget:
    return _window("convert-empty")


def convert_progress() -> QWidget:
    window = _window("convert-progress")
    window.link_input.setText(demo_data.VAA_URL)
    window._set_busy(True)
    window.convert_page.show_progress(2, "(12장)")
    window._status("변환 중…")
    return window


def convert_resume() -> QWidget:
    return _submit(_window("convert-resume", _vaa()), demo_data.VAA_URL)


def convert_done() -> QWidget:
    record, labels = _vaa()
    record.stage, record.completed_at, record.doc_folder = (
        "done",
        "2026-12-20T15:41:00+09:00",
        "2026-12-20_naver_kimwh253967_222990512771",
    )
    return _submit(_window("convert-done", (record, labels)), demo_data.VAA_URL)


def convert_reconvert_confirm() -> QWidget:
    return make_reconvert_box()


def convert_invalid() -> QWidget:
    return _submit(_window("convert-invalid"), "VAA 중도형 전략")


def _fail_through_pipeline(name: str, url: str, status: int = 200, extractor=None, html: str = "") -> QWidget:
    store = demo_data.fresh_store(name)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text=html)

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    pipeline = Pipeline(store, SETTINGS, extractor or _Unused(), client=client)
    window = MainWindow(pipeline)
    window.link_input.setText(url)
    found = pipeline.lookup(url)
    try:
        pipeline.convert(found.ref)
    except ConvertFailure as failure:
        window._show_failure(failure)
    else:
        raise AssertionError(f"{name}: 실패해야 하는 화면이 실패하지 않았다")
    return window


_ARTICLE = (
    "<html><body><div class='contents_style'>"
    + "<p>이 글은 화면 사진용으로 만든 가짜 글입니다. 실제 블로그 글이 아닙니다.</p>" * 8
    + "</div></body></html>"
)


def convert_blocked() -> QWidget:
    return _fail_through_pipeline(
        "convert-blocked", "https://alphaarchitect.com/2015/08/the-best-of-alpha-architect-dual-momentum/", status=403
    )


def convert_login() -> QWidget:
    return _fail_through_pipeline("convert-login", "https://cafe.naver.com/chartstudy/1234567", status=401)


def convert_no_strategy() -> QWidget:
    from tools.extraction import parse_payload
    from tools.gemini import AIResult

    class NoStrategy:
        def extract(self, *args):
            return AIResult(parse_payload('{"has_strategy": false, "strategies": []}'), "demo", "")

    return _fail_through_pipeline(
        "convert-no-strategy", "https://psystat.tistory.com/176", html=_ARTICLE, extractor=NoStrategy()
    )


def convert_ai_failure() -> QWidget:
    class OverQuota:
        def extract(self, *args):
            raise AIError("quota", "429")

    return _fail_through_pipeline(
        "convert-ai-failure", "https://psystat.tistory.com/177", html=_ARTICLE, extractor=OverQuota()
    )


# ── 검수 화면 ──


def _review(name: str, record, labels, select: str | None = None, prepare=None) -> MainWindow:
    window = _window(name, (record, labels))
    if prepare:
        prepare(record, window)
    _submit(window, record.source_url)
    window._on_notice_action("resume")
    if select:
        page = window.review_page  # 저장소에서 다시 읽은 기록이라 record와 다른 객체다. 화면이 든 쪽에서 찾는다
        target = next(item for item in all_items(page.record.strategies) if item.name == select)
        page.table.select_item(target)
    return window


def _confirm_all(record, window) -> None:
    for item in all_items(record.strategies):
        if item.status in NEEDS_REVIEW:
            item.status = "edited" if item.status == "ambiguous" else "confirmed"
    window._pipeline.save(record)


def review_checking() -> QWidget:
    return _review("review-checking", *_vaa())


def review_all_confirmed() -> QWidget:
    return _review("review-all-confirmed", *_vaa(), prepare=_confirm_all)


def review_done() -> QWidget:
    window = _review("review-done", *_vaa(), prepare=_confirm_all)
    window.review_page._on_finish()
    return window


def review_two_strategies() -> QWidget:
    return _review("review-two-strategies", demo_data.gtaa_record(), demo_data.GTAA_FIGURES)


def review_check_needed() -> QWidget:
    return _review("review-check-needed", *_vaa(), select="샤프 지수")


def review_truncated() -> QWidget:
    record, labels = _vaa()
    record = dataclasses.replace(record, truncated=True)
    return _review("review-truncated", record, labels)


SCREENS: dict[str, Callable[[], QWidget]] = {
    "convert-empty": convert_empty,
    "convert-progress": convert_progress,
    "convert-resume": convert_resume,
    "convert-done": convert_done,
    "convert-reconvert-confirm": convert_reconvert_confirm,
    "convert-invalid": convert_invalid,
    "convert-blocked": convert_blocked,
    "convert-login": convert_login,
    "convert-no-strategy": convert_no_strategy,
    "convert-ai-failure": convert_ai_failure,
    "review-checking": review_checking,
    "review-all-confirmed": review_all_confirmed,
    "review-done": review_done,
    "review-two-strategies": review_two_strategies,
    "review-check-needed": review_check_needed,
    "review-truncated": review_truncated,
}
