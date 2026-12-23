"""전략 문서 테스트(완성 기준 12~17, 21): 머리말, 인자표, 상태·근거 표기, 사진, 같은 글의 문서는 하나."""

import pytest

from tools.article import Block
from tools.document import DOC_NAME, PICTURE_DIR, DocumentError, folder_name, render_document, write_document
from tools.images import FigureFile
from tools.records import Record, Store
from tools.review import Evidence, Item, Performance, Strategy

DONE = "2026-12-22T14:31:00+09:00"


def _item(name, value, status, ai_status=None, ai_value=None, evidence=None):
    return Item(name, value, status, value if ai_value is None else ai_value, ai_status or status, evidence or [])


def _text(quote, found=True):
    return Evidence("text", quote, None, found)


def _record(**overrides) -> Record:
    params = [
        _item("투자 대상", "SPY, QQQ", "sure", evidence=[_text("SPY, QQQ에 투자합니다.")]),
        _item("신호·점수 공식", "12×1M + 4×3M", "confirmed", "picture", evidence=[Evidence("figure", "", 2, True)]),
        _item(
            "매수·매도·비중 규칙",
            "4개 이상 100%",
            "edited",
            "ambiguous",
            "4개만 넘어도",
            [Evidence("figure", "", 4, True), _text("4개만 넘어도 자산 전체를", True)],
        ),
        _item("리밸런싱 시점", "월말 종가", "filled", "absent", ""),
        _item("거래 비용·세금", "", "absent"),
        _item("백테스트 기간", "20년", "confirmed", "check", evidence=[_text("없는 문장 | 표", False)]),
    ]
    performance = Performance(
        "본문", "최근 20년", "블로그 본문", [_item("연평균 수익률", "12.9%", "sure", evidence=[_text("CAGR 12.9%")])]
    )
    base = dict(  # noqa: C408 (이름 붙인 인자가 읽기 쉽다)
        key="naver:kimwh253967/222990512771",
        kind="naver",
        slug="kimwh253967_222990512771",
        source_url="https://m.blog.naver.com/kimwh253967/222990512771",
        title="퀀트투자, VAA 중도형 전략",
        converted_at="2026-12-22T14:15:00+09:00",
        model="gemini-test",
        author="감부",
        published="2023-01-21",
        blocks=[
            Block("text", "그림 앞 문장입니다."),
            Block("figure", figure_no=1, image_url="https://x/1"),
            Block("figure", figure_no=2, image_url="https://x/2"),
        ],
        figures=[
            FigureFile(1, "001.png", "image/png", 10, 10),
            FigureFile(2, None, "", 0, 0, "사진을 받지 못했습니다 (오류 404)"),
        ],
        strategies=[Strategy("VAA 중도형", params, [performance])],
    )
    return Record(**(base | overrides))


def _only_confirmed(record: Record) -> Record:
    for strategy in record.strategies:
        for item in strategy.params:
            if item.status in ("check", "picture", "ambiguous"):
                item.status = "confirmed"
    return record


def test_머리말에_S_Info_이름과_BlogtoMD_항목이_있다():
    text = render_document(_record())
    head = text.split("---")[1]
    for line in (
        'title: "퀀트투자, VAA 중도형 전략"',
        "source_url: https://m.blog.naver.com/kimwh253967/222990512771",
        "author: 감부",
        "published: 2023-01-21",
        "retrieved: 2026-12-22",
        "blog_kind: 네이버 블로그",
        "converted_at: 2026-12-22T14:15:00+09:00",
        "ai_model: gemini-test",
        "reviewed: 사장 검수함",
    ):
        assert line in head, line


def test_글쓴이와_게시일이_없으면_글에_없음으로_적는다():
    head = render_document(_record(author=None, published=None)).split("---")[1]
    assert "author: 글에 없음" in head and "published: 글에 없음" in head


def test_본문이_잘렸을_수_있으면_머리말과_본문에_경고를_단다():
    text = render_document(_record(truncated=True))
    assert "truncated: 본문이 잘렸을 수 있음" in text.split("---")[1]
    assert "본문이 잘렸을 수 있음" in text.split("---", 2)[2]


def test_전략마다_백테스트_인자표와_블로그_주장_성과가_있다():
    text = render_document(_record())
    assert "## 전략 1. VAA 중도형" in text
    assert "### 백테스트 인자" in text and "| 인자 | 값 | 상태 | 근거 |" in text
    assert "### 블로그 주장 성과 · 본문 (기간: 최근 20년, 출처: 블로그 본문)" in text
    assert "| 연평균 수익률 | 12.9% | 확실 |" in text


def test_전략이_둘_이상이면_번호가_붙은_절로_나뉜다():
    record = _record()
    record.strategies.append(Strategy("두 번째", [_item("투자 대상", "TLT", "sure", evidence=[_text("TLT")])]))
    text = render_document(record)
    assert text.index("## 전략 1. VAA 중도형") < text.index("## 전략 2. 두 번째")


def test_상태는_검수를_마친_최종_상태이고_확인과_수정에는_AI_직후_상태도_적는다():
    text = render_document(_record())
    assert "| 투자 대상 | SPY, QQQ | 확실 |" in text
    assert "| 신호·점수 공식 | 12×1M + 4×3M | 사장 확인 (AI 직후: 그림에서 읽음) |" in text
    assert "| 거래 비용·세금 | (글에 없음) | 글에 없음 |" in text


def test_사장_수정_행에는_AI가_처음_낸_값도_적는다():
    text = render_document(_record())
    row = next(line for line in text.splitlines() if line.startswith("| 매수·매도·비중 규칙"))
    assert "사장 수정 (AI 직후: 애매함, AI 처음 값: 4개만 넘어도)" in row


def test_근거는_원문_문장_그림_번호_애매함은_둘_다_적는다():
    text = render_document(_record())
    assert '"SPY, QQQ에 투자합니다."' in text
    row = next(line for line in text.splitlines() if line.startswith("| 신호·점수 공식"))
    assert row.endswith("| 그림 2 |")
    ambiguous = next(line for line in text.splitlines() if line.startswith("| 매수·매도·비중 규칙"))
    assert "그림 4" in ambiguous and '"4개만 넘어도 자산 전체를"' in ambiguous


def test_사장이_채운_값의_근거는_사장이_채움이다():
    row = next(line for line in render_document(_record()).splitlines() if line.startswith("| 리밸런싱 시점"))
    assert row.endswith("| 사장이 채움 |") and "| 월말 종가 | 사장이 채움 |" in row


def test_원문에서_찾지_못한_근거는_그렇다고_표시한다():
    row = next(line for line in render_document(_record()).splitlines() if line.startswith("| 백테스트 기간"))
    assert "원문에서 찾지 못함" in row


def test_표_안의_세로선과_줄바꿈은_표가_깨지지_않게_바꾼다():
    row = next(line for line in render_document(_record()).splitlines() if line.startswith("| 백테스트 기간"))
    assert "없는 문장 \\| 표" in row
    record = _record()
    record.strategies[0].params[0].value = "첫 줄\n둘째 줄"
    assert "첫 줄<br>둘째 줄" in render_document(record)


def test_사진은_번호와_글_속_위치_바로_앞_문장과_함께_문서에_넣는다():
    text = render_document(_record())
    assert "### 그림 1" in text and f"![그림 1]({PICTURE_DIR}/001.png)" in text
    assert "글 속 위치: 그림 앞 문장입니다." in text


def test_받지_못한_사진은_문서에_받지_못했다고_적는다():
    text = render_document(_record())
    assert "### 그림 2" in text and "사진을 받지 못했습니다 (오류 404)" in text
    assert "![그림 2]" not in text


def test_바로_앞_문장이_없는_사진은_글_맨_앞이라고_적는다():
    record = _record(
        blocks=[Block("figure", figure_no=1, image_url="https://x/1")],
        figures=[FigureFile(1, "001.png", "image/png", 1, 1)],
    )
    assert "글 속 위치: 글 맨 앞" in render_document(record)


def test_폴더_이름은_변환일_블로그_종류_글_식별자다():
    assert folder_name(_record()) == "2026-12-22_naver_kimwh253967_222990512771"


def _store_for(tmp_path, record, image=b"PNG"):
    store = Store(tmp_path)
    workspace = store.new_workspace(record.slug)
    (workspace / "images").mkdir()
    (workspace / "images" / "001.png").write_bytes(image)
    store.adopt_workspace(record)
    return store


def test_확인할_인자가_남아_있으면_문서를_만들지_않는다(tmp_path):
    record = _record()
    record.strategies[0].params[4].status = "check"  # 아직 사장이 확인하지 않은 인자 하나
    store = _store_for(tmp_path, record)
    with pytest.raises(DocumentError, match="확인할 인자"):
        write_document(store, record, DONE)
    assert not (tmp_path / folder_name(record)).exists()
    assert (record.stage, record.completed_at, record.doc_folder) == ("reviewing", None, None)


def test_완성하면_문서와_사진이_저장되고_기록이_완성이_된다(tmp_path):
    record = _only_confirmed(_record())
    store = _store_for(tmp_path, record, image=b"PNGDATA")
    path = write_document(store, record, DONE)
    folder = tmp_path / folder_name(record)
    assert path == folder / DOC_NAME and path.read_text(encoding="utf-8").startswith("---\n")
    assert (folder / PICTURE_DIR / "001.png").read_bytes() == b"PNGDATA"
    assert (record.stage, record.completed_at, record.doc_folder) == ("done", DONE, folder_name(record))
    assert "completed_at: 2026-12-22T14:31:00+09:00" in path.read_text(encoding="utf-8")


def test_완성_기록은_저장되어_다시_열어도_완성이다(tmp_path):
    from tools.links import parse_link

    record = _only_confirmed(_record())
    store = _store_for(tmp_path, record)
    write_document(store, record, DONE)
    loaded = store.find(parse_link(record.source_url))
    assert (loaded.stage, loaded.doc_folder) == ("done", folder_name(record))


def test_다시_완성하면_같은_문서를_새_내용으로_바꾸고_옛_사진은_남기지_않는다(tmp_path):
    record = _only_confirmed(_record())
    store = _store_for(tmp_path, record)
    write_document(store, record, DONE)
    stale = tmp_path / folder_name(record) / PICTURE_DIR / "099.png"
    stale.write_bytes(b"old")
    record.strategies[0].params[0].value = "바뀐 값"
    write_document(store, record, "2026-12-22T15:00:00+09:00")
    folder = tmp_path / folder_name(record)
    assert "바뀐 값" in (folder / DOC_NAME).read_text(encoding="utf-8")
    assert not stale.exists()
    assert [p.name for p in tmp_path.iterdir() if p.name != "_work"] == [folder_name(record)]


def test_다시_변환해_변환일이_바뀌면_옛_날짜_폴더를_지워_문서가_둘이_되지_않게_한다(tmp_path):
    record = _only_confirmed(_record())
    store = _store_for(tmp_path, record)
    write_document(store, record, DONE)
    old_folder = record.doc_folder
    record.converted_at = "2026-12-25T09:00:00+09:00"
    write_document(store, record, "2026-12-25T09:30:00+09:00")
    names = sorted(p.name for p in tmp_path.iterdir() if p.name != "_work")
    assert names == ["2026-12-25_naver_kimwh253967_222990512771"] and old_folder not in names
    assert record.doc_folder == names[0]


def test_완성_기록을_저장하다_실패하면_옛_문서와_기록을_그대로_되돌린다(tmp_path, monkeypatch):
    from tools.records import StoreError

    record = _only_confirmed(_record())
    store = _store_for(tmp_path, record)
    write_document(store, record, DONE)
    folder = tmp_path / folder_name(record)
    before = (folder / DOC_NAME).read_text(encoding="utf-8")
    record.strategies[0].params[0].value = "바뀐 값"

    def broken(_record):
        raise StoreError("저장 실패")

    monkeypatch.setattr(store, "save", broken)
    with pytest.raises(DocumentError):
        write_document(store, record, "2026-12-22T15:00:00+09:00")
    assert (folder / DOC_NAME).read_text(encoding="utf-8") == before
    assert (record.stage, record.completed_at) == ("done", DONE)
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([folder_name(record), "_work"])


def test_처음_완성하다_기록_저장이_실패하면_만든_문서_폴더도_남기지_않는다(tmp_path, monkeypatch):
    from tools.records import StoreError

    record = _only_confirmed(_record())
    store = _store_for(tmp_path, record)

    def broken(_record):
        raise StoreError("저장 실패")

    monkeypatch.setattr(store, "save", broken)
    with pytest.raises(DocumentError):
        write_document(store, record, DONE)
    assert [p.name for p in tmp_path.iterdir()] == ["_work"]
    assert (record.stage, record.completed_at, record.doc_folder) == ("reviewing", None, None)


@pytest.mark.parametrize("bad", ["_work", ".", "a/b"])
def test_기록에_적힌_옛_문서_폴더가_폴더_이름이_아니면_지우지_않는다(tmp_path, bad):
    record = _only_confirmed(_record())
    store = _store_for(tmp_path, record)
    (tmp_path / "a" / "b").mkdir(parents=True)
    record.doc_folder = bad
    write_document(store, record, DONE)
    assert (tmp_path / "_work").is_dir() and (tmp_path / "a" / "b").is_dir()
    assert (tmp_path / folder_name(record) / DOC_NAME).is_file()


def test_머리말_값에_콜론이_있어도_YAML이_깨지지_않게_따옴표로_감싼다():
    text = render_document(_record(author="Alpha Architect: Wesley Gray"))
    assert 'author: "Alpha Architect: Wesley Gray"' in text
    assert "author: 감부" in render_document(_record(author="감부"))
