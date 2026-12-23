"""창 동작 테스트(완성 기준 3, 4, 6~12, 20~22).

한글은 qtbot.keyClicks로 치지 않고 setText로 넣는다. Windows에서 한글 keyClicks는 Qt를 강제 종료시킨다.
버튼 클릭과 Enter 같은 조작만 흉내 낸다. 화면 모양은 여기서 보지 않는다(offscreen은 글자를 네모로 그린다). tools.snapshot이 맡는다.
"""

import threading

import pytest
from PySide6.QtCore import Qt

from gui.main_window import MainWindow
from tests.fakes import PAGE_URL, FakeExtractor, mock_client
from tools.extraction import CORE_PARAMS
from tools.gemini import AIError
from tools.pipeline import Pipeline
from tools.records import Store
from tools.review import NEEDS_REVIEW, all_items, remaining
from tools.settings import load_settings

SETTINGS = load_settings()
NOW = "2026-12-22T14:15:00+09:00"


class FakeOpener:
    def __init__(self):
        self.paths, self.urls = [], []

    def open_path(self, path):
        self.paths.append(path)
        return True

    def open_url(self, url):
        self.urls.append(url)
        return True


class FakeDialogs:
    def __init__(self, reconvert=True, close=True):
        self.reconvert, self.close = reconvert, close
        self.asked = []

    def confirm_reconvert(self, parent):
        self.asked.append("reconvert")
        return self.reconvert

    def confirm_close(self, parent):
        self.asked.append("close")
        return self.close


class App:
    """창과, 그 뒤의 저장소·가짜 AI를 한데 쥔다."""

    def __init__(self, qtbot, tmp_path, extractor=None, client=None, dialogs=None):
        self.qtbot = qtbot
        self.store = Store(tmp_path)
        self.extractor = extractor or FakeExtractor()
        self.opener = FakeOpener()
        self.dialogs = dialogs or FakeDialogs()
        self.client = client or mock_client()
        self.window = self.new_window()

    def new_window(self) -> MainWindow:
        pipeline = Pipeline(self.store, SETTINGS, self.extractor, client=self.client, clock=lambda: NOW)
        window = MainWindow(pipeline, opener=self.opener, dialogs=self.dialogs)
        self.qtbot.addWidget(window)
        window.show()
        self.window = window
        return window

    def convert(self, link: str = PAGE_URL) -> None:
        self.window.link_input.setText(link)
        self.qtbot.mouseClick(self.window.action_button, Qt.MouseButton.LeftButton)
        self.qtbot.waitUntil(lambda: not self.window.busy, timeout=10000)

    @property
    def review(self):
        return self.window.review_page

    def notice_text(self) -> str:
        return self.window.convert_page.notice.text()

    def select(self, name: str):
        item = next(i for i in self.review.table.items() if i.name == name)
        self.review.table.select_item(item)
        return item

    def click(self, button) -> None:
        self.qtbot.mouseClick(button, Qt.MouseButton.LeftButton)


@pytest.fixture
def app(qtbot, tmp_path):
    return App(qtbot, tmp_path)


def _reviewing(app: App):
    app.convert()
    assert app.window.stack.currentWidget() is app.review
    return app.review.record


# ── 변환 화면 ──


def test_처음에는_빈_입력칸과_변환_버튼과_준비됨_상태_줄이다(app):
    window = app.window
    assert window.link_input.text() == "" and window.link_input.isEnabled()
    assert window.action_button.text() == "변환" and window.action_button.isEnabled()
    assert window.statusBar().currentMessage() == "준비됨"
    assert window.stack.currentWidget() is window.convert_page


def test_링크가_아니면_링크_아님_안내가_뜨고_AI를_부르지_않는다(app):
    app.window.link_input.setText("VAA 중도형 전략")
    app.click(app.window.action_button)
    assert "블로그 글 주소가 아닙니다" in app.notice_text()
    assert app.extractor.calls == 0 and not app.window.busy
    assert app.window.stack.currentWidget() is app.window.convert_page
    assert app.store.root.exists() is False or not any(app.store.root.rglob("review.json"))


def test_Enter로도_변환한다(app):
    app.window.link_input.setText(PAGE_URL)
    app.qtbot.keyClick(app.window.link_input, Qt.Key.Key_Return)
    app.qtbot.waitUntil(lambda: not app.window.busy, timeout=10000)
    assert app.window.stack.currentWidget() is app.review


def test_변환하는_동안_입력칸과_버튼이_잠기고_진행_단계가_보인다(qtbot, tmp_path):
    gate = threading.Event()
    app = App(qtbot, tmp_path, extractor=FakeExtractor(gate=gate))
    app.window.link_input.setText(PAGE_URL)
    app.click(app.window.action_button)
    page = app.window.convert_page
    qtbot.waitUntil(lambda: page._marks[2].text() == "▶", timeout=10000)  # AI 단계에 이르렀다
    assert not app.window.link_input.isEnabled() and not app.window.action_button.isEnabled()
    assert page.group.isVisible() and app.window.busy
    assert [m.text() for m in page._marks] == ["✓", "✓", "▶", "○"]
    assert "(1장)" in page._texts[1].text() or "(1/1장)" in page._texts[1].text()
    assert app.window.statusBar().currentMessage() == "변환 중…"
    gate.set()
    qtbot.waitUntil(lambda: not app.window.busy, timeout=10000)
    assert app.window.stack.currentWidget() is app.review


def test_변환_중에_또_누르면_두_번_변환하지_않는다(qtbot, tmp_path):
    gate = threading.Event()
    app = App(qtbot, tmp_path, extractor=FakeExtractor(gate=gate))
    app.window.link_input.setText(PAGE_URL)
    app.click(app.window.action_button)
    qtbot.waitUntil(lambda: app.extractor.calls == 1, timeout=10000)
    app.window.submit()  # 잠긴 버튼을 우회해 직접 불러도 막힌다
    gate.set()
    qtbot.waitUntil(lambda: not app.window.busy, timeout=10000)
    assert app.extractor.calls == 1


def test_사이트가_막으면_접속_막힘_안내가_뜨고_입력이_풀린다(qtbot, tmp_path):
    app = App(qtbot, tmp_path, client=mock_client(status=403))
    app.convert()
    assert "blog.test" in app.notice_text() and "프로그램 접속을 막고" in app.notice_text()
    assert app.window.link_input.isEnabled() and app.window.action_button.isEnabled()
    assert app.window.stack.currentWidget() is app.window.convert_page
    assert not list(tmp_path.rglob("review.json"))
    assert app.window.statusBar().currentMessage() == "변환하지 못했습니다"


def test_AI가_한도를_넘으면_다시_시도_버튼이_있고_누르면_다시_변환한다(qtbot, tmp_path):
    app = App(qtbot, tmp_path, extractor=FakeExtractor(error=AIError("quota", "429")))
    app.convert()
    notice = app.window.convert_page.notice
    assert "무료 사용 한도" in notice.text() and "retry" in notice.buttons
    app.extractor.error = None
    app.click(notice.buttons["retry"])
    qtbot.waitUntil(lambda: not app.window.busy, timeout=10000)
    assert app.window.stack.currentWidget() is app.review and app.extractor.calls == 2


def test_전략이_없는_글은_전략_없음_안내다(qtbot, tmp_path):
    from tools.extraction import parse_payload
    from tools.gemini import AIResult

    none = AIResult(parse_payload('{"has_strategy": false, "strategies": []}'), "fake-model", "")
    app = App(qtbot, tmp_path, extractor=FakeExtractor(none))
    app.convert()
    assert "투자 전략을 찾지 못했습니다" in app.notice_text() and not list(tmp_path.rglob("review.json"))


def test_예상하지_못한_오류도_창을_멈추지_않고_알린다(qtbot, tmp_path):
    class Exploding:
        def extract(self, *args):
            raise RuntimeError("뜻밖의 문제")

    app = App(qtbot, tmp_path, extractor=Exploding())
    app.convert()
    assert "예상하지 못한 오류" in app.notice_text() and app.window.link_input.isEnabled()
    assert not list(tmp_path.rglob("review.json"))


# ── 검수 화면 ──


def test_변환이_끝나면_검수_화면으로_넘어가고_입력칸은_링크를_보이며_잠긴다(app):
    record = _reviewing(app)
    window = app.window
    assert window.link_input.text() == PAGE_URL and window.link_input.isReadOnly()
    assert window.action_button.text() == "새 글 변환" and window.hint_label.isHidden()
    assert app.review.title_label.text() == record.title
    assert "전략 1개" in app.review.meta_label.text()
    assert window.statusBar().currentMessage() == "검수 중 · 맞음·값 저장·되돌리기를 누르면 바로 저장됩니다"


def test_인자표는_전략마다_묶이고_기본_인자_목록이_모두_있다(app):
    _reviewing(app)
    table = app.review.table
    names = [i.name for i in table.items()]
    assert names[: len(CORE_PARAMS)] == [name for _, name in CORE_PARAMS]  # 빠진 행 없이 순서대로
    texts = [table.item(r, 0).text().strip() for r in range(table.rowCount())]
    assert texts[0] == "전략 1. 테스트 전략" and texts[1] == "백테스트 인자"
    assert any(t.startswith("블로그 주장 성과") for t in texts)


def test_인자표_행에는_인자_값_상태가_보이고_확인할_인자에는_점이_붙는다(app):
    _reviewing(app)
    table = app.review.table
    row = {item.name: r for r, item in table._items.items()}
    assert table.item(row["투자 대상"], 2).text() == "확실"
    assert table.item(row["신호·점수 공식"], 2).text() == "● 그림에서 읽음"
    assert table.item(row["매수·매도·비중 규칙"], 2).text() == "● 애매함"
    assert table.item(row["백테스트 기간"], 2).text() == "● 확인 필요"
    assert (
        table.item(row["리밸런싱 시점"], 1).text() == "글에 없음"
        and table.item(row["리밸런싱 시점"], 2).text() == "글에 없음"
    )


def test_처음에는_확인할_인자_하나가_골라져_있고_남은_수와_완성_버튼이_맞다(app):
    record = _reviewing(app)
    page = app.review
    assert remaining(record.strategies) == 3
    assert page.count_label.text() == "확인할 인자 3개 남음"
    assert not page.finish_button.isEnabled()
    assert page.editor.name_label.text() == "신호·점수 공식"  # 처음 나오는 확인할 인자


def test_행을_고르면_편집_칸에_값_AI_값_근거가_나오고_원문이_근거로_표시된다(app):
    _reviewing(app)
    app.select("투자 대상")
    editor = app.review.editor
    assert editor.value_edit.toPlainText() == "SPY, QQQ" and editor.ai_label.text() == "SPY, QQQ"
    assert editor.evidence_view.toPlainText() == '"SPY와 QQQ에 투자합니다."'
    assert "background-color:#fff176" in app.review.source.html
    app.select("신호·점수 공식")
    assert app.review.editor.evidence_view.toPlainText() == "그림 1" and "#f2c200" in app.review.source.html


def test_애매함은_본문과_그림이_모두_표시된다(app):
    _reviewing(app)
    app.select("매수·매도·비중 규칙")
    html = app.review.source.html
    assert "background-color:#fff176" in html and "#f2c200" in html
    assert app.review.editor.evidence_view.toPlainText().splitlines()[0] == "그림 1"


def test_근거가_원문에_없는_인자는_근거_칸에_찾지_못했다고_나온다(app):
    _reviewing(app)
    app.select("백테스트 기간")
    assert "원문에서 이 문장을 찾지 못했습니다" in app.review.editor.evidence_view.toPlainText()
    assert "#fff176" not in app.review.source.html
    assert not app.review.check_notice.isHidden()


def test_원문_칸에는_글자와_사진_번호가_원래_순서대로_있다(app):
    _reviewing(app)
    html = app.review.source.html
    order = [html.index(s) for s in ("SPY와 QQQ에 투자합니다", "그림 1", "4개만 넘어도", "12.9%")]
    assert order == sorted(order)


def test_맞음을_누르면_사장_확인이_되고_다음_확인할_인자로_넘어가며_저장된다(app):
    _reviewing(app)
    page = app.review
    first = page.editor.name_label.text()
    app.click(page.editor.confirm_button)
    stored = app.store.find(app.window._found.ref)
    assert next(i for i in all_items(stored.strategies) if i.name == first).status == "confirmed"
    assert page.count_label.text() == "확인할 인자 2개 남음"
    assert page.editor.name_label.text() != first and page.editor.status_label.text() in ("애매함", "확인 필요")


def test_확실한_인자는_맞음_버튼이_꺼져_있다(app):
    _reviewing(app)
    app.select("투자 대상")
    assert not app.review.editor.confirm_button.isEnabled()


def test_값을_고쳐_저장하면_사장_수정이_되고_AI_값은_남는다(app):
    _reviewing(app)
    app.select("신호·점수 공식")
    editor = app.review.editor
    editor.value_edit.setPlainText("12×1M + 4×3M + 2×6M + 1×12M")
    app.click(editor.save_button)
    stored = next(i for i in all_items(app.store.find(app.window._found.ref).strategies) if i.name == "신호·점수 공식")
    assert (stored.status, stored.value, stored.ai_value) == ("edited", "12×1M + 4×3M + 2×6M + 1×12M", "12×1M + 4×3M")
    app.select("신호·점수 공식")
    assert editor.ai_label.text() == "12×1M + 4×3M" and editor.status_label.text() == "사장 수정"


def test_글에_없음에_값을_넣으면_사장이_채움이_된다(app):
    _reviewing(app)
    item = app.select("리밸런싱 시점")
    editor = app.review.editor
    assert "사장이 채움" in editor.value_edit.placeholderText()
    editor.value_edit.setPlainText("월말 종가")
    app.click(editor.save_button)
    assert (item.status, item.value) == ("filled", "월말 종가")
    app.select("리밸런싱 시점")
    assert app.review.editor.evidence_view.toPlainText() == "사장이 채움"


def test_AI가_찾은_값을_비워_저장하려_하면_막고_이유를_보인다(app):
    _reviewing(app)
    item = app.select("투자 대상")
    app.review.editor.value_edit.setPlainText("   ")
    app.click(app.review.editor.save_button)
    assert item.value == "SPY, QQQ" and not app.review.editor.error_label.isHidden()
    assert "값을 비울 수 없습니다" in app.review.editor.error_label.text()


def test_바꾸지_않고_저장하면_아무것도_바뀌지_않는다(app):
    _reviewing(app)
    item = app.select("신호·점수 공식")
    before = item.status
    app.click(app.review.editor.save_button)
    assert item.status == before == "picture"


def test_AI_값으로_되돌리기는_값과_상태를_AI가_정리한_직후로_돌린다(app):
    _reviewing(app)
    item = app.select("신호·점수 공식")
    editor = app.review.editor
    assert not editor.revert_button.isEnabled()  # 아직 고치지 않았다
    editor.value_edit.setPlainText("다른 값")
    app.click(editor.save_button)
    app.select("신호·점수 공식")
    assert editor.revert_button.isEnabled()
    app.click(editor.revert_button)
    assert (item.value, item.status) == ("12×1M + 4×3M", "picture")
    stored = next(i for i in all_items(app.store.find(app.window._found.ref).strategies) if i.name == "신호·점수 공식")
    assert (stored.value, stored.status) == ("12×1M + 4×3M", "picture")


def test_확인할_인자가_남아_있으면_MD_완성이_꺼져_있고_모두_처리하면_켜진다(app):
    _reviewing(app)
    page = app.review
    while remaining(page.record.strategies):
        assert not page.finish_button.isEnabled()
        app.click(page.editor.confirm_button)
    assert page.finish_button.isEnabled() and page.count_label.text() == "모든 인자를 확인했습니다"
    assert not page.check_notice.isVisible() or "확인 필요" not in page.check_notice.text()


# ── MD 완성과 열기 ──


def _finish_all(app: App):
    record = _reviewing(app)
    while remaining(record.strategies):
        app.click(app.review.editor.confirm_button)
    app.click(app.review.finish_button)
    return record


def test_MD_완성을_누르면_문서가_저장되고_편집이_잠기고_저장_위치와_열기_버튼이_나온다(app):
    record = _finish_all(app)
    page = app.review
    path = app.window._pipeline.document_path(record)
    assert path.is_file() and path.read_text(encoding="utf-8").startswith("---\n")
    assert page.count_label.text() == "MD를 완성했습니다 (사장 검수함)"
    assert (
        page.finish_button.isHidden() and not page.open_doc_button.isHidden() and not page.open_folder_button.isHidden()
    )
    assert record.doc_folder in page.path_label.text() and "전략문서.md" in page.path_label.text()
    assert page.editor.value_edit.isReadOnly()
    assert not page.editor.confirm_button.isEnabled() and not page.editor.save_button.isEnabled()
    assert app.window.statusBar().currentMessage().startswith("완성 · 2026-12-22 오후 2:15")


def test_완성한_뒤에는_값을_고칠_수_없다(app):
    record = _finish_all(app)
    item = app.select("투자 대상")
    app.review.editor.value_edit.setPlainText("고치려는 값")
    app.review._on_save("고치려는 값")  # 버튼이 꺼져 있어도 직접 불러도 막힌다
    assert item.value == "SPY, QQQ" and record.stage == "done"


def test_문서_열기_폴더_열기_원문_열기는_기본_프로그램에_맡긴다(app):
    record = _finish_all(app)
    app.click(app.review.open_doc_button)
    app.click(app.review.open_folder_button)
    app.click(app.review.source.open_button)
    doc = app.window._pipeline.document_path(record)
    assert app.opener.paths == [doc, doc.parent]
    assert app.opener.urls == [PAGE_URL]


def test_문서_파일이_사라졌으면_열지_않고_이유를_알린다(app):
    record = _finish_all(app)
    app.window._pipeline.document_path(record).unlink()
    app.click(app.review.open_doc_button)
    assert app.opener.paths == [] and "문서 파일을 찾지 못했습니다" in app.window.statusBar().currentMessage()


def test_새_글_변환을_누르면_변환_화면으로_돌아가고_입력칸이_비어_있다(app):
    _reviewing(app)
    app.click(app.window.action_button)
    window = app.window
    assert window.stack.currentWidget() is window.convert_page
    assert window.link_input.text() == "" and not window.link_input.isReadOnly()
    assert window.action_button.text() == "변환" and window.statusBar().currentMessage() == "준비됨"


# ── 같은 글을 다시 넣었을 때 ──


def test_검수하던_글을_다시_넣으면_검수_중인_글이_나오고_AI를_부르지_않는다(app):
    _reviewing(app)
    app.click(app.window.action_button)  # 새 글 변환
    app.convert()  # 같은 링크
    assert app.extractor.calls == 1
    text = app.notice_text()
    assert "이 글은 검수하던 중입니다" in text and "확인할 인자 3개 남음" in text
    notice = app.window.convert_page.notice
    assert list(notice.buttons) == ["resume", "reconvert"]
    assert app.window.statusBar().currentMessage() == "검수하던 글입니다"


def test_프로그램을_닫았다_열어도_이어서_검수하면_그_상태_그대로다(qtbot, tmp_path):
    app = App(qtbot, tmp_path)
    _reviewing(app)
    app.select("신호·점수 공식")
    app.click(app.review.editor.confirm_button)
    app.window.close()
    reopened = app.new_window()  # 같은 저장소, 새 창
    reopened.link_input.setText(PAGE_URL)
    reopened.submit()
    assert "확인할 인자 2개 남음" in reopened.convert_page.notice.text()
    app.click(reopened.convert_page.notice.buttons["resume"])
    assert reopened.review_page.count_label.text() == "확인할 인자 2개 남음"
    assert next(i for i in reopened.review_page.table.items() if i.name == "신호·점수 공식").status == "confirmed"
    assert app.extractor.calls == 1


def test_완성한_글을_다시_넣으면_완성일과_세_버튼이_나온다(app):
    _finish_all(app)
    app.click(app.window.action_button)
    app.convert()
    assert "2026-12-22 오후 2:15에 MD를 완성했습니다. (사장 검수함)" in app.notice_text()
    assert list(app.window.convert_page.notice.buttons) == ["open_doc", "review_again", "reconvert"]
    assert app.extractor.calls == 1 and app.window.statusBar().currentMessage() == "이미 완성한 글입니다"


def test_완성한_글의_문서_열기(app):
    record = _finish_all(app)
    app.click(app.window.action_button)
    app.convert()
    app.click(app.window.convert_page.notice.buttons["open_doc"])
    assert app.opener.paths == [app.window._pipeline.document_path(record)]


def test_다시_검수를_누르면_고칠_수_있는_검수_화면으로_열린다(app):
    _finish_all(app)
    app.click(app.window.action_button)
    app.convert()
    app.click(app.window.convert_page.notice.buttons["review_again"])
    page = app.review
    assert app.window.stack.currentWidget() is page and page.record.stage == "reviewing"
    assert not page.finish_button.isHidden() and page.finish_button.isEnabled()
    app.select("투자 대상")
    page.editor.value_edit.setPlainText("SPY")
    app.click(page.editor.save_button)
    assert next(i for i in page.record.strategies[0].params if i.name == "투자 대상").status == "edited"


def test_다시_검수한_뒤_다시_완성하면_같은_문서가_바뀐다_문서는_하나다(app):
    record = _finish_all(app)
    first_path = app.window._pipeline.document_path(record)
    app.click(app.window.action_button)
    app.convert()
    app.click(app.window.convert_page.notice.buttons["review_again"])
    app.select("투자 대상")
    app.review.editor.value_edit.setPlainText("SPY")
    app.click(app.review.editor.save_button)
    app.click(app.review.finish_button)
    assert "SPY" in first_path.read_text(encoding="utf-8").split("투자 대상")[1].splitlines()[0]
    assert len([p for p in app.store.root.iterdir() if p.is_dir() and not p.name.startswith("_")]) == 1


def test_처음부터_다시_변환_취소는_아무것도_바꾸지_않는다(qtbot, tmp_path):
    app = App(qtbot, tmp_path, dialogs=FakeDialogs(reconvert=False))
    _reviewing(app)
    app.click(app.window.action_button)
    app.convert()
    app.click(app.window.convert_page.notice.buttons["reconvert"])
    assert app.dialogs.asked == ["reconvert"] and app.extractor.calls == 1
    assert not app.window.busy and "검수하던 중" in app.notice_text()


def test_처음부터_다시_변환을_확인하면_새로_변환해_검수_화면을_연다(app):
    _reviewing(app)
    app.select("신호·점수 공식")
    app.click(app.review.editor.confirm_button)  # 검수하던 내용
    app.click(app.window.action_button)
    app.convert()
    app.click(app.window.convert_page.notice.buttons["reconvert"])
    app.qtbot.waitUntil(lambda: not app.window.busy, timeout=10000)
    assert app.extractor.calls == 2 and app.window.stack.currentWidget() is app.review
    assert app.review.count_label.text() == "확인할 인자 3개 남음"  # 하던 검수는 버려졌다


# ── 닫기 ──


def test_변환_중에_닫으려_하면_먼저_묻고_취소하면_닫히지_않는다(qtbot, tmp_path):
    gate = threading.Event()
    app = App(qtbot, tmp_path, extractor=FakeExtractor(gate=gate), dialogs=FakeDialogs(close=False))
    app.window.link_input.setText(PAGE_URL)
    app.click(app.window.action_button)
    qtbot.waitUntil(lambda: app.extractor.calls == 1, timeout=10000)
    assert app.window.close() is False and app.dialogs.asked == ["close"] and app.window.isVisible()
    gate.set()
    qtbot.waitUntil(lambda: not app.window.busy, timeout=10000)
    assert app.window.close() is True  # 변환이 끝났으면 묻지 않고 닫힌다
    assert app.dialogs.asked == ["close"]


# ── 화면 목록 ──


def test_창_크기는_기본_1120x720_최소_900x600이다(app):
    assert (app.window.width(), app.window.height()) == (1120, 720)
    assert (app.window.minimumWidth(), app.window.minimumHeight()) == (900, 600)


def test_화면_사진_목록의_모든_상태가_만들어진다(qtbot):
    from gui.screens import SCREENS

    for name, build in SCREENS.items():
        widget = build()
        qtbot.addWidget(widget)
        assert widget is not None, name


def test_NEEDS_REVIEW는_검수_화면의_표시와_같다():
    assert NEEDS_REVIEW == {"picture", "ambiguous", "check"}
